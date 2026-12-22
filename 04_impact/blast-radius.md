---
id: NF-BLAST
type: reference
title: Blast radius playbook
description: First-order dependents, boundary effects and honest unknowns.
tags: [impact, risk]
---
# Blast radius checklist

- Direct importers and callers of the changed module/symbol.
- Tests that mention the file, symbol or route.
- API/schema/model boundaries: clients, migrations, fixtures, seed data, docs.
- Configuration, environment variables and deployment manifests that name the module.
- UI routes/components consuming a changed API shape.
- Dynamic imports, plugin registries and string-based references are potential unknowns; report them as such.
