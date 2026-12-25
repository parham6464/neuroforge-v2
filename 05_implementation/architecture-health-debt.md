# Technical Debt & Architecture Health (Capability F)
Extends implementation/verification evidence with measurable architecture risks and a durable debt lifecycle.

## Detectors (deterministic, Python AST + static graph)
- `circular_dependency` — import SCCs → **confirmed_defect** (HIGH/MEDIUM).
- `parse_error` — syntax error blocks analysis → **confirmed_defect**.
- `excessive_coupling` — fan-in / fan-out thresholds (default 12).
- `god_object` — class > 15 methods or > 350 lines.
- `excessive_complexity` — function cyclomatic complexity > 12.
- `duplicate_business_logic` — identical normalized AST bodies (≥6 statements, same arity) across files.
- `dead_code` — public functions never referenced elsewhere → **improvement** (medium confidence, dynamic entry points excluded).
- `missing_tests` — Python modules with no matching test file/import.
- `dependency_risk` — deprecated packages and unpinned requirements/wildcard versions.
- `repeated_workaround` — workaround/hack/FIXME/XSS comments.
- Naming/formatting preferences are classified `subjective_preference` and NEVER emitted as defects.

## Prioritization (transparent rubric, not probability)
`priority_score = (impact*likelihood + 2*security_implications + min(5, churn_90d) + 0.8*business_criticality) / remediation_effort`; HIGH ≥ 9, MEDIUM ≥ 4.5, else LOW. Factors are returned with every item.

## Lifecycle & commands
- `neuroforge arch scan --project P --json` → `.neuroforge/arch/scan.json`, `ARCHITECTURE_HEALTH.md`, `.neuroforge/arch/debt.json` (`first_seen`, `last_seen`, `status`: open/acknowledged/resolved).
- `arch list [--status open] --json`, `arch ack --item-id ID --by OWNER --note TEXT`, `arch verify [--item-id ID] --json` (resolved only when a fresh scan no longer reports it), `arch remediate-plan --json`.
- Acknowledged debt stays visible and is re-detected on every scan; it is not silently removed.
- No automatic refactoring: proposals require evidence, scope analysis and regression tests. MCP tool `arch`.
