# Playbook: Configuration Lifecycle
1. Classify the requested change with `neuroforge csae classify --change "<change>" --json`.
2. For A content: draft, preview, publish, revision history/rollback.
3. For B business config: validate typed schema + invariants, preview impact, save version, apply at runtime, allow rollback.
4. For C integration config: validate, server-side test connection, version, approval for critical, activate, health check, rollback.
5. For D/E structural or deployment changes: stop promising admin self-service; run engineering/release workflow (ERE) with tests and explicit deployment approval.
