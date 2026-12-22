---
type: blueprint
project: "{project_name}"
created_at: "{date}"
status: draft
---
# Blueprint - {goal}

## Goal
{goal}

## Assumptions
- None recorded.

## Steps
1. **Inspect** - run the project scan and open the mapped playbook. Check: real counts and affected boundaries.
2. **Implement** - smallest coherent change with a regression test. Check: targeted test passes.
3. **Verify** - run the Quality Gate on the real changed surface. Check: gate PASS.

## Acceptance criteria
- Requested behavior is observable and tested.
- Existing behavior outside scope is preserved.
- Fresh verification evidence exists.

## Risks and rollback
- Risks: unknown until scan.
- Rollback: revert the isolated commit/change set.

## Open questions
- None.
