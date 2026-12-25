# Playbook: Roles & Permissions Design
1. List real operators and duties; pick roles from the map but adapt to the organization (do not invent roles nobody uses).
2. Build the module × role × action matrix; enforce deny-by-default, least privilege and separation of duties.
3. Protect every admin/API route with backend checks (session/role/permission), not just hidden menu items.
4. Audit sensitive actions (payment/gateway, role/user changes, bulk delete, publish, secret rotation) with actor/time/before-after.
5. Test 401/403 responses for each role, privilege escalation attempts and session expiry on the running app.
