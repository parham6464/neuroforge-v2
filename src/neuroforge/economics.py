"""Capability G · Engineering Economics.

Engineering trade-off analysis, not financial prediction: every estimate exposes its
method, assumptions, available evidence, confidence, uncertainty and missing inputs, and
is reported as a range. Infrastructure/API unit prices are illustrative reference defaults
unless the caller supplies their own; they are never presented as quotes. No automatic
selection of the cheapest option and no external billing/network lookups.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .analyzer import scan_project
from .nfutil import CODE_EXTS, now, read, safe_neuroforge_path, safe_project_state_path, write_json

DEFAULT_PRICES: dict[str, dict[str, Any]] = {
    "api_call_per_1k_usd": {"value": 0.50, "low": 0.10, "high": 2.00, "unit": "per 1k API calls", "source": "illustrative_reference_default"},
    "storage_gb_month_usd": {"value": 0.023, "low": 0.015, "high": 0.12, "unit": "per GB-month object storage", "source": "illustrative_reference_default"},
    "compute_vcpu_hour_usd": {"value": 0.045, "low": 0.02, "high": 0.12, "unit": "per vCPU-hour", "source": "illustrative_reference_default"},
    "managed_db_small_month_usd": {"value": 20.0, "low": 10.0, "high": 60.0, "unit": "per small managed DB / month", "source": "illustrative_reference_default"},
    "egress_gb_usd": {"value": 0.09, "low": 0.03, "high": 0.15, "unit": "per GB egress", "source": "illustrative_reference_default"},
    "hourly_dev_rate_usd": {"value": 60.0, "low": 25.0, "high": 120.0, "unit": "per engineer-hour (fully loaded)", "source": "illustrative_reference_default"},
    "hours_per_day": 8,
}
INFRA_FILES = {"Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml", "fly.toml", "vercel.json", "netlify.toml", "render.yaml", "app.yaml", "serverless.yml", "main.tf", "Chart.yaml", "kustomization.yaml", "Procfile"}
TRADEOFF_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "architecture_style": [
        {"name": "monolith", "description": "One deployable application and one primary database.", "complexity": 2, "ops_overhead": 1, "scalability": 2, "time_to_market": 5, "notes": "Simplest to build, debug and transact; scale by vertical/simple replicas first."},
        {"name": "modular_monolith", "description": "One deployable with enforced module boundaries and separate schemas.", "complexity": 3, "ops_overhead": 2, "scalability": 3, "time_to_market": 4, "notes": "Keeps transactions and deployment simple while allowing future extraction of modules."},
        {"name": "microservices", "description": "Independently deployable services with network contracts.", "complexity": 5, "ops_overhead": 5, "scalability": 5, "time_to_market": 2, "notes": "Only justified by independent scaling/team autonomy/critical isolation; adds distributed-data and observability cost."},
    ],
    "database_hosting": [
        {"name": "managed_database", "description": "Provider runs backups, patching, failover and monitoring.", "complexity": 1, "ops_overhead": 1, "time_to_market": 5, "notes": "Monthly cost is predictable and higher per unit; offloads operational risk."},
        {"name": "self_hosted_database", "description": "Team operates the database server and backups.", "complexity": 4, "ops_overhead": 5, "time_to_market": 3, "notes": "Lower list price but requires real backup/restore, patching and incident ownership."},
    ],
    "build_vs_buy": [
        {"name": "build", "description": "Implement the capability in-house.", "complexity": 4, "ops_overhead": 3, "time_to_market": 2, "notes": "Justified for core differentiation; carries long-term maintenance and hiring cost."},
        {"name": "buy_or_adopt", "description": "Adopt a managed product or maintained open-source component.", "complexity": 2, "ops_overhead": 2, "time_to_market": 5, "notes": "Faster if licensing/vendor lock-in/data residency/exit plan are acceptable."},
    ],
    "processing_style": [
        {"name": "synchronous", "description": "Handle work in the request cycle.", "complexity": 2, "ops_overhead": 1, "time_to_market": 5, "notes": "Simple and easy to reason about; user latency grows with work duration and failures propagate directly."},
        {"name": "asynchronous_queue", "description": "Enqueue jobs processed by workers.", "complexity": 4, "ops_overhead": 3, "time_to_market": 3, "notes": "Needed for long/retriable work; requires idempotency, retries, dead-letter handling and observability."},
    ],
    "rendering": [
        {"name": "server_side_rendering", "description": "Render HTML on the server per request.", "complexity": 2, "ops_overhead": 2, "time_to_market": 4, "notes": "Good for SEO and first contentful paint; server compute scales with traffic."},
        {"name": "client_side_rendering", "description": "Ship a JS app that calls APIs.", "complexity": 3, "ops_overhead": 1, "time_to_market": 4, "notes": "Cheap static hosting; weaker SEO/first-paint without extra work, richer app interactions."},
    ],
    "caching": [
        {"name": "no_cache", "description": "Always read from the source of truth.", "complexity": 1, "ops_overhead": 1, "notes": "Simplest correctness story; cost/latency grow linearly with traffic."},
        {"name": "application_cache", "description": "In-process or HTTP caching with explicit invalidation.", "complexity": 3, "ops_overhead": 2, "notes": "Cheap latency win; bounded by correctness of invalidation and memory sizing."},
        {"name": "distributed_cache", "description": "Redis/Memcached shared cache tier.", "complexity": 4, "ops_overhead": 3, "notes": "Shared across instances; adds a stateful dependency and cache-coherence failure modes."},
    ],
}


def _prices(overrides: dict[str, Any] | None) -> dict[str, Any]:
    prices = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_PRICES.items()}
    for key, value in (overrides or {}).items():
        if key in prices and isinstance(prices[key], dict):
            numeric = _num(value)
            if numeric is not None and not isinstance(value, dict):
                prices[key]["value"] = numeric
                prices[key]["low"] = min(numeric, float(prices[key]["low"]))
                prices[key]["high"] = max(numeric, float(prices[key]["high"]))
                prices[key]["source"] = "caller_supplied"
            elif isinstance(value, dict):
                updated = False
                for sub in ("value", "low", "high"):
                    if sub in value:
                        parsed = _num(value[sub])
                        if parsed is not None:
                            prices[key][sub] = parsed
                            updated = True
                if updated:
                    prices[key]["source"] = "caller_supplied"
    return prices


def _evidence(project: Path) -> dict[str, Any]:
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    loc = 0
    external_apis: set[str] = set()
    for f in files:
        p = project / f
        if p.suffix.lower() in CODE_EXTS:
            try:
                text = read(p, 120_000)
                loc += len(text.splitlines())
                external_apis |= set(re.findall(r"""(?:fetch|axios\.\w+|requests\.\w+|httpx\.\w+)\s*\(\s*[`'"](https?://[^`'"\s]+)""", text))
            except Exception:
                pass
    infra = sorted({Path(f).name for f in files if Path(f).name in INFRA_FILES or f.startswith((".github/workflows/", "k8s/", "helm/", "terraform/", "infra/"))})
    compose_services: list[str] = []
    for name in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        if (project / name).is_file():
            compose_services += re.findall(r"(?m)^  ([A-Za-z0-9_.-]+):\s*$", read(project / name, 80_000))
    try:
        pkg = json.loads(read(project / "package.json", 80_000)) if (project / "package.json").is_file() else {}
    except Exception:
        pkg = {}
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    has_db = bool(re.search(r"(?i)(postgres|mysql|sqlite|mongodb|prisma|django\.db|sqlalchemy|mongoose|sequelize)", " ".join(files) + " " + read(project / "requirements.txt", 50_000) if (project / "requirements.txt").is_file() else " ".join(files)))
    has_background = bool({"celery", "rq", "bull", "bullmq", "sidekiq", "dramatiq"} & set(deps)) or any("celery" in f.lower() or "worker" in f.lower() for f in files)
    has_spa = bool({"react", "vue", "svelte", "next", "vite"} & set(deps)) or any(f.endswith((".tsx", ".jsx", ".vue", ".svelte")) for f in files)
    return {
        "files": len(files), "loc": loc, "routes": len(scanned["public"].get("routes") or []), "models": len(scanned["public"].get("models") or []),
        "integrations": len(external_apis), "infra_files": infra[:20], "compose_services": compose_services[:20],
        "has_database": has_db, "has_background_jobs": has_background, "has_spa_frontend": has_spa,
        "has_docker": any(Path(f).name.lower().startswith("dockerfile") for f in files) or bool(compose_services),
        "has_cloud_config": any(tag in " ".join(f.lower() for f in infra) for tag in ("vercel", "netlify", "fly", "render", "serverless", "main.tf", "k8s", "helm", "app.yaml")),
        "evidence_files": sorted({Path(f).name for f in files if Path(f).name in INFRA_FILES or Path(f).name in {"package.json", "pyproject.toml", "requirements.txt", "pubspec.yaml"}})[:20],
    }


def _num(value: Any) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _round(value: float) -> float:
    return round(float(value), 2)


def estimate(project_path: str | Path, *, request: str = "", inputs: dict[str, Any] | None = None, prices: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    ev = _evidence(project)
    inp = {k: _num(v) for k, v in (inputs or {}).items()}
    p = _prices(prices)
    dimensions: list[dict[str, Any]] = []
    missing: list[str] = []
    assumptions: list[str] = [
        "Costs are engineering decision support, not quotes or predictions; all amounts are ranges in USD.",
        "Reference unit prices are illustrative defaults unless overridden with `--prices`; verify them with the actual provider or finance owner.",
        "Effort uses a transparent heuristic over available scope evidence; it is not a measured velocity or a commitment.",
    ]
    # API cost
    calls = inp.get("api_calls_per_month")
    if calls is not None:
        lo = calls / 1000 * p["api_call_per_1k_usd"]["low"]
        hi = calls / 1000 * p["api_call_per_1k_usd"]["high"]
        dimensions.append({"kind": "api_usage", "status": "estimated", "monthly_usd": {"low": _round(lo), "high": _round(hi)}, "method": "calls/1000 * unit price range", "inputs": {"api_calls_per_month": calls}, "unit_price": p["api_call_per_1k_usd"], "assumptions": ["linear pricing with no free tier/volume discount modeled"], "evidence": ["caller-supplied monthly call volume"], "confidence": "low"})
    else:
        missing.append("api_calls_per_month")
        dimensions.append({"kind": "api_usage", "status": "unknown", "monthly_usd": None, "reason": "missing api_calls_per_month", "confidence": "unknown"})
    # Storage cost
    storage = inp.get("storage_gb")
    if storage is not None:
        dimensions.append({"kind": "storage", "status": "estimated", "monthly_usd": {"low": _round(storage * p["storage_gb_month_usd"]["low"]), "high": _round(storage * p["storage_gb_month_usd"]["high"])}, "method": "GB-month * unit price range", "inputs": {"storage_gb": storage}, "unit_price": p["storage_gb_month_usd"], "assumptions": ["uniform object storage; excludes backups/replicas unless counted in GB"], "evidence": ["caller-supplied storage size"], "confidence": "low"})
    else:
        missing.append("storage_gb")
        dimensions.append({"kind": "storage", "status": "unknown", "monthly_usd": None, "reason": "missing storage_gb", "confidence": "unknown"})
    # Compute cost
    compute_hours = inp.get("compute_hours_per_month") or (inp.get("compute_vcpu_hours_per_month"))
    if compute_hours is not None:
        dimensions.append({"kind": "compute", "status": "estimated", "monthly_usd": {"low": _round(compute_hours * p["compute_vcpu_hour_usd"]["low"]), "high": _round(compute_hours * p["compute_vcpu_hour_usd"]["high"])}, "method": "vCPU-hours * unit price range", "inputs": {"compute_hours_per_month": compute_hours}, "unit_price": p["compute_vcpu_hour_usd"], "assumptions": ["always-on/steady usage; autoscaling and idle savings not modeled"], "evidence": ["caller-supplied compute hours"], "confidence": "low"})
    else:
        missing.append("compute_hours_per_month")
        dimensions.append({"kind": "compute", "status": "unknown", "monthly_usd": None, "reason": "missing compute_hours_per_month", "confidence": "unknown"})
    # Egress
    egress = inp.get("egress_gb")
    if egress is not None:
        dimensions.append({"kind": "egress", "status": "estimated", "monthly_usd": {"low": _round(egress * p["egress_gb_usd"]["low"]), "high": _round(egress * p["egress_gb_usd"]["high"])}, "method": "GB egress * unit price range", "inputs": {"egress_gb": egress}, "unit_price": p["egress_gb_usd"], "assumptions": ["internet egress only; CDN pricing not modeled"], "evidence": ["caller-supplied egress volume"], "confidence": "low"})
    else:
        missing.append("egress_gb")
        dimensions.append({"kind": "egress", "status": "unknown", "monthly_usd": None, "reason": "missing egress_gb", "confidence": "unknown"})
    # Database (only when evidence of a hosted/compose DB or explicit input)
    db_services = [s for s in ev["compose_services"] if re.search(r"(?i)(db|postgres|mysql|mariadb|mongo|sqlite|redis)", s)]
    db_count = inp.get("managed_db_instances")
    if db_count is not None or db_services or (ev["has_database"] and (ev["has_cloud_config"] or ev["compose_services"])):
        count = db_count if db_count is not None else max(1.0, float(len([s for s in db_services if "redis" not in s.lower()]) or (1 if ev["has_database"] else 0)))
        dimensions.append({"kind": "managed_database", "status": "estimated", "monthly_usd": {"low": _round(count * p["managed_db_small_month_usd"]["low"]), "high": _round(count * p["managed_db_small_month_usd"]["high"])}, "method": "instances * small managed DB monthly range", "inputs": {"instances": count}, "unit_price": p["managed_db_small_month_usd"], "assumptions": ["small instance tier; HA/replicas/backups may cost more"], "evidence": ["compose db services: " + ", ".join(db_services)] if db_services else ["database usage detected in repository files"], "confidence": "low" if db_count is not None else "low-medium"})
    else:
        missing.append("managed_db_instances (no hosted DB evidence in repository)")
        dimensions.append({"kind": "managed_database", "status": "unknown", "monthly_usd": None, "reason": "no managed database evidence or instance count supplied", "confidence": "unknown"})
    known = [d for d in dimensions if d.get("monthly_usd")]
    infra_low = _round(sum(d["monthly_usd"]["low"] for d in known)) if known else None
    infra_high = _round(sum(d["monthly_usd"]["high"] for d in known)) if known else None
    infra_status = "estimated" if known and len(known) == len(dimensions) else ("partial" if known else "unknown")
    # Effort estimate
    hourly = inp.get("hourly_rate") or p["hourly_dev_rate_usd"]["value"]
    effort: dict[str, Any]
    loc_changed = inp.get("loc_changed")
    files_changed = inp.get("files_changed") or inp.get("changed_files")
    migration_count = inp.get("migration_count") or 0
    services = inp.get("services_count")
    if loc_changed is not None or files_changed is not None:
        base_loc = loc_changed if loc_changed is not None else files_changed * 60
        base = (0.5 + math.sqrt(max(0.0, base_loc) / 800.0)) * 1.0
        if inp.get("team_size"):
            base *= max(0.6, 1 + 0.15 * (inp["team_size"] - 1))
        low_days = base * 0.7 + migration_count * 1.0
        high_days = base * 1.8 + migration_count * 3.0 + (services or 0) * 0.5
        effort = {"status": "estimated", "effort_days": {"low": _round(max(0.25, low_days)), "high": _round(max(0.5, high_days))}, "effort_cost_usd": {"low": _round(low_days * p["hours_per_day"] * hourly * 0.75), "high": _round(high_days * p["hours_per_day"] * hourly * 1.4)}, "method": "heuristic: (0.5 + sqrt(loc_changed/800)) days, team factor, + 1–3 days per migration; cost = days * 8h * hourly rate range", "inputs": {"loc_changed": loc_changed, "files_changed": files_changed, "migration_count": migration_count, "team_size": inp.get("team_size"), "hourly_rate_used": hourly}, "assumptions": ["Existing codebase with known stack; greenfield and unfamiliar domains need more.", "Excludes product discovery, design, procurement and post-release operations."], "evidence": ["caller-supplied scope: " + ("loc_changed" if loc_changed is not None else "files_changed")], "confidence": "low" if loc_changed is None else "medium-low"}
    else:
        missing.append("loc_changed or files_changed (scope size for effort)")
        effort = {"status": "unknown", "effort_days": None, "effort_cost_usd": None, "reason": "Missing scope size: supply loc_changed or files_changed (and optional migration_count/services_count).", "confidence": "unknown"}
    estimated_count = sum(1 for d in dimensions if d.get("status") == "estimated")
    uncertainty_level = "high" if (missing or estimated_count < 2) else "medium"
    return {
        "ok": True, "domain": "Economics", "project": str(project), "request": request, "generated_at": now(),
        "currency": "USD", "evidence": ev, "assumptions": assumptions,
        "estimates": {
            "monthly_infrastructure": {"low": infra_low, "high": infra_high, "currency": "USD", "status": infra_status, "known_dimensions": len(known), "total_dimensions": len(dimensions)},
            "effort": effort,
            "dimensions": dimensions,
        },
        "unit_price_sources": {k: v.get("source") for k, v in p.items() if isinstance(v, dict)},
        "missing_information": missing,
        "uncertainty": {"level": uncertainty_level, "reasons": ["missing inputs: " + ", ".join(missing)] if missing else ["heuristic effort method and reference unit prices"]},
        "confidence": "low" if uncertainty_level == "high" else "medium-low",
        "method": "engineering_estimate_ranges_v1",
        "integrity": "Every number is a range with a named method, evidence, assumptions and confidence. Do not present these figures as measured costs or quotes.",
        "note": "No cloud billing APIs, network calls or financial predictions are used.",
    }


def _complexity_from_name(name: str, description: str = "") -> int:
    text = (name + " " + description).lower()
    if any(k in text for k in ("microservice", "distributed", "multi-region", "kubernetes", "self-host", "asynchronous", "queue")):
        return 5 if "microservice" in text else 4
    if any(k in text for k in ("modular", "cache", "queue", "custom", "build")):
        return 3
    if any(k in text for k in ("managed", "buy", "adopt", "sync", "monolith", "server-side", "server_side", "no_cache")):
        return 2
    return 3


def _normalize_alternative(alt: dict[str, Any]) -> dict[str, Any]:
    name = str(alt.get("name") or "alternative").strip()
    desc = str(alt.get("description") or "").strip()
    complexity = _num(alt.get("complexity"))
    complexity = int(complexity) if complexity is not None else _complexity_from_name(name, desc)
    ops = _num(alt.get("ops_overhead"))
    ops = int(ops) if ops is not None else min(5, max(1, complexity))
    scalability = _num(alt.get("scalability"))
    scalability = int(scalability) if scalability is not None else min(5, max(1, 6 - complexity))
    effort = alt.get("effort_days") if isinstance(alt.get("effort_days"), dict) else None
    effort_low = _num(effort.get("low")) if effort else None
    effort_high = _num(effort.get("high")) if effort else None
    effort_status = "caller_supplied" if effort_low is not None and effort_high is not None else "not_provided"
    monthly = alt.get("monthly_cost") if isinstance(alt.get("monthly_cost"), dict) else None
    monthly_low = _num(monthly.get("low")) if monthly else None
    monthly_high = _num(monthly.get("high")) if monthly else None
    monthly_status = "caller_supplied" if monthly_low is not None and monthly_high is not None else "unknown"
    time_to_market = _num(alt.get("time_to_market"))
    return {
        "name": name, "description": desc, "complexity": complexity, "ops_overhead": ops, "scalability": scalability,
        "time_to_market": int(time_to_market) if time_to_market is not None else min(5, max(1, 6 - complexity + 1)),
        "effort_days": {"low": effort_low, "high": effort_high} if effort_status == "caller_supplied" else None,
        "effort_status": effort_status,
        "monthly_cost": {"low": monthly_low, "high": monthly_high} if monthly_status == "caller_supplied" else None,
        "cost_status": monthly_status,
        "notes": str(alt.get("notes") or ""), "assumptions": list(alt.get("assumptions") or []), "evidence": list(alt.get("evidence") or []),
    }


def compare(project_path: str | Path, alternatives: list[dict[str, Any]], *, priorities: dict[str, float] | None = None, prices: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not alternatives:
        return {"ok": False, "error": "Provide at least two alternatives (JSON list) to compare."}
    p = _prices(prices)
    norm = [_normalize_alternative(a if isinstance(a, dict) else {"name": str(a)}) for a in alternatives]
    hourly = p["hourly_dev_rate_usd"]
    matrix: list[dict[str, Any]] = []
    for a in norm:
        first_year = None
        if a["cost_status"] == "caller_supplied" and a["monthly_cost"]:
            first_year = {"low": _round(a["monthly_cost"]["low"] * 12), "high": _round(a["monthly_cost"]["high"] * 12)}
        effort_cost = None
        if a["effort_status"] == "caller_supplied" and a["effort_days"]:
            effort_cost = {"low": _round(a["effort_days"]["low"] * p["hours_per_day"] * hourly["low"]), "high": _round(a["effort_days"]["high"] * p["hours_per_day"] * hourly["high"])}
        matrix.append({
            "name": a["name"], "description": a["description"], "complexity_1_5": a["complexity"], "ops_overhead_1_5": a["ops_overhead"],
            "scalability_1_5": a["scalability"], "time_to_market_1_5": a["time_to_market"], "effort_days": a["effort_days"], "effort_status": a["effort_status"],
            "effort_cost_usd": effort_cost, "monthly_cost_usd": a["monthly_cost"], "cost_status": a["cost_status"],
            "first_year_monthly_only_usd": first_year, "notes": a["notes"], "assumptions": a["assumptions"], "evidence": a["evidence"],
        })
    scoring: dict[str, Any] | None = None
    recommended: str | None = None
    if isinstance(priorities, dict) and priorities:
        valid_weights: dict[str, float] = {}
        for key, raw_weight in priorities.items():
            if key not in {"cost", "speed", "simplicity", "scalability", "ops"}:
                continue
            weight = _num(raw_weight)
            if weight is not None and weight > 0:
                valid_weights[key] = weight
        if valid_weights:
            total_w = sum(valid_weights.values())
            def cost_score(m: dict[str, Any]) -> float | None:
                if m["first_year_monthly_only_usd"] and m["effort_cost_usd"]:
                    total = (m["first_year_monthly_only_usd"]["low"] + m["first_year_monthly_only_usd"]["high"]) / 2 + (m["effort_cost_usd"]["low"] + m["effort_cost_usd"]["high"]) / 2
                    return total
                if m["first_year_monthly_only_usd"]:
                    return (m["first_year_monthly_only_usd"]["low"] + m["first_year_monthly_only_usd"]["high"]) / 2
                return None
            costs = {m["name"]: cost_score(m) for m in matrix}
            known_costs = [c for c in costs.values() if c is not None]
            max_cost = max(known_costs) if known_costs else None
            ranked = []
            for m in matrix:
                parts: dict[str, float] = {}
                if "cost" in valid_weights:
                    if costs[m["name"]] is not None and max_cost and max_cost > 0:
                        parts["cost"] = 100 * (1 - costs[m["name"]] / max_cost)
                    else:
                        parts["cost"] = 50.0  # unknown cost: neutral, never treated as cheapest
                if "speed" in valid_weights:
                    parts["speed"] = 100 * (m["time_to_market_1_5"] - 1) / 4
                if "simplicity" in valid_weights:
                    parts["simplicity"] = 100 * (5 - m["complexity_1_5"]) / 4
                if "scalability" in valid_weights:
                    parts["scalability"] = 100 * (m["scalability_1_5"] - 1) / 4
                if "ops" in valid_weights:
                    parts["ops"] = 100 * (5 - m["ops_overhead_1_5"]) / 4
                score = sum(parts.get(k, 50.0) * valid_weights.get(k, 0.0) for k in valid_weights) / total_w
                ranked.append({"name": m["name"], "score_0_100": round(score, 1), "components": {k: round(v, 1) for k, v in parts.items()}, "cost_known": costs[m["name"]] is not None})
            ranked.sort(key=lambda x: -x["score_0_100"])
            top = ranked[0] if ranked else None
            fully_costed = [r for r in ranked if r["cost_known"]]
            if "cost" in valid_weights and top is not None and not top["cost_known"] and fully_costed:
                recommended = fully_costed[0]["name"]
                cost_note = f"Top weighted score is {top['name']} but its cost is unknown; recommendation prefers the best fully-costed alternative. Obtain vendor pricing before deciding."
            else:
                recommended = top["name"] if top else None
                cost_note = "Some alternatives have unknown cost and received a neutral cost score; confirm missing figures before deciding." if any(not r["cost_known"] for r in ranked) else ""
            scoring = {"weights": valid_weights, "weighted_ranking": ranked, "top_by_weighted_score": top["name"] if top else None, "recommended_under_priorities": recommended, "cost_unknown_warning": cost_note, "note": "Ranking is relative to the caller-supplied weights; alternatives with unknown cost receive a neutral cost score and are never treated as cheapest. This is decision support, not an automatic choice."}
    return {
        "ok": True, "domain": "Economics", "project": str(project), "generated_at": now(), "currency": "USD",
        "tradeoff_matrix": matrix,
        "scoring": scoring,
        "recommended_strategy": recommended,
        "decision_required": None if recommended else "No priorities supplied: compare trade-offs manually or pass priorities {cost, speed, simplicity, scalability, ops}. The cheapest option is never auto-selected.",
        "price_assumptions": {"hourly_dev_rate": hourly, "hours_per_day": p["hours_per_day"], "note": "Reference defaults are illustrative; pass --prices to override."},
        "integrity": "Missing cost/effort data stays unknown (never zero). Scores use only caller priorities and disclosed heuristics.",
        "note": "Engineering trade-off analysis only; not a financial forecast.",
    }


def templates() -> dict[str, Any]:
    return {"ok": True, "domain": "Economics", "categories": sorted(TRADEOFF_TEMPLATES), "templates": TRADEOFF_TEMPLATES, "note": "Qualitative reference templates with generic complexity/ops heuristics; adapt attributes to the actual team and product before comparing."}


def report(project_path: str | Path, *, request: str = "", inputs: dict[str, Any] | None = None, prices: dict[str, Any] | None = None, alternatives: list[dict[str, Any]] | None = None, priorities: dict[str, float] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    est = estimate(project, request=request, inputs=inputs, prices=prices)
    comp = compare(project, alternatives, priorities=priorities, prices=prices) if alternatives else None
    out = safe_project_state_path(project, "econ")
    out.mkdir(parents=True, exist_ok=True)
    payload = {"ok": True, "domain": "Economics", "project": str(project), "generated_at": now(), "estimate": est, "comparison": comp, "templates_available": sorted(TRADEOFF_TEMPLATES)}
    write_json(out / "economics_report.json", payload)
    infra = est["estimates"]["monthly_infrastructure"]
    effort = est["estimates"]["effort"]
    effort_text = (
        f"{effort['effort_days']['low']:.1f}–{effort['effort_days']['high']:.1f} days ({effort['status']})"
        if effort.get("effort_days") else "unknown"
    )
    infra_text = (
        f"${infra['low']}–${infra['high']} ({infra['status']})" if infra.get("low") is not None else "unknown"
    )
    lines = [
        "# Engineering Economics Report", "",
        f"- Project: `{project}`",
        f"- Generated: {payload['generated_at']}",
        f"- Monthly infrastructure: {infra_text}",
        f"- Effort: {effort_text}",
        f"- Uncertainty: {est['uncertainty']['level']} — {'; '.join(est['uncertainty']['reasons'])}",
        "", "## Cost dimensions", "",
        "| Dimension | Status | Monthly USD low | Monthly USD high | Confidence |",
        "|---|---|---|---|---|",
    ]
    for d in est["estimates"]["dimensions"]:
        m = d.get("monthly_usd") or {}
        lines.append(f"| {d['kind']} | {d.get('status')} | {m.get('low', '—')} | {m.get('high', '—')} | {d.get('confidence')} |")
    lines += ["", "## Assumptions", ""] + [f"- {a}" for a in est["assumptions"]] + ["", "## Missing information", ""] + ([f"- {m}" for m in est["missing_information"]] or ["- None"]) + ["", "## Integrity", "", est["integrity"], ""]
    safe_neuroforge_path(out / "ECONOMICS_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    payload["artifacts"] = {"directory": str(out), "json": str(out / "economics_report.json"), "markdown": str(out / "ECONOMICS_REPORT.md")}
    return payload


__all__ = ["DEFAULT_PRICES", "TRADEOFF_TEMPLATES", "compare", "estimate", "report", "templates"]
