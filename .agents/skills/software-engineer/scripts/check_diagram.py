#!/usr/bin/env python3
"""Check one raw UML diagram and optionally render with an already installed local tool."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
from _project import InputError, configure_console, emit, positive_timeout, run_process


def inspect_source(text, format_, kind, strict=False):
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith(("%%", "'"))]
    if not lines:
        raise InputError("Diagram is empty")
    if format_ == "auto":
        format_ = "plantuml" if lines[0].startswith("@startuml") else "mermaid"
    if format_ == "mermaid":
        detected = {"sequenceDiagram": "sequence", "classDiagram": "class"}.get(lines[0])
        if detected is None:
            raise InputError("Expected raw sequenceDiagram or classDiagram source; extract one diagram from Markdown first.")
    else:
        if lines[0] != "@startuml" or lines[-1] != "@enduml" or sum(line.startswith("@start") for line in lines) != 1:
            raise InputError("PlantUML input must contain exactly one @startuml ... @enduml block, without output filename directives.")
        detected = kind  # PlantUML shares the same header for several UML types.
    if kind != "auto" and detected not in {kind, "auto"}:
        raise InputError(f"Requested {kind} diagram but found {detected}")
    relationships, warnings = [], []
    if format_ == "mermaid" and detected == "class":
        declared = set(re.findall(r"^\s*class\s+([A-Za-z_][\w-]*)", text, re.MULTILINE))
        pattern = r'^\s*([A-Za-z_][\w-]*)\s*(?:"[^"]*"\s*)?((?:<\|--|--\|>|\*--|--\*|o--|--o|<--|-->|<\.\.|\.\.>|--|\.\.))\s*(?:"[^"]*"\s*)?([A-Za-z_][\w-]*)'
        for left, relation, right in re.findall(pattern, text, re.MULTILINE):
            relationships.append({"left": left, "relation": relation, "right": right})
            undeclared = {left, right} - declared
            if undeclared:
                message = "Relationship uses implicitly declared classes: " + ", ".join(sorted(undeclared))
                if strict:
                    raise InputError(message + "; add explicit class declarations or omit --strict-references.")
                warnings.append(message)
    return format_, detected, relationships, warnings


def renderer_command(source, format_, destination, executable=None, jar=None):
    if format_ == "mermaid":
        if jar:
            raise InputError("--plantuml-jar is only valid for PlantUML")
        if executable:
            tool = Path(executable)
            command = ["node", str(tool.resolve())] if tool.suffix.lower() in {".js", ".mjs", ".cjs"} else [str(tool)]
        else:
            # Resolve the project's already-installed npm package without invoking npx.
            for parent in (source.parent, *source.parents):
                cli = parent / "node_modules/@mermaid-js/mermaid-cli/src/cli.js"
                if cli.is_file():
                    break
            else:
                cli = None
            command = ["node", str(cli)] if cli else ["mmdc"]
        return [*command, "-i", str(source), "-o", str(destination)]
    if jar:
        jar_path = Path(jar).resolve()
        if not jar_path.is_file():
            raise FileNotFoundError(f"PlantUML JAR not found: {jar_path}")
        command = ["java", "-jar", str(jar_path)]
    else:
        command = [executable or "plantuml"]
    # Render only a temporary source with a fixed safe basename.
    return [*command, "-charset", "UTF-8", "-failfast2", "-tsvg", "-o", str(destination.parent), str(source)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="One raw .mmd/.puml file (not a Markdown document).")
    parser.add_argument("--kind", choices=("auto", "sequence", "class"), default="auto")
    parser.add_argument("--format", choices=("auto", "mermaid", "plantuml"), default="auto")
    parser.add_argument("--renderer", help="Installed executable or Mermaid JS CLI path; no command-line fragments.")
    parser.add_argument("--plantuml-jar", help="Existing local PlantUML JAR; never downloaded.")
    parser.add_argument("--output", help="Optional new SVG preview path; existing files are never overwritten.")
    parser.add_argument("--structure-only", action="store_true", help="Only inspect supported headers/relationships; this is NOT syntax validation.")
    parser.add_argument("--strict-references", action="store_true", help="Require explicitly declared endpoints for supported Mermaid class relationships.")
    parser.add_argument("--timeout", type=positive_timeout, default=120)
    parser.add_argument("--dry-run", action="store_true", help="Read input and print intent; no tool, temporary file or output is created.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        source = Path(args.input).resolve()
        text = source.read_text(encoding="utf-8-sig")
        format_, kind, relations, warnings = inspect_source(text, args.format, args.kind, args.strict_references)
        output = Path(args.output).resolve() if args.output else None
        if output and (output.exists() or output.suffix.lower() != ".svg" or not output.parent.is_dir()):
            raise InputError("--output must be a new .svg path in an existing directory.")
        if args.structure_only and output:
            raise InputError("--structure-only cannot create a preview")
        data = {"status": "STRUCTURE_ONLY", "exit_code": 0, "message": "Supported structure checked; full syntax and UML semantics remain unverified.",
                "format": format_, "kind": kind, "relationships": relations, "warnings": warnings, "syntax_validated": False}
        if args.dry_run:
            command = renderer_command(source, format_, Path("<temporary-preview>/diagram.svg"), args.renderer, args.plantuml_jar)
            data.update(status="DRY_RUN", message="No rendering tool executed or output written.",
                        checks=[{"name": "diagram-render", "kind": "render", "argv": command}])
        elif not args.structure_only:
            with tempfile.TemporaryDirectory(prefix="skill-diagram-") as temporary:
                # Isolate renderer output, and do not honor filenames/directives from the input path.
                working = Path(temporary)
                isolated = working / ("diagram.mmd" if format_ == "mermaid" else "diagram.puml")
                isolated.write_text(text, encoding="utf-8")
                preview = working / "diagram.svg"
                # Resolve Mermaid's local CLI using the original source directory.
                command = renderer_command(source, format_, preview, args.renderer, args.plantuml_jar)
                command[-1 if format_ == "plantuml" else -3] = str(isolated)
                result = run_process(command, source.parent, args.timeout, {"PLANTUML_SECURITY_PROFILE": "SANDBOX"})
                data.update(status=result["status"], exit_code=result["exit_code"], results=[result])
                if result["exit_code"] == 0:
                    try:
                        svg_valid = preview.is_file() and ET.parse(preview).getroot().tag.rsplit("}", 1)[-1] == "svg"
                    except (OSError, ET.ParseError):
                        svg_valid = False
                    if not svg_valid:
                        data.update(status="FAILED", exit_code=1, message="Renderer exited 0 but did not create an SVG preview.")
                    else:
                        data.update(status="SYNTAX_VALIDATED", syntax_validated=True,
                                    message="Installed renderer accepted the diagram; UML semantic review is still required.")
                        if output:
                            # Exclusive creation also protects against a race after the existence check.
                            with output.open("xb") as destination:
                                destination.write(preview.read_bytes())
                            data["output"] = str(output)
                else:
                    data["message"] = "Rendering failed or its dependencies are unavailable; syntax has not been validated."
    except (OSError, ValueError, UnicodeError) as error:
        missing_tool = isinstance(error, FileNotFoundError) and source.is_file()
        data = {"status": "MISSING_TOOL" if missing_tool else "ERROR", "exit_code": 3 if missing_tool else 2,
                "message": str(error), "syntax_validated": False}
    emit(data, args.json)
    return data["exit_code"]


if __name__ == "__main__":
    configure_console()
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
