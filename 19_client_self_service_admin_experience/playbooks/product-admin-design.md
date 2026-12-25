# Playbook: Product Admin Design (Before Implementation)
1. Clarify the product's business category, owner, roles and what the owner must change weekly/monthly without calling the developer.
2. Run `neuroforge csae map --project <path> --request "<request>" --json` (or `csae run`).
3. Review the Admin Capability Map: confirm selected vs excluded modules; correct the category if confidence is low.
4. Validate every operation's change class, independence, risk, approval flag and lifecycle with the owner; move internal variables out of customer settings.
5. Produce the design artifacts (`ADMIN_CAPABILITY_MAP.md`, `ROLE_PERMISSION_MATRIX.json`, `CONFIGURATION_SCHEMA.json`) and feed them into PXI/PEIG/ERE planning; integrate with the existing design system and stack.
