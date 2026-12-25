# Playbook: Client Independence Audit
1. Run `neuroforge csae independence --project <path> --request "<product>" --json`.
2. Verify expected operations match the real business (add missing operations only with owner evidence).
3. Inspect current vs target scores, per-operation status/evidence, developer-required items and top missing capabilities.
4. Check honesty: statuses are evidence-based, not self-reported; `verified` requires executed tests.
5. Prioritize implementation by weighted gain × business urgency; re-run independence after real features/tests land.
