---
id: NF-12
type: map
title: Capabilities and compatibility
description: Legacy command coverage, Studio bridge contract, MCP tools and assistance catalogue.
tags: [capabilities, compatibility, studio, mcp]
---
# 12_capabilities - nothing lost in the rewrite

One job: show where every pre-v2 NeuroForge capability now lives and how Studio/MCP reach it.

## Inputs
- Working (this run): a legacy command, Studio API or tool question
- Reference (every run): `legacy-command-map.md`
- Reference (every run): `mcp-tools.md`
- Reference (every run): `assistance.md`
- Reference (every run): `native-commands.md`
- Reference (every run): `studio-integration.md`

Do NOT load: source code of old NeuroForge; use the coverage table and the live runtime.

## Process
1. Find the command/tool/feature in the coverage table or `capability_matrix.xlsx`; for v2 additions use `native-commands.md`.
2. If marked `runtime`, call the thin deterministic implementation.
3. If marked `playbook`, follow the named map and produce the artifact/check there.
4. Never say a capability exists if the table says `not_automated`; say which model/tool action is required.

## Outputs
- Capability matrix or command route guidance
- Honest availability status

## Check
Every old CLI command and every MCP tool appears exactly once in the map; every Studio bridge method names its JSON contract and has a test.
