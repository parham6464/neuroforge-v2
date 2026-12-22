---
id: NF-PRINCIPLES
type: reference
title: Engineering principles
description: Small checked steps, plain-text state, prevent over compression.
tags: [principles, icm]
---
# Principles carried from ICM into NeuroForge v2

- **One folder, one job**: each numbered folder states its purpose in its own `CONTEXT.md`.
- **Small stable catalog**: `AGENTS.md` and `MAP.md` route; they do not carry the payload.
- **Numbering encodes order** where order matters; hierarchy scopes context.
- **Factory vs product**: rules, playbooks and templates live in this workspace; per-run outputs and evidence live in the target project or run folder.
- **Every step ends at a check**: a person, a script or a small model checks; a failed check stops the chain.
- **Load only what the step needs**: start from the route, read declared inputs, avoid slurping the whole tree.
- **Plain text, linkable, queryable**: Markdown plus YAML frontmatter; relative links must resolve.
- **Status lives on disk**: `.neuroforge/state.json`, `.neurocode` and evidence files state what happened.
- **Instantiate by copying**: start new plans, ADRs, handovers and checks from `_templates/`.
- **Know where ICM loses**: real-time collaboration, high-concurrency multi-user serving and automatic branching still need framework code. NeuroForge v2 keeps a thin runtime for deterministic scanning, commands, checks and protocol transport.
