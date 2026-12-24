# Feature lifecycle and flags

Deployment (code is on the server) and activation (users see the behavior) are separate. Use feature flags only when staged rollout, segmentation, environment gating or a kill switch is worth the extra branch complexity.

- Discover existing flags (`ENABLE_*`, `FEATURE_*`, LaunchDarkly/Unleash/etc.) before adding another mechanism.
- A flag must have an owner, rollout rule and removal condition. Stale flags are technical debt.
- Removing a flag requires evidence that the disabled path is unused, tests for the enabled path and explicit cleanup approval.
- Avoid flags for trivial copy/style changes; they add paths without meaningful risk reduction.
- Flags do not make breaking schema/API changes safe by themselves.
