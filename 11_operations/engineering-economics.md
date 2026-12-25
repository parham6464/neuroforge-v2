# Engineering Economics (Capability G)
Engineering trade-off analysis, not financial prediction or automatic cheapest selection.

## Estimate (`neuroforge econ estimate --project P [--request ..] [--inputs JSON] [--prices JSON] --json`)
- Cost dimensions: API usage, storage, compute, egress, managed database, effort (days + cost range). Each dimension is `estimated`, `partial` or `unknown`, with method, inputs, unit price (value/low/high), assumptions, evidence and confidence.
- Reference unit prices are explicitly `illustrative_reference_default` unless overridden by `--prices`; never quotes.
- Missing inputs are never treated as zero; they are listed in `missing_information` and lower confidence/uncertainty honestly.
- Effort: requires `loc_changed` or `files_changed` (plus optional migration_count/team_size) — transparent heuristic `(0.5 + sqrt(loc/800))` days with low/high band and cost; otherwise `unknown`.
- Repository evidence (files, LOC, routes, models, integrations, infra files, compose services, DB/background/SPA/cloud hints) is reported to ground assumptions.

## Compare (`neuroforge econ compare --project P --alternatives JSON [--priorities JSON] --json`)
Alternatives carry description, complexity 1–5, ops overhead, scalability, time-to-market, effort_days {low,high}, monthly_cost {low,high}, notes, assumptions, evidence. Missing cost/effort stays `unknown`.
Without priorities: trade-off matrix only, `recommended_strategy: null`, decision required.
With owner-supplied priorities `{cost, speed, simplicity, scalability, ops}`: weighted 0–100 relative scores; unknown-cost alternatives receive neutral cost score (50) and are flagged `cost_known: false`; cheapest is never auto-chosen. Templates (`econ templates --json`) cover architecture style, database hosting, build-vs-buy, sync vs async, rendering and caching — qualitative presets, not project facts.
`econ report` writes `.neuroforge/econ/ECONOMICS_REPORT.md/.json`; MCP tool `econ`; planner `advanced_capabilities.engineering_economics`.
