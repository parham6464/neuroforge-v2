from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .analyzer import analyze_project
from .impact import analyze_impact
from .memory import add_memory, search_memory
from .missions import create_mission, mission_status, resume_mission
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
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "files": {"type": "array", "items": {"type": "string"}}, "symbols": {"type": "array", "items": {"type": "string"}}, "depth": {"type": "integer"}}},
    },
    "verify": {
        "description": "Run real project checks and evaluate the Quality Gate. Only PASS is complete; evidence is saved under .neuroforge/evidence.",
        "inputSchema": {"type": "object", "properties": {"project": PROJECT_SCHEMA, "test_cmd": {"type": "string"}, "lint_cmd": {"type": "string"}, "url": {"type": "string"}, "label": {"type": "string"}, "auto_discover": {"type": "boolean"}}},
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
    folder = Path(project) / ".neuroforge" / "research"
    items: list[dict[str, str]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            if query and query.lower() not in text.lower():
                continue
            items.append({"title": path.stem, "path": str(path), "excerpt": " ".join(text.split())[:400]})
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
        )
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
    method = str(message.get("method") or "")
    msg_id = message.get("id")
    params = message.get("params") or {}
    if method == "notifications/initialized" or (method.startswith("notifications/") and msg_id is None):
        return None
    if method == "initialize":
        return _respond(
            msg_id,
            {
                "protocolVersion": params.get("protocolVersion") or "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "neuroforge", "version": __version__},
                "instructions": "NeuroForge v2 (ICM workspace). Start with plan or analyze; read the returned route cards; only verify PASS counts as complete.",
            },
        )
    if method == "ping":
        return _respond(msg_id, {})
    if method == "tools/list":
        tools = [{"name": name, "description": schema["description"], "inputSchema": schema["inputSchema"]} for name, schema in TOOL_SCHEMAS.items()]
        return _respond(msg_id, {"tools": tools})
    if method == "tools/call":
        name = str(params.get("name") or "")
        if name not in TOOL_SCHEMAS:
            return _respond(msg_id, error={"code": -32602, "message": f"Unknown tool: {name}"})
        try:
            output = call_tool(name, params.get("arguments") or {}, default_project)
            text = json.dumps(output, ensure_ascii=False, indent=2)
            return _respond(msg_id, {"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as exc:
            return _respond(msg_id, {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
    if msg_id is None:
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
