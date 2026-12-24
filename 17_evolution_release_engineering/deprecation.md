# Deprecation management

Lifecycle: `ACTIVE -> DEPRECATED -> MIGRATION_PERIOD -> RETIRED`. Track target, reason, replacement, affected consumers, announced sunset date, usage evidence and removal prerequisites.

- Announce a sunset before removal and give consumers a migration window.
- Zero-usage evidence must come from a real source (gateway metrics, telemetry, closed client versions), not an assumption.
- Removal requires replacement documentation, passed sunset, zero active usage and explicit approval. ERE stores this state under `.neuroforge/ere/deprecations.json` and refuses premature retirement.
- Never automatically delete an API version, endpoint, field or feature merely because a newer implementation exists.
