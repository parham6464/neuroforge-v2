---
id: DSI-13
type: reference
title: Licensing and provenance
description: Identify license, redistribution constraints and source provenance before any transfer.
tags: [dsi]
---

# Licensing and provenance

- **License detection:** LICENSE/COPYING/NOTICE files and manifest license fields; classify permissive (MIT/Apache/BSD/ISC), weak copyleft (MPL/LGPL), copyleft (GPL/AGPL), unknown; report obligations and redistribution status.
- **Provenance:** source root, digest, git remote/commit/branch when present, generated timestamp; record per-feature source locations.
- **Runtime:** `detect_license`, `_provenance`; included in every DSI bundle and `LICENSE_AND_PROVENANCE_REPORT.md/json`.
- **Check:** unknown or copyleft license requires review; detection is static evidence, not legal advice; never echo secrets.
