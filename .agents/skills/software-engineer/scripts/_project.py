"""Shared, standard-library-only project discovery and process execution (Python 3.11+)."""
from __future__ import annotations

import ast
import configparser
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tomllib


class InputError(ValueError):
    pass


def configure_console():
    """Use a stable UTF-8 protocol even when Windows redirects a legacy-codepage console."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


@dataclass
class Check:
    name: str
    kind: str
    argv: list[str]
    root: Path

    def info(self):
        return {**asdict(self), "root": str(self.root)}


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise InputError(f"JSON document must be an object: {path}")
        if path.name == "package.json":
            for key in ("scripts", "dependencies", "devDependencies"):
                if key in data and (not isinstance(data[key], dict) or any(not isinstance(value, str) for value in data[key].values())):
                    raise InputError(f"package.json {key} must map names to strings")
        return data
    except (OSError, ValueError) as error:
        raise InputError(f"Cannot read JSON {path}: {error}") from error


def project_root(value):
    root = Path(value).resolve()
    if not root.is_dir():
        raise InputError(f"Project directory not found: {root}")
    return root


def python_for(root, override=None):
    if override:
        found = shutil.which(override)
        path = Path(override)
        if found:
            return found
        if path.is_file():
            return str(path.resolve())
        raise InputError(f"Python executable not found: {override}")
    for path in (root / ".venv/Scripts/python.exe", root / ".venv/bin/python"):
        if path.is_file():
            return str(path)
    return sys.executable


def available_executable(name):
    """Resolve native programs; never send untrusted arguments to a batch shell."""
    found = shutil.which(str(name))
    if not found:
        raise FileNotFoundError(f"Executable is not installed: {name}")
    if Path(found).suffix.lower() in {".bat", ".cmd", ".ps1"}:
        raise FileNotFoundError(
            f"Cannot execute shell wrapper safely: {found}. Use a native executable or a documented Node/JAR entry point."
        )
    return found


def package_manager(root):
    package = read_json(root / "package.json")
    declared = package.get("packageManager", "")
    if not isinstance(declared, str):
        raise InputError("packageManager must be a string")
    locks = [name for name, filename in [("npm", "package-lock.json"), ("pnpm", "pnpm-lock.yaml"),
                                         ("yarn", "yarn.lock"), ("bun", "bun.lockb"), ("bun", "bun.lock")]
             if (root / filename).exists()]
    choices = set(locks)
    if declared:
        manager = declared.split("@", 1)[0]
        if manager not in {"npm", "pnpm", "yarn", "bun"}:
            raise InputError(f"Unsupported package manager: {manager}")
        if choices - {manager}:
            raise InputError("packageManager and lockfiles disagree; choose the intended tooling manually.")
        return manager
    if len(choices) > 1:
        raise InputError("Conflicting package-manager lockfiles; refusing to guess.")
    return next(iter(choices), "npm")


def resolve_process(argv, root):
    """Resolve npm.cmd via its JS entry point on Windows, with shell=False."""
    argv = list(argv)
    if argv[0] == "npm":
        located = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not located:
            raise FileNotFoundError("npm is not installed")
        if os.name == "nt":
            cli = Path(located).parent / "node_modules/npm/bin/npm-cli.js"
            if not cli.is_file():
                raise FileNotFoundError(f"npm JS entry point not found: {cli}")
            return [available_executable("node"), str(cli), *argv[1:]]
    return [available_executable(argv[0]), *argv[1:]]


def run_process(argv, root, timeout=120, env=None):
    started = time.monotonic()
    result = {"command": list(argv), "cwd": str(root), "returncode": None,
              "stdout": "", "stderr": "", "status": "ERROR", "exit_code": 1}
    try:
        command = resolve_process(argv, root)
        environment = os.environ.copy()
        environment.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"})
        if env:
            environment.update(env)
        completed = subprocess.run(command, cwd=root, shell=False, capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=timeout, env=environment)
        result.update(returncode=completed.returncode, stdout=completed.stdout, stderr=completed.stderr,
                      status="PASS" if completed.returncode == 0 else "FAILED",
                      exit_code=0 if completed.returncode == 0 else 1)
    except FileNotFoundError as error:
        result.update(status="MISSING_TOOL", exit_code=3, stderr=str(error))
    except subprocess.TimeoutExpired as error:
        def decode(value):
            return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else (value or "")
        result.update(status="TIMED_OUT", exit_code=124, stdout=decode(error.stdout), stderr=decode(error.stderr))
    except OSError as error:
        result.update(status="ERROR", exit_code=2, stderr=str(error))
    result["duration_seconds"] = round(time.monotonic() - started, 3)
    return result


def emit(data, as_json=False):
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    print(f"{data.get('status', 'INFO')}: {data.get('message', '')}")
    for check in data.get("checks", []):
        print(f"  {check['name']} [{check['kind']}]: {check['argv']}")
    for result in data.get("results", []):
        print(f"  {result['status']} | exit={result['returncode']} | {result['command']}")
        for key in ("stdout", "stderr"):
            if result.get(key):
                print(result[key].rstrip())
    for message in data.get("warnings", []):
        print(f"  WARNING: {message}")


def positive_timeout(value):
    import argparse
    try:
        number = float(value)
        if not 0 < number < float("inf"):
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError("timeout must be a finite positive number") from None


def project_config(root):
    path = root / "pyproject.toml"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
        tool = data.get("tool", {})
        if not isinstance(tool, dict):
            raise InputError("pyproject.toml tool must be a table")
        for key in ("pytest", "mypy", "ruff"):
            if key in tool and not isinstance(tool[key], dict):
                raise InputError(f"pyproject.toml tool.{key} must be a table")
        targets = tool.get("mypy", {}).get("files", [])
        if not (isinstance(targets, str) or isinstance(targets, list) and all(isinstance(value, str) for value in targets)):
            raise InputError("tool.mypy.files must be a string or a list of strings")
        return data
    except (OSError, ValueError) as error:
        raise InputError(f"Invalid {path}: {error}") from error


def test_runners(root):
    """Read metadata only: no project imports, commands, installs or downloads."""
    config = project_config(root)
    runners = []
    if (root / "manage.py").is_file():
        runners.append("django")
    tool = config.get("tool", {})
    pytest_in_config = "pytest" in tool
    if (root / "setup.cfg").is_file():
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(root / "setup.cfg", encoding="utf-8-sig")
            pytest_in_config |= parser.has_section("tool:pytest")
        except configparser.Error as error:
            raise InputError(f"Invalid setup.cfg: {error}") from error
    if pytest_in_config or (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        runners.append("pytest")
    if (root / "pom.xml").is_file():
        runners.append("maven")
    if any((root / name).is_file() for name in ("build.gradle", "build.gradle.kts")):
        runners.append("gradle")
    if (root / "package.json").is_file():
        package = read_json(root / "package.json")
        dependencies = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
        scripts = package.get("scripts", {})
        for runner in ("jest", "vitest"):
            if runner in dependencies or any(re.search(r"\b" + runner + r"\b", str(v)) for v in scripts.values()):
                runners.append(runner)
    return runners


def detect_checks(root, python):
    config = project_config(root)
    tool = config.get("tool", {})
    checks = []
    if (root / "manage.py").is_file():
        checks.append(Check("django-check", "check", [python, "manage.py", "check"], root))
    if "ruff" in tool or any((root / p).exists() for p in ("ruff.toml", ".ruff.toml")):
        checks.append(Check("ruff", "lint", [python, "-m", "ruff", "check", "."], root))
    if "mypy" in tool or any((root / p).exists() for p in ("mypy.ini", ".mypy.ini")):
        mypy = tool.get("mypy", {})
        targets = mypy.get("files", [])
        if isinstance(targets, str):
            targets = [targets]
        checks.append(Check("mypy", "typecheck", [python, "-m", "mypy", *targets], root))
    for runner in test_runners(root):
        checks.append(Check("test-" + runner, "test", [], root))
    if (root / "package.json").exists():
        package = read_json(root / "package.json")
        scripts = package.get("scripts", {})
        if not isinstance(scripts, dict) or any(not isinstance(v, str) for v in scripts.values()):
            raise InputError("package.json scripts must map names to strings")
        manager = package_manager(root)
        for name in sorted(scripts):
            kind = next((label for label, pattern in [("lint", r"^lint(?:$|:)"),
                        ("typecheck", r"^(?:typecheck|type-check)(?:$|:)"),
                        ("build", r"^build(?:$|:)"), ("test", r"^test(?:$|:)")]
                         if re.search(pattern, name)), None)
            if kind:
                checks.append(Check("script:" + name, kind, [manager, "run", name], root))
    if (root / "pom.xml").exists():
        checks.append(Check("maven-build", "build", ["mvn", "-B", "-o", "-DskipTests", "package"], root))
    if any((root / p).exists() for p in ("build.gradle", "build.gradle.kts")):
        checks.append(Check("gradle-build", "build", ["gradle", "--offline", "--console=plain", "assemble"], root))
    return checks


def python_test_definitions(root, targets):
    """Advisory AST inventory, not proof that a framework will collect these tests."""
    ignored = {".git", ".venv", "venv", "node_modules", ".agents", "__pycache__", "site-packages"}
    paths = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ignored]
        for name in files:
            if name.endswith(".py") and (name.startswith("test") or name.endswith("_test.py")):
                paths.append(Path(directory) / name)
    if targets:
        selected = []
        for path in paths:
            relative = path.relative_to(root).as_posix()
            dotted = relative[:-3].replace("/", ".")
            for target in targets:
                selector = target.split("::", 1)[0].replace("\\", "/")
                direct = Path(selector)
                if direct.is_absolute():
                    try:
                        selector = direct.relative_to(root).as_posix()
                    except ValueError:
                        continue
                if relative == selector or relative.startswith(selector.rstrip("/") + "/") or dotted == selector or dotted.startswith(selector + ".") or selector.startswith(dotted + "."):
                    selected.append(path)
                    break
        paths = selected
    definitions, errors = 0, []
    for path in paths:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            definitions += sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test") for node in ast.walk(tree))
        except (SyntaxError, OSError, UnicodeError) as error:
            errors.append(f"{path}: {error}")
    return {"files": len(paths), "test_definitions": definitions, "errors": errors}
