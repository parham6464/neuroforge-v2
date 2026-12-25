# Knowledge Integrity & Research Intelligence (Capability D)
Extends DSI/Knowledge/Research with a provenance-aware claim ledger at `.neuroforge/knowledge/claims.json` (no network calls, no invented citations).

## Source integrity
`neuroforge knowledge add-source --url U --source-type T [--title .. --publisher .. --software-version .. --published-at ..] --json`
Source types and reliability weights: official_docs 0.92, release_notes 0.90, security_advisory 0.96, standard_spec 0.95, research_paper 0.82, github_repo 0.72, engineering_article 0.58, vendor_blog 0.50, internal_verified 0.90, internal_unverified 0.45, unknown 0.30. Non-internal types require a URL. Reliability is not popularity; it is an explicit curated heuristic.

## Claims
`neuroforge knowledge add --claim "..." --topic react --key "data fetching" --source-url U --source-type official_docs --software-version 19.1 --ecosystem react [--published-at YYYY-MM-DD --retrieved-at .. --confidence .. --limitations .. --evidence .. --alternatives A --alternatives B] --json`
Each claim stores URL/type, publisher, published/retrieved date, applicable software version, scope (internal_project vs external_general), confidence (source weight or caller-supplied), limitations, alternatives, expiry based on max age.

## Lifecycle checks (`knowledge check [--as-of YYYY-MM-DD] --json`)
- `unverified` — no reliable source URL (confidence capped at 0.4).
- `deprecated` — text/source says deprecated/removed/no longer supported.
- `contradicted` — stored claims on the same topic+key make conflicting statements for the same version (token overlap < 0.35); both marked and confidence halved.
- `historical` — pinned software version does not match detected project version (different major, or different minor for major ≥ 1).
- `stale` — source older than its type's max age (180–1820 days).
- `current` — otherwise. `applicable: false` for non-current lifecycle.

## Synthesis & commands
`knowledge synthesize --topic T --json` returns current/reviewable claims, weak/conflicting IDs, explicit conflict pairs, alternatives comparison and strong limitations (“no model inference or online verification”). `knowledge list|report --json`. MCP tool `knowledge`; planner `advanced_capabilities.knowledge_integrity`.
