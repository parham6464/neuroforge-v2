# Roles, Permissions & Administrative Governance
Model the customer's real organization — do not copy a fixed role list blindly.
- Common roles (derive as needed): Owner, Administrator, Content Manager, Editor, Store Manager, Order Operator, Finance Manager, Integration Manager, Support Operator, Read-only Auditor.
- Permissions: view, create, edit, delete, publish, approve, configure, export, manage_users, manage_integrations, access_sensitive_operations. Scope by module/resource and restrict sensitive fields.
- Deny by default; least privilege; role inheritance only where justified; separation of duties for publish, payment/refund, integration secrets and user/role management.
- Backend enforcement on every protected admin endpoint; frontend visibility is not security. Test 401/403 paths for each role.
- Sensitive actions (payments/refunds, gateway change, role changes, bulk delete, secret rotation, publishing) require explicit confirmation, re-auth or approval, rate limits and an append-only audit log (actor, time, action, target, before/after summary, outcome).
- Session controls: secure cookies/tokens, expiry, optional MFA for owners; revoke sessions on role change.
- Onboarding: invite flow, temporary credentials, clear permission explanations.
