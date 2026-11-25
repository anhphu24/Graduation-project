#!/usr/bin/env python3
"""Validate the local engineering skills and optionally run a selected existing utility."""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path, PureWindowsPath
import re
import sys
from urllib.parse import unquote, urlparse

sys.dont_write_bytecode = True
from _project import InputError, configure_console, emit, positive_timeout, run_process


def metadata(text):
    """Validate our explicit two-scalar-field YAML contract without requiring PyYAML."""
    match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.DOTALL)
    if not match:
        raise InputError("Missing or unclosed YAML frontmatter")
    result = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        field = re.fullmatch(r"(name|description):\s+(.+?)\s*", line)
        if not field:
            raise InputError("Supported frontmatter: single-line name and description strings only; use the full skill-creator validator for other YAML forms.")
        key, value = field.groups()
        if key in result:
            raise InputError(f"Duplicate metadata field: {key}")
        if value.startswith(('"', "'")):
            if not value.endswith(value[0]):
                raise InputError(f"Unclosed quoted {key}")
            if value[0] == '"':
                try:
                    value = json.loads(value)
                except ValueError as error:
                    raise InputError(f"Unsupported quoted value: {error}") from error
            else:
                value = value[1:-1].replace("''", "'")
        elif value in {"|", ">", "true", "false", "null", "~"} or value[0] in "[{&*!" or ": " in value:
            raise InputError(f"{key} must be a scalar string; quote values containing YAML syntax")
        result[key] = value
    if set(result) != {"name", "description"}:
        raise InputError("Both name and description are required")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", result["name"]) or len(result["name"]) >= 64:
        raise InputError("Invalid skill name: use lower-case hyphenated words, under 64 characters")
    if not result["description"].strip() or len(result["description"]) > 1024:
        raise InputError("description must contain 1–1024 characters")
    return result


def resolve_reference(value, document, skills_root):
    value = unquote(value.strip().strip("<>"))
    if Path(value).is_absolute() or PureWindowsPath(value).is_absolute():
        raise InputError(f"Nonportable absolute reference: {value}")
    if urlparse(value).scheme or value.startswith("#"):
        return None
    value = value.split("#", 1)[0].split("?", 1)[0]
    if not value:
        return None
    if value.startswith(".agents/skills/"):
        return skills_root / value[len(".agents/skills/"):]
    return document.parent / value


def inspect_skills(root):
    if not root.is_dir():
        raise InputError(f"Skills directory does not exist: {root}")
    errors, skills, automation = [], [], []
    for directory in sorted(path for path in root.iterdir() if path.is_dir() and not path.name.startswith((".", "__"))):
        entry = directory / "SKILL.md"
        try:
            text = entry.read_text(encoding="utf-8-sig")
            info = metadata(text)
            if info["name"] != directory.name:
                raise InputError(f"Folder name {directory.name} does not match skill name {info['name']}")
            skills.append(info)
        except (OSError, ValueError, UnicodeError) as error:
            errors.append(f"{entry}: {error}")
            continue
        for document in [entry, *sorted((directory / "references").rglob("*.md"))]:
            try:
                content = document.read_text(encoding="utf-8-sig")
                links = re.findall(r"\[[^\]]*\]\(([^)]+)\)", content)
                # Check literal supporting paths, including shell examples. Wildcard patterns are not file references.
                literals = re.findall(r"`((?:\.\./[\w-]+/)*(?:scripts|references)/[\w./-]+\.(?:py|md|json))`", content)
                for reference in set(links + literals):
                    target = resolve_reference(reference, document, root)
                    if target is not None and not target.exists():
                        errors.append(f"{document}: missing reference {reference}")
            except (OSError, ValueError, UnicodeError) as error:
                errors.append(f"{document}: {error}")
        for script in sorted((directory / "scripts").rglob("*.py")):
            try:
                tree = ast.parse(script.read_text(encoding="utf-8-sig"), filename=str(script))
                is_cli = any(isinstance(node, ast.If) and "__name__" in ast.unparse(node.test) and "__main__" in ast.unparse(node.test) for node in tree.body)
                automation.append({"skill": directory.name, "script": str(script.relative_to(root)), "kind": "cli" if is_cli else "module"})
            except (SyntaxError, OSError, UnicodeError) as error:
                errors.append(f"{script}: {error}")
    if not skills:
        errors.append("No valid skills found")
    return {"status": "VALID" if not errors else "INVALID", "exit_code": 0 if not errors else 1,
            "message": f"Validated {len(skills)} skill(s), inspected {len(automation)} Python file(s). Frontmatter contract: name + description scalar strings.",
            "skills": skills, "automation": automation, "warnings": errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--run", choices=("self-tests", "project-list", "project-tests", "diagram"), help="Execute exactly one selected utility after structural validation.")
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--runner", default="auto", help="Test framework forwarded only with --run project-tests.")
    parser.add_argument("--target", action="append", default=[])
    parser.add_argument("--input", help="Raw diagram source, required with --run diagram.")
    parser.add_argument("--timeout", type=positive_timeout, default=120)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = Path(args.skills_root).resolve()
        data = inspect_skills(root)
        if data["exit_code"] == 0 and args.run:
            common = root / "software-engineer/scripts"
            if args.run == "self-tests":
                command = [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(common / "tests"), "-v"]
            elif args.run == "project-list":
                command = [sys.executable, "-B", str(root / "implement-software/scripts/verify_project.py"), "--root", args.project_root, "--list", "--json"]
            elif args.run == "project-tests":
                command = [sys.executable, "-B", str(root / "test-business-service/scripts/run_tests.py"), "--root", args.project_root, "--runner", args.runner, "--json"]
                for target in args.target:
                    command.extend(["--target", target])
            else:
                if not args.input:
                    raise InputError("--run diagram requires --input")
                command = [sys.executable, "-B", str(common / "check_diagram.py"), args.input, "--json"]
            if args.dry_run:
                data.update(status="DRY_RUN", checks=[{"name": args.run, "kind": "utility", "argv": command}], message="Structural validation completed; selected utility was not executed.")
            else:
                result = run_process(command, Path.cwd(), args.timeout)
                if result["returncode"] is not None:
                    result["exit_code"] = result["returncode"]
                data.update(results=[result], exit_code=result["exit_code"], status="UTILITY_OK" if not result["exit_code"] else "UTILITY_FAILED")
    except (OSError, ValueError, UnicodeError) as error:
        data = {"status": "ERROR", "exit_code": 2, "message": str(error)}
    if not args.json:
        for item in data.get("automation", []):
            print(f"  {item['kind']}: {item['script']}")
    emit(data, args.json)
    return data["exit_code"]


if __name__ == "__main__":
    configure_console()
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
