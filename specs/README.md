# Specs

This folder contains specification documents for the application using a simple three-document structure:

- `spec.md`: product behavior, scope, users, requirements, and non-goals
- `plan.md`: technical architecture, design decisions, constraints, and risks
- `tasks.md`: concrete execution steps, maintenance work, and follow-up items

## Current Spec Set

The current spec set for the app is:

- `001-current-app/spec.md`
- `001-current-app/plan.md`
- `001-current-app/tasks.md`

These files describe the application as it exists in the codebase today. They should be treated as the source of truth for the current system behavior until the implementation changes.

## When to Add a New Spec

Create a new numbered folder when:

- adding a new feature
- changing API behavior
- changing ingestion rules or data contracts
- changing frontend behavior in a meaningful way
- making architectural changes that affect operation or maintenance

Use the next available numeric prefix:

- `002-some-feature`
- `003-another-change`

## How to Use the Documents

### `spec.md`

Use this file to define:

- what the feature or system does
- who it is for
- functional requirements
- non-goals
- success criteria

This document should stay product-focused and avoid implementation details unless they are externally observable requirements.

### `plan.md`

Use this file to define:

- architecture and component changes
- key technical decisions
- data contracts and operational assumptions
- limitations, risks, and verification strategy

This document should explain how the system works or will work technically.

### `tasks.md`

Use this file to define:

- implementation phases
- concrete engineering tasks
- follow-up hardening work
- maintenance actions after delivery

This document should be actionable and easy to track.

## Maintenance Rules

- Update the current spec set when the app behavior changes.
- Do not leave outdated specs in place after implementation changes.
- If a new feature is shipped, either:
  - update `001-current-app` to reflect the new current state, or
  - create a new numbered spec and then update `001-current-app` once the change is complete.
- Keep specs concise and specific to the codebase.
- Keep the documents aligned with the shipped implementation.
