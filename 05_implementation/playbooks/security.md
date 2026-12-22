---
id: NF-SECURITY
type: playbook
title: Security implementation
description: Secrets, authz, injection, uploads, SSRF and dependencies.
tags: [security, auth, secrets]
---
# Security playbook

- Never hardcode or log secrets; read from environment/secret storage and keep examples fake.
- Parameterize SQL; never concatenate user input into queries.
- Escape output by context; frontend-visible is not authorization.
- Validate uploads: size, type sniffing, random stored name, path traversal and public serving rules.
- Server-side fetch features need allowlists/private-IP blocking to reduce SSRF.
- Rate-limit login, OTP and password reset; return generic responses.
- When a security change is requested or login/token/secret/audit appears, run the runtime `security` scan and read `../08_knowledge/corpus/owasp-authz.md` plus relevant corpus cards.
- Findings from a scanner are leads until reproduced; never claim a clean vulnerability audit from a regex scan alone.
