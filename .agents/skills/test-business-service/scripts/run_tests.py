#!/usr/bin/env python3
"""Run configured tests without installing tooling; missing tests are never a pass."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "software-engineer/scripts"))
from _project import (InputError, configure_console, emit, positive_timeout, project_root, python_for,
                      python_test_definitions, run_process, test_runners)


RUNNERS = ("auto", "django", "pytest", "unittest", "maven", "gradle", "jest", "vitest")


def command_for(root, runner, python, targets, report, keepdb=False):
    for target in targets:
        if target.startswith("-") or "\x00" in target:
            raise InputError("Targets must be test selectors, not command-line options.")
    if runner == "django":
        if not (root / "manage.py").is_file():
            raise InputError("Django runner requires manage.py")
        if any("/" in target or "\\" in target or target.endswith(".py") for target in targets):
            raise InputError("Django targets must be dotted labels, e.g. tests.integration.test_customer_flow")
        return [python, "manage.py", "test", *targets, "--noinput", *(["--keepdb"] if keepdb else [])]
    if runner == "pytest":
        return [python, "-m", "pytest", *targets, "--junitxml", str(report)]
    if runner == "unittest":
        return [python, "-m", "unittest", *(targets or ["discover"]), "-v"]
    if runner in {"maven", "gradle"}:
        manifest = "pom.xml" if runner == "maven" else "build.gradle"
        if runner == "maven" and not (root / manifest).exists():
            raise InputError("Maven runner requires pom.xml")
        if runner == "gradle" and not any((root / p).exists() for p in ("build.gradle", "build.gradle.kts")):
            raise InputError("Gradle runner requires build.gradle or build.gradle.kts")
        # Bootstrap wrappers may download a build distribution even in offline mode.
        # Use only an already-installed build tool; never launch a wrapper implicitly.
        program = "mvn" if runner == "maven" else "gradle"
        if runner == "maven":
            return [program, "-B", "-o", "test", *(["-Dtest=" + ",".join(targets)] if targets else [])]
        return [program, "--offline", "--console=plain", "test", *[arg for target in targets for arg in ("--tests", target)]]
    if runner in {"jest", "vitest"}:
        entry = "jest/bin/jest.js" if runner == "jest" else "vitest/vitest.mjs"
        script = root / "node_modules" / entry
        if not script.is_file():
            raise FileNotFoundError(f"Local {runner} is not installed: {script}")
        if runner == "jest":
            return ["node", str(script), "--runInBand", "--watch=false", "--json", "--outputFile", str(report), *targets]
        return ["node", str(script), "run", "--reporter=json", "--outputFile", str(report), *targets]
    raise InputError(f"Unsupported runner: {runner}")


def java_reports(root):
    result = {}
    # Multi-module reports are supported; ignore unrelated dependencies/caches.
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in {".git", ".venv", "node_modules", ".agents", ".gradle"}]
        path = Path(directory)
        if "surefire-reports" in path.parts or "test-results" in path.parts:
            for name in files:
                if name.startswith("TEST-") and name.endswith(".xml"):
                    file = path / name
                    result[file] = (file.stat().st_mtime_ns, file.stat().st_size)
    return result


def junit_counts(paths):
    tests = skipped = failures = 0
    for path in paths:
        tree = ET.parse(path).getroot()
        suites = [tree] if tree.tag == "testsuite" else list(tree.iter("testsuite"))
        # Nested aggregate suites: use only leaf suites to avoid double counting.
        for suite in suites:
            if suite.findall("testsuite"):
                continue
            tests += int(suite.get("tests", "0"))
            skipped += int(suite.get("skipped", "0"))
            failures += int(suite.get("failures", "0")) + int(suite.get("errors", "0"))
    return tests, skipped, failures


def classify(result, runner, report, root, before):
    if result["exit_code"] != 0:
        if runner == "pytest" and result["returncode"] == 5:
            result.update(status="NO_TESTS", exit_code=4, tests=0)
        elif runner in {"unittest", "django"} and result["returncode"] == 5 and re.search(r"\bRan 0 tests\b", result["stdout"] + result["stderr"]):
            result.update(status="NO_TESTS", exit_code=4, tests=0)
        return result
    tests = skipped = failures = None
    try:
        if runner in {"django", "unittest"}:
            output = result["stdout"] + "\n" + result["stderr"]
            matches = re.findall(r"\bRan (\d+) tests?\b", output)
            if matches:
                tests = int(matches[-1])
                skipped_matches = re.findall(r"\bskipped=(\d+)", output)
                skipped = int(skipped_matches[-1]) if skipped_matches else 0
                failures = 0
        elif runner == "pytest" and report.is_file():
            tests, skipped, failures = junit_counts([report])
        elif runner in {"jest", "vitest"} and report.is_file():
            data = json.loads(report.read_text(encoding="utf-8-sig"))
            tests = int(data["numTotalTests"])
            skipped = int(data.get("numPendingTests", 0)) + int(data.get("numTodoTests", 0))
            failures = int(data.get("numFailedTests", 0))
            if data.get("success") is False:
                failures = max(1, failures)
        elif runner in {"maven", "gradle"}:
            after = java_reports(root)
            fresh = [path for path, stamp in after.items() if before.get(path) != stamp]
            if fresh:
                tests, skipped, failures = junit_counts(fresh)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        result.update(status="UNVERIFIED", exit_code=5, diagnostic=f"Invalid test report: {error}")
        return result
    if tests is None:
        result.update(status="UNVERIFIED", exit_code=5, diagnostic="Process exited 0 but no supported fresh test summary was found. This is not a verified pass.")
    elif failures:
        result.update(status="FAILED", exit_code=1, tests=tests, skipped=skipped, failures=failures)
    elif tests == 0:
        result.update(status="NO_TESTS", exit_code=4, tests=0)
    elif skipped >= tests:
        result.update(status="ALL_SKIPPED", exit_code=4, tests=tests, skipped=skipped)
    else:
        result.update(tests=tests, skipped=skipped, failures=0)
    return result


def execute_tests(root, runner="auto", targets=(), python=None, dry_run=False, timeout=120, keepdb=False):
    detected = test_runners(root)
    if runner == "auto":
        if not detected:
            raise InputError("No supported test configuration detected; specify --runner when appropriate.")
        if len(detected) > 1:
            raise InputError(f"Multiple test runners detected: {', '.join(detected)}. Select --runner explicitly.")
        runner = detected[0]
    if keepdb and runner != "django":
        raise InputError("--keepdb is supported only for Django.")
    interpreter = python_for(root, python)
    inventory = python_test_definitions(root, targets) if runner in {"django", "pytest", "unittest"} else None
    warnings = []
    if inventory and inventory["test_definitions"] == 0:
        warnings.append("No Python test definitions found in the selected scope. TODO files are not business-test coverage; the actual runner remains authoritative.")
    if inventory:
        warnings.extend(inventory["errors"])
    if runner in {"jest", "vitest"}:
        warnings.append("Uses the installed local test CLI and its config; package.json test-script wrapper flags are not inherited. Review them before execution.")
    if dry_run:
        # No temporary directory, dependency probe, process, report or cache is created.
        report = Path("<temporary-test-report.json>" if runner in {"jest", "vitest"} else "<temporary-junit.xml>")
        command = command_for(root, runner, interpreter, list(targets), report, keepdb=keepdb)
        return {"status": "DRY_RUN", "exit_code": 0, "message": f"Selected {runner}; nothing executed.",
                "runner": runner, "inventory": inventory, "checks": [{"name": runner, "kind": "test", "argv": command}], "warnings": warnings}
    with tempfile.TemporaryDirectory(prefix="skill-tests-") as temporary:
        report = Path(temporary) / ("tests.json" if runner in {"jest", "vitest"} else "tests.xml")
        command = command_for(root, runner, interpreter, list(targets), report, keepdb=keepdb)
        before = java_reports(root) if runner in {"maven", "gradle"} else {}
        if runner in {"django", "pytest"}:
            module = "django" if runner == "django" else "pytest"
            probe = run_process([interpreter, "-c", f"import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('{module}') else 3)"], root, timeout)
            if probe["exit_code"] != 0:
                if probe["status"] not in {"TIMED_OUT", "ERROR"}:
                    probe.update(status="MISSING_TOOL", exit_code=3)
                return {"status": probe["status"], "exit_code": probe["exit_code"], "runner": runner,
                        "message": f"Cannot load {module} using selected Python. No dependencies installed.", "results": [probe], "warnings": warnings, "inventory": inventory}
        result = classify(run_process(command, root, timeout), runner, report, root, before)
        if result.get("diagnostic"):
            warnings.append(result["diagnostic"])
        return {"status": result["status"], "exit_code": result["exit_code"], "runner": runner,
                "message": f"{runner}: tests={result.get('tests', 'unknown')}, skipped={result.get('skipped', 'unknown')}; actual process exit={result['returncode']}",
                "results": [result], "inventory": inventory, "warnings": warnings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Project directory; no application code is modified by the runner itself.")
    parser.add_argument("--runner", choices=RUNNERS, default="auto")
    parser.add_argument("--target", action="append", default=[], help="Repeat for test files, dotted Django labels, or Java test selectors; no flags.")
    parser.add_argument("--python", help="Python executable, otherwise project .venv or current Python.")
    parser.add_argument("--timeout", type=positive_timeout, default=120)
    parser.add_argument("--keepdb", action="store_true", help="Django only: reuse an existing isolated test database.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true", help="Print machine-readable result, including captured logs.")
    args = parser.parse_args(argv)
    try:
        if args.keepdb and args.runner not in {"auto", "django"}:
            raise InputError("--keepdb is supported only for Django.")
        result = execute_tests(project_root(args.root), args.runner, args.target, args.python,
                               args.dry_run, args.timeout, keepdb=args.keepdb)
    except (InputError, OSError, ValueError) as error:
        result = {"status": "MISSING_TOOL" if isinstance(error, FileNotFoundError) else "ERROR",
                  "exit_code": 3 if isinstance(error, FileNotFoundError) else 2, "message": str(error)}
    emit(result, args.json)
    return result["exit_code"]


if __name__ == "__main__":
    configure_console()
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
