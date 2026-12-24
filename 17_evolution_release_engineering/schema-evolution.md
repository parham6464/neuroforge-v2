# Schema evolution and database migrations

A migration that runs successfully is not automatically safe. Evaluate data loss, old-code compatibility, lock duration, backfills, rollback/restore and production-size behavior.

- Default to Expand and Contract: (1) Expand schema with additive nullable/defaulted columns/tables; (2) backfill and optionally dual-write/dual-read; (3) switch application reads/writes; (4) verify old code and client usage; (5) contract/remove old structure in a separate release only with evidence and approval.
- Destructive operations (`RemoveField`, `DeleteModel`, `DROP COLUMN`, `DROP TABLE`) lose data and can break old code. `Rename` and `ALTER TYPE` without adapters break old readers/writers.
- `AddField` non-null without default can fail on existing rows; `CREATE INDEX` and constraints can lock large tables. Rehearse on a restored production-size copy.
- Data migrations (`RunPython`, `RunSQL`, backfill `UPDATE`) need explicit reverse logic or a forward-fix strategy; never assume every migration is reversible.
- Before applying, search code, serializers, views, jobs and documented consumers for dropped/renamed column references. The analyzer labels static references; unseen external consumers remain unknown.
- Take a consistent backup and verify restoration. Code rollback and database rollback are separate operations.
- ERE never executes migrations or destructive DDL automatically; production execution needs explicit approval and real evidence.
