# Admin Architecture Intelligence (Admin-First Product Design)
Before implementing a customer product, answer: after delivery, what can the owner change, publish, configure, monitor and recover without the developer?
- Discover business model from the request and project evidence (models, routes, copy) — never assume every product needs the same panel.
- Output a project-specific Admin Capability Map: modules, operations, entities, change classes, independence levels, importance, risk, approval needs and lifecycle.
- Separate five change classes: A content (no deploy), B business configuration (validated runtime config), C integration configuration (secure, tested, versioned), D structural (new entity/workflow — engineering), E deployment-dependent (infra/dependencies/runtime — engineering + release).
- Admin navigation/forms derive from real modules; exclude irrelevant modules explicitly (e.g. no inventory/subscriptions in a corporate site).
- Keep architectural invariants out of customer-editable settings. Never promise an admin operation the app does not implement.
- Admin is an OPERATIONAL surface: authenticated, authorized, audited, not linked from public pages (see PEIG NF-19).
