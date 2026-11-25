---
name: test-business-service
description: Design, implement, and run automated tests for a software application's business service layer and domain logic. Use when the user requests Business Service testing, unit or integration tests for business rules, service classes/functions, transaction behavior, authorization, repository interactions, or regression coverage in Python/Django/Flask, Java, JavaScript, or TypeScript.
---

# Test Business Services

## Objective

Verify business decisions and state changes independently of superficial UI behavior, while preserving realistic integration coverage where boundaries matter.

## Procedure

1. Inspect the service contract, use cases, business rules, existing tests, dependency injection, and configured test framework.
2. Build a test matrix mapping each acceptance criterion to relevant scenarios:
   - Successful behavior and output/state changes.
   - Boundary values and invalid inputs.
   - Authorization and role-dependent behavior.
   - Not-found, duplicate, expired, unavailable, and external-failure cases where relevant.
   - Transaction rollback, concurrency, and idempotency for operations that mutate shared state.
3. Separate unit tests of business decisions from integration tests of persistence, transaction semantics, and framework wiring.
4. Mock external or nondeterministic boundaries, not the business logic under test. Use realistic fixtures and deterministic clocks, random seeds, and IDs when relevant.
5. Implement tests using the project's configured tools: pytest/Django test tools, JUnit and suitable mocks, or Jest/Vitest and framework test utilities as applicable.
6. Run the targeted suite. Inspect failures, confirm whether the behavior or expectation is wrong, and avoid weakening tests just to make them pass.
7. Report executed commands, observed results, coverage gaps, and any test blocked by unavailable dependencies or services.

## Examples of Business Invariants

- A single-use coupon must not be redeemed twice.
- An operation must not be performed by a user lacking permission.
- A failed multi-step update must not leave partial persisted state.
- Repeated equivalent requests must not double-apply a change when idempotency is required.

Treat these as examples; include them only when the application actually has corresponding rules.

## Quality Gate

- Assert business outcomes and persisted state, not only response status codes or mock call counts.
- Ensure meaningful failure paths and negative authorization cases are covered.
- Check that tests can be rerun independently without leaking state.
- Keep database and network integration tests clearly distinguished from unit tests.
- Never report 'passed' without an observed test result.

## Handoff

Provide the rule-to-test mapping, new or changed tests, executed results, remaining risks, and suggested next verification level if needed.

## Project Context and Additional Guidance

- This skill can be used independently; an existing specification or design may supply the necessary inputs. Do not run every engineering phase automatically.
- For Food Rescue, consult the applicable project `AGENTS.md`, relevant `README.md` sections, and [project-context.md](../software-engineer/references/project-context.md). Project-specific context does not impose this stack or domain on other repositories.
- Keep the user's requested scope, existing edits, and observed evidence authoritative. A request to create skill instructions does not authorize performing the workflow described in them.

Consult the testing, database, and integrity sections of [engineering-guidelines.md](../software-engineer/references/engineering-guidelines.md) when those details affect the service under test.

## Test Execution Automation

Use [run_tests.py](scripts/run_tests.py) after selecting actual tests and reviewing test settings. It supports configured pytest/Django, installed Maven/Gradle and local Jest/Vitest tools, with optional targets, captured results and distinct no-tests/missing-tool/unverified statuses. Preview using `--dry-run`; do not treat TODO files or a zero-test suite as a pass. Keep test design and business-invariant review in this skill; the runner cannot create missing business coverage. See [runner commands, exit codes and limitations](../software-engineer/references/automation.md#test-execution-priority-utility).

```bash
python .agents/skills/test-business-service/scripts/run_tests.py --root . --runner django --target tests.integration --dry-run
```
