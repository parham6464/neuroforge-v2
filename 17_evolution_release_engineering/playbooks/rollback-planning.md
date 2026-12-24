# Playbook: Rollback and recovery planning

**Activation:** risky release, migration, destructive change or explicit rollback request.

1. Separate code rollback from database/data recovery. Confirm the previous code can run against the current schema.
2. List irreversible operations and external side effects (payments, webhooks, queues, sent messages).
3. Prefer forward-fix corrective migrations over unsafe reversal; use verified backups for disaster recovery only.
4. Define rollback triggers, traffic/version switch, data integrity checks, external effect reconciliation and post-recovery smoke/health checks.
5. Rehearse rollback/forward-fix and backup restore on a safe copy. Keep verdict NOT_VERIFIED until evidence exists.
