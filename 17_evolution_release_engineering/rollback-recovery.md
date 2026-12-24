# Rollback and recovery

Rolling back code does not roll back the database.

- Keep the previous application release deployable and able to run against the expanded schema during the transition.
- Prefer forward-compatible corrective migrations over reversing destructive or data migrations. Backups are for disaster recovery, not a free undo button.
- Record irreversible operations, backup verification, restore test status and external side effects (payments, webhooks, queues, emails).
- A rollback plan names triggers (health/smoke failure, contract errors, integrity mismatch), the traffic/version switch, database recovery strategy, external side-effect reconciliation and post-recovery health/data checks.
- Never call rollback safe without evidence that the previous code tolerates the current schema and the restore path works. ERE leaves the verdict NOT_VERIFIED until that evidence exists.
