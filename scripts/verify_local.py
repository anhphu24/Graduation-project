#!/usr/bin/env python3
"""Run Food Rescue checks locally and write compact, reproducible evidence."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND / ".agents/skills/software-engineer/scripts"))
from _project import configure_console, python_for, run_process  # noqa: E402

configure_console()

HELPER_TEST = BACKEND / ".agents/skills/test-business-service/scripts/run_tests.py"
HELPER_CHECK = BACKEND / ".agents/skills/implement-software/scripts/verify_project.py"
EXPECTED_APP_DB = "food_rescue_phase2_dev"
EXPECTED_TEST_DB = "test_food_rescue_phase2_dev"
SECRET_NAMES = ("GEMINI_API_KEY", "TAVILY_API_KEY", "FOOD_RESCUE_PG_PASSWORD", "DJANGO_SECRET_KEY")
# Django's bare discovery omits schema_checks and some explicit API modules.
# This is the single list used by local verification and the Linux CI wrapper.
BACKEND_TEST_TARGETS = (
    "accounts.tests", "stores.tests",
    "catalog.tests", "catalog.schema_checks", "catalog.test_integration_setup",
    "recipes.tests", "recipes.schema_checks",
    "coupons.tests", "coupons.schema_checks", "coupons.postgres_checks",
    "api.tests", "api.test_accounts", "api.test_store_catalog", "api.test_recipes",
    "api.test_management", "api.test_dashboard", "api.test_recipe_sets",
    "api.test_coupons", "api.test_coupon_acquisition", "api.test_ai_recipes",
    "api.test_phase34b",
)

DB_PROBE = r"""
import ipaddress, json, os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_greenfield")
import django
django.setup()
from django.conf import settings
import psycopg
d = settings.DATABASES["default"]
expected = "test_food_rescue_phase2_dev"
if (d["ENGINE"] != "django.db.backends.postgresql" or
    d["NAME"] != "food_rescue_phase2_dev" or
    d["TEST"]["NAME"] != expected or
    d["HOST"] not in ("localhost", "127.0.0.1") or str(d["PORT"]) != "5432"):
    sys.exit("Refusing an unapproved PostgreSQL test target")
with psycopg.connect(dbname=expected, user=d["USER"], password=d["PASSWORD"],
                     host=d["HOST"], port=d["PORT"], connect_timeout=5) as connection:
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), current_user, inet_server_addr()::text, "
                       "(SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database())")
        name, user, address, owner = cursor.fetchone()
if (name != expected or user != d["USER"] or owner != d["USER"] or
    not address or not ipaddress.ip_address(address.split("/")[0]).is_loopback):
    print(json.dumps({"database": name, "user": user, "owner": owner, "loopback": address}))
    sys.exit("PostgreSQL test database identity, owner or loopback address mismatch")
print(json.dumps({"database": name, "owner": owner, "loopback": address}))
"""


def parse_counts(output: str, kind: str) -> tuple[int | None, int | None, int | None]:
    if kind == "django":
        ran = re.findall(r"\bRan (\d+) tests?\b", output)
        if not ran:
            return None, None, None
        skipped = re.findall(r"\bskipped=(\d+)", output)
        failures = re.findall(r"\bfailures=(\d+)", output)
        errors = re.findall(r"\berrors=(\d+)", output)
        return int(ran[-1]), int(skipped[-1]) if skipped else 0, (
            int(failures[-1]) if failures else 0) + (int(errors[-1]) if errors else 0)
    if kind == "tap":
        def value(name: str) -> int | None:
            values = re.findall(rf"(?m)^(?:#|ℹ)\s+{name}\s+(\d+)\s*$", output)
            return int(values[-1]) if values else None
        return value("tests"), value("skipped") or 0, value("fail")
    if kind == "browser":
        matches = re.findall(r"(?m)^\s*(\d+) passed(?:\s|$)", output)
        if not matches:
            return None, None, None
        failed = re.findall(r"(?m)^\s*(\d+) failed(?:\s|$)", output)
        skipped = re.findall(r"(?m)^\s*(\d+) skipped(?:\s|$)", output)
        return int(matches[-1]) + (int(failed[-1]) if failed else 0) + (
            int(skipped[-1]) if skipped else 0), int(skipped[-1]) if skipped else 0, (
            int(failed[-1]) if failed else 0)
    return None, None, None


def safe_text(value: str) -> str:
    for name in SECRET_NAMES:
        secret = os.environ.get(name, "")
        if secret:
            value = value.replace(secret, "[REDACTED]")
    return value


class Report:
    def __init__(self, mode: str, output: Path):
        self.mode = mode
        self.output = output
        self.steps: list[dict] = []
        self.started = time.monotonic()
        output.mkdir(parents=True, exist_ok=False)

    def add(self, name: str, result: dict | None, *, kind: str = "check", note: str = "") -> bool:
        if result is None:
            step = dict(name=name, status="NOT_RUN", tests=None, skipped=None, failures=None,
                        duration_seconds=0.0, exit_code=3, log=None, note=note)
        else:
            output = safe_text(result.get("stdout", "") + "\n" + result.get("stderr", ""))
            log = self.output / f"{name}.log"
            log.write_text(output, encoding="utf-8")
            tests, skipped, failures = parse_counts(output, kind)
            exit_code = result.get("returncode")
            if exit_code is None:
                exit_code = result.get("exit_code")
            if not note and result.get("status") == "TIMED_OUT":
                note = "Process timed out before the configured deadline."
            status = "PASS" if exit_code == 0 else "FAIL"
            if kind in {"django", "tap", "browser"} and (
                    tests is None or tests == 0 or failures is None or skipped is not None and skipped >= tests):
                status = "UNVERIFIED" if exit_code == 0 else "FAIL"
            elif failures:
                status = "FAIL"
            step = dict(name=name, status=status, tests=tests, skipped=skipped, failures=failures,
                        duration_seconds=result.get("duration_seconds"), exit_code=exit_code,
                        log=str(log), note=note)
        self.steps.append(step)
        print(f"{step['status']}: {name} (exit={step['exit_code']}, tests={step['tests']})", flush=True)
        self.save()
        return step["status"] == "PASS"

    def save(self) -> None:
        status = "FAIL" if not self.steps or any(s["status"] == "FAIL" for s in self.steps) else (
            "NOT_RUN" if any(s["status"] in {"NOT_RUN", "UNVERIFIED"} for s in self.steps) else "PASS")
        summary = {
            "mode": self.mode, "status": status,
            "duration_seconds": round(time.monotonic() - self.started, 3),
            "tests": sum(s["tests"] or 0 for s in self.steps),
            "failures": sum(s["failures"] or 0 for s in self.steps),
            "skipped": sum(s["skipped"] or 0 for s in self.steps),
            "failed_steps": sum(s["status"] == "FAIL" for s in self.steps),
            "steps": self.steps,
        }
        (self.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [f"# Food Rescue verification — {self.mode}", "", f"Status: **{status}**",
                 f"Tests: {summary['tests']} | Failures: {summary['failures']} | Skipped: {summary['skipped']} | Failed steps: {summary['failed_steps']}",
                 f"Duration: {summary['duration_seconds']} s", "",
                 "| Step | Status | Tests | Failed | Skipped | Seconds | Exit | Note |",
                 "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
        for step in self.steps:
            lines.append(f"| {step['name']} | {step['status']} | {step['tests'] if step['tests'] is not None else '—'} "
                         f"| {step['failures'] if step['failures'] is not None else '—'} "
                         f"| {step['skipped'] if step['skipped'] is not None else '—'} "
                         f"| {step['duration_seconds']} | {step['exit_code']} | {step['note']} |")
        lines.extend(["", "Detailed output is in the adjacent .log files."])
        (self.output / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def offline_env() -> dict[str, str]:
    return {
        "FOOD_RESCUE_DB_TARGET": "phase2_dev",
        "FOOD_RESCUE_PG_NAME": EXPECTED_APP_DB,
        "FOOD_RESCUE_PG_HOST": "localhost",
        "FOOD_RESCUE_PG_PORT": "5432",
        "FOOD_RESCUE_AI_PROVIDER": "",
        "FOOD_RESCUE_SEARCH_PROVIDER": "",
        "GEMINI_API_KEY": "",
        "TAVILY_API_KEY": "",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def helper_check(report: Report, name: str, root: Path, check: str, python: str, env: dict, timeout: int) -> None:
    outer = run_process([sys.executable, str(HELPER_CHECK), "--root", str(root), "--python", python,
                         "--check", check, "--timeout", str(timeout), "--json"], root, timeout + 10, env)
    try:
        data = json.loads(outer["stdout"])
        inner = data["results"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        inner = outer
    report.add(name, inner)


def backend_tests(report: Report, python: str, env: dict, timeout: int, targets: list[str]) -> None:
    probe = run_process([python, "-c", DB_PROBE], BACKEND, 20, env)
    if not report.add("postgres_test_db_guard", probe):
        report.add("backend_tests", None, note="Isolated PostgreSQL test database was not verified.")
        return
    command = [sys.executable, str(HELPER_TEST), "--root", str(BACKEND), "--python", python,
               "--runner", "django", "--keepdb", "--timeout", str(timeout), "--json"]
    for target in targets or BACKEND_TEST_TARGETS:
        command.extend(["--target", target])
    outer = run_process(command, BACKEND, timeout + 20, env)
    try:
        data = json.loads(outer["stdout"])
        inner = data["results"][-1]
    except (ValueError, KeyError, IndexError, TypeError):
        inner = outer
    report.add("backend_tests", inner, kind="django")


def backend_checks(report: Report, python: str, env: dict, timeout: int) -> None:
    report.add("automation_tests", run_process(
        [python, "-m", "unittest", "scripts.test_verify_local", "-v"], BACKEND, timeout, env),
        kind="django")
    helper_check(report, "django_check", BACKEND, "django-check", python, env, timeout)
    report.add("migration_dry_run", run_process(
        [python, "manage.py", "makemigrations", "--check", "--dry-run"], BACKEND, timeout, env))
    target = "NUL" if os.name == "nt" else "/dev/null"
    report.add("openapi", run_process(
        [python, "manage.py", "spectacular", "--validate", "--fail-on-warn", "--file", target],
        BACKEND, timeout, env))


def frontend_tests(report: Report, frontend: Path, env: dict, timeout: int, test_file: str | None = None) -> None:
    argv = ["npm", "test"]
    if test_file:
        argv += ["--", "--file", test_file]
    label = "frontend_tests" if not test_file else "frontend_" + re.sub(r"[^A-Za-z0-9]+", "_", test_file).strip("_")
    report.add(label,
               run_process(argv, frontend, timeout, env), kind="tap")


def frontend_checks(report: Report, frontend: Path, env: dict, timeout: int) -> None:
    helper_check(report, "typescript", frontend, "script:lint", sys.executable, env, timeout)
    with tempfile.TemporaryDirectory(prefix="food-rescue-vite-") as output:
        report.add("vite_build", run_process(
            ["npm", "run", "build", "--", "--outDir", output], frontend, timeout, env),
            note="Output uses a temporary directory to avoid OneDrive dist locks.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("backend", "frontend", "focused", "full", "browser"))
    parser.add_argument("--frontend-root", type=Path, default=BACKEND.parent / "frontend")
    parser.add_argument("--backend-target", action="append", default=[], help="Dotted Django test label for focused mode.")
    parser.add_argument("--frontend-test-file", action="append", default=[], help="Existing frontend *.test.ts module for focused mode.")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--report-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    frontend = args.frontend_root.resolve()
    if args.timeout < 1:
        parser.error("--timeout must be positive")
    if args.mode == "focused" and not (args.backend_target or args.frontend_test_file):
        parser.error("focused mode requires --backend-target and/or --frontend-test-file")
    if args.mode != "focused" and (args.backend_target or args.frontend_test_file):
        parser.error("test selectors are supported only in focused mode")
    if args.mode in {"frontend", "full", "browser"} or args.frontend_test_file:
        if not (frontend / "package.json").is_file():
            parser.error(f"frontend package.json not found: {frontend}")
    if args.dry_run:
        print(json.dumps({"mode": args.mode, "backend": str(BACKEND), "frontend": str(frontend),
                          "backend_targets": args.backend_target, "frontend_test_files": args.frontend_test_file,
                          "test_database": EXPECTED_TEST_DB, "external_providers": "disabled",
                          "browser": "NOT_RUN until an isolated browser E2E runner is verified"},
                         ensure_ascii=False, indent=2))
        return 0
    output = args.report_dir or (BACKEND / "artifacts/verification" /
                                  (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]))
    report = Report(args.mode, output.resolve())
    env = offline_env()
    python = python_for(BACKEND)
    started = time.monotonic()
    try:
        if args.mode in {"backend", "full"}:
            backend_checks(report, python, env, args.timeout)
            backend_tests(report, python, env, args.timeout, [])
        if args.mode in {"frontend", "full"}:
            frontend_tests(report, frontend, env, args.timeout)
            frontend_checks(report, frontend, env, args.timeout)
        if args.mode == "focused":
            if args.backend_target:
                backend_tests(report, python, env, args.timeout, args.backend_target)
            for test_file in args.frontend_test_file:
                frontend_tests(report, frontend, env, args.timeout, test_file)
        if args.mode == "browser":
            package = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
            if "test:e2e" not in package.get("scripts", {}):
                report.add("browser_e2e", None, note="No browser E2E runner is configured in package.json.")
            else:
                report.add("browser_e2e", None, note=(
                    "A browser script exists, but no isolated Django server/bootstrap has been verified. "
                    "Refusing to run E2E against a potentially persistent application database."))
    except Exception as error:
        report.add("runner_error", {"stdout": "", "stderr": str(error),
                                    "returncode": 2, "duration_seconds": 0.0})
    finally:
        report.save()
    status = json.loads((report.output / "summary.json").read_text(encoding="utf-8"))["status"]
    print(f"Summary: {report.output / 'summary.md'} ({round(time.monotonic() - started, 2)} s)")
    return 0 if status == "PASS" else 3 if status == "NOT_RUN" else 1


if __name__ == "__main__":
    raise SystemExit(main())
