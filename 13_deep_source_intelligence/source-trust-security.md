---
id: DSI-15
type: reference
title: Source trust and security
description: Treat external repositories as untrusted input and keep analysis isolated.
tags: [dsi]
---

# Source trust and security

- Remote clone requires explicit opt-in plus a short-lived, single-use Trust approval token; only canonical public `https://github.com/OWNER/REPOSITORY[.git]` URLs are accepted. Alternate transports, custom hosts, URL credentials, ports, query/fragment components and redirects are blocked.
- Git clone runs with inherited Git URL rewrites, custom transports, askpass helpers, system/global configuration and proxy variables disabled; never execute repository scripts, build hooks, package installers or tests automatically.
- Scan source for secrets and risky patterns with `security_scan`; redact findings; report scripts present and isolation policy; never expose target project secrets.
- **Runtime:** `trust` block in DSI bundle, `security` report; optional dynamic probes only in an isolated environment with approval.
- **Check:** `executes_source_code` is false for default analysis; high/critical findings and plugin trust boundaries are surfaced in feature evaluation.
