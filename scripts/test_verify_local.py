"""Regression checks for the local verification summary and safety defaults."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.verify_local import BACKEND_TEST_TARGETS, Report, offline_env, parse_counts


class LocalVerificationTests(unittest.TestCase):
    def test_django_counts_include_failures_and_skips(self):
        output = "Ran 12 tests in 1.2s\nFAILED (failures=2, errors=1, skipped=3)"
        self.assertEqual(parse_counts(output, "django"), (12, 3, 3))

    def test_node_tap_counts_accept_current_node_format(self):
        output = "ℹ tests 14\nℹ pass 11\nℹ fail 1\nℹ skipped 2"
        self.assertEqual(parse_counts(output, "tap"), (14, 2, 1))

    def test_missing_browser_suite_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Report("browser", Path(folder) / "run")
            self.assertFalse(report.add("browser_e2e", None))
            summary = json.loads((report.output / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "NOT_RUN")
            self.assertEqual(summary["steps"][0]["exit_code"], 3)

    def test_all_skipped_suite_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Report("focused", Path(folder) / "run")
            self.assertFalse(report.add("backend_tests", {
                "stdout": "Ran 2 tests in 0.1s\nOK (skipped=2)",
                "stderr": "", "returncode": 0, "duration_seconds": 0.1,
            }, kind="django"))
            summary = json.loads((report.output / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "NOT_RUN")

    def test_timeout_retains_exit_code_and_failed_step(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Report("focused", Path(folder) / "run")
            self.assertFalse(report.add("backend_tests", {
                "stdout": "", "stderr": "test deadline exceeded", "status": "TIMED_OUT",
                "returncode": None, "exit_code": 124, "duration_seconds": 300.0,
            }, kind="django"))
            summary = json.loads((report.output / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["failed_steps"], 1)
            self.assertEqual(summary["steps"][0]["exit_code"], 124)
            self.assertIn("timed out", (report.output / "summary.md").read_text(encoding="utf-8"))

    def test_backend_tests_are_offline_and_target_only_the_named_database(self):
        env = offline_env()
        self.assertEqual(env["FOOD_RESCUE_DB_TARGET"], "phase2_dev")
        self.assertEqual(env["FOOD_RESCUE_PG_NAME"], "food_rescue_phase2_dev")
        for name in ("FOOD_RESCUE_AI_PROVIDER", "FOOD_RESCUE_SEARCH_PROVIDER",
                     "GEMINI_API_KEY", "TAVILY_API_KEY"):
            self.assertEqual(env[name], "")

    def test_full_suite_keeps_nonstandard_schema_modules(self):
        self.assertIn("catalog.schema_checks", BACKEND_TEST_TARGETS)
        self.assertIn("recipes.schema_checks", BACKEND_TEST_TARGETS)
        self.assertIn("api.test_phase34b", BACKEND_TEST_TARGETS)
        self.assertEqual(len(BACKEND_TEST_TARGETS), len(set(BACKEND_TEST_TARGETS)))


if __name__ == "__main__":
    unittest.main()
