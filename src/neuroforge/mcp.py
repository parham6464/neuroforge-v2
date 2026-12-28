from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from . import (
    __version__,
    aeaf,
    antislop,
    archhealth,
    cei,
    csae,
    dsi,
    economics,
    ere,
    gitops,
    gpci,
    graph,
    gvei,
    knowledge,
    observability,
    peig,
    pesm,
    pxi,
    qep,
    repro,
    trust,
    twin,
)
from .analyzer import analyze_project
from .impact import analyze_impact
from .memory import add_memory, search_memory
from .missions import create_mission, mission_status, resume_mission
from .nfutil import safe_neuroforge_path, safe_project_state_path
from .planner import build_plan
from .project import project_maturity
from .verify import run_verify

PROJECT_SCHEMA = {"type": "string", "description": "Target project folder. Defaults to the server's --project or current working directory."}

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "plan": {
        "description": "Route a request through the NeuroForge v2 Markdown maps and return a checked blueprint, domain requirements and an INCOMPLETE gate until verified.",
        "inputSchema": {"type": "object", "properties": {"request": {"type": "string"}, "project": PROJECT_SCHEMA, "mode": {"type": "string", "enum": ["report", "debug", "full_engineering"]}}, "required": ["request"]},
    },
    "analyze": {
        "description": "Fresh deterministic architecture index of the project: stack, files, symbols, routes, models, tests and parse errors.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA}},
    },
    "impact": {
        "description": "Static blast radius of changed files or symbols: dependents, affected tests/routes/models, risk and unknowns.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "files": {"type": "array", "items": {"type": "string"}}, "file": {"type": "string"}, "symbols": {"type": "array", "items": {"type": "string"}}, "depth": {"type": "integer"}}},
    },
    "verify": {
        "description": "Run real project checks and evaluate the Quality Gate. Only PASS is complete; evidence is saved under .neuroforge/evidence.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "test_cmd": {"type": "string"}, "lint_cmd": {"type": "string"}, "url": {"type": "string"}, "label": {"type": "string"}, "auto_discover": {"type": "boolean"}, "pesm_baseline": {"type": "string", "description": "Optional PESM baseline label/path; adds a required scope_audit check."}, "peig": {"type": "boolean", "description": "Run Product Experience Intelligence readiness audit as part of the Quality Gate."}}},
    },
    "dsi": {
        "description": "Deep Source Intelligence: static evidence-backed source inventory, AST/lexical structure and relationship graphs, architecture reconstruction, full feature catalog/evaluation, target mapping and transfer plan. Never executes source code; remote clone requires explicit allow_clone.",
        "inputSchema": {"type": "object", "properties": {"source": {"type": "string", "description": "Local repository path or Git URL"}, "project": PROJECT_SCHEMA, "target": {"type": "string"}, "mode": {"type": "string", "enum": list(dsi.DSI_MODES)}, "select": {"type": "array", "items": {"type": "string"}}, "output_dir": {"type": "string"}, "allow_clone": {"type": "boolean"}, "approval_id": {"type": "string"}}, "required": ["source"]},
    },
    "pesm": {
        "description": "Precision Engineering & Safe Modification: change-scope map with conventions/impact/production safety, baseline snapshot, and post-edit diff/scope audit. Default for modifications: understand broadly, modify narrowly, verify, audit.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["scope", "baseline", "audit"]}, "request": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}}, "symbols": {"type": "array", "items": {"type": "string"}}, "allowed_scope": {"type": "array", "items": {"type": "string"}}, "label": {"type": "string"}, "baseline": {"type": "string"}}},
    },
    "aeaf": {
        "description": "Adaptive Exploration & Anti-Fixation: persist exploration state, classify/compare strategies, detect fixation from contextual signals, trigger independent reasoning/reset, manage hypotheses/experiments and assess genuine vs unsupported impossibility.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["init", "status", "attempt", "evaluate", "reset", "revisit", "hypothesis", "experiment", "perspective", "impossible", "constraint", "assumption", "contradiction", "limitation"]}, "task_id": {"type": "string"}, "objective": {"type": "string"}, "domain": {"type": "string"}, "description": {"type": "string"}, "proposal": {"type": "string"}, "why": {"type": "string"}, "family": {"type": "string"}, "level": {"type": "string"}, "result": {"type": "string"}, "error_cause": {"type": "string"}, "progress": {"type": "number"}, "evidence": {"type": "array", "items": {"type": "string"}}, "new_evidence": {"type": "array", "items": {"type": "string"}}, "hypothesis_id": {"type": "string"}, "assumption_id": {"type": "string"}, "target": {"type": "string"}, "expected": {"type": "string"}, "actual": {"type": "string"}, "decision": {"type": "string"}, "scope": {"type": "string"}, "reason": {"type": "string"}, "conditions_changed": {"type": "string"}, "constraint": {"type": ["string", "array"], "items": {"type": "string"}}, "explicit": {"type": "boolean"}, "source": {"type": "string"}, "confidence": {"type": "number"}, "rejected": {"type": "boolean"}, "search_boundary": {"type": "string"}, "metrics": {"type": "object"}, "limit": {"type": "integer"}}},
    },
    "pxi": {
        "description": "Product Experience Intelligence: reconstruct product context, discover broad implicit opportunities without premature filtering, run evidence-based Product Quality Audit, build category-appropriate validation plans and a scoped execution plan that preserves deferred/authorization-gated opportunities.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["brief", "discover", "audit", "validate", "run"]}, "request": {"type": "string"}, "measurements": {"type": "object"}, "output_dir": {"type": "string"}, "research_notes": {"type": "array", "items": {"type": "string"}}}},
    },
    "ere": {
        "description": "Evolution & Release Engineering: version/API/schema/client/deployment inventory, direction-aware JSON contract compatibility and adapters, Expand/Contract migration analysis, risk-based release/rollback/deployment planning, deprecation lifecycle and feature flags. Analysis/planning only; never runs production migrations or deployments.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["inventory", "contracts", "schema", "risk", "plan", "run", "deprecation"]}, "request": {"type": "string"}, "old_contract": {"type": ["object", "string"], "description": "Old JSON schema, OpenAPI doc or sample JSON (object or JSON/file path string)"}, "new_contract": {"type": ["object", "string"]}, "direction": {"type": "string", "enum": list(ere.CONTRACT_DIRECTIONS)}, "schema_name": {"type": "string"}, "migration_files": {"type": "array", "items": {"type": "string"}}, "backup_verified": {"type": "boolean"}, "output_dir": {"type": "string"}, "deprecation_action": {"type": "string", "enum": ["list", "create", "assess", "transition"]}, "item_id": {"type": "string"}, "data": {"type": "object"}, "as_of": {"type": "string"}}},
    },
    "inspect": {
        "description": "Read-only Report Mode route and scan; no project source files are edited.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "request": {"type": "string"}}, "required": ["request"]},
    },
    "repair": {
        "description": "Create a bounded Debug Mode mission record with a root-cause playbook route and INCOMPLETE gate; the host AI executes and verifies it.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "request": {"type": "string"}}, "required": ["request"]},
    },
    "improve": {
        "description": "Create a Full Engineering mission record with route cards, acceptance criteria and INCOMPLETE gate for the host AI to execute.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "request": {"type": "string"}}, "required": ["request"]},
    },
    "resume": {
        "description": "Re-inspect the current repository and return the latest mission with a fresh scan; stale plans are not replayed blindly.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA}},
    },
    "mission_status": {
        "description": "Read saved mission state, tasks, gate and evidence from .neuroforge/missions.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "mission_id": {"type": "string"}}},
    },
    "maturity": {
        "description": "Honest recognition/parsing/test-runner readiness per language; never claims unexecuted L4/L5 probes.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA}},
    },
    "memory_search": {
        "description": "Search durable project decisions, lessons, sessions and notes under .neuroforge/memory.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "query": {"type": "string"}}},
    },
    "record_decision": {
        "description": "Write an Architecture Decision Record with context, decision and consequences under .neuroforge/memory/decisions.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "title": {"type": "string"}, "decision": {"type": "string"}, "context": {"type": "string"}, "consequences": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}}, "required": ["title", "decision"]},
    },
    "tech_recommend": {
        "description": "Curated, explicitly non-benchmark technology heuristics for a product layer; check constraints before deciding.",
        "inputSchema": {"type": "object", "properties": {"layer": {"type": "string", "enum": ["backend", "frontend", "mobile", "database", "infrastructure"]}, "product": {"type": "string"}}, "required": ["layer", "product"]},
    },
    "research_latest": {
        "description": "Read local research radar notes saved under the project's .neuroforge/research folder; does not perform implicit network calls.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "query": {"type": "string"}}},
    },
    "peig": {
        "description": "Product Experience & Identity Governance: audit user-facing content, admin surface exposure, info/debug leaks, AI fingerprints, metadata, product-native behavior and git/attribution identity. Static, read-only planning; never auto-changes identity or legal attribution.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(peig.PEIG_MODES)}, "request": {"type": "string"}, "output_dir": {"type": "string"}}},
    },
    "graph": {
        "description": "Causal code graph (graphify-inspired, deterministic, local): confidence-tagged file/API edges, hot files, blast cone for a diff/changed files, and standalone interactive index.html. Auto-updates when stale.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["build", "status", "blast"]}, "diff": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}}, "html": {"type": "boolean"}, "output": {"type": "string"}, "max_nodes": {"type": "integer"}}},
    },
    "git": {
        "description": "Local-only Git helpers: status, identity (never changes git config), log, checkpoint (local commit with existing identity; requires a single-use Trust approval token), restore (destructive; requires explicit confirm plus a single-use Trust approval token and keeps a safety stash).",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["status", "identity", "log", "checkpoint", "restore"]}, "message": {"type": "string"}, "ref": {"type": "string"}, "confirm": {"type": "boolean"}, "approval_id": {"type": "string"}, "keep_backup": {"type": "boolean"}, "allow_empty": {"type": "boolean"}, "limit": {"type": "integer"}}},
    },
    "observe": {
        "description": "Engineering Observability & Evaluation: append-only evidence ledger, verification evaluation (VERIFIED/PARTIALLY_VERIFIED/UNVERIFIED/FAILED), failure-pattern detection, false-completion checks and timeline reconstruction. Only neuroforge verify runner output is trusted execution evidence; generic record cannot forge reserved verify.result or claim events.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["evaluate", "patterns", "replay", "report", "decision", "attempt", "claim", "record"]}, "run_id": {"type": "string"}, "decision": {"type": "string"}, "assumptions": {"type": "array", "items": {"type": "string"}}, "evidence": {"type": "array", "items": {"type": "string"}}, "task": {"type": "string"}, "approach": {"type": "string"}, "outcome": {"type": "string"}, "family": {"type": "string"}, "claim": {"type": "string"}, "verified": {"type": "boolean"}, "kind": {"type": "string"}, "data": {"type": "object"}}},
    },
    "trust": {
        "description": "Secure Execution & Trust Boundary: risk classification (LOW/MEDIUM/HIGH/CRITICAL), actor/tool permission decisions with approvals, path/command policies, untrusted-content injection scan, manifest and audit log.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["classify", "evaluate", "manifest", "scan-content", "audit-log", "approve", "posture"]}, "actor": {"type": "string"}, "tool": {"type": "string"}, "operation": {"type": "string"}, "action_text": {"type": "string"}, "path": {"type": "string"}, "command": {"type": "string"}, "network": {"type": "string"}, "external": {"type": "boolean"}, "environment": {"type": "string"}, "approval_id": {"type": "string"}, "content": {"type": "string"}, "limit": {"type": "integer"}, "request_id": {"type": "string"}, "approved_by": {"type": "string"}, "note": {"type": "string"}, "acknowledge_critical": {"type": "boolean"}}},
    },
    "twin": {
        "description": "Project Digital Twin: persisted incremental representation of files, symbols, routes, models, tests and cross-layer links with EXTRACTED/INFERRED confidence, staleness, query and layered impact analysis.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["build", "update", "status", "query", "impact", "report"]}, "query": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}}, "depth": {"type": "integer"}, "force": {"type": "boolean"}, "refresh": {"type": "boolean"}}},
    },
    "knowledge": {
        "description": "Knowledge Integrity & Research Intelligence: provenance-aware claim ledger with source type/date/version/confidence/limitations; detects stale, version-mismatched, deprecated, unverified and contradictory claims; evidence-only synthesis.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["add-source", "add", "list", "check", "synthesize", "report"]}, "claim": {"type": "string"}, "topic": {"type": "string"}, "key": {"type": "string"}, "source_url": {"type": "string"}, "source_type": {"type": "string"}, "software_version": {"type": "string"}, "ecosystem": {"type": "string"}, "published_at": {"type": "string"}, "retrieved_at": {"type": "string"}, "confidence": {"type": "number"}, "limitations": {"type": "string"}, "evidence": {"type": "string"}, "alternatives": {"type": "array", "items": {"type": "string"}}, "url": {"type": "string"}, "title": {"type": "string"}, "publisher": {"type": "string"}, "status": {"type": "string"}, "as_of": {"type": "string"}}},
    },
    "repro": {
        "description": "Engineering Reproducibility: secret-free environment manifest (runtime, lockfiles, package managers, Docker/CI, env key names), declaration drift detection between environments, symptom diagnosis and reproduction report.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["manifest", "drift", "diagnose", "report"]}, "other": {"type": ["object", "string"]}, "symptom": {"type": "string"}, "output_dir": {"type": "string"}}},
    },
    "arch": {
        "description": "Technical Debt & Architecture Health: circular dependencies, coupling, god objects, complexity, duplicate logic, dead-code candidates, missing tests, dependency risks and workaround comments with transparent prioritization and durable debt lifecycle.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["scan", "list", "ack", "verify", "remediate-plan"]}, "item_id": {"type": "string"}, "by": {"type": "string"}, "note": {"type": "string"}, "status": {"type": "string"}}},
    },
    "econ": {
        "description": "Engineering Economics: range-based effort and infrastructure/API cost estimates with method, assumptions, evidence, confidence and uncertainty; architecture trade-off comparison with optional owner-supplied priorities (never auto-selects cheapest).",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": ["estimate", "compare", "templates", "report"]}, "request": {"type": "string"}, "inputs": {"type": "object"}, "prices": {"type": "object"}, "alternatives": {"type": "array", "items": {"type": "object"}}, "priorities": {"type": "object"}}},
    },
    "csae": {
        "description": "Client Self-Service & Admin Experience: domain-specific Admin Capability Map (no universal admin template), roles/permission matrix, validated configuration & integration schema (secrets write-only/masked), change classification/lifecycle, weighted Client Independence score and honest static admin verification.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(csae.CSAE_MODES)}, "request": {"type": "string"}, "change": {"type": "string"}, "output_dir": {"type": "string"}}},
    },
    "cei": {
        "description": "Creative Experience Intelligence: context-aware creative opportunities (context/value-classified), safe typed theme presets with WCAG contrast validation, seasonal/event/campaign definitions with deterministic scheduling/conflict/fallback, CSAE Creative Studio blueprint, static aesthetic audit (never visual verification without browser), evidence-aware trend evaluation and asset/licensing plan.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(cei.CEI_MODES)}, "request": {"type": "string"}, "now": {"type": "string"}, "events": {"type": "array", "items": {"type": "object"}}, "trends": {"type": "array", "items": {"type": "object"}}, "theme_id": {"type": "string"}, "output_dir": {"type": "string"}}},
    },
    "gvei": {
        "description": "Game Visual & Experience Intelligence: classify visual intent (quality/photorealism/naturalism/cinematic/stylization/detail/performance), structure references by role without fabricating image analysis, maintain a per-project Visual Bible, detect engine (Godot/Unreal/Unity), produce cheap-first engine-aware visual plans and gap analysis, and gate validation on real before/after output evidence.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(gvei.GVEI_MODES)}, "request": {"type": "string"}, "references": {"type": "array", "items": {"type": "object"}}, "current": {"type": "object"}, "target": {"type": "object"}, "engine_change_requested": {"type": "boolean"}, "engine_change": {"type": "boolean"}, "bible_patch": {"type": "object"}, "approved_by": {"type": "string"}, "validation": {"type": "object"}, "output_dir": {"type": "string"}}},
    },
    "gpci": {
        "description": "Game Product Completeness Intelligence: discover game product context from request+repo, build a genre/platform/dialogue/multiplayer-aware feature matrix (REQUIRED/STRONGLY_RECOMMENDED/OPTIONAL/CONDITIONAL/NOT_APPLICABLE/NEEDS_USER_DECISION), detect dependencies before settings, distinguish static implementation from functional verification, record evidence-gated verification, and write GAME_PRODUCT_REQUIREMENTS artifact. Never calls a menu option implemented or verified without evidence.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(gpci.GPCI_MODES)}, "request": {"type": "string"}, "genre": {"type": "string"}, "platforms": {"type": "array", "items": {"type": "string"}}, "multiplayer": {"type": "boolean"}, "has_dialogue": {"type": "boolean"}, "has_voice": {"type": "boolean"}, "languages": {"type": "array", "items": {"type": "string"}}, "distribution": {"type": "array", "items": {"type": "string"}}, "is_2d": {"type": "boolean"}, "feature": {"type": "string"}, "evidence": {"type": "string"}, "method": {"type": "string"}, "passed": {"type": "boolean"}, "notes": {"type": "string"}, "output_dir": {"type": "string"}}},
    },
    "antislop": {
        "description": "Anti-Slop UI & copy review (NF-24): deterministic audit mapped to upstream anti-slop rules (low contrast declarations, tiny text, placeholder copy, buzzwords, focus-visible, zoom blocking, reduced motion, gradient text), optional real rendered browser evidence and a PASS/FAIL gate. A filter, not a style guide; static PASS never claims visual perfection.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(antislop.ANTISLOP_MODES)}, "request": {"type": "string"}, "browser_report": {"type": "string"}, "output_dir": {"type": "string"}}},
    },
    "qep": {
        "description": "Quality Equivalence Principle (cross-cutting policy, not a domain): workload-invariant per-task quality contracts (same task => same contract/fingerprint regardless of task count), dependency/conflict-aware batching with capacity pausing, evidence-based completion states (IMPLEMENTED != VERIFIED; direct update records caller-supplied attestations and does not execute checks), drift detection, context handoff/resume and multi-agent integration review. Agent-reported VERIFIED claims in review are applied only as IMPLEMENTED until independently verified; changed-file reports must use safe project-relative paths, stay within declared task file scope, and be present for IMPLEMENTED/VERIFIED scoped claims; this validates the report, not the actual Git diff; submit all concurrent agents' outputs in one review batch for cross-agent conflict detection.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "action": {"type": "string", "enum": list(qep.QEP_MODES)}, "request": {"type": "string"}, "tasks": {"type": "array", "items": {"type": ["string", "object"]}}, "capacity": {"type": "integer"}, "task": {"type": "string"}, "acceptance": {"type": "array", "items": {"type": "string"}}, "files": {"type": "array", "items": {"type": "string"}}, "risk": {"type": "string"}, "complexity": {"type": "string"}, "task_type": {"type": "string"}, "agent": {"type": "string"}, "role": {"type": "string"}, "task_id": {"type": "string"}, "state": {"type": "string"}, "evidence": {"type": ["array", "string"], "items": {"type": "string"}}, "checks": {"type": "object"}, "note": {"type": "string"}, "blockers": {"type": "array", "items": {"type": "string"}}, "signals": {"type": "object"}, "update_baseline": {"type": "boolean"}, "objective": {"type": "string"}, "decisions": {"type": "array", "items": {"type": "string"}}, "discoveries": {"type": "array", "items": {"type": "string"}}, "open_questions": {"type": "array", "items": {"type": "string"}}, "files_touched": {"type": "array", "items": {"type": "string"}}, "outputs": {"type": "array", "items": {"type": "object"}}, "apply": {"type": "boolean"}}},
    },
}

TECH_HEURISTICS: dict[str, dict[str, str]] = {
    "backend": {"default": "Use the language/framework already in the project; for new services prefer a simple typed HTTP stack with a real relational database.", "fintech": "Prefer transactional integrity, idempotency and audit history over framework novelty."},
    "frontend": {"default": "Use the project's existing component stack; optimize for accessibility and real-browser verification.", "content": "Prefer server-rendered or statically generated pages for SEO and fast first paint."},
    "mobile": {"default": "Choose Flutter for a single codebase when the team knows Dart; otherwise use the native stack that matches device integrations.", "ecommerce": "Prioritize reliable checkout, deep links and offline-tolerant catalogs."},
    "database": {"default": "Default to the relational database already operated by the team; add specialty stores only for a measured access pattern.", "fintech": "Use relational transactions and immutable ledger/audit records."},
    "infrastructure": {"default": "Start with one reproducible process plus managed database and backups; add redundancy only for measured availability needs.", "saas": "Add background workers, queue and per-tenant limits after measured load or task latency requires them."},
}


def tech_recommend(layer: str, product: str) -> dict[str, Any]:
    layer_norm = str(layer or "").lower()
    product_norm = str(product or "").lower()
    if layer_norm not in TECH_HEURISTICS:
        return {"ok": False, "error": f"unknown layer: {layer}; expected one of {sorted(TECH_HEURISTICS)}"}
    table = TECH_HEURISTICS[layer_norm]
    guidance = table.get(product_norm) or table.get("default")
    return {
        "ok": True,
        "layer": layer_norm,
        "product": product_norm,
        "recommendation": guidance,
        "status": "curated_heuristic_not_benchmark",
        "note": "Confirm constraints and write an ADR in .neuroforge/memory/decisions.",
    }


def _research_latest(project: str, query: str) -> dict[str, Any]:
    items: list[dict[str, str]] = []
    try:
        folder = safe_project_state_path(project, "research")
    except (OSError, ValueError) as exc:
        return {"ok": False, "query": query, "items": [], "error": f"Research folder is unsafe: {exc}", "note": "Local radar notes only; no network fetch was performed."}
    if folder.is_dir():
        for path in sorted(folder.glob("*.md")):
            try:
                safe_path = safe_neuroforge_path(path)
                if not safe_path.is_file():
                    continue
                text = safe_path.read_text(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                continue
            if query and query.lower() not in text.lower():
                continue
            items.append({"title": path.stem, "path": str(safe_path), "excerpt": " ".join(text.split())[:400]})
    return {"ok": True, "query": query, "items": items, "note": "Local radar notes only; no network fetch was performed."}


def call_tool(name: str, arguments: dict[str, Any] | None, default_project: str) -> dict[str, Any]:
    args = arguments or {}
    project = str(args.get("project") or default_project or os.getcwd())
    if name == "plan":
        return build_plan(project, str(args.get("request") or "Inspect this project."), args.get("mode"))
    if name == "analyze":
        return {"ok": True, **analyze_project(project)}
    if name == "impact":
        files = list(args.get("files") or [])
        if args.get("file"):
            files.append(str(args["file"]))
        return analyze_impact(project, files, symbols=args.get("symbols"), depth=int(args.get("depth") or 3))
    if name == "verify":
        return run_verify(
            project,
            label=str(args.get("label") or "mcp-verify"),
            test_cmd=args.get("test_cmd"),
            lint_cmd=args.get("lint_cmd"),
            url=args.get("url"),
            auto_discover=bool(args.get("auto_discover")),
            pesm_baseline=args.get("pesm_baseline"),
            peig=bool(args.get("peig")),
        )
    if name == "dsi":
        project_path = Path(project).expanduser().resolve()
        source = str(args.get("source") or "").strip()
        if not source:
            return {"ok": False, "error": "dsi requires a local source path or Git URL."}
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", source.rstrip("/\\").replace("\\", "/").split("/")[-1].removesuffix(".git")) or "source"
        out_dir = args.get("output_dir") or str(project_path / ".neuroforge" / "dsi" / slug)
        return dsi.run_dsi(source, target=args.get("target"), mode=str(args.get("mode") or "full"), select=args.get("select") or [], output_dir=out_dir, allow_clone=bool(args.get("allow_clone")), approval_id=str(args.get("approval_id") or ""), trust_project=project_path)
    if name == "pesm":
        action = str(args.get("action") or "scope")
        if action == "baseline":
            return pesm.capture_baseline(project, allowed_scope=args.get("allowed_scope"), label=str(args.get("label") or "default"))
        if action == "audit":
            return pesm.audit_changes(project, allowed_scope=args.get("allowed_scope"), baseline=args.get("baseline"))
        return pesm.build_change_map(project, str(args.get("request") or ""), files=list(args.get("files") or []), symbols=list(args.get("symbols") or []), allowed_scope=args.get("allowed_scope"))
    if name == "aeaf":
        action = str(args.get("action") or "status")
        task_id = str(args.get("task_id") or "default")
        raw_constraint = args.get("constraint")
        constraints = [raw_constraint] if isinstance(raw_constraint, str) else list(raw_constraint or []) if isinstance(raw_constraint, list) else []
        if action == "init":
            state = aeaf.new_state(str(args.get("objective") or "Continue the task"), task_id=task_id, domain=str(args.get("domain") or "general"))
            for text in constraints:
                aeaf.add_constraint(state, str(text), explicit=bool(args.get("explicit")), source=str(args.get("source") or ("user" if args.get("explicit") else "agent")), confidence=float(args.get("confidence") if args.get("confidence") is not None else 0.5))
            return {"ok": True, "state": state, "saved": aeaf.save_state(project, state, task_id)}
        try:
            state = aeaf.load_state(project, task_id)
        except FileNotFoundError:
            objective = str(args.get("objective") or args.get("description") or "")
            if not objective and action not in {"constraint", "contradiction", "limitation"}:
                return {"ok": False, "error": "No AEAF state found; call action=init with an objective first."}
            state = aeaf.new_state(objective or "Continue the task", task_id=task_id, domain=str(args.get("domain") or "general"))
        if action == "attempt":
            outcome = aeaf.record_attempt(
                state, str(args.get("description") or ""),
                result=str(args.get("result") or "failed"), family=str(args.get("family") or ""),
                level=args.get("level"), error_cause=str(args.get("error_cause") or ""),
                progress=args.get("progress"), evidence=list(args.get("evidence") or []),
                hypothesis_id=str(args.get("hypothesis_id") or ""),
                metrics=args.get("metrics") if isinstance(args.get("metrics"), dict) else None,
                new_evidence=list(args.get("new_evidence") or []),
            )
            outcome["saved"] = aeaf.save_state(project, state, task_id)
            return outcome
        if action == "reset":
            brief = aeaf.generate_reset_brief(state)
            return {"ok": True, "brief": brief, "mode_transition": brief["mode_transition"], "saved": aeaf.save_state(project, state, task_id)}
        if action == "revisit":
            result = aeaf.revisit_strategy(
                state, str(args.get("target") or args.get("hypothesis_id") or ""),
                reason=str(args.get("reason") or ""), new_evidence=list(args.get("new_evidence") or []),
                conditions_changed=str(args.get("conditions_changed") or ""),
                confidence=args.get("confidence") if isinstance(args.get("confidence"), (int, float)) else None,
            )
            if result.get("ok"):
                result["saved"] = aeaf.save_state(project, state, task_id)
            return result
        if action == "hypothesis":
            hyp = aeaf.add_hypothesis(
                state, str(args.get("description") or args.get("proposal") or ""),
                str(args.get("reason") or args.get("why") or ""),
                strategy_family=str(args.get("family") or ""),
                evidence=list(args.get("evidence") or []),
                expected=str(args.get("expected") or ""),
            )
            return {"ok": True, "hypothesis": hyp, "saved": aeaf.save_state(project, state, task_id)}
        if action == "experiment":
            if not args.get("hypothesis_id"):
                return {"ok": False, "error": "experiment requires hypothesis_id."}
            hyp = aeaf.record_experiment(
                state, str(args["hypothesis_id"]), description=str(args.get("description") or ""),
                expected=str(args.get("expected") or ""), actual=str(args.get("actual") or ""),
                result=str(args.get("result") or "failed"), decision=args.get("decision"),
                scope=str(args.get("scope") or ""),
                confidence=args.get("confidence") if isinstance(args.get("confidence"), (int, float)) else None,
                evidence=list(args.get("evidence") or []),
            )
            return {"ok": True, "hypothesis": hyp, "saved": aeaf.save_state(project, state, task_id)}
        if action == "constraint":
            texts = [str(item) for item in constraints if str(item).strip()]
            if not texts and args.get("description"):
                texts = [str(args.get("description"))]
            if not texts:
                return {"ok": False, "error": "constraint action requires constraint text or description."}
            added = [
                aeaf.add_constraint(state, text, explicit=bool(args.get("explicit")), source=str(args.get("source") or "agent"), confidence=float(args.get("confidence") if args.get("confidence") is not None else 0.5))
                for text in texts
            ]
            return {"ok": True, "constraints": added, "constraint": added[-1], "saved": aeaf.save_state(project, state, task_id)}
        if action == "assumption":
            if not args.get("assumption_id"):
                return {"ok": False, "error": "assumption action requires assumption_id."}
            item = aeaf.update_assumption(
                state, str(args["assumption_id"]), text=args.get("description"),
                confidence=args.get("confidence") if isinstance(args.get("confidence"), (int, float)) else None,
                rejected=True if args.get("rejected") else None, reason=str(args.get("reason") or ""),
            )
            return {"ok": True, "assumption": item, "saved": aeaf.save_state(project, state, task_id)}
        if action == "contradiction":
            item = aeaf.record_contradiction(
                state, str(args.get("description") or ""),
                evidence=", ".join(str(item) for item in (args.get("evidence") or [])),
                source=str(args.get("source") or ""),
            )
            return {"ok": True, "contradiction": item, "saved": aeaf.save_state(project, state, task_id)}
        if action == "limitation":
            result = aeaf.record_verified_limitation(
                state, str(args.get("description") or ""), evidence=list(args.get("evidence") or []),
                search_boundary=str(args.get("search_boundary") or ""),
            )
            if result.get("ok"):
                result["saved"] = aeaf.save_state(project, state, task_id)
            return result
        if action == "perspective":
            return {"ok": True, "perspectives": aeaf.multi_perspective(state, limit=int(args.get("limit") or 6))}
        if action == "impossible":
            return {"ok": True, "impossibility": aeaf.impossibility_assessment(state), "assessment": aeaf.assess_exploration(state)}
        return {"ok": True, "state": state, "assessment": aeaf.assess_exploration(state), "impossibility": aeaf.impossibility_assessment(state)}
    if name == "pxi":
        action = str(args.get("action") or "run")
        request_text = str(args.get("request") or "")
        measurements = args.get("measurements") if isinstance(args.get("measurements"), dict) else None
        if action == "brief":
            return pxi.planner_advice(project, request_text)
        if action == "discover":
            product = pxi.reconstruct_product(project, request_text)
            opps = pxi.evaluate_opportunities(pxi.discover_opportunities(project, request_text, frame=product), product)
            return {"ok": True, "domain": "PXI", "product": product, "total_opportunities": len(opps), "opportunities": opps}
        if action == "audit":
            return pxi.quality_audit(project, request_text, measurements=measurements)
        if action == "validate":
            product = pxi.reconstruct_product(project, request_text)
            opps = pxi.discover_opportunities(project, request_text, frame=product)
            audit = pxi.quality_audit(project, request_text, frame=product, opportunities=opps, measurements=measurements)
            return pxi.validation_plan(project, request_text, product, opps, audit)
        out_dir = args.get("output_dir") or str(safe_project_state_path(project, "pxi"))
        return pxi.run_pxi(project, request_text, mode="full", measurements=measurements, output_dir=out_dir, research_notes=list(args.get("research_notes") or []))
    if name == "ere":
        action = str(args.get("action") or "inventory")
        if action == "deprecation":
            result = ere.manage_deprecation(project, str(args.get("deprecation_action") or "list"), item_id=str(args.get("item_id") or ""), data=args.get("data") if isinstance(args.get("data"), dict) else {}, as_of=str(args.get("as_of") or "") or None)
            if not result.get("ok") and "blockers" in result:
                return {**result, "error": result.get("error") or "Deprecation transition is blocked by unmet prerequisites."}
            return result
        return ere.run_ere(
            project,
            str(args.get("request") or ""),
            mode=action,
            old_contract=args.get("old_contract"),
            new_contract=args.get("new_contract"),
            direction=str(args.get("direction") or "response"),
            schema_name=str(args.get("schema_name") or ""),
            migration_files=list(args.get("migration_files") or []) or None,
            backup_verified=bool(args.get("backup_verified")),
            output_dir=args.get("output_dir"),
        )
    if name == "peig":
        action = str(args.get("action") or "run")
        return peig.run_peig(project, str(args.get("request") or ""), mode=action if action in peig.PEIG_MODES else "run", output_dir=args.get("output_dir"))
    if name == "graph":
        action = str(args.get("action") or "build")
        if action == "status":
            return {**graph.status(project), "ok": True, "domain": "Graph"}
        return graph.run_graph(project, html=bool(args.get("html", True)), output=args.get("output"), max_nodes=int(args.get("max_nodes") or 300), diff_text=str(args.get("diff") or ""), changed_files=list(args.get("files") or []) or None, build=action != "blast")
    if name == "git":
        action = str(args.get("action") or "status")
        if action == "identity":
            return gitops.identity(project)
        if action == "log":
            return gitops.log(project, int(args.get("limit") or 15))
        if action == "checkpoint":
            return gitops.create_checkpoint(
                project, str(args.get("message") or ""),
                allow_empty=bool(args.get("allow_empty")),
                approval_id=str(args.get("approval_id") or ""),
            )
        if action == "restore":
            return gitops.restore(
                project, str(args.get("ref") or ""),
                confirm=bool(args.get("confirm")),
                keep_backup=bool(args.get("keep_backup", True)),
                approval_id=str(args.get("approval_id") or ""),
            )
        return gitops.status(project)
    if name == "observe":
        action = str(args.get("action") or "report")
        if action == "evaluate":
            return observability.evaluate(project, args.get("run_id") or None)
        if action == "patterns":
            return observability.detect_patterns(project)
        if action == "replay":
            return observability.replay(project, args.get("run_id") or None)
        if action == "decision":
            return observability.record_decision(project, str(args.get("decision") or ""), assumptions=list(args.get("assumptions") or []), evidence=list(args.get("evidence") or []), task=str(args.get("task") or ""))
        if action == "attempt":
            return observability.record_attempt(project, str(args.get("task") or ""), str(args.get("approach") or ""), str(args.get("outcome") or "failed"), family=str(args.get("family") or ""), evidence="; ".join(args.get("evidence") or []))
        if action == "claim":
            return observability.record_claim(project, str(args.get("task") or ""), str(args.get("claim") or ""), evidence_refs=list(args.get("evidence") or []), verified=bool(args.get("verified")))
        if action == "record":
            data = args.get("data") if isinstance(args.get("data"), dict) else {}
            return observability.record_event(project, str(args.get("kind") or "note"), **data)
        return observability.report(project)
    if name == "trust":
        action = str(args.get("action") or "manifest")
        if action == "manifest":
            return trust.manifest()
        if action == "classify":
            return trust.classify_operation(project, {"tool": args.get("tool"), "action": args.get("operation") or args.get("action_text") or "", "path": args.get("path"), "command": args.get("command"), "network": args.get("network"), "external": bool(args.get("external")), "environment": args.get("environment")})
        if action == "evaluate":
            return trust.evaluate(project, actor=str(args.get("actor") or "ai_agent"), tool=str(args.get("tool") or ""), action=str(args.get("operation") or args.get("action_text") or ""), path=str(args.get("path") or ""), command=str(args.get("command") or ""), network=str(args.get("network") or ""), external=bool(args.get("external")), environment=str(args.get("environment") or ""), approval_id=str(args.get("approval_id") or ""))
        if action == "scan-content":
            return trust.scan_untrusted_content(str(args.get("content") or ""), source="mcp")
        if action == "approve":
            return {
                "ok": False,
                "domain": "Trust",
                "error": "MCP arguments cannot authenticate a human owner. Record approvals only through the interactive local CLI confirmation flow.",
                "approval_recorded": False,
            }
        if action == "audit-log":
            return trust.audit_log(project, int(args.get("limit") or 50))
        return trust.security_posture(project)
    if name == "twin":
        action = str(args.get("action") or "status")
        if action in {"build", "update", "report"}:
            payload = twin.build_twin(project, force=bool(args.get("force")))
            if action == "report":
                payload["status"] = twin.status_twin(project)
            return payload
        if action == "query":
            return twin.query_twin(project, str(args.get("query") or ""))
        if action == "impact":
            return twin.impact_in_twin(project, list(args.get("files") or []), depth=int(args.get("depth") or 3), refresh=bool(args.get("refresh")))
        return twin.status_twin(project)
    if name == "knowledge":
        action = str(args.get("action") or "list")
        if action == "add-source":
            return knowledge.add_source(project, url=str(args.get("url") or ""), source_type=str(args.get("source_type") or "unknown"), title=str(args.get("title") or ""), publisher=str(args.get("publisher") or ""), software_version=str(args.get("software_version") or ""), published_at=str(args.get("published_at") or ""), retrieved_at=str(args.get("retrieved_at") or ""))
        if action == "add":
            return knowledge.add_claim(project, str(args.get("claim") or ""), topic=str(args.get("topic") or ""), key=str(args.get("key") or ""), source_url=str(args.get("source_url") or ""), source_type=str(args.get("source_type") or ""), software_version=str(args.get("software_version") or ""), ecosystem=str(args.get("ecosystem") or ""), published_at=str(args.get("published_at") or ""), retrieved_at=str(args.get("retrieved_at") or ""), confidence=args.get("confidence"), limitations=str(args.get("limitations") or ""), evidence=str(args.get("evidence") or ""), alternatives=list(args.get("alternatives") or []))
        if action == "check":
            return knowledge.revalidate(project, as_of=str(args.get("as_of") or ""))
        if action == "synthesize":
            return knowledge.synthesize(project, str(args.get("topic") or ""))
        if action == "report":
            return knowledge.report(project)
        return knowledge.list_claims(project, topic=str(args.get("topic") or ""), status=str(args.get("status") or ""))
    if name == "repro":
        action = str(args.get("action") or "report")
        if action == "manifest":
            return repro.write_manifest(project, output_dir=args.get("output_dir"))
        if action == "drift":
            return repro.detect_drift(project, args.get("other"))
        if action == "diagnose":
            return repro.diagnose(project, str(args.get("symptom") or ""), args.get("other"))
        return repro.report(project, other_manifest=args.get("other"))
    if name == "arch":
        action = str(args.get("action") or "scan")
        if action == "list":
            return archhealth.list_debt(project, status=str(args.get("status") or ""))
        if action == "ack":
            return archhealth.acknowledge_debt(project, str(args.get("item_id") or ""), by=str(args.get("by") or ""), note=str(args.get("note") or ""))
        if action == "verify":
            ids = [args["item_id"]] if isinstance(args.get("item_id"), str) and args.get("item_id") else None
            return archhealth.verify_remediation(project, ids)
        if action == "remediate-plan":
            return archhealth.remediate_plan(project)
        return archhealth.scan_architecture(project, persist=True)
    if name == "econ":
        action = str(args.get("action") or "estimate")
        inputs = args.get("inputs") if isinstance(args.get("inputs"), dict) else None
        prices = args.get("prices") if isinstance(args.get("prices"), dict) else None
        if action == "templates":
            return economics.templates()
        if action == "compare":
            return economics.compare(project, list(args.get("alternatives") or []), priorities=args.get("priorities") if isinstance(args.get("priorities"), dict) else None, prices=prices)
        if action == "report":
            return economics.report(project, request=str(args.get("request") or ""), inputs=inputs, prices=prices, alternatives=list(args.get("alternatives") or []) or None, priorities=args.get("priorities") if isinstance(args.get("priorities"), dict) else None)
        return economics.estimate(project, request=str(args.get("request") or ""), inputs=inputs, prices=prices)
    if name == "csae":
        return csae.run_csae(project, str(args.get("request") or ""), mode=str(args.get("action") or "run"), change=str(args.get("change") or ""), output_dir=args.get("output_dir"))
    if name == "cei":
        return cei.run_cei(project, str(args.get("request") or ""), mode=str(args.get("action") or "run"), now_iso=str(args.get("now") or ""), events=args.get("events") if isinstance(args.get("events"), list) else None, trends=args.get("trends") if isinstance(args.get("trends"), list) else None, theme_id=str(args.get("theme_id") or ""), output_dir=args.get("output_dir"))
    if name == "antislop":
        return antislop.run_antislop(project, mode=str(args.get("action") or "audit"), request=str(args.get("request") or ""), browser_report=args.get("browser_report") or None, output_dir=args.get("output_dir"))
    if name == "qep":
        qep_action = str(args.get("action") or "principle")
        if qep_action == "principle":
            return {"ok": True, "domain": "QEP", "principle": qep.QEP_PRINCIPLE, "principle_en": qep.QEP_PRINCIPLE_EN, "workload_invariant": True, "completion_states": qep.COMPLETION_STATES, "states_meaning": qep.STATE_MEANING, "note": "QEP is a cross-cutting policy, not a domain; applies to every task and plan."}
        if qep_action == "contract":
            return {"ok": True, "domain": "QEP", **qep.quality_contract(str(args.get("task") or args.get("request") or ""), acceptance=args.get("acceptance") if isinstance(args.get("acceptance"), list) else None, files=args.get("files") if isinstance(args.get("files"), list) else None, risk=args.get("risk"), complexity=args.get("complexity"), task_type=args.get("task_type"))}
        if qep_action == "delegate":
            return qep.delegation_contract(str(args.get("task") or args.get("request") or ""), agent=str(args.get("agent") or ""), role=str(args.get("role") or ""), scope_files=args.get("files") if isinstance(args.get("files"), list) else None, acceptance=args.get("acceptance") if isinstance(args.get("acceptance"), list) else None, risk=args.get("risk"), complexity=args.get("complexity"))
        tasks_arg = args.get("tasks") if isinstance(args.get("tasks"), list) else (args["tasks"].get("tasks") if isinstance(args.get("tasks"), dict) and isinstance(args["tasks"].get("tasks"), list) else [])
        if qep_action == "plan":
            return qep.plan_workload(tasks_arg, capacity=args.get("capacity", 2))
        if qep_action == "start":
            return qep.start_execution(project, tasks_arg, capacity=args.get("capacity", 2), request=str(args.get("request") or args.get("objective") or ""))
        if qep_action == "update":
            ev = args.get("evidence")
            return qep.update_task(project, str(args.get("task_id") or ""), str(args.get("state") or ""), evidence=ev, checks=args.get("checks") if isinstance(args.get("checks"), dict) else None, note=str(args.get("note") or ""), agent=str(args.get("agent") or ""), blockers=args.get("blockers") if isinstance(args.get("blockers"), list) else None)
        if qep_action == "status":
            return qep.execution_status(project)
        if qep_action == "drift":
            return qep.assess_drift(project, args.get("signals") if isinstance(args.get("signals"), dict) else None, update_baseline=bool(args.get("update_baseline")))
        if qep_action == "handoff":
            return qep.create_handoff(project, objective=str(args.get("objective") or args.get("request") or ""), decisions=args.get("decisions") if isinstance(args.get("decisions"), list) else None, discoveries=args.get("discoveries") if isinstance(args.get("discoveries"), list) else None, open_questions=args.get("open_questions") if isinstance(args.get("open_questions"), list) else None, blockers=args.get("blockers") if isinstance(args.get("blockers"), list) else None, files_touched=args.get("files_touched") if isinstance(args.get("files_touched"), list) else None)
        if qep_action == "resume":
            return qep.resume_from_handoff(project)
        if qep_action == "review":
            return qep.review_agent_outputs(project, args.get("outputs") if isinstance(args.get("outputs"), list) else [], apply=bool(args.get("apply", True)))
        return qep.qep_report(project)
    if name == "gpci":
        return gpci.run_gpci(project, str(args.get("request") or ""), mode=str(args.get("action") or "run"), genre=args.get("genre"), platforms=args.get("platforms") if isinstance(args.get("platforms"), list) else None, multiplayer=args.get("multiplayer") if isinstance(args.get("multiplayer"), bool) else None, has_dialogue=args.get("has_dialogue") if isinstance(args.get("has_dialogue"), bool) else None, has_voice=args.get("has_voice") if isinstance(args.get("has_voice"), bool) else None, languages=args.get("languages") if isinstance(args.get("languages"), list) else None, distribution=args.get("distribution") if isinstance(args.get("distribution"), list) else None, is_2d=args.get("is_2d") if isinstance(args.get("is_2d"), bool) else None, feature=str(args.get("feature") or ""), evidence=str(args.get("evidence") or ""), method=str(args.get("method") or "manual_evidence"), passed=bool(args.get("passed")), notes=str(args.get("notes") or ""), output_dir=args.get("output_dir"))
    if name == "gvei":
        return gvei.run_gvei(project, str(args.get("request") or ""), mode=str(args.get("action") or "run"), references=args.get("references") if isinstance(args.get("references"), list) else None, current=args.get("current") if isinstance(args.get("current"), dict) else None, target=args.get("target") if isinstance(args.get("target"), dict) else None, engine_change_requested=bool(args.get("engine_change_requested") or args.get("engine_change")), bible_patch=args.get("bible_patch") if isinstance(args.get("bible_patch"), dict) else None, approved_by=str(args.get("approved_by") or ""), validation=args.get("validation") if isinstance(args.get("validation"), dict) else None, output_dir=args.get("output_dir"))
    if name == "inspect":
        return build_plan(project, str(args.get("request") or "Inspect this project."), "report", command="inspect")
    if name == "repair":
        return create_mission(project, "repair", str(args.get("request") or "Diagnose and fix the reported problem."), "debug")
    if name == "improve":
        return create_mission(project, "improve", str(args.get("request") or "Improve this project."), "full_engineering")
    if name == "resume":
        return resume_mission(project)
    if name == "mission_status":
        return mission_status(project, args.get("mission_id"))
    if name == "maturity":
        return project_maturity(project)
    if name == "memory_search":
        return search_memory(project, str(args.get("query") or ""))
    if name == "record_decision":
        content = f"## Context\n{args.get('context') or 'Not recorded.'}\n\n## Decision\n{args.get('decision')}\n\n## Consequences\n{args.get('consequences') or 'To be observed and updated.'}"
        return add_memory(project, "decision", str(args.get("title") or "Untitled decision"), content, tags=args.get("tags") or ["adr"], source="record_decision")
    if name == "tech_recommend":
        return tech_recommend(str(args.get("layer") or ""), str(args.get("product") or "saas"))
    if name == "research_latest":
        return _research_latest(project, str(args.get("query") or ""))
    return {"ok": False, "error": f"unknown tool: {name}"}


def _respond(message_id: Any, result: dict[str, Any] | None = None, error: dict[str, Any] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"jsonrpc": "2.0", "id": message_id}
    if error:
        payload["error"] = error
    else:
        payload["result"] = result
    return payload


def handle_message(message: dict[str, Any], default_project: str) -> dict[str, Any] | None:
    if not isinstance(message, dict):
        return _respond(None, error={"code": -32600, "message": "Invalid Request: expected a JSON-RPC object"})
    has_id = "id" in message
    msg_id = message.get("id")
    if message.get("jsonrpc") != "2.0":
        return _respond(msg_id, error={"code": -32600, "message": "Invalid Request: jsonrpc must be \"2.0\""})
    if "id" in message and msg_id is not None and (isinstance(msg_id, bool) or not isinstance(msg_id, (str, int, float))):
        return _respond(None, error={"code": -32600, "message": "Invalid Request: id must be a string, number, or null"})
    method_value = message.get("method")
    if not isinstance(method_value, str) or not method_value:
        return _respond(msg_id, error={"code": -32600, "message": "Invalid Request: method must be a non-empty string"})
    method = method_value
    raw_params = message.get("params", {})
    if raw_params is None:
        raw_params = {}
    if not isinstance(raw_params, dict):
        return _respond(msg_id, error={"code": -32602, "message": "Invalid params: expected an object"}) if has_id else None
    params = raw_params
    if method == "notifications/initialized" or (method.startswith("notifications/") and msg_id is None):
        return None
    if method == "initialize":
        response = {
            "protocolVersion": params.get("protocolVersion") or "2024-11-05",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "neuroforge", "version": __version__},
            "instructions": "NeuroForge v2 (ICM workspace). Start with plan or analyze; use dsi for deep source/feature/transfer intelligence, pesm for safe modification scope/audit, aeaf for anti-fixation exploration state, pxi for product completeness/UX/audit/validation, ere for API/schema evolution, compatibility, release and rollback planning; only verify PASS counts as complete.",
        }
        return _respond(msg_id, response) if has_id else None
    if method == "ping":
        return _respond(msg_id, {}) if has_id else None
    if method == "tools/list":
        tools = [{"name": name, "description": schema["description"], "inputSchema": schema["inputSchema"]} for name, schema in TOOL_SCHEMAS.items()]
        return _respond(msg_id, {"tools": tools}) if has_id else None
    if method == "tools/call":
        name = str(params.get("name") or "")
        if name not in TOOL_SCHEMAS:
            return _respond(msg_id, error={"code": -32602, "message": f"Unknown tool: {name}"}) if has_id else None
        arguments = params.get("arguments", {})
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _respond(msg_id, error={"code": -32602, "message": "Invalid params: tool arguments must be an object"}) if has_id else None
        try:
            output = call_tool(name, arguments, default_project)
            text = json.dumps(output, ensure_ascii=False, indent=2)
            return _respond(msg_id, {"content": [{"type": "text", "text": text}], "isError": False}) if has_id else None
        except Exception as exc:
            return _respond(msg_id, {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}) if has_id else None
    if not has_id:
        return None
    return _respond(msg_id, error={"code": -32601, "message": f"Method not found: {method}"})


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    args = list(sys.argv[1:] if argv is None else argv)
    project = os.getcwd()
    index = 0
    while index < len(args):
        if args[index] == "--project" and index + 1 < len(args):
            project = args[index + 1]
            index += 2
        else:
            index += 1
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = _respond(None, error={"code": -32700, "message": "Parse error"})
        else:
            response = handle_message(message, project)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
