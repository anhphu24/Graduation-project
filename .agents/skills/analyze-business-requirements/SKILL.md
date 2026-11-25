---
name: analyze-business-requirements
description: Analyze software business requirements and use cases before UML design or implementation. Use when the user needs actors, goals, domain vocabulary, functional rules, use-case flows, alternate and exception flows, acceptance criteria, or a structured specification for an application or service.
---

# Analyze Business Requirements

## Input

Use the user's request, current application behavior, existing specifications, stakeholder constraints, and relevant repository artifacts. Treat missing information as unknown, not as permission to invent requirements.

## Procedure

1. State the business objective and the boundaries of the requested feature.
2. Identify actors, their permissions, triggers, and expected outcomes.
3. Define the domain vocabulary and important entities. Separate user-facing behavior from implementation choices.
4. Describe each relevant use case with:
   - Identifier and goal.
   - Primary actor and supporting actors/systems.
   - Preconditions and trigger.
   - Main success flow, numbered in order.
   - Alternative flows, validation failures, and exceptional outcomes.
   - Postconditions and business invariants.
5. Extract explicit rules such as eligibility, quantity limits, deadlines, pricing, authorization, and state transitions.
6. Write testable acceptance criteria using specific inputs, conditions, and observable results.
7. Flag contradictory or missing rules. Ask only questions whose answers materially affect behavior or risk.

## Quality Gate

- Ensure each action has an accountable actor and observable outcome.
- Ensure failure and cancellation paths do not silently contradict the success flow.
- Keep assumptions and open questions separate from confirmed requirements.
- Do not generate controllers, database schemas, or production code unless requested.

## Handoff

Provide a concise use-case specification, business-rule list, scenario list for sequence diagrams, and acceptance criteria for implementation and testing.

## Project Context and Additional Guidance

- This skill can be used independently; an existing specification or design may supply the necessary inputs. Do not run every engineering phase automatically.
- For Food Rescue, consult the applicable project `AGENTS.md`, relevant `README.md` sections, and [project-context.md](../software-engineer/references/project-context.md). Project-specific context does not impose this stack or domain on other repositories.
- Keep the user's requested scope, existing edits, and observed evidence authoritative. A request to create skill instructions does not authorize performing the workflow described in them.

## Automation and Handoff

The repository has no established structured requirements schema. Validate actors, preconditions, success/failure flows, use-case identifiers and acceptance criteria against source evidence; do not substitute keyword matching for business analysis. Do not create a speculative schema validator. Use the [shared handoff contract](../software-engineer/references/automation.md#handoff-contract) to pass confirmed rules and scenario identifiers to the next requested phase.
