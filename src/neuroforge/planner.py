from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import (
    IDENTITY,
    __version__,
    aeaf,
    antislop,
    cei,
    csae,
    dsi,
    ere,
    gitops,
    gpci,
    gvei,
    knowledge,
    observability,
    peig,
    pesm,
    pxi,
    qep,
    trust,
    twin,
)
from . import graph as causal_graph
from .analyzer import scan_project
from .domains import discover_requirements
from .paths import workspace_root
from .workspace import map_by_id, normalize_text, one_job, select_route, steering_context

MAX_STEPS = 16


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _mode_reason(text: str, mode: str) -> str:
    norm = normalize_text(text)
    if mode == "report":
        return "Request asks for inspection/report/status without changing the project."
    if mode == "debug":
        return "Request names a failure/bug/debugging outcome; reproduce and find root cause first."
    if any(word in norm for word in ("rewrite", "refactor", "feature", "implement", "improve", "بازنویسی", "قابلیت", "پیاده", "بهبود")):
        return "Request asks for engineering change/improvement; use the full checked workflow."
    return "Default full-engineering mode: plan, change, verify with real evidence."


def _candidate_files(text: str) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r"(?<![\w/])([\w./\\-]+\.(?:py|ts|tsx|js|jsx|json|yaml|yml|toml|md|dart|go|rs|java|kt|css|html|sql|sh|ps1))", text):
        value = match.group(1).replace("\\", "/")
        if value not in found:
            found.append(value)
    return found[:20]


def _acceptance(mode: str) -> list[str]:
    if mode == "report":
        return [
            "Every finding cites a source file/line or an executed read-only command.",
            "No project files are modified; assumptions and unknowns are labeled.",
            "Recommended next actions are concrete and prioritize verified risks.",
        ]
    if mode == "debug":
        return [
            "The bug is reproduced with a failing check before the fix and passes after it.",
            "The root cause is explained and locked with a regression test.",
            "Existing behavior outside the fix remains intact; Quality Gate returns PASS.",
        ]
    return [
        "The requested behavior is implemented in the smallest coherent change.",
        "PESM: Understanding the whole system is not permission to change it; unrelated observations stay documented, not modified.",
        "Relevant automated tests cover the new behavior and existing suite remains green.",
        "Fresh verification evidence (tests, and browser/database when relevant) exists; Quality Gate returns PASS.",
        "Final report states verified facts, skipped checks and remaining risks honestly.",
    ]


def _risks(mode: str, route: dict[str, Any], domains: list[dict[str, Any]]) -> list[str]:
    risks = [
        "Scope creep: read only the selected route cards and preserve behavior outside the requested change.",
        "Static scan limits: JS/TS/Dart symbols are lexical and dynamic imports or external consumers can be missed.",
        "False completion: the plan is advisory until a fresh Quality Gate passes with real evidence.",
    ]
    if mode == "debug":
        risks.insert(0, "Fixing a symptom: do not change code until the failure is reproduced and one cause is supported by evidence.")
    if mode == "report":
        risks.insert(0, "Read-only boundary: do not edit project files while inspecting.")
    if any(item.get("domain") in {"payments_fintech", "ecommerce", "booking_reservation"} for item in domains):
        risks.append("Money/booking integrity: duplicate submissions, callbacks and concurrent stock/slot updates need explicit tests.")
    if any(item["id"] in {"NF-05", "NF-06", "NF-15", "NF-18"} for item in route["maps"]):
        risks.append("Verification gap: browser/database/security checks may be missing if only unit tests are run.")
        risks.append("Production safety: assume real users, data, public contracts and existing UI conventions; additional modifications require explicit justification and scope audit.")
    if any(item["id"] == "NF-18" for item in route["maps"]):
        risks.append("Release safety: code rollback and database rollback are different; destructive migrations and external side effects require Expand/Contract, verified restore evidence and explicit production approval.")
    if any(item["id"] == "NF-14" for item in route["maps"]):
        risks.append("Untrusted source: never execute external repository code on the host; inspect license/provenance and security before capability transfer.")
    if any(item["id"] == "NF-17" for item in route["maps"]) or route["mode"] == "full_engineering":
        risks.append("PXI: Requested Features != Complete Product; discover implicit product/experience opportunities broadly, but implement only authorized evidence-backed scope and preserve deferred opportunities.")
    if any(item["id"] == "NF-19" for item in route["maps"]):
        risks.append("PEIG: Users must see the product, not its development environment or AI signatures; hiding an admin link is not authorization (verify backend auth), copy must match real backend state, and Git identity belongs to the owner — never auto-change identity, legal attribution or history.")
    if any(item["id"] == "NF-19" for item in route["maps"]) or route["mode"] == "full_engineering":
        risks.append("Advanced engineering capabilities: treat estimates as ranges with assumptions (economics), confirmed vs inferred graph/twin edges, static-only PEIG findings and read-only reproducibility manifests — never fabricate verification, cost precision or citations.")
    return risks


def _dsi_advisory(text: str) -> dict[str, Any]:
    norm = normalize_text(text)
    recommended = "full"
    if any(word in norm for word in ("transfer", "port feature", "انتقال", "پورت")):
        recommended = "transfer"
    elif any(word in norm for word in ("compare", "comparison", "مقایسه")):
        recommended = "compare"
    elif any(word in norm for word in ("feature discovery", "discover feature", "کشف قابلیت", "فیچر")):
        recommended = "discover"
    elif any(word in norm for word in ("understand repository", "architecture", "مهندسی معکوس", "سورس", "repository", "repo", "source code")):
        recommended = "understand"
    url = re.search(r"https?://[^\s\"']+", text)
    return {
        "available": True,
        "domain": "DSI",
        "modes": list(dsi.DSI_MODES),
        "recommended_mode": recommended,
        "suggested_source": url.group(0) if url else "",
        "when_to_use": "External/local repositories, source code understanding, architecture reconstruction, comprehensive feature discovery, capability comparison and engineering transfer.",
        "commands": ["neuroforge dsi --source <local-path-or-git-url> --mode <mode> --json"],
        "policy": "Static analysis only; remote clones require explicit approval; license/provenance/security gates precede transfer; runtime never edits source or target.",
        "route_card": "13_deep_source_intelligence/CONTEXT.md",
    }


def build_plan(project_path: str | Path, request: str, mode: str | None = None, *, command: str = "plan") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    text = str(request or "").strip() or "Inspect this project and recommend the smallest safe next step."
    route = select_route(text, mode)
    scanned = scan_project(project)
    analysis = scanned["public"]
    root = workspace_root()
    aeaf_advice = aeaf.planner_advice(project, text, mode=route["mode"])
    route_ids = {item["id"] for item in route["maps"]}
    if aeaf_advice.get("apply") and "NF-16" not in route_ids:
        extra_map = map_by_id("NF-16", root)
        if extra_map:
            insert_at = next((index + 1 for index, item in enumerate(route["maps"]) if item["id"] == "NF-02"), len(route["maps"]))
            route["maps"].insert(insert_at, extra_map)
            route["matched_routes"].append({"signals": "AEAF planner state/signal", "mode_hint": "any", "maps": ["NF-16"], "hits": ["stagnation_or_alternative_needed"]})
    domain_result = discover_requirements(project, text, root=root)
    pesm_scope = pesm.build_change_map(project, text, files=_candidate_files(text), scanned=scanned)
    dsi_info = _dsi_advisory(text)
    pxi_advice = pxi.planner_advice(project, text, scanned=scanned)
    if any(item["id"] == "NF-17" for item in route["maps"]) or route["mode"] == "full_engineering":
        if pxi_advice and pxi_advice.get("available") and not any(item["id"] == "NF-17" for item in route["maps"]):
            extra_pxi = map_by_id("NF-17", root)
            if extra_pxi:
                route["maps"].append(extra_pxi)
    ere_advice = ere.planner_advice(project, text, scanned=scanned)
    if ere_advice.get("apply") and not any(item["id"] == "NF-18" for item in route["maps"]):
        extra_ere = map_by_id("NF-18", root)
        if extra_ere:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] == "NF-06"), len(route["maps"]))
            route["maps"].insert(insert_at, extra_ere)
            route["matched_routes"].append({"signals": "ERE evolution/release signal", "mode_hint": "any", "maps": ["NF-18"], "hits": ere_advice.get("triggers") or []})
    # Keep the release-engineering route before the final verification gate even when the routing table matched it.
    if any(item["id"] == "NF-18" for item in route["maps"]):
        ere_map_obj = next(item for item in route["maps"] if item["id"] == "NF-18")
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-18"]
        gate_index = next((index for index, item in enumerate(route["maps"]) if item["id"] == "NF-06"), len(route["maps"]))
        route["maps"].insert(gate_index, ere_map_obj)
    peig_advice = peig.planner_advice(project, text, scanned=scanned)
    if peig_advice.get("apply") and not any(item["id"] == "NF-19" for item in route["maps"]):
        extra_peig = map_by_id("NF-19", root)
        if extra_peig:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] == "NF-06"), len(route["maps"]))
            route["maps"].insert(insert_at, extra_peig)
            route["matched_routes"].append({"signals": "PEIG product-experience/identity governance signal", "mode_hint": "any", "maps": ["NF-19"], "hits": peig_advice.get("triggers") or []})
    gvei_advice = gvei.planner_advice(project, text, scanned=scanned)
    if gvei_advice.get("apply") and not any(item["id"] == "NF-22" for item in route["maps"]):
        extra_gvei = map_by_id("NF-22", root)
        if extra_gvei:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] in {"NF-19", "NF-06"}), len(route["maps"]))
            route["maps"].insert(insert_at, extra_gvei)
            route["matched_routes"].append({"signals": "GVEI game visual intent signal", "mode_hint": "any", "maps": ["NF-22"], "hits": gvei_advice.get("triggers") or []})
    if not gvei_advice.get("apply"):
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-22"]
        for matched in route.get("matched_routes", []):
            if "NF-22" in matched.get("maps", []):
                matched["maps"] = [m for m in matched["maps"] if m != "NF-22"]
        route["matched_routes"] = [m for m in route.get("matched_routes", []) if m.get("maps")]
    gpci_advice = gpci.planner_advice(project, text, scanned=scanned)
    if gpci_advice.get("apply") and not any(item["id"] == "NF-23" for item in route["maps"]):
        extra_gpci = map_by_id("NF-23", root)
        if extra_gpci:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] in {"NF-19", "NF-06"}), len(route["maps"]))
            route["maps"].insert(insert_at, extra_gpci)
            route["matched_routes"].append({"signals": "GPCI game product completeness signal", "mode_hint": "any", "maps": ["NF-23"], "hits": gpci_advice.get("triggers") or []})
    if not gpci_advice.get("apply"):
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-23"]
        for matched in route.get("matched_routes", []):
            if "NF-23" in matched.get("maps", []):
                matched["maps"] = [m for m in matched["maps"] if m != "NF-23"]
        route["matched_routes"] = [m for m in route.get("matched_routes", []) if m.get("maps")]
    antislop_advice = antislop.planner_advice(project, text, scanned=scanned)
    if antislop_advice.get("apply") and not any(item["id"] == "NF-24" for item in route["maps"]):
        extra_antislop = map_by_id("NF-24", root)
        if extra_antislop:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] in {"NF-19", "NF-06"}), len(route["maps"]))
            route["maps"].insert(insert_at, extra_antislop)
            route["matched_routes"].append({"signals": "anti-slop UI/copy review signal", "mode_hint": "any", "maps": ["NF-24"], "hits": antislop_advice.get("triggers") or []})
    if not antislop_advice.get("apply"):
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-24"]
        for matched in route.get("matched_routes", []):
            if "NF-24" in matched.get("maps", []):
                matched["maps"] = [m for m in matched["maps"] if m != "NF-24"]
        route["matched_routes"] = [m for m in route.get("matched_routes", []) if m.get("maps")]
    cei_advice = cei.planner_advice(project, text, scanned=scanned)
    if cei_advice.get("apply") and not any(item["id"] == "NF-21" for item in route["maps"]):
        extra_cei = map_by_id("NF-21", root)
        if extra_cei:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] in {"NF-19", "NF-06"}), len(route["maps"]))
            route["maps"].insert(insert_at, extra_cei)
            route["matched_routes"].append({"signals": "CEI creative experience signal", "mode_hint": "any", "maps": ["NF-21"], "hits": cei_advice.get("triggers") or []})
    csae_advice = csae.planner_advice(project, text, scanned=scanned)
    if csae_advice.get("apply") and not any(item["id"] == "NF-20" for item in route["maps"]):
        extra_csae = map_by_id("NF-20", root)
        if extra_csae:
            insert_at = next((index for index, item in enumerate(route["maps"]) if item["id"] in {"NF-19", "NF-06"}), len(route["maps"]))
            route["maps"].insert(insert_at, extra_csae)
            route["matched_routes"].append({"signals": "CSAE client self-service / admin experience signal", "mode_hint": "any", "maps": ["NF-20"], "hits": csae_advice.get("triggers") or []})
    # CSAE is a design-time product architecture route: keep it before PEIG/ERE/verification.
    if any(item["id"] == "NF-20" for item in route["maps"]):
        csae_map_obj = next(item for item in route["maps"] if item["id"] == "NF-20")
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-20"]
        anchor_id = "NF-19" if any(item["id"] == "NF-19" for item in route["maps"]) else "NF-06"
        idx = next((index for index, item in enumerate(route["maps"]) if item["id"] == anchor_id), len(route["maps"]))
        route["maps"].insert(idx, csae_map_obj)
    # CEI creative experience design comes after CSAE (admin architecture) and before PEIG/verification.
    if any(item["id"] == "NF-21" for item in route["maps"]):
        cei_map_obj = next(item for item in route["maps"] if item["id"] == "NF-21")
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-21"]
        anchor_id = "NF-19" if any(item["id"] == "NF-19" for item in route["maps"]) else "NF-06"
        idx = next((index for index, item in enumerate(route["maps"]) if item["id"] == anchor_id), len(route["maps"]))
        if any(item["id"] == "NF-20" for item in route["maps"]):
            idx = max(idx, next(index for index, item in enumerate(route["maps"]) if item["id"] == "NF-20") + 1)
        route["maps"].insert(idx, cei_map_obj)
    # GVEI game visual engineering comes after CEI/CSAE and before PEIG/verification.
    if any(item["id"] == "NF-22" for item in route["maps"]):
        gvei_map_obj = next(item for item in route["maps"] if item["id"] == "NF-22")
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-22"]
        anchor_id = "NF-19" if any(item["id"] == "NF-19" for item in route["maps"]) else "NF-06"
        idx = next((index for index, item in enumerate(route["maps"]) if item["id"] == anchor_id), len(route["maps"]))
        for prev in ("NF-20", "NF-21"):
            if any(item["id"] == prev for item in route["maps"]):
                idx = max(idx, next(index for index, item in enumerate(route["maps"]) if item["id"] == prev) + 1)
        route["maps"].insert(idx, gvei_map_obj)
    # GPCI product completeness follows GVEI and precedes PEIG/ERE/verification.
    if any(item["id"] == "NF-23" for item in route["maps"]):
        gpci_map_obj = next(item for item in route["maps"] if item["id"] == "NF-23")
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-23"]
        idx = next((index for index, item in enumerate(route["maps"]) if item["id"] in {"NF-19", "NF-06"}), len(route["maps"]))
        route["maps"].insert(idx, gpci_map_obj)
    # PEIG is a cross-stage governance route: keep it before ERE and the final verification gate.
    if any(item["id"] == "NF-19" for item in route["maps"]):
        peig_map_obj = next(item for item in route["maps"] if item["id"] == "NF-19")
        route["maps"] = [item for item in route["maps"] if item["id"] != "NF-19"]
        gate_index = next((index for index, item in enumerate(route["maps"]) if item["id"] == "NF-06"), len(route["maps"]))
        route["maps"].insert(gate_index, peig_map_obj)
    base_route_ids = {item["id"] for item in select_route(text, route["mode"], root)["maps"]}
    steering = steering_context(text, route["mode"], root, extra_map_ids=[item["id"] for item in route["maps"] if item["id"] not in base_route_ids])
    steps: list[dict[str, Any]] = []
    for item in route["maps"]:
        if item["id"] in {"NF-00", "NF-01"}:
            continue
        job = one_job(Path(item["path"]))
        steps.append(
            {
                "order": len(steps) + 1,
                "title": f"{item['id']} · {item['area']}",
                "description": f"Open `{item['file']}`. {job}",
                "map": item["id"],
                "path": item["file"],
                "done_when": item["check"],
            }
        )
        if len(steps) >= MAX_STEPS:
            break
    if not any(step["map"] == "NF-06" for step in steps) and route["mode"] != "report":
        final_map = next((m for m in route["maps"] if m["id"] == "NF-06"), None)
        if final_map:
            steps = steps[: MAX_STEPS - 1] + [
                {
                    "order": MAX_STEPS,
                    "title": "NF-06 · Verification and Quality Gate",
                    "description": f"Open `{final_map['file']}`. {one_job(Path(final_map['path']))}",
                    "map": "NF-06",
                    "path": final_map["file"],
                    "done_when": final_map["check"],
                }
            ]
    for index, step in enumerate(steps, start=1):
        step["order"] = index
    acceptance = _acceptance(route["mode"])
    qep_advice = qep.planner_advice(project, text)
    qep_contract = qep.quality_contract(text)
    acceptance.append("QEP: the task's quality contract/fingerprint is computed only from its type/risk/complexity/acceptance (not workload size); large workloads are batched with per-task identity, dependency ordering and checkpoints; completion is evidence-based (IMPLEMENTED ≠ VERIFIED; partial/blocked stay visible); drift indicators are checked; context handoffs preserve objective/decisions/evidence and previous claims are re-verified.")
    risks = _risks(route["mode"], route, domain_result["domains"])
    risks.insert(0, "QEP (always): quality must be workload-invariant — the same task gets the same contract, acceptance criteria and verification depth whether there is 1 task or 1000; workload only changes scheduling/batching. Never silently skip investigation/tests/security/regression, combine unrelated tasks, or claim IMPLEMENTED/PARTIAL work as VERIFIED. If capacity is exhausted, pause/reduce concurrency or narrow scope explicitly — never lower quality; record evidence before VERIFIED.")
    if aeaf_advice.get("fixation_detected"):
        risks.insert(0, "AEAF fixation detected: do not repeat the same strategy family; run independent reasoning/reset and record evidence for the next strategy.")
    if ere_advice.get("apply"):
        risks.insert(0, "ERE evolution risk: compare old/new contracts and migration operations, preserve legacy clients with adapters/Expand-Contract, verify backup/restore and rollback, and never execute production migrations/deployments without explicit approval.")
        acceptance.append("ERE: compatibility impact, migration safety, deployment feasibility and rollback/forward-fix plan are evidenced; release gates remain unverified until real checks pass.")
    if gpci_advice.get("apply"):
        risks.insert(0, "GPCI game product completeness: never force a universal feature checklist or ship a fake settings menu; decide applicability from genre/platform/dialogue/multiplayer/distribution, mark irrelevant features NOT_APPLICABLE, verify dependencies before settings, treat UI-only options as menu-only suspected until real behavior is verified, and never add online/account/monetization systems silently.")
        acceptance.extend(gpci.acceptance_criteria())
    if antislop_advice.get("apply"):
        risks.insert(0, "Anti-slop UI/copy (NF-24): generic AI-looking UI, unreadable low-contrast or too-small text, placeholder/filler copy and disabled zoom fail review; run `neuroforge antislop audit` and fix every HIGH finding. Use real browser evidence for rendered contrast/accessibility; the static filter never proves visual quality.")
        acceptance.append("Anti-slop (NF-24): `neuroforge antislop audit --project <path>` reports PASS (no HIGH findings) or every HIGH is fixed and re-audited; browser-rendered contrast is checked with real evidence when UI is visible; findings cite AS/upstream R rules.")
    if gvei_advice.get("apply"):
        risks.insert(0, "GVEI game visuals: never upgrade the engine/renderer or rendering pipeline just because the user said 'better graphics'; distinguish visual quality, photorealism, naturalism, cinematic, stylization and detail density; inspect engine + references first; prefer smallest effective reversible lighting/material/composition/environment changes; never fabricate image analysis or claim visual validation without actual before/after output evidence.")
        acceptance.append("GVEI: visual intent is classified with non-goals (no automatic engine upgrade/photorealism); reference roles are preserved and composed without invented measurements; project Visual Bible is updated per project; engine-aware plan is cheap-first and marks high-impact approvals; validation requires real before/after output evidence and otherwise stays not_performed.")
    if cei_advice.get("apply"):
        risks.insert(0, "CEI creative experience: creativity must improve the product, not compromise usability, accessibility, reduced-motion, performance, security or brand identity; themes use typed design tokens only (no arbitrary CSS/JS), cultural events require owner opt-in and confirmed annual dates, expired events must fall back to the brand theme, trends need source evidence (never fabricate popularity), and visual verification requires real browser inspection.")
        acceptance.append("CEI: context-aware creative opportunities are value-classified with rationale; theme tokens pass contrast validation and reduced-motion rules; event windows/priority/conflicts/fallback are deterministic and tested; Creative Studio controls are defined for CSAE without duplicating admin/permissions; aesthetic findings are labeled static-only and trends with no evidence stay unverified.")
    if csae_advice.get("apply"):
        risks.insert(0, "CSAE client-independence: design the admin experience from the real business domain (content, media, business config, roles, integrations, lifecycle) instead of a universal admin template; secrets must be write-only/encrypted/masked; structural and deployment changes remain developer-owned; never claim an admin operation is verified without executed admin/authorization tests.")
        acceptance.append("CSAE: Admin Capability Map, roles/permission matrix, configuration/integration schema, change lifecycle and weighted Client Independence assessment exist; no developer dependency is promised away without static implementation evidence and executed admin tests.")
    if peig_advice.get("apply"):
        risks.insert(0, "PEIG product-experience governance: " + str(peig_advice.get("mode")) + " (depth=" + str(peig_advice.get("depth")) + "); audit user-facing content, exposure, identity/attribution and metadata before release, and keep every gate unverified until real evidence exists.")
        acceptance.append("PEIG: the product policy is applied at design/implementation/release time; `peig audit` has no unresolved FAIL findings (or they are documented with owner approval); git identity is verified before consequential commits; warnings are reported honestly.")
    requirements = domain_result["requirements"]
    blueprint = {
        "goal": text,
        "mode": route["mode"],
        "steps": steps,
        "affected_files": _candidate_files(text),
        "acceptance_criteria": acceptance,
        "quality_contract": qep_contract,
        "risks": risks,
        "rollback": "Keep the change isolated and revert it if a required check fails; never widen scope to hide a failure.",
        "open_questions": [item["title"] for item in requirements if item["category"] == "essential" and item["coverage"] == "missing"][:3],
    }
    plan = {
        "ok": True,
        "run_id": f"nf2-{int(datetime.now(UTC).timestamp() * 1000)}",
        "generated_at": _now(),
        "engine": "neuroforge-v2-icm",
        "engine_version": __version__,
        "identity": IDENTITY,
        "command": command,
        "project": str(project),
        "project_name": project.name,
        "mode": route["mode"],
        "request": text,
        "language": route["language"],
        "intent": {"mode": route["mode"], "confidence": 0.8, "reason": _mode_reason(text, route["mode"]), "language": route["language"]},
        "blueprint": blueprint,
        "overview": {
            "summary": analysis["overview"]["summary"],
            "file_count": analysis["overview"]["file_count"],
            "symbol_count": analysis["overview"]["symbol_count"],
            "edge_count": analysis["overview"]["edge_count"],
            "test_file_count": analysis["overview"]["test_file_count"],
            "stack": analysis["architecture"]["stack"],
        },
        "architecture": analysis["architecture"],
        "discovered_requirements": requirements,
        "domains": domain_result["domains"],
        "route": {
            "master_map": str(root / "MAP.md"),
            "maps": [{"id": m["id"], "area": m["area"], "file": m["file"], "read_when": m["read_when"], "check": m["check"]} for m in route["maps"]],
            "matched_signals": route["matched_routes"],
        },
        "steering": {"pack": steering, "read_order": [m["file"] for m in route["maps"]]},
        "risks": risks,
        "dsi": dsi_info,
        "pesm": pesm_scope,
        "aeaf": aeaf_advice,
        "pxi": pxi_advice,
        "ere": ere_advice,
        "peig": peig_advice,
        "csae": csae_advice,
        "cei": cei_advice,
        "gvei": gvei_advice,
        "gpci": gpci_advice,
        "antislop": antislop_advice,
        "qep": qep_advice,
        "advanced_capabilities": advanced_capabilities(project, route["mode"]),
        "findings": [],
        "evidence": [],
        "gate": {
            "status": "INCOMPLETE",
            "summary": "No verification evidence has been executed for this plan. Run the route checks and `neuroforge verify` before calling work complete.",
            "checks": [],
        },
    }
    try:
        if (project / ".neuroforge" / "graph" / "graph.json").is_file():
            updated = causal_graph.auto_update(project, html=True)
            plan["graph"] = {"exists": True, "updated": bool(updated.get("updated")), "html": str(project / ".neuroforge" / "graph" / "index.html"), "command": "neuroforge graph --project <path> --json"}
    except Exception:
        pass
    return plan


def advanced_capabilities(project: Path, mode: str) -> dict[str, Any]:
    """Lightweight, honest advisory snapshot of the seven advanced capabilities for the plan."""
    obs_eval = observability.evaluate(project)
    twin_status = twin.status_twin(project) if (project / ".neuroforge" / "twin" / "twin.json").is_file() else {"exists": False, "stale": True, "note": "No digital twin yet; run `neuroforge twin build`."}
    graph_status = causal_graph.status(project) if (project / ".neuroforge" / "graph" / "graph.json").is_file() else {"exists": False, "note": "No causal graph yet; run `neuroforge graph --project <path> --json`."}
    git_st = gitops.status(project)
    knowledge_rep = knowledge.report(project) if (project / ".neuroforge" / "knowledge" / "claims.json").is_file() else {"claims": 0, "sources": 0, "lifecycle_counts": {}}
    debt_scan = project / ".neuroforge" / "arch" / "debt.json"
    return {
        "note": "Additive advisory snapshot. Each capability has a native CLI command and MCP tool; nothing is executed by planning beyond cheap reads.",
        "observability": {"evaluation": obs_eval.get("evaluation"), "verified": obs_eval.get("verified"), "latest_run_id": obs_eval.get("run_id"), "command": "neuroforge observe report --project <path> --json"},
        "trust_boundary": {"actors": sorted(trust.ACTOR_POLICIES), "default_autonomous_risk": trust.ACTOR_POLICIES["ai_agent"]["max_autonomous_risk"], "approval_required_for": ["HIGH", "CRITICAL"], "command": "neuroforge trust evaluate --tool <tool> --operation <op> --json"},
        "digital_twin": {"exists": twin_status.get("exists"), "stale": twin_status.get("stale"), "stats": twin_status.get("stats"), "command": "neuroforge twin update --project <path> --json"},
        "knowledge_integrity": {"claims": knowledge_rep.get("claims", 0), "sources": knowledge_rep.get("sources", 0), "lifecycle": knowledge_rep.get("lifecycle_counts") or {}, "command": "neuroforge knowledge report --project <path> --json"},
        "reproducibility": {"command": "neuroforge repro report --project <path> --json", "note": "Run to build a secret-free manifest and declaration drift report."},
        "architecture_health": {"debt_store_exists": debt_scan.is_file(), "command": "neuroforge arch scan --project <path> --json"},
        "engineering_economics": {"command": "neuroforge econ estimate --project <path> --inputs <json> --json", "policy": "ranges with assumptions; never auto-selects cheapest"},
        "causal_graph": {"exists": graph_status.get("exists"), "stale": graph_status.get("stale"), "html": graph_status.get("html"), "command": "neuroforge graph --project <path> --json"},
        "git_version_control": {"is_repo": git_st.get("is_repo"), "branch": git_st.get("branch"), "dirty": git_st.get("dirty"), "command": "neuroforge git status|checkpoint|restore --project <path> --json", "restore_requires_confirm": True},
        "client_self_service_admin": {"command": "neuroforge csae run --project <path> --request <request> --json", "policy": "domain-specific admin map, never a universal template; independence is measured by weighted customer operations"},
        "creative_experience": {"command": "neuroforge cei run --project <path> --request <request> --json", "policy": "typed theme tokens, seasonal/event experiences, static aesthetic baseline (no visual verification without browser), evidence-aware trends"},
        "game_visual_experience": {"command": "neuroforge gvei run --project <path> --request <request> --json", "policy": "understand game visual intent first; engine-aware cheap-first plans; no automatic engine upgrade; validation requires real before/after output evidence"},
        "game_product_completeness": {"command": "neuroforge gpci run --project <path> --request <request> --json", "policy": "genre/platform-aware requirements (not a universal checklist); menu-only is never implemented; static is never verified; dependencies before settings"},
        "anti_slop_review": {"command": "neuroforge antislop audit --project <path> --json [--browser-report <report.json>]", "policy": "filter, not a style guide; HIGH findings fail the gate; static-only never claims visual verification; upstream anti-slop by Miqdad Badjuber (MIT)"},
        "quality_equivalence_principle": {"command": "neuroforge qep status --project <path> --json", "policy": "workload-invariant quality contracts; batching changes scheduling only; evidence-based completion; no hidden quality compression; QEP is a cross-cutting policy, not a domain"},
    }


def plan_summary_text(plan: dict[str, Any]) -> str:
    bp = plan.get("blueprint") or {}
    lines = [
        f"NeuroForge v2 plan · mode={plan.get('mode')} · engine={plan.get('engine_version')}",
        f"Goal: {bp.get('goal')}",
        f"Project: {plan.get('project')}",
        f"Scan: {plan.get('overview', {}).get('summary')}",
        "",
        "Steps:",
    ]
    for step in bp.get("steps") or []:
        lines.append(f"{step['order']}. {step['title']} — {step['description']}")
    lines += ["", "Acceptance criteria:"] + [f"- {item}" for item in bp.get("acceptance_criteria") or []]
    lines += ["", "Risks:"] + [f"- {item}" for item in bp.get("risks") or []]
    gate = plan.get("gate") or {}
    lines += ["", f"Quality Gate: {gate.get('status')} — {gate.get('summary')}"]
    return "\n".join(lines)
