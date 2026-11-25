# Engineering automation

All commands below run from the repository root. The utilities require Python 3.11+ and use only the standard library. They locate each other relative to their own files. Run `--help` for full arguments.

## Existing capabilities and automation decisions

| Skill | Existing capability | Automation decision |
|---|---|---|
| analyze-business-requirements | Actors, rules, scenarios, acceptance criteria | Keep semantic review with AI. No fixed machine-readable specification format exists; no keyword-based specification validator is added. |
| design-sequence-diagram | UML interactions, error paths and transaction boundaries | Share a local renderer adapter with the class-diagram skill. |
| design-class-diagram | Classes, responsibilities, relationships and cardinality | Share the renderer; inspect a documented subset of explicit Mermaid relationships. |
| implement-software | Implementation, debugging, refactoring and optimization | Discover configured checks; execute only exact selected check names. |
| test-business-service | Rule-based unit and integration test design | Execute actual configured test tooling and distinguish absent/skipped/unverified tests from verified passes. |
| software-engineer | Stage coordination, consistency and handoffs | Check skill metadata, supporting paths, Python syntax and available automation; invoke one selected utility when requested. |

The original detailed engineering guide and project context remain the sources for reasoning and business decisions. No new application features or business tests are supplied by these utilities.

## Test execution (priority utility)

Entry point: [run_tests.py](../../test-business-service/scripts/run_tests.py).
Shared implementation: [_project.py](../scripts/_project.py), also used by project verification. It is an internal module, not a standalone CLI.

Use the runner after reviewing the relevant business rules, test code and test settings. Select a known test environment before running tests that might access databases or external services. The runner does not make arbitrary project tests safe or turn a production configuration into a test configuration.

Inputs: project directory, optional framework, Python executable, repeatable test targets, and timeout. Detection reads manifests without importing application code. If more than one framework is detected, select `--runner` explicitly.

```bash
python .agents/skills/test-business-service/scripts/run_tests.py --root . --dry-run
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner django --target tests.integration --dry-run
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner django --target tests.integration --json
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner pytest --target tests/test_service.py
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner maven --target "ExampleServiceTest#rejectInvalidInput"
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner gradle --target "example.ExampleServiceTest"
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner vitest --target tests/example.test.ts
```

Do not execute an example target unless it exists. Django uses dotted labels; pytest uses file/node selectors; Maven and Gradle use their test selectors. `--target` does not accept CLI options. Unit-test fixtures can use explicit `--runner unittest`; unittest is not guessed for arbitrary projects.

Expected output: selected runner, actual command and process return code, captured stdout/stderr, elapsed time, observed test counts where available, warnings and a distinct utility exit code. `--json` emits the same evidence in machine-readable form. Reports are temporary and removed automatically; no persistent report file is added to the application.

Missing tooling is reported without installation. A zero process exit with no supported result report is `UNVERIFIED`, never a verified pass. AST inventory of Python test definitions is advisory, not framework collection or coverage measurement. Zero collected tests and an all-skipped suite return code 4.

Supported evidence:

- Django/unittest: actual `Ran N test(s)` summary, including Python 3.13's nonzero no-tests exit.
- pytest: a fresh temporary JUnit XML report; exit 5 means no collected tests.
- Jest/Vitest: a fresh temporary JSON report from the installed local CLI. Their CLI configuration is used, but custom flags in package.json script wrappers are not inherited; inspect those flags before choosing this path.
- Maven: newly created/updated Surefire JUnit XML. Gradle: newly created/updated test-results XML. Stale or up-to-date cached reports do not prove tests ran in this invocation; such runs are reported as unverified.

Java uses installed tools in offline mode; bootstrap wrappers are not launched because they can download distributions. No `npx`, package installation, dependency upgrade, migration command or default password is provided. On Windows, arbitrary `.cmd`, `.bat` and `.ps1` wrappers are refused to avoid unsafe shell argument handling; use supported native tools or run the reviewed Java commands manually in an appropriate environment. Python and direct Node entry points work without a shell.

## Project verification

Entry point: [verify_project.py](../../implement-software/scripts/verify_project.py).

Use discovery before choosing checks. Detection identifies Django `check`, explicit pytest configurations, Ruff/mypy configurations, Maven/Gradle projects, package-manager lockfiles and named package.json lint/typecheck/build/test scripts. It reports configured checks without assuming dependencies are installed or executing configuration code. Existing manifests with invalid types or conflicting lockfiles produce errors.

```bash
python .agents/skills/implement-software/scripts/verify_project.py --root . --list
python .agents/skills/implement-software/scripts/verify_project.py --root . --check django-check --dry-run
python .agents/skills/implement-software/scripts/verify_project.py --root . --check django-check
python .agents/skills/implement-software/scripts/verify_project.py --root . --check test-django --json
```

No `--check` means discovery only. There is no implicit run-all. Selecting `test-FRAMEWORK` uses the test utility's evidence and exit codes. `script:NAME` uses the existing package-manager script; read that script and lifecycle hooks before running it. Process exit 0 for arbitrary package scripts means command success only, not verified test coverage. Do not select scripts that install dependencies, migrate data or modify code as part of this task. Lint commands are read-only variants; build/test commands may create their normal project outputs when explicitly executed.

Unknown check names fail rather than falling back to a different command. Missing dependencies and all subprocess errors retain diagnostics. The tools do not invent lint settings, test targets, type-check scopes or build configuration where none is configured.

## Shared diagram utility

Entry point: [check_diagram.py](../scripts/check_diagram.py). Both UML skills use this same implementation.

Inputs: exactly one raw Mermaid `sequenceDiagram`/`classDiagram`, or one PlantUML `@startuml`/`@enduml` block. Extract a single diagram from Markdown before using this utility. PlantUML output-filename directives are not accepted. Mermaid frontmatter/init directives and multiple Markdown blocks are outside the supported structural subset.

```bash
python .agents/skills/software-engineer/scripts/check_diagram.py diagram.mmd --kind sequence --structure-only
python .agents/skills/software-engineer/scripts/check_diagram.py classes.mmd --kind class --strict-references --structure-only
python .agents/skills/software-engineer/scripts/check_diagram.py diagram.mmd --output diagram.svg --dry-run
python .agents/skills/software-engineer/scripts/check_diagram.py diagram.mmd --output diagram.svg
python .agents/skills/software-engineer/scripts/check_diagram.py diagram.puml --format plantuml --plantuml-jar path/to/plantuml.jar
```

Default execution uses an already-installed `mmdc` or `plantuml`; Mermaid can also use its local node_modules CLI, and `--renderer` can select an installed executable or Mermaid JS entry point. PlantUML can use an existing JAR. Nothing is downloaded or installed. Renderer invocation follows the official [Mermaid CLI](https://github.com/mermaid-js/mermaid-cli) and [PlantUML CLI](https://plantuml.com/command-line) interfaces.

Default rendering happens in a temporary directory with a fixed basename. The adapter checks the exit code, preserves diagnostics and requires a parseable SVG result. `--output` copies the preview only after success, to a new `.svg` path in an existing directory; existing output is never overwritten. Without `--output`, only temporary artifacts are created. `--dry-run` launches no tool and creates no output or temporary directory.

`--structure-only` does not invoke a renderer and explicitly reports `syntax_validated: false`. Full syntax is validated only when the installed renderer accepts the source and creates SVG. Syntax acceptance does not establish correct UML semantics, actor permissions, transaction behavior or business logic. Review those separately.

Class relationship checks cover simple Mermaid identifier endpoints and common association/inheritance/aggregation/composition operators. Mermaid allows implicit endpoint declarations, so these are warnings unless `--strict-references` is selected. Complex identifiers, namespaces and semantic cardinality checks remain outside this mechanical subset. PlantUML kind cannot be inferred reliably from its shared header; `--kind` records intent, not semantic classification. External themes/includes/assets and renderer configuration may require manual environment setup; inspect trusted input before rendering.

## Skill structure and selected utilities

Entry point: [validate_skills.py](../scripts/validate_skills.py).

```bash
python .agents/skills/software-engineer/scripts/validate_skills.py
python .agents/skills/software-engineer/scripts/validate_skills.py --json
python .agents/skills/software-engineer/scripts/validate_skills.py --run self-tests --dry-run
python .agents/skills/software-engineer/scripts/validate_skills.py --run self-tests
python .agents/skills/software-engineer/scripts/validate_skills.py --run project-list --project-root .
python .agents/skills/software-engineer/scripts/validate_skills.py --run project-tests --project-root . --runner django --target tests.integration --dry-run
python .agents/skills/software-engineer/scripts/validate_skills.py --run diagram --input diagram.mmd --dry-run
```

Default behavior checks all skill entry points, matching folder/name metadata, relative Markdown supporting-file links, literal script/reference paths, Python parseability and available automation. It does not import application code, execute referenced Python files or follow external URLs. Metadata validation intentionally supports this bundle's two single-line scalar YAML fields (`name` and `description`), not the entire YAML language. Unsupported formats fail explicitly; use the existing skill-creator validator when broader metadata is needed.

`--run` chooses exactly one fixed utility after structural checks pass; no general orchestration DSL is provided. Result status and utility exit codes are preserved. Missing references or script paths are errors. Python parsing and link checks do not prove script correctness; self-tests provide behavioral evidence.

## Exit codes and failures

| Exit | Meaning |
|---|---|
| 0 | Requested operation succeeded, discovery completed or dry-run completed. Always read the status: `STRUCTURE_ONLY` is not syntax validation. |
| 1 | Executed check/test/render failed, or skill validation found an invalid structure/reference. |
| 2 | Invalid arguments, input, manifest, unsupported metadata or missing input file. |
| 3 | Required executable, test framework or renderer dependency is unavailable/unsupported. |
| 4 | No tests executed or the entire observed test suite was skipped. |
| 5 | Process exited successfully but a supported fresh test result could not be verified. |
| 124 | Timeout; partial captured diagnostics are retained. |
| 130 | Interrupted by the user. |

Subprocess return codes are recorded separately from normalized utility codes. Utilities never erase failures, weaken tests or turn unknown results into passes. A timeout stops the directly launched process; descendant process cleanup depends on the platform and the external tool. Avoid running untrusted project hooks in this environment.

## Handoff contract

Each stage passes a concise record using existing project artifacts; a new JSON format is not mandatory:

| Field | Content |
|---|---|
| Scope and evidence | User request, confirmed requirements, inspected sources and relevant versions. |
| Identifiers | Use-case/scenario/rule/acceptance identifiers already established by the project. |
| Inputs and artifacts | Relevant specification, editable diagram, service contract or source/test paths. |
| Invariants and exceptions | Preconditions, authorization, state transitions, failure/rollback and idempotency rules. |
| Verification | Command, selected environment, actual status, process/utility codes and result artifact when one exists. |
| Open items | Assumptions, missing implementation, unavailable tools, uncovered criteria and limitations. |

Maintain existing identifiers across stages. For natural-language requirements, AI checks actors, preconditions, success/failure outcomes and acceptance criteria directly against source evidence; no keyword count substitutes for business review.

For Food Rescue, inventory availability, eligibility, duplicate requests, branch authorization, rollback, order transitions, idempotency and concurrency remain future business-test targets. Existing TODO files do not implement these rules or tests. Concurrent locking needs PostgreSQL-specific verification; no utility infers that from SQLite.

## Automation self-tests

The maintained suite is [test_automation.py](../scripts/tests/test_automation.py). It uses standard-library unittest and isolated temporary projects, subprocesses, fixture reports and explicitly mocked unavailable tools. Passing fixture tests demonstrate utility behavior, not Food Rescue business correctness or availability of the real renderer/frameworks.

```bash
python -B -m unittest discover -s .agents/skills/software-engineer/scripts/tests -v
```

Tests cover successful/failing real unittest subprocesses, missing/zero/skipped tests, invalid inputs, absent tools, timeouts, literal shell metacharacters and paths, dry-run side effects, metadata/references, report freshness and renderer errors. Real Java/Jest/Vitest and Mermaid/PlantUML integration must additionally be run where those tools are installed; their absence is a reported limitation, not permission to install them.

## Observed verification for this update

- Windows, Python 3.13.3: 60 automation self-tests passed, using isolated temporary fixtures. Real subprocesses verified unittest success, failure, no-tests and all-skipped behavior; unavailable framework/renderer paths are separately tested or mocked explicitly. UTF-8 diagnostics were also checked under a simulated legacy output encoding.
- All four CLI entry points executed `--help` successfully. The six skill entry points passed both the bundle validator and the existing skill-creator validator.
- Project discovery recognized Django and the project's existing virtual environment. The selected `django-check` command ran successfully: no system-check issues.
- The actual Django target `tests.integration` collected zero tests. The utility correctly reported `NO_TESTS`, utility exit 4, while preserving the framework's process exit 0; no business coverage is claimed.
- pytest was unavailable in the selected project environment and the utility returned `MISSING_TOOL`, exit 3, without installation.
- The diagram CLI executed its structure-only path. Mermaid CLI and PlantUML were not installed, so real renderer syntax/rendering integration was not verified. Renderer invocation, failures and SVG handling were checked with explicit test doubles.
- Real Maven/Gradle/Jest/Vitest suites were not run in this Django repository. Argument construction, report parsing and stale-report handling have self-test coverage; those are not substitutes for running the actual tools.
