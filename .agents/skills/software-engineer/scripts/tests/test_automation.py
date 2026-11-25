"""Behavioral self-tests for skill automation; all fixtures live in temporary directories."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
SKILLS = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
import _project as project
import check_diagram as diagram
import validate_skills as validator


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load("skill_test_runner", SKILLS / "test-business-service/scripts/run_tests.py")
verify = load("skill_verify", SKILLS / "implement-software/scripts/verify_project.py")


class TemporaryProject(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="skill fixture unicode-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def cli(self, module, args):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = module.main(args + ["--json"])
        return code, json.loads(stream.getvalue())


class ProcessTests(TemporaryProject):
    def test_capture_success_and_literal_metacharacters(self):
        value = "日本語 path & $(no-execution); value"
        result = project.run_process([sys.executable, "-c", "import sys;print(sys.argv[1])", value], self.root)
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["stdout"].strip(), value)

    def test_failed_process_keeps_error_and_exit(self):
        result = project.run_process([sys.executable, "-c", "import sys;print('failure details',file=sys.stderr);sys.exit(7)"], self.root)
        self.assertEqual(result["returncode"], 7)
        self.assertEqual(result["exit_code"], 1)
        self.assertIn("failure details", result["stderr"])

    def test_missing_dependency(self):
        result = project.run_process(["missing-skill-program-948102"], self.root)
        self.assertEqual(result["exit_code"], 3)
        self.assertEqual(result["status"], "MISSING_TOOL")

    def test_timeout(self):
        result = project.run_process([sys.executable, "-c", "import time;time.sleep(5)"], self.root, timeout=0.2)
        self.assertEqual(result["exit_code"], 124)

    def test_shell_wrappers_are_not_implicitly_executed(self):
        with patch.object(project.shutil, "which", return_value="C:/tools/gradlew.bat"):
            with self.assertRaises(FileNotFoundError):
                project.available_executable("gradlew")


class DiscoveryTests(TemporaryProject):
    def test_django_detected_without_importing_project(self):
        self.write("manage.py", "raise RuntimeError('MUST NOT EXECUTE')")
        names = [check.name for check in project.detect_checks(self.root, sys.executable)]
        self.assertEqual(names, ["django-check", "test-django"])

    def test_python_configuration(self):
        self.write("pyproject.toml", '[tool.pytest.ini_options]\ntestpaths=["tests"]\n[tool.ruff]\n[tool.mypy]\nfiles=["src"]\n')
        checks = project.detect_checks(self.root, sys.executable)
        self.assertEqual({check.name for check in checks}, {"test-pytest", "ruff", "mypy"})
        self.assertIn("src", next(check.argv for check in checks if check.name == "mypy"))

    def test_node_and_java_detected(self):
        self.write("pom.xml", "<project/>")
        self.write("build.gradle", "plugins {}")
        self.write("package.json", json.dumps({"scripts": {"test": "vitest run", "lint": "eslint .", "typecheck": "tsc --noEmit", "build": "vite build"}, "devDependencies": {"vitest": "1"}}))
        self.assertEqual(set(project.test_runners(self.root)), {"maven", "gradle", "vitest"})
        names = {check.name for check in project.detect_checks(self.root, sys.executable)}
        self.assertTrue({"script:lint", "script:build", "script:typecheck", "maven-build", "gradle-build"} <= names)

    def test_conflicting_package_managers(self):
        self.write("package.json", "{}")
        self.write("yarn.lock", "")
        self.write("package-lock.json", "{}")
        with self.assertRaises(project.InputError):
            project.package_manager(self.root)

    def test_malformed_toml_is_not_hidden(self):
        self.write("pyproject.toml", "[unclosed")
        with self.assertRaises(project.InputError):
            project.test_runners(self.root)

    def test_invalid_manifest_shapes_are_reported(self):
        for value in ("[]", '{"scripts": []}', '{"dependencies": {"jest": null}}'):
            path = self.write("package.json", value)
            with self.assertRaises(project.InputError):
                project.read_json(path)
        self.write("pyproject.toml", 'tool = "not a table"')
        with self.assertRaises(project.InputError):
            project.project_config(self.root)

    def test_todo_files_are_not_tests(self):
        self.write("tests/test_reserved.py", "# TODO: future test\n")
        self.assertEqual(project.python_test_definitions(self.root, ["tests"])["test_definitions"], 0)

    def test_ast_inventory_selects_dotted_and_windows_paths(self):
        self.write("tests/test_one.py", "def test_one(): pass\n")
        self.write("tests/test_two.py", "def test_two(): pass\n")
        for target in ("tests.test_one", "tests\\test_one.py", "tests.test_one.TestClass"):
            self.assertEqual(project.python_test_definitions(self.root, [target])["test_definitions"], 1)


class TestRunnerTests(TemporaryProject):
    def fixture(self, assertion):
        self.write("test_example.py", "import unittest\nclass Example(unittest.TestCase):\n    def test_observable(self):\n        " + assertion + "\n")

    def test_real_unittest_success(self):
        self.fixture("self.assertEqual(2 + 2, 4)")
        data = runner.execute_tests(self.root, "unittest")
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(data["results"][0]["tests"], 1)

    def test_real_unittest_failure(self):
        self.fixture("self.fail('fixture failure')")
        data = runner.execute_tests(self.root, "unittest")
        self.assertEqual(data["exit_code"], 1)
        self.assertIn("fixture failure", data["results"][0]["stderr"])

    def test_real_zero_tests_is_not_pass(self):
        data = runner.execute_tests(self.root, "unittest")
        self.assertEqual(data["exit_code"], 4)
        self.assertEqual(data["status"], "NO_TESTS")

    def test_all_skipped_is_not_pass(self):
        self.fixture("self.skipTest('not implemented')")
        data = runner.execute_tests(self.root, "unittest")
        self.assertEqual(data["exit_code"], 4)
        self.assertEqual(data["status"], "ALL_SKIPPED")

    def test_missing_test_module_fails(self):
        data = runner.execute_tests(self.root, "unittest", ["missing_module"])
        self.assertEqual(data["exit_code"], 1)

    def test_dry_run_creates_nothing_and_launches_nothing(self):
        self.fixture("self.assertTrue(True)")
        before = sorted(self.root.rglob("*"))
        with patch.object(runner, "run_process", side_effect=AssertionError("must not execute")), patch.object(runner.tempfile, "TemporaryDirectory", side_effect=AssertionError("must not create output")):
            data = runner.execute_tests(self.root, "unittest", dry_run=True)
        self.assertEqual(data["status"], "DRY_RUN")
        self.assertEqual(before, sorted(self.root.rglob("*")))

    def test_missing_python_framework(self):
        self.write("manage.py", "")
        missing = {"status": "FAILED", "exit_code": 1, "returncode": 3, "command": [], "stdout": "", "stderr": ""}
        with patch.object(runner, "run_process", return_value=missing):
            self.assertEqual(runner.execute_tests(self.root, "django")["exit_code"], 3)

    def test_ambiguous_runner_requires_selection(self):
        self.write("manage.py", "")
        self.write("pytest.ini", "[pytest]")
        with self.assertRaises(project.InputError):
            runner.execute_tests(self.root)

    def test_no_configuration_has_actionable_error(self):
        code, data = self.cli(runner, ["--root", str(self.root)])
        self.assertEqual(code, 2)
        self.assertIn("No supported", data["message"])

    def test_missing_root(self):
        self.assertEqual(self.cli(runner, ["--root", str(self.root / "missing")])[0], 2)

    def test_target_cannot_inject_options(self):
        with self.assertRaises(project.InputError):
            runner.command_for(self.root, "pytest", sys.executable, ["--override-ini=x"], self.root / "report")

    def test_django_target_must_be_dotted(self):
        self.write("manage.py", "")
        with self.assertRaises(project.InputError):
            runner.command_for(self.root, "django", sys.executable, ["tests/test.py"], self.root / "report")

    def test_junit_counts_nested_without_double_counting(self):
        report = self.write("report.xml", '<testsuites><testsuite tests="2"><testsuite tests="2" skipped="1" failures="0" errors="0"/></testsuite></testsuites>')
        self.assertEqual(runner.junit_counts([report]), (2, 1, 0))

    def test_successful_process_without_summary_is_unverified(self):
        result = {"exit_code": 0, "returncode": 0, "stdout": "BUILD SUCCESSFUL", "stderr": "", "status": "PASS"}
        self.assertEqual(runner.classify(result, "gradle", self.root / "missing", self.root, {})["exit_code"], 5)

    def test_stale_java_reports_do_not_prove_this_run(self):
        self.write("target/surefire-reports/TEST-A.xml", '<testsuite tests="2"/>')
        before = runner.java_reports(self.root)
        result = {"exit_code": 0, "returncode": 0, "stdout": "", "stderr": "", "status": "PASS"}
        self.assertEqual(runner.classify(result, "maven", self.root / "missing", self.root, before)["exit_code"], 5)

    def test_invalid_and_zero_json_report(self):
        report = self.write("report.json", '{"numTotalTests": 0, "success": true}')
        result = {"exit_code": 0, "returncode": 0, "stdout": "", "stderr": "", "status": "PASS"}
        self.assertEqual(runner.classify(result.copy(), "jest", report, self.root, {})["exit_code"], 4)
        report.write_text("not json", encoding="utf-8")
        self.assertEqual(runner.classify(result.copy(), "vitest", report, self.root, {})["exit_code"], 5)

    def test_pytest_xml_reports_actual_counts_and_skips(self):
        report = self.write("pytest.xml", '<testsuite tests="3" skipped="1" failures="0" errors="0"/>')
        result = {"exit_code": 0, "returncode": 0, "stdout": "", "stderr": "", "status": "PASS"}
        data = runner.classify(result, "pytest", report, self.root, {})
        self.assertEqual((data["tests"], data["skipped"], data["exit_code"]), (3, 1, 0))

    def test_failed_test_report_overrides_zero_process_exit(self):
        report = self.write("jest.json", '{"numTotalTests": 2, "numFailedTests": 1, "success": false}')
        result = {"exit_code": 0, "returncode": 0, "stdout": "", "stderr": "", "status": "PASS"}
        self.assertEqual(runner.classify(result, "jest", report, self.root, {})["exit_code"], 1)

    def test_build_wrappers_are_not_bootstrapped(self):
        self.write("pom.xml", "<project/>")
        self.write("mvnw", "must never execute")
        command = runner.command_for(self.root, "maven", sys.executable, [], self.root / "report")
        self.assertEqual(command[0], "mvn")

    def test_java_target_arguments(self):
        self.write("pom.xml", "<project/>")
        self.write("build.gradle.kts", "")
        maven = runner.command_for(self.root, "maven", sys.executable, ["Example#case"], self.root / "report")
        gradle = runner.command_for(self.root, "gradle", sys.executable, ["Example.case"], self.root / "report")
        self.assertIn("-o", maven)
        self.assertIn("-Dtest=Example#case", maven)
        self.assertEqual(gradle[-2:], ["--tests", "Example.case"])


class VerificationTests(TemporaryProject):
    def test_default_detection_does_not_execute_manage(self):
        self.write("manage.py", "raise RuntimeError('must not run')")
        code, data = self.cli(verify, ["--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "DISCOVERED")

    def test_unknown_check_rejected(self):
        self.assertEqual(self.cli(verify, ["--root", str(self.root), "--check", "missing"])[0], 2)

    def test_explicit_check_executes_and_preserves_failure(self):
        self.write("manage.py", "import sys;print('check error');sys.exit(8)")
        code, data = self.cli(verify, ["--root", str(self.root), "--python", sys.executable, "--check", "django-check"])
        self.assertEqual(code, 1)
        self.assertEqual(data["results"][0]["returncode"], 8)

    def test_dry_check_does_not_execute(self):
        self.write("manage.py", "raise RuntimeError('must not run')")
        with patch.object(verify, "run_process", side_effect=AssertionError("must not run")):
            self.assertEqual(self.cli(verify, ["--root", str(self.root), "--check", "django-check", "--dry-run"])[0], 0)


class DiagramTests(TemporaryProject):
    def test_structure_is_not_claimed_as_syntax(self):
        source = self.write("diagram.mmd", "sequenceDiagram\nA->>B: reserve\n")
        code, data = self.cli(diagram, [str(source), "--structure-only", "--kind", "sequence"])
        self.assertEqual(code, 0)
        self.assertFalse(data["syntax_validated"])

    def test_relationship_checks_explicit_declarations(self):
        source = self.write("diagram.mmd", "classDiagram\nclass Order\nOrder --> Missing\n")
        self.assertEqual(self.cli(diagram, [str(source), "--structure-only", "--strict-references"])[0], 2)
        self.assertEqual(self.cli(diagram, [str(source), "--structure-only"])[1]["relationships"][0]["right"], "Missing")

    def test_invalid_header_and_kind(self):
        for content, kind in [("flowchart TD", "auto"), ("classDiagram", "sequence"), ("", "auto")]:
            source = self.write("diagram.mmd", content)
            self.assertEqual(self.cli(diagram, [str(source), "--kind", kind, "--structure-only"])[0], 2)

    def test_plantuml_requires_single_safe_block(self):
        for text in ("@startuml outputname\n@enduml", "@startuml\n@enduml\n@startuml\n@enduml"):
            with self.assertRaises(project.InputError):
                diagram.inspect_source(text, "plantuml", "class")

    def test_missing_file(self):
        self.assertEqual(self.cli(diagram, [str(self.root / "missing.mmd")])[0], 2)

    def test_missing_renderer_does_not_claim_validation(self):
        source = self.write("diagram.mmd", "sequenceDiagram\nA->>B: reserve\n")
        code, data = self.cli(diagram, [str(source), "--renderer", "missing-renderer-8822"])
        self.assertEqual(code, 3)
        self.assertFalse(data["syntax_validated"])

    def test_renderer_failure_is_reported(self):
        source = self.write("diagram.mmd", "sequenceDiagram\nA->>B: reserve\n")
        failed = {"status": "FAILED", "exit_code": 1, "returncode": 1, "command": ["renderer"], "stdout": "", "stderr": "parse error line 2"}
        with patch.object(diagram, "run_process", return_value=failed):
            code, data = self.cli(diagram, [str(source)])
        self.assertEqual(code, 1)
        self.assertIn("parse error", data["results"][0]["stderr"])

    def test_zero_exit_without_output_is_not_accepted(self):
        source = self.write("diagram.mmd", "sequenceDiagram\nA->>B: reserve\n")
        result = {"status": "PASS", "exit_code": 0, "returncode": 0, "command": ["renderer"], "stdout": "", "stderr": ""}
        with patch.object(diagram, "run_process", return_value=result):
            self.assertEqual(self.cli(diagram, [str(source)])[0], 1)

    def test_malformed_svg_is_not_accepted(self):
        source = self.write("diagram.mmd", "classDiagram\nclass A\n")
        def malformed(command, *args):
            Path(command[-1]).write_text("<svg invalid", encoding="utf-8")
            return {"status": "PASS", "exit_code": 0, "returncode": 0, "command": command, "stdout": "", "stderr": ""}
        with patch.object(diagram, "run_process", side_effect=malformed):
            self.assertEqual(self.cli(diagram, [str(source)])[0], 1)

    def test_plantuml_local_jar_and_command(self):
        source = self.write("diagram.puml", "@startuml\nAlice -> Bob: hello\n@enduml")
        jar = self.write("plantuml.jar", "fixture: not executed")
        command = diagram.renderer_command(source, "plantuml", self.root / "diagram.svg", jar=str(jar))
        self.assertEqual(command[:3], ["java", "-jar", str(jar)])
        self.assertIn("-failfast2", command)
        self.assertIn("-tsvg", command)

    def test_preview_copy_and_exclusive_output(self):
        source = self.write("diagram.mmd", "sequenceDiagram\nA->>B: reserve\n")
        output = self.root / "preview.svg"
        def renderer(command, *args):
            Path(command[-1]).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
            return {"status": "PASS", "exit_code": 0, "returncode": 0, "command": command, "stdout": "", "stderr": ""}
        with patch.object(diagram, "run_process", side_effect=renderer):
            code, data = self.cli(diagram, [str(source), "--output", str(output)])
        self.assertEqual(code, 0)
        self.assertTrue(data["syntax_validated"])
        self.assertTrue(output.is_file())
        self.assertEqual(self.cli(diagram, [str(source), "--output", str(output)])[0], 2)

    def test_dry_run_does_not_create_or_execute(self):
        source = self.write("diagram.mmd", "classDiagram\nclass Order\n")
        output = self.root / "preview.svg"
        with patch.object(diagram, "run_process", side_effect=AssertionError("must not run")), patch.object(diagram.tempfile, "TemporaryDirectory", side_effect=AssertionError("no temporary output")):
            self.assertEqual(self.cli(diagram, [str(source), "--output", str(output), "--dry-run"])[0], 0)
        self.assertFalse(output.exists())

    def test_cli_dry_run_without_B_does_not_write_bytecode(self):
        tools = self.root / "tools"
        tools.mkdir()
        for name in ("_project.py", "check_diagram.py"):
            shutil.copyfile(SCRIPTS / name, tools / name)
        source = self.write("diagram.mmd", "sequenceDiagram\nA->>B: reserve\n")
        before = sorted(self.root.rglob("*"))
        result = subprocess.run([sys.executable, str(tools / "check_diagram.py"), str(source), "--dry-run"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(before, sorted(self.root.rglob("*")))


class SkillValidatorTests(TemporaryProject):
    def skill(self, extra=""):
        self.write("sample/SKILL.md", '---\nname: sample\ndescription: A focused sample skill.\n---\n# Sample\n' + extra)

    def test_valid_metadata_and_linked_script_inventory(self):
        self.skill("[helper](scripts/helper.py)\n")
        self.write("sample/scripts/helper.py", 'if __name__ == "__main__":\n    print("helper")\n')
        data = validator.inspect_skills(self.root)
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(data["automation"][0]["kind"], "cli")

    def test_missing_supporting_files_detected(self):
        self.skill("[missing](scripts/missing.py)\n`references/missing.md`\n")
        self.assertEqual(len(validator.inspect_skills(self.root)["warnings"]), 2)

    def test_missing_skill_and_duplicate_metadata_detected(self):
        self.write("missing/references/doc.md", "")
        self.assertEqual(validator.inspect_skills(self.root)["exit_code"], 1)
        with self.assertRaises(project.InputError):
            validator.metadata("---\nname: x\nname: x\ndescription: y\n---\n")

    def test_unsupported_yaml_does_not_silently_pass(self):
        with self.assertRaises(project.InputError):
            validator.metadata("---\nname: sample\ndescription: >\n  text\n---\n")

    def test_windows_absolute_reference_is_rejected(self):
        self.skill('[bad](C:/private/script.py)\n')
        self.assertEqual(validator.inspect_skills(self.root)["exit_code"], 1)

    def test_script_syntax_errors_are_detected(self):
        self.skill()
        self.write("sample/scripts/broken.py", "def unclosed(")
        self.assertEqual(validator.inspect_skills(self.root)["exit_code"], 1)

    def test_selected_utility_dry_run(self):
        self.skill()
        with patch.object(validator, "run_process", side_effect=AssertionError("must not execute")):
            self.assertEqual(self.cli(validator, ["--skills-root", str(self.root), "--run", "project-list", "--dry-run"])[0], 0)

    def test_missing_skills_root(self):
        self.assertEqual(self.cli(validator, ["--skills-root", str(self.root / "missing")])[0], 2)

    def test_all_entrypoints_have_executable_help(self):
        for script in (SCRIPTS / "validate_skills.py", SCRIPTS / "check_diagram.py", SKILLS / "implement-software/scripts/verify_project.py", SKILLS / "test-business-service/scripts/run_tests.py"):
            result = subprocess.run([sys.executable, "-B", str(script), "--help"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--dry-run", result.stdout)

    def test_cli_json_keeps_unicode_under_legacy_encoding(self):
        environment = dict(os.environ, PYTHONIOENCODING="ascii")
        missing = self.root / "日本語-tiếng-Việt"
        script = SKILLS / "implement-software/scripts/verify_project.py"
        result = subprocess.run([sys.executable, str(script), "--root", str(missing), "--json"], capture_output=True, env=environment)
        self.assertEqual(result.returncode, 2, result.stderr)
        data = json.loads(result.stdout.decode("utf-8"))
        self.assertIn("tiếng-Việt", data["message"])


if __name__ == "__main__":
    unittest.main()
