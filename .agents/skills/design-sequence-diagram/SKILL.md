---
name: design-sequence-diagram
description: Create or revise UML sequence diagrams (シーケンス図) for software use cases, backend flows, APIs, controllers, services, repositories, and databases. Use when the user requests a sequence diagram, message flow, interaction order, success/alternate scenarios, or consistency checks between a use case and its implementation.
---

# Design UML Sequence Diagrams

## Input

Read the relevant use case, business rules, existing architecture, and code when available. Identify the scenario and abstraction level before drawing.

## Procedure

1. Name the scenario and define its start condition, successful outcome, and important failure outcomes.
2. Choose participants from the actual design: actor, UI or boundary, controller, service, repository, database, or external system. Do not invent layers solely to fill a diagram.
3. Order messages according to the use-case flow. Label calls with meaningful operations and essential parameters or return values.
4. Use `alt` for mutually exclusive branches, `opt` for optional behavior, and `loop` for repetition only when the scenario requires them.
5. Show important validation, authorization, transaction, and error responses at the responsible boundary.
6. Use Mermaid sequence syntax by default for portable text output; follow an existing PlantUML or other project convention when present or requested.
7. For complex features, create a primary success diagram and separate failure/concurrency diagrams when a single diagram would become unreadable.

## Quality Gate

- Verify that every depicted message has a plausible receiver and responsibility.
- Check that call order, branching, and outcomes match the use-case specification.
- Keep message names consistent with approved service contracts and the class diagram where available.
- Do not confuse a sequence diagram with a process flowchart or a database ER diagram.
- Clearly label modeled behavior that has not yet been implemented.

## Output

Provide editable diagram source, a short scenario explanation, and a list of assumptions or unresolved design decisions. Do not implement the feature unless asked.

## Project Context and Additional Guidance

- This skill can be used independently; an existing specification or design may supply the necessary inputs. Do not run every engineering phase automatically.
- For Food Rescue, consult the applicable project `AGENTS.md`, relevant `README.md` sections, and [project-context.md](../software-engineer/references/project-context.md). Project-specific context does not impose this stack or domain on other repositories.
- Keep the user's requested scope, existing edits, and observed evidence authoritative. A request to create skill instructions does not authorize performing the workflow described in them.

## Diagram Automation

Use the shared [check_diagram.py](../software-engineer/scripts/check_diagram.py) for a single raw diagram. First inspect input and tool availability; use `--dry-run` to preview invocation, or `--structure-only` for explicitly limited checks. Run the installed renderer when syntax validation is requested; do not install one implicitly. Renderer acceptance does not prove correct UML or business semantics. See [diagram commands, outputs and limitations](../software-engineer/references/automation.md#shared-diagram-utility) and the shared handoff contract.

```bash
python .agents/skills/software-engineer/scripts/check_diagram.py diagram.mmd --kind sequence --dry-run
```
