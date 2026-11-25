---
name: software-engineer
description: Coordinate end-to-end software engineering across business requirements, UML sequence and class design, implementation, and business-service testing. Use when the user requests a complete feature or project from analysis through delivery, or a task spanning several of these phases. For a request limited to one phase, use its specialized skill instead of forcing the entire workflow.
---

# Software Engineer — Workflow Coordinator

## Objective

Deliver coherent, tested software that implements business requirements across Python, Java, JavaScript, TypeScript, SQL, and web stacks.

## Route Work

1. Determine whether the user wants analysis, a sequence diagram, a class diagram, implementation, service tests, or an end-to-end result.
2. For a single phase, use the corresponding focused workflow without generating unrelated artifacts.
3. For end-to-end requests, proceed through:
   - Business requirements and acceptance criteria.
   - Sequence diagrams for important use-case scenarios.
   - Class diagrams for domain and service contracts.
   - Implementation and relevant integration work.
   - Business-service tests and verification.
4. Revisit an earlier artifact only when a later discovery invalidates it. Avoid needless rework.

## Shared Contracts

- Keep business terms, identifiers, roles, preconditions, and outcomes consistent across artifacts.
- Map each critical acceptance criterion to design responsibilities, implementation behavior, and at least one verification approach.
- Distinguish confirmed requirements from assumptions; clarify decisions that affect money, permissions, data loss, or core behavior.
- Respect the existing project's architecture and conventions. Do not impose a new framework or diagram tool without a reason.
- For diagram-only or planning-only tasks, do not modify application code.
- Do not deploy, change production data, install paid resources, or overwrite unrelated changes without authorization.

## Completion

Summarize the artifacts delivered, cross-phase consistency checks, actual verification results, and unresolved decisions. Never claim tests passed unless executed.

## Specialized Skills and Handoffs

Select only the skills needed for the user's actual scope. The relative links below identify sibling skills; do not load every skill for every task.

| Requested outcome | Skill instructions | Handoff |
|---|---|---|
| Business analysis, use cases, acceptance criteria | [analyze-business-requirements](../analyze-business-requirements/SKILL.md) | Actors, rules, scenarios, acceptance criteria. |
| UML sequence diagram or interaction order | [design-sequence-diagram](../design-sequence-diagram/SKILL.md) | Editable diagram source, responsibilities, failure paths. |
| UML class diagram or object responsibilities | [design-class-diagram](../design-class-diagram/SKILL.md) | Editable diagram source, associations, service contracts. |
| Source-code implementation, debugging, refactoring, optimization | [implement-software](../implement-software/SKILL.md) | Scoped changes and observed verification results. |
| Business-service tests | [test-business-service](../test-business-service/SKILL.md) | Rule-to-test mapping and observed execution results. |

Route a code-review-only request to the review procedure in [engineering-guidelines.md](references/engineering-guidelines.md). Report findings without editing application code unless the user requests fixes.

A handoff should preserve relevant use-case identifiers, business terms, preconditions, invariants, service contracts, acceptance criteria, and unresolved assumptions. Reuse existing artifacts when they are sufficient; do not force a new diagram or specification as a prerequisite for a small request. Using another workflow does not itself authorize delegation to another agent or actions beyond the user's scope.

## Supporting References

- For Food Rescue work, read [project-context.md](references/project-context.md), the applicable root `AGENTS.md`, and relevant `README.md` sections. Verify the current repository before treating proposed behavior as implemented.
- Read [engineering-guidelines.md](references/engineering-guidelines.md) when detailed implementation, debugging, refactoring, optimization, review, stack, safety, or delivery guidance is needed. This reference preserves the complete original engineering guide.
- For folder/file-only or documentation-only requests, deliver the requested structure or documentation without implementing application behavior.
- `scripts/` contains shared automation and isolated self-tests; execute only the utility needed for the current authorized task.

## Automation and Verification

Use [validate_skills.py](scripts/validate_skills.py) to check skill metadata, supporting references, script paths, Python parseability and available automation. It can invoke one explicitly selected utility; default validation does not execute project workflows. See the [automation reference](references/automation.md) for the capability audit, justified automation choices, commands, handoff contract, failure handling and self-tests. `_project.py` is the shared process/discovery module, not an executable workflow.

```bash
python .agents/skills/software-engineer/scripts/validate_skills.py
python .agents/skills/software-engineer/scripts/validate_skills.py --run self-tests --dry-run
```

Use [run_tests.py](../test-business-service/scripts/run_tests.py) for actual test evidence, [verify_project.py](../implement-software/scripts/verify_project.py) for configured checks, and [check_diagram.py](scripts/check_diagram.py) for both UML diagram skills. Do not infer semantic correctness from structural or renderer checks.
