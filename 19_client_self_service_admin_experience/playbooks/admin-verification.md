# Playbook: Admin Verification
1. Run `neuroforge csae verify --project <path> --json` to inspect static admin evidence (routes/files/auth guards/audit/secret patterns/tests).
2. Execute real admin E2E: admin routes require auth; unauthorized role gets 403; content draft→publish→rollback; price/hours apply at runtime; integration test with sandbox credentials; secret masked in GET and absent from logs/exports; audit log entries exist.
3. Record executed evidence (e.g. `neuroforge observe`, test logs, browser screenshots) — static checks alone never upgrade a capability to `verified`.
4. Report unimplemented/partial operations honestly and their developer dependency.
