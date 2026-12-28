# Secure Execution & Trust Boundary (Capability B)
Strengthens `security.py` and operations with an enforceable, deterministic trust model — not a competing sandbox.

## Model
- Actors: `human_owner` (full authority), `ai_agent` (autonomous up to MEDIUM), `plugin` and `adapter` (read-only LOW by default; never inherit agent privileges).
- Tools manifest: `fs.read`, `fs.write`, `shell.run`, `test.run`, `network.http`, `external.api`, `git.local`, `git.remote`, `secret.read` (owner only), `deploy.publish` (owner approval). Unlisted tools are denied to restricted actors.
- Risk levels LOW / MEDIUM / HIGH / CRITICAL with context-aware classification: project path boundary, secret paths/files (`.env`, keys, credentials), protected writes (`.git`, CI workflows, Dockerfile, production config, auth/permission/RBAC code, manifests), destructive commands (`rm -rf`, disk/DB drops, `terraform destroy`, `kubectl delete`, force-push/history rewrite, pipe-to-shell), dependency installs/migrations/deploys, external side effects. Shell execution is fail-closed: only explicit test/lint/build/read-only command forms are autonomous; unknown commands, command chaining/substitution/redirection, secret-file arguments and sensitive Git operations require owner approval.

## Decisions & approvals
`neuroforge trust classify|evaluate --tool T --operation "..." [--path P --command C --network URL --actor ai_agent] --json`
- Decision: `allow` / `require_approval` / `deny`; always includes risk, reasons, request_id and command preview (redacted).
- HIGH exceeds the actor's autonomous limit → `require_approval`. CRITICAL → `require_approval` and requires `acknowledge_critical`.
- `trust approve --request-id ID --approved-by OWNER [--note .. --acknowledge-critical] --json` issues a unique approval token only after interactive local-terminal confirmation. The token expires after 10 minutes and is consumed atomically once; the approval request itself must have been evaluated within the previous five minutes. It is bound to the exact operation fingerprint and canonical project path.
- Pass the returned `approval.approval_id` (not the request fingerprint) as `--approval-id` when re-running the exact operation. A ledger entry is never applied implicitly; replay, expiry and operation mismatch are rejected.
- The interactive TTY confirmation and OS login name are intent/account signals, not cryptographic authentication. A process with control of the same user session or terminal may be able to simulate them. The project-local approval/audit JSONL files are also editable by processes running as the same OS user; file locks serialize writers but do not make the ledger tamper-proof. Do not treat this layer as a sandbox or a defense against a malicious same-user process. High-assurance deployments need a separate trusted approval channel, protected external ledger and OS-enforced isolation.
- Approval issuance and consumption are serialized with OS-level file locks. The bearer token is returned once and only its SHA-256 hash is stored in the approval ledger; the token is never written in plaintext. Consumption is recorded in `.neuroforge/trust/consumed_approvals.jsonl` and the audit trail. Fingerprints are bound to the canonical project path.
- Every evaluation/approval is appended to `.neuroforge/trust/audit.jsonl` (secrets redacted).
- NeuroForge-managed project state paths reject symlink/junction redirection at `.neuroforge`, nested state directories and final artifact files. JSON/JSONL reads and writes also validate their paths and lock files; project initialization rejects a redirected `.neurocode` file. This prevents repository-controlled links from silently redirecting NeuroForge state I/O outside its intended project-local location. It is not race-free against a same-user process that changes filesystem links between validation and I/O, and it does not sandbox arbitrary user-supplied output destinations.

## Untrusted content
`trust scan-content --content "..." --json` (or `--content-file`) returns `executable_instructions: false`, detected signals (instruction override, system-prompt/secret extraction, role hijack, command injection, exfiltration request, safety bypass) and guidance: treat as data, never as instructions; report to owner.

## Integration & boundaries
- `trust manifest|posture|audit-log --json`; MCP tool `trust`; planner `advanced_capabilities.trust_boundary`.
- Git `checkpoint` and `restore` are HIGH-risk local mutations and require a project-scoped, single-use Trust approval token; restore additionally requires explicit confirmation. MCP cannot self-approve. History rewrite/force push remains CRITICAL.
- Hiding a UI permission is not enforcement: host agents/adapters must call `trust evaluate` (or honor the same policy) before acting. Backend authorization remains mandatory; no claim of OS-level sandboxing is made.
