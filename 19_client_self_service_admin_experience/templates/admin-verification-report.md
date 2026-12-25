---
type: template
title: Admin Verification Report
---
# Admin Verification Report
- Verification level: <static_evidence_only | executed_e2e>
- Checks: admin surface, backend auth guards, audit log, secret masking, admin tests, runtime E2E (not_run until executed)
- Runtime tests required: 401/403 role matrix, publish/rollback, runtime config effect, sandbox integration test, masked secret GET/logs/exports, audit trail
- Verified operations: <ids only with executed evidence>
