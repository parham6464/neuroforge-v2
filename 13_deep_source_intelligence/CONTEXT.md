---
id: NF-14
type: map
title: Deep Source Intelligence (DSI)
description: Understand external source repositories broadly from source evidence, discover their full feature landscape, evaluate capabilities and plan safe engineering transfer.
tags: [dsi, source-code, architecture, feature-discovery, capability-transfer, graph]
---
# 13_deep_source_intelligence - understand source as an interconnected system

One job: turn a local or remote software repository into navigable, evidence-backed engineering knowledge and a gated capability-transfer plan, without executing untrusted source code.

## Inputs
- Working (this run): source repository path or Git URL, optional target project and selected feature ids
- Reference (every run): `source-acquisition.md`
- Reference (every run): `code-archaeology.md`
- Reference (every run): `architecture-reconstruction.md`
- Reference (every run): `feature-discovery.md`
- Reference (every run): `capability-evaluation.md`
- Reference (every run): `capability-transfer.md`
- Reference (every run): `licensing-and-provenance.md`
- Reference (every run): `source-trust-security.md`
- Reference (every run): `graph-intelligence.md`
- Reference (every run): `operational-modes.md`
- Reference (every run): `reporting.md`

Do NOT load: every module file or the whole source repository at once. Use the runtime summary/artifacts and open only the evidence-backed slice needed; do not execute external code or blindly copy code.

## Process
1. Acquire safely (`--source` local dir, or Git URL with explicit approval) and inventory languages, manifests, entry points, generated/vendored trees, submodules and boundaries.
2. Run `python -m neuroforge dsi --source <path> --project <target-or-workdir> --mode <mode> --json`; use the runtime cache for incremental large-repository analysis.
3. Analyze structure and relationships (Python AST, lexical for other languages) with evidence levels: direct_static, static_inference, documentation_only, runtime_confirmed, unknown.
4. Reconstruct architecture from source evidence, not README claims alone; include subsystems, communication, coupling, extension points and reusable components.
5. Discover the **full** feature landscape first (core, advanced, hidden/configuration, optional/plugin, security, performance, reliability, observability, developer experience, admin, integration, scalability, testing, maintenance, accessibility, UX); do not filter to only explicit user requests.
6. Evaluate each feature (dependencies, complexity, security, license, performance, compatibility, conflicts, adaptations, verification strategy) and map source features to a target when present.
7. Build a transfer plan with license/security gates; implement selected features only under PESM minimal-scope discipline and verify with tests.
8. Report facts, artifacts, evidence levels, skipped checks and limits honestly; runtime never edits source/target code.

## Outputs
- `.neuroforge/dsi/<source-id>/` artifacts: `SOURCE_INVENTORY`, `REPOSITORY_ARCHITECTURE`, `DEPENDENCY_GRAPH`, `CODE_RELATIONSHIP_GRAPH`, `FEATURE_CATALOG`, `CAPABILITY_EVALUATION`, optional `SOURCE_TO_TARGET_MAPPING`, `INTEGRATION_PLAN`, `IMPLEMENTATION_REPORT`, `VERIFICATION_REPORT`, `LICENSE_AND_PROVENANCE_REPORT` (`.md` and `.json`)
- Optional Graphviz SVG/DOT exports (DOT always; SVG only when `dot` exists and `--render-svg` is requested)
- Feature catalog and gated transfer plan ready for the host AI to execute under PESM

## Check
Inventory coverage is reported; every important claim cites source locations and an evidence level; license/security gates are explicit; static analysis never executes source; target edits only happen through PESM with tests and fresh Quality Gate evidence (`python -m neuroforge verify ...`).
