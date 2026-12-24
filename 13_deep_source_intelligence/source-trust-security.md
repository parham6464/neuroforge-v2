---
id: DSI-15
type: reference
title: Source trust and security
description: Treat external repositories as untrusted input and keep analysis isolated.
tags: [dsi]
---

# Source trust and security

- Remote clone requires explicit approval; never execute repository scripts, build hooks, package installers or tests automatically.
- Scan source for secrets and risky patterns with `security_scan`; redact findings; report scripts present and isolation policy; never expose target project secrets.
- **Runtime:** `trust` block in DSI bundle, `security` report; optional dynamic probes only in an isolated environment with approval.
- **Check:** `executes_source_code` is false for default analysis; high/critical findings and plugin trust boundaries are surfaced in feature evaluation.
