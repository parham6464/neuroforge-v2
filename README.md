# NeuroForge v2

**Version 2.0.0-beta.1** · AI-First, NeuroForge-Assisted · An ICM workspace that is also the engine.

NeuroForge v2 pairs an interpretable **framework of Markdown route cards, playbooks, cited knowledge, templates and workbooks** with a small deterministic runtime. The map tells an AI where to look; the runtime scans projects, reconstructs evidence, runs real checks and records findings. It does not hide engineering rules in code and never claims completion without fresh evidence.

> The user's request is not the complete specification. The AI and human keep decision authority.

## How it works

```mermaid
flowchart LR
  U[User request] --> A[AGENTS.md + MAP.md]
  A --> R[01_intake/ROUTING.md]
  R --> P[Selected CONTEXT cards + references]
  P --> T[Thin runtime: analyze / plan / impact / verify / dsi / pesm / aeaf / pxi / ere / peig / csae / cei / gvei / gpci / qep / graph / git / observe / trust / twin / knowledge / repro / arch / econ]
  P --> W[Model follows playbooks with native tools]
  T --> E[.neuroforge evidence + .neurocode project state]
  W --> E
  E --> G{Quality Gate}
  G -->|PASS| D[Done with evidence]
  G -->|FAIL / INCOMPLETE| X[Debug or run missing check]
  X --> P
```

- **Master map**: [MAP.md](MAP.md) routes to 25 paths (14 original routes plus DSI `NF-14`, PESM `NF-15`, AEAF `NF-16`, PXI `NF-17`, ERE `NF-18`, PEIG `NF-19`, CSAE `NF-20`, CEI `NF-21`, GVEI `NF-22`, GPCI `NF-23`, Anti-Slop UI & Copy Review `NF-24`); [AGENTS.md](AGENTS.md) is the small entry file every agent reads.
- **Factory vs product**: playbooks, knowledge and templates live in this repo. A target project gets `.neurocode` (human contract) and `.neuroforge/` (state, memory, missions, evidence, AEAF exploration, PESM baselines, DSI artifacts, PXI product registry/audits).
- **Thin Python runtime**: no third-party runtime dependencies. It loads maps, scans project trees, analyses impact, scans for risky patterns, runs real commands, evaluates the Quality Gate and speaks CLI + MCP.
- **Deep Source Intelligence (DSI)**: `neuroforge dsi` turns local or remote repositories into evidence-backed inventory, architecture reconstruction, dependency/call/inheritance/data-flow graphs (JSON + DOT), a broad feature catalog with evaluation, target mapping and a license/security-gated transfer plan. Python uses AST; other languages are honestly labeled lexical/static inference. Untrusted source is never executed; remote clones require explicit approval.
- **Precision Engineering & Safe Modification (PESM)**: `neuroforge pesm` builds change-scope maps with project conventions, impact and production-safety flags, captures baselines, and audits diffs for out-of-scope files, deleted/skipped tests and debug prints. `verify --pesm-baseline` adds a required `scope_audit`, and every modification plan includes PESM by default.
- **Adaptive Exploration & Anti-Fixation (AEAF)**: `neuroforge aeaf` persists objectives/constraints/assumptions/attempts/hypotheses, classifies strategy families, detects fixation contextually (not by fixed retry count), triggers independent reasoning/reset, tracks experiments and only accepts impossibility claims with evidence and a search boundary. `plan` consumes AEAF state and injects `NF-16` guidance when needed.
- **Product Experience Intelligence (PXI)**: `neuroforge pxi` applies **Requested Features != Complete Product**: reconstructs product category/platform/lifecycle and multi-actor context, discovers broad implicit product/UX/performance/workflow/accessibility opportunities without premature filtering, preserves uncertain/deferred/authorization-gated items, runs evidence-based Product Quality Audit (verified vs suspected vs unverified findings) and produces category-appropriate real validation and scoped execution plans. `plan` includes `NF-17` for full engineering and a `pxi` advice block.
- **Evolution & Release Engineering (ERE)**: `neuroforge ere` treats application, API contract, database schema, client and deployment versions as independent. It inventories versions from evidence, compares old/new JSON/OpenAPI contracts direction-aware (breaking vs non-breaking, semantic changes), generates compatibility adapter/versioning strategies, analyzes Django/SQL migrations with Expand/Contract + legacy-reference checks, models feasible deployment strategies only from infrastructure evidence, separates code vs database rollback, tracks deprecation/feature lifecycles, and produces artifact-backed release/verification/rollback plans. `plan` adds `NF-18` and an `ere` advice block for evidenced compatibility/release impact; `impact` adds an `evolution_impact` advisory. It never runs production migrations, deployments or legacy removals automatically.
- **PEIG · Product Experience & Identity Governance (NF-19)**: `neuroforge peig policy|audit|identity|remediate|run` (plus `verify --peig`) audits what real users see across 10 dimensions — user-facing content, product-native behavior, information exposure, identity/attribution, brand, frontend polish, metadata, error handling, accessibility and production readiness. It flags framework boilerplate, placeholder/demo copy, raw stack traces/debug mode, public admin links, Sitemap-in-navigation, unwanted AI signatures, placeholder metadata and Git identity mismatches while preserving legal/third-party attribution and legitimate infrastructure (sitemap.xml/robots.txt). Findings are evidence-based, context-aware and permission-classified for remediation; identity/Git/legal/authorization changes always require the owner; `NF-19` auto-routes at design, implementation and release time.
- **CSAE · Client Self-Service & Admin Experience (NF-20)**: `neuroforge csae run|map|classify|config|roles|independence|verify` makes **Client Independence by Design** first-class. It derives a project-specific Admin Capability Map from the real domain (corporate site → pages/media/blog/SEO/contact; store → products/orders/payments/shipping; SaaS → plans/subscriptions/billing/users/limits; restaurant → menu/availability/hours/tables/orders — never one universal admin template), role/permission matrix (deny by default, separation of duties), typed configuration & integration schema (payment/SMS/SMTP/maps/analytics; secrets write-only, encrypted in the existing vault, masked, excluded from logs/exports/AI context, server-side connection tests, rollback), five-class change lifecycle (content/business/integration/structural/deployment), and a transparent **weighted Client Independence Score** based on realistic customer-owned operations (never settings count). `csae verify` reports static evidence only and never claims `verified` without executed tests. `NF-20` auto-routes before PEIG/verification for commercial product requests.
- **CEI · Creative Experience Intelligence (NF-21)**: `neuroforge cei run|opportunities|themes|events|schedule|aesthetic|studio|assets|trends|directions` makes products beautiful, expressive and delightful *in context* without compromising usability, accessibility, performance or brand. Its Design Diversity Engine proposes multiple distinct art directions per business (editorial luxury, minimal architectural, immersive storytelling, playful energetic, data-dense precision, warm craft), detects generic-AI tells and cross-project design overlap from a static fingerprint, and never forces one template. It proposes value-classified creative opportunities per product category/audience/region (and marks dark patterns / misaligned gamification NOT_RECOMMENDED), validates safe typed theme tokens (WCAG contrast ≥4.5:1, allowlisted fonts, reduced-motion guard; no arbitrary CSS/JS), defines seasonal/event/campaign experiences with timezone-aware deterministic scheduling, conflict resolution and brand-default fallback (cultural/lunar dates require owner opt-in/confirmation), produces a CSAE-integrated Creative Studio blueprint (permissions/lifecycle/rollback owned by CSAE), runs a static aesthetic baseline that never claims visual verification without browser inspection, evaluates trends only from supplied evidence (never fabricates popularity), and outputs asset/performance/licensing plans.
- **QEP · Quality Equivalence Principle (cross-cutting policy, not a domain)**: the number of tasks never lowers the quality of any task. `neuroforge qep` (CLI + MCP `qep`, documented in [12_capabilities/quality-equivalence-principle.md](12_capabilities/quality-equivalence-principle.md)) builds a workload-invariant per-task quality contract (same task ⇒ same `contract_fingerprint`, whether alone or 1 of 1000), plans dependency/conflict-aware batches with safe capacity pausing, enforces evidence-based completion in `.neuroforge/qep/execution.json` (`IMPLEMENTED` ≠ `VERIFIED`; `VERIFIED` requires evidence + passing checks + verified dependencies), detects measurable quality drift, preserves context across handoffs (previous claims are not proof) and reviews multi-agent outputs for missing evidence, declared-scope violations, conflicts and duplicate work; agent-reported `VERIFIED` claims remain `IMPLEMENTED` until independently verified. Every plan carries `blueprint.quality_contract` and a `qep` advice block.
- **GPCI · Game Product Completeness Intelligence (NF-23)**: `neuroforge gpci run|discover|features|requirements|dependencies|assess|verify` understands what a complete game product needs for its own genre/platform/audience/dialogue/multiplayer/distribution profile — standard settings, subtitles & languages, audio categories, controls, accessibility, saves, onboarding and online expectations. It never forces a universal checklist (irrelevant features are `NOT_APPLICABLE`), checks subsystem dependencies before settings, treats menu-only options as `PARTIALLY_IMPLEMENTED` (never implemented/verified), records functional verification evidence in `.neuroforge/gpci/`, and writes a traceable `GAME_PRODUCT_REQUIREMENTS.md`.
- **GVEI · Game Visual & Experience Intelligence (NF-22)**: `neuroforge gvei run|intent|reference|bible|engines|gap|plan|validate` understands what game developers mean by "better graphics", "more realistic", "more natural", "cinematic", "stylized" or "closer to this reference". It classifies visual intent into distinct dimensions with explicit non-goals (better graphics ≠ engine upgrade; stylized ≠ forced photorealism), structures references by role without fabricating image analysis, maintains a per-project **Game Visual Bible** (`.neuroforge/gvei/GAME_VISUAL_BIBLE.md`), detects Godot/Unreal/Unity, produces cheap-first engine-aware lighting/material/composition/environment/animation plans with high-impact approvals, performs gap analysis from supplied observations, and gates validation on real before/after output evidence (never claims visual verification from code or shader compilation).
- **Anti-Slop UI & Copy Review (NF-24)**: `neuroforge antislop audit|rules|status` integrates the MIT-licensed [anti-slop](https://github.com/miqdadbadjuber/anti-slop) rulebook by Miqdad Badjuber as a deterministic filter for generic AI-looking UI, copy and accessibility mistakes: declared text/background contrast below 4.5:1, tiny text, placeholder or lorem-ipsum copy, marketing buzzwords, missing focus-visible/reduced-motion handling, zoom-blocking viewports and gradient text. `--browser-report` ingests real rendered findings as HIGH evidence. It writes `.neuroforge/antislop/audit.json` and `ANTISLOP_REPORT.md`, FAILs the gate on any HIGH finding, and never claims visual quality from a static PASS. The upstream rulebook and skills are vendored unchanged in `23_anti_slop/vendor/anti-slop/` with MIT credit in THIRD_PARTY_NOTICES.md.
- **Seven advanced capabilities (integrated, not parallel systems)**: `neuroforge observe` (append-only evidence ledger auto-fed by `verify`, verified vs self-reported evaluation, failure patterns, evidence timeline replay), `neuroforge trust` (actor/tool permission model, LOW–CRITICAL risk classification, path/command policies, untrusted-content injection scan, scoped approvals, audit log), `neuroforge twin` (incremental Project Digital Twin with EXTRACTED/INFERRED confidence, staleness, cross-layer impact), `neuroforge knowledge` (provenance-aware claims with version/staleness/deprecation/contradiction checks and evidence-only synthesis), `neuroforge repro` (secret-free environment manifest, lockfile/runtime/config drift, diagnosis, reproduction report), `neuroforge arch` (circular dependencies, coupling, god objects, complexity, duplicate logic, dead-code candidates, missing tests, dependency risks; transparent prioritization and debt lifecycle), and `neuroforge econ` (range-based effort/infrastructure estimates with assumptions/uncertainty and trade-off comparison that never auto-selects the cheapest). Details: [12_capabilities/advanced-engineering-intelligence.md](12_capabilities/advanced-engineering-intelligence.md).
- **Causal graph & Git safety**: `neuroforge graph` (Graphify-inspired local deterministic graph: EXTRACTED/INFERRED edges, hot/god nodes, subsystems, reverse blast cone from a diff, auto-update, report + JSON + standalone interactive `index.html`). `neuroforge git` provides local-only status, identity inspection (never changes config), log, checkpoint commits with the existing owner identity and a one-time Trust approval token, and restore gated by explicit confirmation plus a project-scoped, single-use Trust approval token; restores preserve a safety stash.
- **ICM attribution**: the workspace method follows the open ICM (Interpretable Context Methodology) skill `icm-architect` (MIT, Jake Van Clief) and includes adapted link/index scripts. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- **Full legacy surface**: all 52 v0.4.1 CLI command names and the original 14 MCP tools keep their documented v2 homes; native MCP tools (`dsi`, `pesm`, `aeaf`, `pxi`, `ere`, `peig`, `csae`, `cei`, `gvei`, `gpci`, `qep`, `graph`, `git`, `observe`, `trust`, `twin`, `knowledge`, `repro`, `arch`, `econ`) extend them. See [12_capabilities/legacy-command-map.md](12_capabilities/legacy-command-map.md), [12_capabilities/native-commands.md](12_capabilities/native-commands.md) and `12_capabilities/capability_matrix.xlsx`.

## Quick start (source)

```powershell
cd neuroforge-v2
python -m pip install -e ".[dev]"
python -m neuroforge version
python -m neuroforge map --json
python -m neuroforge route "باگ ورود کاربران را رفع کن" --json
python -m neuroforge init --project D:\path\to\project
python -m neuroforge analyze --project D:\path\to\project --json
python -m neuroforge plan --project D:\path\to\project --json -- "یک قابلیت جدید اضافه کن"
python -m neuroforge verify --project D:\path\to\project --label demo --test-cmd "python -m pytest -q" --json
python -m neuroforge pesm scope --project D:\path\to\project --request "Add safe total" --files app/service.py --json
python -m neuroforge pesm baseline --project D:\path\to\project --scope app/service.py --json
python -m neuroforge dsi --source D:\path\to\source --mode full --out D:\work\dsi-out --json
python -m neuroforge aeaf init --project D:\path\to\project --objective "Fix the flaky import pipeline" --json
python -m neuroforge pxi run --project D:\path\to\project --request "Add a chat page where users send messages" --json
python -m neuroforge ere inventory --project D:\path\to\project --json
python -m neuroforge ere plan --project D:\path\to\project --request "Change API response and database schema safely" --old-contract old.json --new-contract new.json --json
python -m neuroforge peig audit --project D:\path\to\project --json
python -m neuroforge csae run --project D:\path\to\project --request "Build a restaurant ordering website with admin panel for the owner" --json
python -m neuroforge cei run --project D:\path\to\project --request "Nowruz seasonal theme and event campaign for the restaurant with owner-managed themes" --json
python -m neuroforge gvei run --project D:\path\to\game --request "محیط قلعه قدیمی طبیعی‌تر و نورپردازی سینمایی‌تر بشه" --json
python -m neuroforge gpci run --project D:\path\to\game --request "بازی موبایل پازل بدون دیالوگ بساز؛ امکانات استاندارد و دسترسی‌پذیری رو بررسی کن" --json
python -m neuroforge graph --project D:\path\to\project --json   # writes .neuroforge/graph/index.html
python -m neuroforge verify --project D:\path\to\project --peig --test-cmd "python -m pytest -q" --json
```

If the package is not installed, run from the repo root with `python -m neuroforge` after `pip install -e .` or set `PYTHONPATH=src`. The runtime locates the workspace automatically from this repo (or from `NEUROFORGE_HOME`).

## Workspace tools

```powershell
python -I _tools/links.py
python -I _tools/index.py 00_identity 05_implementation 12_capabilities 13_deep_source_intelligence 14_precision_engineering 15_adaptive_exploration 16_product_experience_intelligence 17_evolution_release_engineering 18_product_experience_identity_governance 19_client_self_service_admin_experience 20_creative_experience_intelligence 21_game_visual_experience_intelligence 22_game_product_completeness_intelligence 12_capabilities/quality-equivalence-principle.md
python -I _tools/validate_map.py
python -I _tools/walk_test.py
python -I _tools/make_workbooks.py
```

- `links.py`: checks relative links and declared inputs (adapted from ICM).
- `index.py`: writes `_index.md` from note frontmatter (adapted from ICM).
- `validate_map.py`: checks every `MAP.md` route resolves, every numbered folder has `CONTEXT.md`, every legacy command and MCP tool is covered, and project metadata templates exist.
- `walk_test.py`: cold walk test using only files: can a stranger orient in two hops and reach checks?
- `make_workbooks.py`: rebuilds the `.xlsx` workbooks from Markdown sources.

## Runtime commands (Studio-critical)

| Command | Purpose |
|---|---|
| `route "request"` / `context "request"` | choose maps including DSI/PESM/AEAF signals and print the small steering pack |
| `analyze --project P` | fresh deterministic architecture index |
| `plan --project P -- "request"` | mode, route, blueprint, requirements, PESM change map, DSI advisory, AEAF state guidance, gate `INCOMPLETE` |
| `impact --project P files...` | blast radius and affected tests/routes |
| `security --project P` | static secret/risky-pattern scan |
| `verify --project P --test-cmd ... [--pesm-baseline B]` | real checks + Quality Gate (`PASS` only on exit 0) + optional scope audit |
| `deps --project P` | dependency inventory from manifests |
| `dsi --source SRC [--target TGT] [--mode M] [--select IDS]` | Deep Source Intelligence static analysis and artifacts |
| `pesm scope` / `baseline` / `audit --project P` | Precision Engineering scope, baseline and diff/scope audit |
| `aeaf <action> --project P ...` | Adaptive Exploration state, anti-fixation, reset/revisit/impossibility |
| `pxi brief` / `discover` / `audit` / `validate` / `run --project P --request ...` | Product context, opportunity registry, Product Quality Audit, validation and scoped execution plan |
| `ere inventory` / `contracts` / `schema` / `risk` / `plan` / `run` / `deprecation` | Evolution & Release Engineering: version inventory, contract diff/adapters, migration analysis, risk/release/rollback/deprecation plans |
| `assist` | AI-first assistance contract and capability list |
| `mcp --project P` | 19-tool JSON-RPC stdio server (14 legacy-compatible + 5 native) |
| `status`, `init`, `memory`, `product`, `maturity`, `benchmark-ai-first` | supporting deterministic tools |

Legacy command names are accepted. Implemented ones run; playbook-only ones return a clear route card rather than pretending to automate model judgment. See [12_capabilities/legacy-command-map.md](12_capabilities/legacy-command-map.md).

## Native domains

| Domain | Route | Runtime | Key artifacts/state |
|---|---|---|---|
| Deep Source Intelligence | `NF-14` / `13_deep_source_intelligence/CONTEXT.md` | `neuroforge dsi`, MCP `dsi` | `.neuroforge/dsi/<source-id>/` inventory, architecture, graphs, feature catalog/evaluation, mapping/integration/verification/license reports |
| Precision Engineering & Safe Modification | `NF-15` / `14_precision_engineering/CONTEXT.md` | `neuroforge pesm`, MCP `pesm`, `verify --pesm-baseline` | change-scope map, `.neuroforge/pesm/baseline-*.json`, audit JSON, `scope_audit` check |
| Adaptive Exploration & Anti-Fixation | `NF-16` / `15_adaptive_exploration/CONTEXT.md` | `neuroforge aeaf`, MCP `aeaf`, planner `aeaf` block | `.neuroforge/aeaf/<task-id>.json`, reset brief, impossibility assessment |
| Product Experience Intelligence | `NF-17` / `16_product_experience_intelligence/CONTEXT.md` | `neuroforge pxi`, MCP `pxi`, planner `pxi` block | `.neuroforge/pxi/` product context, full opportunity registry, Product Quality Audit, validation and execution plans |
| Evolution & Release Engineering | `NF-18` / `17_evolution_release_engineering/CONTEXT.md` | `neuroforge ere`, MCP `ere`, planner `ere` block, `impact.evolution_impact` | `.neuroforge/ere/` version inventory, compatibility matrix, breaking-change/migration/release/rollback/deprecation/feature-lifecycle/risk/verification artifacts, `deprecations.json` |

## Studio Beta

The companion [NeuroForge Studio Beta](https://github.com/parham6464/neuroforge-studio-beta) repository uses this engine through the existing `NeuroForgeBridge` contract (`plan`, `analyze`, `security`, `verify`, `impact`, `deps`, `assist`, `mcp`). Existing fields remain compatible; `plan` now also returns additive `dsi`, `pesm`, `aeaf`, `pxi` and `ere` objects, `impact` returns additive `evolution_impact`, and the MCP server exposes the legacy-compatible tools plus the native capabilities. It has its own product identity, data directory and install location so stable NeuroForge Studio stays installed beside it. See [12_capabilities/studio-integration.md](12_capabilities/studio-integration.md).

## Tests

```powershell
python -m pytest tests -q
```

Tests cover route selection, link integrity, the workspace walk, project initialization, scanning, impact, security, Quality Gate pass/fail/incomplete behavior, MCP protocol shape, DSI source/graph/feature/mapping/transfer/incremental behavior, PESM scope/baseline/audit/verify integration, AEAF anti-fixation scenarios across domains, PXI product understanding/opportunity discovery/audit/validation/authorization scenarios, and ERE version/contract/migration/risk/release/rollback/deprecation/planner scenarios.

MIT licensed. See [LICENSE](LICENSE).
