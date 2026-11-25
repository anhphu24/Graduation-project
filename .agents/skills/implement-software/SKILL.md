---
name: implement-software
description: Implement, extend, debug, refactor, and optimize software in Python, Java, JavaScript, TypeScript, SQL, and web repositories. Use when the user requests actual source-code changes, feature implementation from requirements or UML designs, bug fixes, API or database integration, refactoring, or measurable performance improvements.
---

# Implement Software

## Procedure

1. Inspect relevant project instructions, current changes, dependency manifests, configuration, entry points, code, and tests before editing an existing repository.
2. Confirm the requested behavior and relevant design constraints. Treat UML diagrams as design guidance and reconcile them with the actual code and user requirements.
3. Choose a small, coherent plan for nontrivial changes. Reuse established modules, naming, frameworks, and dependencies.
4. Implement the feature across the necessary layers without expanding scope:
   - UI or API boundary, validation, and user-visible feedback.
   - Controller or request handler, if applicable.
   - Business/service logic and authorization.
   - Data access, persistence, transaction handling, and migrations when required.
5. Preserve stable public interfaces unless breaking changes are explicitly authorized. Avoid unrelated rewrites and destructive operations.
6. Add relevant automated tests and run focused checks; run broader checks when warranted.
7. Inspect the diff, resolve introduced failures, and report what was actually verified.

## Stack Guidance

- **Python/Django/Flask:** Follow configured Python and framework versions, migrations, test setup, session/auth rules, typing, and resource management.
- **Java/Jakarta/Spring:** Follow supported Java version, Maven/Gradle setup, interface contracts, exception handling, transactions, and JUnit conventions.
- **JavaScript/TypeScript:** Honor package manager and lockfiles, existing type model, runtime boundaries, async behavior, lint/typecheck/build scripts.
- **SQL:** Use engine-specific syntax, bound parameters, constraints, appropriate indexes, and safe transactions; inspect migration risk before altering data.
- **Web:** Preserve semantic structure, accessibility, responsive behavior, API contracts, and appropriate security boundaries.

## Special Cases

- **Debug:** Reproduce the failure, isolate the root cause, fix minimally, and add a regression test when feasible.
- **Refactor:** Protect observable behavior with characterization or existing tests; separate refactoring from feature changes.
- **Optimize:** Establish a baseline and bottleneck, measure comparable before/after results, and explain tradeoffs.

## Safety

Never expose secrets, silently overwrite user-owned changes, bypass approval workflows, or perform unauthorized production writes, deployment, external communication, or irreversible deletion.

## Handoff

Summarize changed behavior and files, compatibility and migration concerns, actual test/build results, and outstanding limitations. Do not claim checks passed unless run.

## Project Context and Additional Guidance

- This skill can be used independently; an existing specification or design may supply the necessary inputs. Do not run every engineering phase automatically.
- For Food Rescue, consult the applicable project `AGENTS.md`, relevant `README.md` sections, and [project-context.md](../software-engineer/references/project-context.md). Project-specific context does not impose this stack or domain on other repositories.
- Keep the user's requested scope, existing edits, and observed evidence authoritative. A request to create skill instructions does not authorize performing the workflow described in them.

For detailed debugging, refactoring, optimization, code-review, and technology-specific practices, read the relevant sections of [engineering-guidelines.md](../software-engineer/references/engineering-guidelines.md). A review-only request produces findings rather than source changes.

## Project Verification Automation

Use [verify_project.py](scripts/verify_project.py) to discover existing lint, type-check, build and test configurations. Its default is read-only detection; execute only named checks after inspecting their configured commands and scope. It does not install dependencies or modify application source. Tests/build hooks may have project-defined side effects and need an appropriate test environment. See [inputs, examples, outputs and failure handling](../software-engineer/references/automation.md#project-verification).

```bash
python .agents/skills/implement-software/scripts/verify_project.py --root . --list
python .agents/skills/implement-software/scripts/verify_project.py --root . --check django-check --dry-run
```
