#!/usr/bin/env python3
"""Discover existing project checks; execute only explicitly selected checks."""
import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "software-engineer/scripts"))
from _project import InputError, configure_console, detect_checks, emit, positive_timeout, project_root, python_for, run_process


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--python", help="Python executable override.")
    parser.add_argument("--list", action="store_true", help="List only (also the default when --check is omitted).")
    parser.add_argument("--check", action="append", default=[], help="Exact detected check name. Repeat to select several; no implicit 'all'.")
    parser.add_argument("--timeout", type=positive_timeout, default=120)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = project_root(args.root)
        interpreter = python_for(root, args.python)
        checks = detect_checks(root, interpreter)
        by_name = {check.name: check for check in checks}
        missing = set(args.check) - by_name.keys()
        if missing:
            raise InputError("Unknown checks: " + ", ".join(sorted(missing)))
        if args.list and args.check:
            raise InputError("--list cannot be combined with --check")
        if not args.check:
            data = {"status": "DISCOVERED", "message": "Read-only detection; no checks executed.",
                    "exit_code": 0, "checks": [check.info() for check in checks]}
        else:
            results = []
            for name in dict.fromkeys(args.check):
                check = by_name[name]
                if name.startswith("test-"):
                    runner = Path(__file__).resolve().parents[2] / "test-business-service/scripts/run_tests.py"
                    command = [sys.executable, str(runner), "--root", str(root), "--python", interpreter, "--runner", name[5:], "--json", "--timeout", str(args.timeout)]
                    if args.dry_run:
                        command.append("--dry-run")
                        # Plan only: do not launch even the runner.
                        results.append({"status": "DRY_RUN", "returncode": None, "command": command, "exit_code": 0})
                    else:
                        result = run_process(command, root, args.timeout + 5)
                        # Preserve the test utility's distinct no-tests/dependency/unknown result.
                        if result["returncode"] is not None:
                            result["exit_code"] = result["returncode"]
                        results.append(result)
                elif args.dry_run:
                    results.append({"status": "DRY_RUN", "returncode": None, "command": check.argv, "exit_code": 0})
                else:
                    results.append(run_process(check.argv, root, args.timeout))
            code = next((result["exit_code"] for result in results if result["exit_code"]), 0)
            data = {"status": "DRY_RUN" if args.dry_run else ("CHECKS_OK" if not code else "CHECKS_FAILED"),
                    "message": "Only selected commands were considered; command success is not proof of business coverage.",
                    "exit_code": code, "results": results}
    except (InputError, OSError, ValueError, TypeError) as error:
        data = {"status": "ERROR", "exit_code": 2, "message": str(error)}
    emit(data, args.json)
    return data["exit_code"]


if __name__ == "__main__":
    configure_console()
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
