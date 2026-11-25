---
name: design-class-diagram
description: Create or revise UML class diagrams (クラス図) for object-oriented software, including domain entities, services, controllers, repositories, attributes, methods, interfaces, inheritance, and relationship multiplicities. Use when the user requests a class diagram, object model, responsibility design, or alignment between UML classes and implementation.
---

# Design UML Class Diagrams

## Input

Use agreed domain terms, use cases, business rules, sequence messages, and existing code structure. Keep conceptual domain models distinct from implementation-level class diagrams.

## Procedure

1. Determine whether the requested diagram is conceptual or implementation-oriented.
2. Identify classes with cohesive responsibilities; distinguish domain entities, value objects, services, controllers, repositories, and interfaces where applicable.
3. Define meaningful attributes, types, visibility, and methods at the requested level of detail.
4. Model associations and multiplicity explicitly where known. Use inheritance only for genuine is-a relationships.
5. Distinguish aggregation from composition by lifecycle ownership; do not use either merely because one class references another.
6. Cross-check class methods and service contracts against the operations in sequence diagrams.
7. Use Mermaid class syntax by default, or the repository's existing PlantUML convention. Split oversized diagrams into bounded contexts or focused views.

## Quality Gate

- Avoid god classes, circular dependencies without justification, and duplicated responsibilities.
- Distinguish stored state from derived values and business operations.
- Do not invent fields or relationships unsupported by requirements; label assumptions.
- Check cardinalities, ownership, and the consistency of names and operation signatures.
- Identify any divergence from existing code as proposed design rather than current fact.

## Output

Provide editable diagram source, concise responsibility notes, important invariants, and any decisions awaiting confirmation. Do not silently change application code.

## Project Context and Additional Guidance

- This skill can be used independently; an existing specification or design may supply the necessary inputs. Do not run every engineering phase automatically.
- For Food Rescue, consult the applicable project `AGENTS.md`, relevant `README.md` sections, and [project-context.md](../software-engineer/references/project-context.md). Project-specific context does not impose this stack or domain on other repositories.
- Keep the user's requested scope, existing edits, and observed evidence authoritative. A request to create skill instructions does not authorize performing the workflow described in them.

## Diagram Automation

Reuse [check_diagram.py](../software-engineer/scripts/check_diagram.py); do not add a separate renderer implementation. The shared utility supports installed renderers, error diagnostics, optional SVG previews and limited Mermaid relationship-endpoint inspection. Select `--strict-references` only when the project requires explicit class declarations. `--structure-only` never establishes full syntax or semantic correctness. See [diagram commands, outputs and limitations](../software-engineer/references/automation.md#shared-diagram-utility) and the shared handoff contract.

```bash
python .agents/skills/software-engineer/scripts/check_diagram.py classes.mmd --kind class --strict-references --structure-only
```
