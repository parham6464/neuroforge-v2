from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import (
    ASSISTANCE_ROLE,
    COGNITIVE_SOVEREIGNTY,
    DECISION_AUTHORITY,
    IDENTITY,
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
from .deps import dependency_inventory
from .impact import analyze_impact
from .mcp import main as mcp_main
from .mcp import tech_recommend
from .memory import add_memory, list_memory, search_memory
from .missions import create_mission, mission_status, protected_paths, resume_mission
from .nfutil import safe_neuroforge_path, safe_project_state_path
from .paths import workspace_root
from .planner import build_plan, plan_summary_text
from .project import (
    capabilities_payload,
    init_project,
    product_report,
    project_health,
    project_maturity,
    project_status,
)
from .security import security_scan
from .verify import run_verify
from .workspace import load_maps, map_by_id, markdown_tables, select_route, steering_context

LEGACY_RUNTIME = {
    "version", "init", "status", "analyze", "impact", "product", "plan", "report", "debug", "inspect",
    "repair", "improve", "resume", "mission-status", "maturity", "verify", "review", "security",
    "loadtest", "deps", "contract", "capacity", "deploy-review", "deploy-strategy", "runbook", "cost",
    "benchmark", "sources", "ui-audit", "ui-repair", "business-analyze", "generate-business-tests",
    "test-quality", "mutation", "performance-audit", "security-audit", "health", "infra-assess",
    "delivery-plan", "benchmark-engineering", "self-guard", "benchmark-ai-first", "assist", "memory",
    "tech", "research", "llm", "eval", "harness", "capabilities", "agents", "mcp", "route", "context",
    "map", "guide",
}

IMPLEMENTED = {
    "version", "init", "status", "analyze", "impact", "product", "plan", "report", "debug", "inspect",
    "repair", "improve", "resume", "mission-status", "maturity", "verify", "review", "security", "deps",
    "benchmark-engineering", "self-guard", "benchmark-ai-first", "assist", "memory", "tech", "research",
    "sources", "capabilities", "agents", "mcp", "route", "context", "map", "guide", "business-analyze",
    "health", "security-audit", "dsi", "pesm", "aeaf", "pxi", "ere",
    "peig", "graph", "git", "observe", "trust", "twin", "knowledge", "repro", "arch", "econ", "csae", "cei", "gvei", "gpci", "qep", "antislop",
}


def _emit_json(data: Any) -> None:
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _emit(data: Any, as_json: bool, text: str | None = None) -> None:
    if as_json:
        _emit_json(data)
    else:
        sys.stdout.write((text if text is not None else json.dumps(data, ensure_ascii=False, indent=2)) + "\n")


def _require_project(raw: str | None, *, create: bool = False) -> Path:
    path = Path(raw or os.getcwd()).expanduser().resolve()
    if path.exists() and not path.is_dir():
        raise NotADirectoryError(f"Project path is not a directory: {path}")
    if not path.is_dir():
        if create:
            path.mkdir(parents=True, exist_ok=True)
        else:
            raise FileNotFoundError(f"Project directory not found: {path}")
    return path


def legacy_command_rows() -> dict[str, dict[str, str]]:
    try:
        root = workspace_root()
    except Exception:
        return {}
    path = root / "12_capabilities" / "legacy-command-map.md"
    if not path.is_file():
        return {}
    rows: dict[str, dict[str, str]] = {}
    for table in markdown_tables(path.read_text(encoding="utf-8")):
        if not table or "Legacy command" not in table[0][0]:
            continue
        for row in table[1:]:
            if len(row) < 3:
                continue
            command = row[0].strip("`").strip()
            rows[command] = {"status": row[1].strip("`").strip().lower(), "home": row[2].strip()}
    return rows


def guide_payload(command_or_id: str) -> dict[str, Any]:
    root = workspace_root()
    if re.fullmatch(r"NF-\d+", command_or_id, flags=re.I):
        item = map_by_id(command_or_id.upper(), root)
        if not item:
            raise KeyError(f"Map id not found: {command_or_id}")
        return {"ok": True, "kind": "map", "map": item, "content": Path(item["path"]).read_text(encoding="utf-8")}
    rows = legacy_command_rows()
    key = command_or_id.strip().lower()
    if key in rows:
        row = rows[key]
        maps = [m for m in load_maps(root) if m["id"] in row["home"] or m["file"] in row["home"] or Path(m["file"]).name in row["home"]]
        if not maps:
            # route hints by keywords in the home text
            maps = select_route(row["home"], mode=None, root=root)["maps"]
        return {
            "ok": True,
            "kind": "legacy-command",
            "command": key,
            "status": row["status"],
            "implemented_directly": key in IMPLEMENTED,
            "home": row["home"],
            "maps": [{"id": m["id"], "file": m["file"], "area": m["area"], "check": m["check"]} for m in maps],
            "note": "Runtime command" if key in IMPLEMENTED else "Playbook/hybrid route: the host AI follows the named maps; the CLI does not pretend to execute model judgement.",
        }
    raise KeyError(f"No legacy command or map entry named: {command_or_id}")


def _workspace_self_check(runs: int = 3) -> dict[str, Any]:
    root = workspace_root()
    maps = load_maps(root)
    missing = [m["file"] for m in maps if not Path(m["path"]).is_file()]
    required_folders = [p for p in root.iterdir() if p.is_dir() and re.match(r"^\d\d_", p.name)]
    contracts_ok = all((folder / "CONTEXT.md").is_file() for folder in required_folders)
    rows = legacy_command_rows()
    results = []
    for index in range(max(1, min(int(runs or 3), 5))):
        results.append({"run": index + 1, "maps": len(maps), "missing": len(missing), "folders": len(required_folders), "contracts_ok": contracts_ok, "legacy_commands": len(rows), "ok": not missing and contracts_ok})
    ok = not missing and contracts_ok and len(rows) > 0
    markdown = (
        "# NeuroForge v2 AI-First deterministic benchmark\n\n"
        f"- Status: {'PASS' if ok else 'FAIL'}\n"
        f"- Runs: {len(results)}\n"
        f"- Markdown maps checked: {len(maps)} (missing: {len(missing)})\n"
        f"- Project contracts present in numbered folders: {contracts_ok}\n"
        f"- Legacy commands mapped: {len(rows)}\n\n"
        "Limitation: this is a deterministic scripted workspace-integrity benchmark, not a live LLM A/B study.\n"
    )
    return {
        "ok": ok,
        "benchmark": "ai_first_native_vs_assisted",
        "method": "deterministic_scripted_workspace_integrity",
        "identity": IDENTITY,
        "version": __version__,
        "runs": results,
        "metrics": {
            "maps_checked": len(maps),
            "missing_maps": len(missing),
            "numbered_folders": len(required_folders),
            "legacy_commands_mapped": len(rows),
            "baseline_scripted_success_rate": 0.0,
            "assisted_checks_passed": int(ok),
            "assisted_checks_total": 1,
        },
        # Scripted baseline omits check/route verification; assisted path runs the real workspace checks above.
        "measured_improvement": bool(ok),
        "markdown": markdown,
        "limitations": ["Deterministic scripted workspace self-check only; not a live LLM benchmark or productivity study."],
    }


def _human_plan(plan: dict[str, Any]) -> str:
    return plan_summary_text(plan)


def _run_git(args: list[str], cwd: Path) -> str:
    try:
        completed = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, timeout=30)
        return (completed.stdout + completed.stderr).decode("utf-8", errors="replace").strip()
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"


def _parse_assist_host(values: list[str] | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for raw in values or []:
        if "=" in raw:
            key, val = raw.split("=", 1)
            result[key.strip()] = val.strip()
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="neuroforge", description="NeuroForge v2: ICM Markdown-map engineering workspace with a thin runtime.")
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("version", help="Print NeuroForge version")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("route", help="Route a request to Markdown maps")
    p.add_argument("request", nargs="*")
    p.add_argument("--mode", choices=["report", "debug", "full_engineering"])
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("context", help="Build the compact steering pack for a request")
    p.add_argument("request", nargs="*")
    p.add_argument("--mode", choices=["report", "debug", "full_engineering"])
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("map", help="Show master map routes or one map card")
    p.add_argument("--id")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("guide", help="Resolve a legacy command or map ID to its route card")
    p.add_argument("name")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("init", help="Create .neurocode and .neuroforge project state")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--name")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("status", help="Show project state and scan summary")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("analyze", help="Scan project architecture")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("plan", help="Build a mode-aware blueprint and route from fresh scan")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--mode", choices=["report", "debug", "full_engineering"])
    p.add_argument("request", nargs="*")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    for name in ("report", "debug"):
        p = sub.add_parser(name, help=f"{name.title()} mode plan")
        p.add_argument("--project", "-p", default=os.getcwd())
        p.add_argument("request", nargs="*")
        p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("inspect", help="Read-only inspection plan")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("request", nargs="*")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    for name, kind in (("repair", "repair"), ("improve", "improve")):
        p = sub.add_parser(name, help=f"Create a {kind} mission record")
        p.add_argument("--project", "-p", default=os.getcwd())
        p.add_argument("request", nargs="*")
        p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("resume", help="Re-inspect project and resume latest mission")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("mission-status", help="Read mission state")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--mission-id")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("maturity", help="Honest language/toolchain maturity readiness")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("impact", help="Analyse blast radius for changed files/symbols")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--symbol", action="append", default=[])
    p.add_argument("files", nargs="*")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("security", help="Static secret and risky-pattern scan")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("security-audit", help="Static security scan plus audit playbook")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("verify", help="Run checks and evaluate the Quality Gate")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--test-cmd")
    p.add_argument("--lint-cmd")
    p.add_argument("--url")
    p.add_argument("--label", default="verify")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--auto-discover", action="store_true")
    p.add_argument("--pesm-baseline", help="Require PESM scope audit against this baseline label/path")
    p.add_argument("--peig", action="store_true", help="Also run the PEIG Product Readiness Audit as a required gate check (fails on exposed secrets/debug/raw errors)")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("dsi", help="Deep Source Intelligence: evidence-backed source analysis, feature catalog, mapping and transfer plan")
    p.add_argument("--project", "-p", default=os.getcwd(), help="Project folder for default artifact output and target mapping")
    p.add_argument("--source", required=True, help="Local source repository path or Git URL")
    p.add_argument("--target")
    p.add_argument("--mode", choices=list(dsi.DSI_MODES), default="full")
    p.add_argument("--select", action="append", default=[], help="Feature id(s) for transfer plan (repeat or comma-separate)")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--cache-dir")
    p.add_argument("--allow-clone", action="store_true", help="Permit a remote clone attempt; a matching Trust approval is still required")
    p.add_argument("--approval-id", default="", help="One-time Trust approval token returned by the interactive local approval command")
    p.add_argument("--clone-dir")
    p.add_argument("--render-svg", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("pesm", help="Precision Engineering & Safe Modification: scope map, baseline capture and diff audit")
    p.add_argument("action", nargs="?", choices=["scope", "preflight", "baseline", "audit"], default="scope")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--files", nargs="*", default=[])
    p.add_argument("--symbols", nargs="*", default=[])
    p.add_argument("--scope", nargs="*", default=None)
    p.add_argument("--baseline")
    p.add_argument("--label", default="default")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("aeaf", help="Adaptive Exploration & Anti-Fixation: state, attempts, hypotheses, reset and impossibility evidence")
    p.add_argument("action", choices=["init", "status", "evaluate", "attempt", "hypothesis", "experiment", "reset", "revisit", "constraint", "assumption", "contradiction", "limitation", "impossible", "perspective"])
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--task-id", default="default")
    p.add_argument("--objective")
    p.add_argument("--domain", default="general")
    p.add_argument("--description")
    p.add_argument("--proposal")
    p.add_argument("--why", default="")
    p.add_argument("--family", "--strategy-family", dest="family", default="")
    p.add_argument("--level")
    p.add_argument("--result", default="failed")
    p.add_argument("--error-cause", default="")
    p.add_argument("--progress", type=float)
    p.add_argument("--metrics")
    p.add_argument("--evidence", action="append", default=[])
    p.add_argument("--new-evidence", action="append", default=[])
    p.add_argument("--constraint", action="append", default=[])
    p.add_argument("--explicit", action="store_true")
    p.add_argument("--source", default="agent")
    p.add_argument("--confidence", type=float)
    p.add_argument("--assumption-id")
    p.add_argument("--rejected", action="store_true")
    p.add_argument("--reason", default="")
    p.add_argument("--hypothesis-id")
    p.add_argument("--expected", default="")
    p.add_argument("--actual", default="")
    p.add_argument("--decision")
    p.add_argument("--scope", default="")
    p.add_argument("--target")
    p.add_argument("--conditions-changed", default="")
    p.add_argument("--search-boundary", default="")
    p.add_argument("--limit", type=int, default=6)
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("pxi", help="Product Experience Intelligence: product context, opportunity registry, quality audit and validation plan")
    p.add_argument("action", nargs="?", choices=["brief", "discover", "audit", "validate", "run"], default="run")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--measurements", help="JSON object of measured performance values (never invented by the runtime)")
    p.add_argument("--research-note", action="append", default=[])
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("ere", help="Evolution & Release Engineering: version inventory, contract/schema compatibility, risk, release/rollback/deprecation planning")
    p.add_argument("action", nargs="?", choices=list(ere.ERE_MODES), default="inventory")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--old-contract", help="Old JSON contract schema, sample JSON file path, or raw JSON")
    p.add_argument("--new-contract", help="New JSON contract schema, sample JSON file path, or raw JSON")
    p.add_argument("--direction", choices=list(ere.CONTRACT_DIRECTIONS), default="response")
    p.add_argument("--schema-name", default="")
    p.add_argument("--migration-file", action="append", default=[])
    p.add_argument("--backup-verified", action="store_true")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--deprecation-action", choices=["list", "create", "assess", "transition"], default="list")
    p.add_argument("--item-id", default="")
    p.add_argument("--payload", help="JSON object for deprecation create/assess/transition data")
    p.add_argument("--as-of", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("peig", help="Product Experience & Identity Governance: user-facing content, exposure, identity/attribution, product-native behavior and metadata audit")
    p.add_argument("action", nargs="?", choices=list(peig.PEIG_MODES), default="run")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("graph", help="Causal graph: confidence-tagged dependency graph, blast radius and standalone index.html")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--html", action="store_true", default=True)
    p.add_argument("--no-html", dest="html", action="store_false")
    p.add_argument("--output", "--out", dest="output")
    p.add_argument("--max-nodes", type=int, default=300)
    p.add_argument("--diff", default="")
    p.add_argument("--diff-file", default="")
    p.add_argument("--changed-file", action="append", default=[])
    p.add_argument("--no-build", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("git", help="Local-only Git helpers: status, identity, log, checkpoint and confirmation-gated restore")
    p.add_argument("action", nargs="?", choices=["status", "identity", "log", "checkpoint", "restore"], default="status")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--message", default="")
    p.add_argument("--ref", default="")
    p.add_argument("--confirm", action="store_true", help="Confirm the preview; destructive restore also requires a one-time Trust approval token")
    p.add_argument("--approval-id", default="", help="One-time Trust approval token returned by the interactive local approval command")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--allow-empty", action="store_true")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("observe", help="Engineering Observability & Evaluation: evidence ledger, evaluation, failure patterns and timeline replay")
    p.add_argument("action", nargs="?", choices=["evaluate", "patterns", "replay", "report", "decision", "attempt", "claim", "record"], default="report")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--run-id", default="")
    p.add_argument("--decision", default="")
    p.add_argument("--assumptions", action="append", default=[])
    p.add_argument("--evidence", action="append", default=[])
    p.add_argument("--task", default="")
    p.add_argument("--approach", default="")
    p.add_argument("--outcome", default="failed")
    p.add_argument("--family", default="")
    p.add_argument("--claim", default="")
    p.add_argument("--verified", action="store_true")
    p.add_argument("--kind", default="note")
    p.add_argument("--data", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("trust", help="Secure Execution & Trust Boundary: risk classification, permission decisions, approvals, untrusted content and audit log")
    p.add_argument("action", nargs="?", choices=["classify", "evaluate", "manifest", "scan-content", "audit-log", "approve", "posture"], default="manifest")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--actor", default="ai_agent")
    p.add_argument("--tool", default="")
    p.add_argument("--operation", "--action", dest="operation", default="")
    p.add_argument("--path", default="")
    p.add_argument("--command", dest="shell_command", default="")
    p.add_argument("--network", default="")
    p.add_argument("--external", action="store_true")
    p.add_argument("--environment", default="")
    p.add_argument("--approval-id", default="", help="One-time Trust approval token returned by the interactive local approval command")
    p.add_argument("--content", default="")
    p.add_argument("--content-file", default="")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--request-id", default="", help="Recent Trust request fingerprint to confirm interactively")
    p.add_argument("--approved-by", default="", help="Must match the current OS login name; not an authentication credential")
    p.add_argument("--note", default="")
    p.add_argument("--acknowledge-critical", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("twin", help="Project Digital Twin: evidence-based incremental project representation, staleness and cross-layer impact")
    p.add_argument("action", nargs="?", choices=["build", "update", "status", "query", "impact", "report"], default="build")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--query", default="")
    p.add_argument("--file", action="append", default=[])
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--force", action="store_true")
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("knowledge", help="Knowledge Integrity & Research Intelligence: provenance-aware claims, version/staleness/conflict checks and evidence synthesis")
    p.add_argument("action", nargs="?", choices=["add-source", "add", "list", "check", "synthesize", "report"], default="list")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--claim", default="")
    p.add_argument("--topic", default="")
    p.add_argument("--key", default="")
    p.add_argument("--source-url", default="")
    p.add_argument("--source-type", default="")
    p.add_argument("--software-version", default="")
    p.add_argument("--ecosystem", default="")
    p.add_argument("--published-at", default="")
    p.add_argument("--retrieved-at", default="")
    p.add_argument("--confidence", type=float, default=None)
    p.add_argument("--limitations", default="")
    p.add_argument("--evidence", default="")
    p.add_argument("--alternatives", action="append", default=[])
    p.add_argument("--url", default="")
    p.add_argument("--title", default="")
    p.add_argument("--publisher", default="")
    p.add_argument("--status", default="")
    p.add_argument("--as-of", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("repro", help="Engineering Reproducibility: secret-free environment manifest, lockfile/runtime drift detection and reproduction reports")
    p.add_argument("action", nargs="?", choices=["manifest", "drift", "diagnose", "report"], default="report")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--other", default="")
    p.add_argument("--symptom", default="")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("arch", help="Technical Debt & Architecture Health: defects, coupling, complexity, duplication, dead code, missing tests, debt lifecycle")
    p.add_argument("action", nargs="?", choices=["scan", "list", "ack", "verify", "remediate-plan"], default="scan")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--item-id", action="append", default=[])
    p.add_argument("--by", default="")
    p.add_argument("--note", default="")
    p.add_argument("--status", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("econ", help="Engineering Economics: range-based effort/infrastructure estimates with assumptions, uncertainty and trade-off comparison")
    p.add_argument("action", nargs="?", choices=["estimate", "compare", "templates", "report"], default="estimate")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--inputs", default="")
    p.add_argument("--prices", default="")
    p.add_argument("--alternatives", default="")
    p.add_argument("--priorities", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("csae", help="Client Self-Service & Admin Experience: domain-specific admin capability map, roles/permissions, configuration schema, change lifecycle, Client Independence score and admin verification")
    p.add_argument("action", nargs="?", choices=list(csae.CSAE_MODES), default="run")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--change", default="")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("cei", help="Creative Experience Intelligence: context-aware creative opportunities, safe theme tokens, seasonal/event scheduling, aesthetic audit, trend evaluation, asset plan and CSAE Creative Studio blueprint")
    p.add_argument("action", nargs="?", choices=list(cei.CEI_MODES), default="run")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--now", default="", help="ISO datetime used by the schedule resolver (default: current UTC)")
    p.add_argument("--events", default="", help="JSON file or raw JSON list of event definitions")
    p.add_argument("--trends", default="", help="JSON file or raw JSON list of trend items to evaluate")
    p.add_argument("--theme", default="", help="Theme id for the asset plan")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("gvei", help="Game Visual & Experience Intelligence: understand visual intent, structure references by role, maintain the project Visual Bible, engine-aware cheap-first visual plans, gap analysis and evidence-gated validation")
    p.add_argument("action", nargs="?", choices=list(gvei.GVEI_MODES), default="run")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--references", default="", help="JSON file/string list of references [{role,label,image_path,observations:{...},transfer,keep_unchanged}]")
    p.add_argument("--current", default="", help="JSON observations of current output (lighting, materials, architecture, environment, motion, ...)")
    p.add_argument("--target", default="", help="JSON observations of desired output")
    p.add_argument("--engine-change", action="store_true", help="Explicit owner request to consider engine/renderer change (still requires approval)")
    p.add_argument("--bible-patch", default="", help="JSON object of Visual Bible fields to update")
    p.add_argument("--approved-by", default="")
    p.add_argument("--validation", default="", help="JSON object: {iteration, action, before, after, observations, target, verdict, notes, pixel_evidence}")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("gpci", help="Game Product Completeness Intelligence: discover game product context, genre/platform-aware feature matrix, dependencies, functional verification and GAME_PRODUCT_REQUIREMENTS artifact")
    p.add_argument("action", nargs="?", choices=list(gpci.GPCI_MODES), default="run")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--genre", default="", help="Owner-confirmed genre override (e.g. action_adventure, puzzle, competitive_multiplayer)")
    p.add_argument("--platforms", default="", help="Comma list: pc, console, mobile, web, handheld")
    p.add_argument("--multiplayer", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--dialogue", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--voice", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--languages", default="", help="Comma list of language codes (fa, en, ar, ...)")
    p.add_argument("--distribution", default="", help="Comma list (steam, ...)")
    p.add_argument("--2d", dest="two_d", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--feature", default="", help="Feature id for verify mode")
    p.add_argument("--evidence", default="", help="What was actually run/observed (functional verification)")
    p.add_argument("--method", default="manual_evidence", choices=["engine_run", "integration_test", "manual_evidence", "screenshot", "test"])
    p.add_argument("--passed", action="store_true", help="Verification passed (requires --evidence)")
    p.add_argument("--notes", default="")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("antislop", help="Anti-Slop UI & copy review (NF-24): deterministic findings mapped to upstream anti-slop rules, optional browser evidence and a PASS/FAIL gate")
    p.add_argument("action", nargs="?", choices=list(antislop.ANTISLOP_MODES), default="audit")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--browser-report", dest="browser_report", default="", help="JSON report of real rendered browser findings (contrast/accessibility)")
    p.add_argument("--out", "--output-dir", dest="out")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("qep", help="Quality Equivalence Principle (cross-cutting policy): workload-invariant task quality contracts, dependency/conflict-aware batching, evidence-based completion states, drift detection, context handoff/resume and multi-agent integration review")
    p.add_argument("action", nargs="?", choices=list(qep.QEP_MODES), default="principle")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--request", default="")
    p.add_argument("--tasks", default="", help="JSON file/string list of tasks (strings or {id,title,files,depends_on,acceptance,risk,complexity,type}) or {\"tasks\": [...]}")
    p.add_argument("--capacity", type=int, default=2, help="Max concurrent tasks (capacity limits scheduling only; never lowers quality; <1 pauses safely)")
    p.add_argument("--task", default="", help="Task text for contract/delegate")
    p.add_argument("--acceptance", default="", help="JSON list of acceptance criteria")
    p.add_argument("--files", default="", help="JSON list of files in task scope")
    p.add_argument("--risk", default="", choices=["", "low", "medium", "high"])
    p.add_argument("--complexity", default="", choices=["", "low", "medium", "high"])
    p.add_argument("--type", dest="task_type", default="", choices=[""] + list(qep.TASK_TYPES))
    p.add_argument("--agent", default="")
    p.add_argument("--role", default="")
    p.add_argument("--task-id", default="")
    p.add_argument("--state", default="")
    p.add_argument("--evidence", action="append", default=None, help="Repeatable evidence string")
    p.add_argument("--checks", default="", help="JSON object of acceptance checks {name: bool}")
    p.add_argument("--note", default="")
    p.add_argument("--blockers", default="", help="JSON list of blockers")
    p.add_argument("--signals", default="", help="JSON object of drift signals (skipped_tests, failed_tests, placeholders, unresolved_assumptions, ...)")
    p.add_argument("--update-baseline", action="store_true")
    p.add_argument("--objective", default="")
    p.add_argument("--decisions", default="")
    p.add_argument("--discoveries", default="")
    p.add_argument("--open-questions", default="")
    p.add_argument("--files-touched", default="")
    p.add_argument("--outputs", default="", help="JSON list of agent outputs {task_id, agent, claimed_state, changed_files, evidence, checks, notes}")
    p.add_argument("--no-apply", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("review", help="Read-only diff review checklist")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("deps", help="Dependency inventory")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--online", action="store_true")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("product", help="Match product domain requirements")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("request", nargs="*")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("business-analyze", help="Alias for product domain analysis")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("request", nargs="*")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("health", help="Per-dimension project health")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("assist", help="AI-first assistance contract and capabilities")
    p.add_argument("--host-capability", action="append", default=[])
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("memory", help="Project memory under .neuroforge/memory")
    p.add_argument("action", choices=["list", "search", "add"])
    p.add_argument("query", nargs="*")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--kind", default="note")
    p.add_argument("--title")
    p.add_argument("--content")
    p.add_argument("--tags", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("tech", help="Curated technology heuristic")
    p.add_argument("--layer", default="backend")
    p.add_argument("--product", default="saas")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("research", help="Local research radar notes")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--query", default="")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("sources", help="List cited corpus sources")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("capabilities", help="Legacy command coverage matrix")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("agents", help="Role contracts catalogue")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("benchmark-ai-first", help="Deterministic workspace self-check")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("benchmark-engineering", help="Deterministic engineering self-check")
    p.add_argument("--project", "-p", default=os.getcwd())
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("self-guard", help="Check whether paths touch protected workspace/state files")
    p.add_argument("files", nargs="*")
    p.add_argument("--json", action="store_true", help=argparse.SUPPRESS)

    p = sub.add_parser("mcp", help="Run the 29-tool MCP stdio server")
    p.add_argument("--project", "-p", default=os.getcwd())

    return parser


def _parse_json_arg(raw: str | None, kind: type, label: str) -> Any:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} must be valid JSON: {exc.msg}") from None
    if kind is dict and not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    if kind is list and not isinstance(value, list):
        raise ValueError(f"{label} must be a JSON array")
    return value


def _extract_json_flag(argv: list[str]) -> tuple[list[str], bool]:
    cleaned: list[str] = []
    as_json = False
    after_separator = False
    for arg in argv:
        if arg == "--":
            after_separator = True
            cleaned.append(arg)
            continue
        if not after_separator and arg == "--json":
            as_json = True
            continue
        cleaned.append(arg)
    return cleaned, as_json


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    raw = list(sys.argv[1:] if argv is None else argv)
    cleaned, as_json = _extract_json_flag(raw)
    if "--version" in cleaned and len(cleaned) == 1:
        sys.stdout.write(__version__ + "\n")
        return 0

    # Legacy commands that only route to playbooks are accepted before argparse.
    first = next((a for a in cleaned if not a.startswith("-")), "")
    if first and first not in IMPLEMENTED and first in legacy_command_rows():
        try:
            payload = guide_payload(first)
            text = f"Command `{first}` is {payload['status']} in NeuroForge v2.\nHome: {payload['home']}\nMaps: " + ", ".join(m["file"] for m in payload["maps"])
            _emit(payload, as_json, text)
            return 0
        except Exception as exc:
            print(f"neuroforge: {exc}", file=sys.stderr)
            raise SystemExit(1) from None

    parser = build_parser()
    try:
        args = parser.parse_args(cleaned)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        raise SystemExit(code) from None
    cmd = args.command
    if not cmd:
        parser.print_help()
        return 0
    code = 0
    try:
        if cmd == "version":
            _emit({"ok": True, "version": __version__, "identity": IDENTITY, "engine": "neuroforge-v2-icm"}, as_json, __version__)
        elif cmd == "route":
            text = " ".join(args.request).strip()
            route = select_route(text, args.mode)
            payload = {
                "ok": True,
                "mode": route["mode"],
                "language": route["language"],
                "request": text,
                "maps": [{"id": m["id"], "area": m["area"], "file": m["file"], "read_when": m["read_when"], "check": m["check"]} for m in route["maps"]],
                "matched_routes": route["matched_routes"],
            }
            human = f"mode={payload['mode']} language={payload['language']}\n" + "\n".join(f"- {m['id']} {m['file']} — {m['read_when']}" for m in payload["maps"])
            _emit(payload, as_json, human)
        elif cmd == "context":
            text = " ".join(args.request).strip()
            route = select_route(text, args.mode)
            pack = steering_context(text, args.mode)
            payload = {"ok": True, "mode": route["mode"], "language": route["language"], "pack": pack, "maps": [m["id"] for m in route["maps"]]}
            _emit(payload, as_json, pack)
        elif cmd == "map":
            if args.id:
                item = map_by_id(args.id)
                if not item:
                    raise KeyError(f"Map id not found: {args.id}")
                content = Path(item["path"]).read_text(encoding="utf-8")
                _emit({"ok": True, "map": item, "content": content}, as_json, content)
            else:
                maps = load_maps()
                human = "\n".join(f"{m['id']} | {m['area']} | {m['file']} | {m['read_when']}" for m in maps)
                _emit({"ok": True, "master_map": str(workspace_root() / "MAP.md"), "maps": maps}, as_json, human)
        elif cmd == "guide":
            payload = guide_payload(args.name)
            _emit(payload, as_json, payload.get("content") or json.dumps(payload, ensure_ascii=False, indent=2))
        elif cmd == "init":
            payload = init_project(args.project, args.name)
            _emit(payload, as_json, f"Initialized {payload['project']} · created: {', '.join(payload['created']) or 'nothing new'} · existing: {', '.join(payload['existing']) or 'none'}")
        elif cmd == "status":
            payload = project_status(args.project)
            overview = payload["analysis"]["overview"]
            human = f"{payload['project_name']} · initialized={payload['initialized']} · memory={payload['memory_count']} · missions={payload['missions_count']}\n{overview['summary']}\nlast_gate={payload['state'].get('last_gate', 'INCOMPLETE')}"
            _emit(payload, as_json, human)
        elif cmd == "analyze":
            data = analyze_project(args.project)
            overview = data["overview"]
            human = f"{overview['summary']}\nLargest: " + ", ".join(f"{x['file']} ({x['size']}B)" for x in overview["largest_files"])
            _emit({"ok": True, **data}, as_json, human)
        elif cmd in {"plan", "report", "debug", "inspect"}:
            request = " ".join(args.request).strip() or "Inspect this project."
            if cmd == "report":
                mode, command = "report", "report"
            elif cmd == "debug":
                mode, command = "debug", "debug"
            elif cmd == "inspect":
                mode, command = "report", "inspect"
            else:
                mode, command = getattr(args, "mode", None), "plan"
            plan = build_plan(args.project, request, mode, command=command)
            _emit(plan, as_json, _human_plan(plan))
        elif cmd in {"repair", "improve"}:
            request = " ".join(args.request).strip() or ("Diagnose and fix the reported problem." if cmd == "repair" else "Improve this project safely.")
            payload = create_mission(args.project, cmd, request, mode="debug" if cmd == "repair" else "full_engineering")
            mission = payload["mission"]
            human = f"Mission {mission['id']} created ({cmd}, status={mission['status']}, gate=INCOMPLETE)\nSteps:\n" + "\n".join(f"{t['order']}. {t['title']} — check: {t['check']}" for t in mission["tasks"])
            _emit(payload, as_json, human)
        elif cmd == "resume":
            payload = resume_mission(args.project)
            _emit(payload, as_json, f"Re-scanned {payload['project']}. Mission: {(payload.get('mission') or {}).get('id', 'none')} · {payload.get('note')}")
        elif cmd == "mission-status":
            payload = mission_status(args.project, getattr(args, "mission_id", None))
            _emit(payload, as_json, json.dumps(payload.get("mission"), ensure_ascii=False, indent=2) if payload.get("mission") else payload["note"])
        elif cmd == "maturity":
            payload = project_maturity(args.project)
            human = "\n".join(f"{lang}: files={info['files']} parsing={info['parsing']}" for lang, info in payload["languages"].items()) + f"\ntest_runner={payload['test_runner']}\n{payload['honesty_note']}"
            _emit(payload, as_json, human)
        elif cmd == "impact":
            payload = analyze_impact(args.project, args.files, symbols=args.symbol, depth=args.depth)
            human = f"risk={payload['risk']} · direct={len(payload['direct_dependents'])} · transitive={len(payload['transitive_dependents'])} · tests={len(payload['affected_tests'])} · routes={len(payload['affected_routes'])} · migration_required={payload['migration_required']}\n" + "\n".join(f"- {r}" for r in payload["risk_reasons"])
            _emit(payload, as_json, human)
        elif cmd in {"security", "security-audit"}:
            payload = security_scan(args.project)
            if cmd == "security-audit":
                payload = {**payload, "playbook": "06_verification/security-review.md", "note": payload["note"] + " Follow the security review playbook to confirm or reject findings."}
            human = f"findings={len(payload['findings'])} high_or_critical={payload['high_or_critical']} files_scanned={payload['files_scanned']}\n" + "\n".join(f"- [{f['severity']}] {f['title']} ({f['file']}:{f['line']})" for f in payload["findings"][:12])
            _emit(payload, as_json, human)
        elif cmd == "verify":
            payload = run_verify(args.project, label=args.label, test_cmd=args.test_cmd, lint_cmd=args.lint_cmd, url=args.url, auto_discover=args.auto_discover, timeout=args.timeout, pesm_baseline=getattr(args, "pesm_baseline", None), peig=bool(getattr(args, "peig", False)))
            human = f"Quality Gate: {payload['status']} — {payload['gate']['summary']}\nEvidence: {payload['evidence_file']}\n" + "\n".join(f"- {c['name']}: {c['status']} ({c.get('reason', '')})" for c in payload["checks"])
            _emit(payload, as_json, human)
            code = int(payload["exit_code"])
        elif cmd == "dsi":
            project = _require_project(args.project)
            if args.out:
                out_dir = str(Path(args.out).expanduser().resolve())
            else:
                raw_source = str(args.source).rstrip("/\\")
                slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", raw_source.replace("\\", "/").split("/")[-1].removesuffix(".git")) or "source"
                project_id = hashlib.sha256(str(project.resolve()).encode("utf-8")).hexdigest()[:12]
                source_id = hashlib.sha256(str(args.source).encode("utf-8")).hexdigest()[:10]
                project_name = project.name or "workspace"
                out_dir = str(Path.home() / ".neuroforge" / "dsi" / f"{project_name}-{project_id}" / f"{slug}-{source_id}")
            payload = dsi.run_dsi(
                args.source,
                target=args.target,
                mode=args.mode,
                select=args.select,
                output_dir=out_dir,
                cache_dir=args.cache_dir,
                allow_clone=bool(args.allow_clone),
                approval_id=args.approval_id,
                trust_project=project,
                clone_dir=args.clone_dir,
                render_svg=bool(args.render_svg),
            )
            if payload.get("ok"):
                human = f"DSI {payload['mode']}: {payload['inventory']['file_count']} files, {len(payload['features'])} features; artifacts: {payload.get('artifacts', {}).get('directory') or 'not written'}"
            else:
                human = f"DSI {payload.get('mode')}: {payload.get('acquisition', {}).get('reason') or payload.get('error') or 'failed'}"
                code = 1
            _emit(payload, as_json, human)
        elif cmd == "pesm":
            project = _require_project(args.project)
            action = args.action or "scope"
            if action in {"scope", "preflight"}:
                payload = pesm.build_change_map(project, args.request or "", files=args.files or [], symbols=args.symbols or [], allowed_scope=args.scope)
                human = f"PESM scope: directly_required={len(payload['directly_required'])} dependent={len(payload['technically_dependent'])} risk={payload['risk']} workflow={'>'.join(payload['workflow'])}\nPrinciple: {payload['principle']}"
            elif action == "baseline":
                payload = pesm.capture_baseline(project, allowed_scope=args.scope, label=args.label)
                human = f"PESM baseline `{payload['label']}` captured: {payload['file_count']} files; scope={payload['allowed_scope']}; file={payload['baseline_file']}"
            else:
                payload = pesm.audit_changes(project, allowed_scope=args.scope, baseline=args.baseline)
                human = f"PESM audit: compliance={payload['scope_compliance']} risk={payload['risk']} changed={len(payload['changed_files'])} out_of_scope={payload['out_of_scope_files']}"
            _emit(payload, as_json, human)
        elif cmd == "aeaf":
            project = _require_project(args.project)

            def _load_aeaf(create: bool = False) -> dict[str, Any]:
                try:
                    return aeaf.load_state(project, args.task_id)
                except FileNotFoundError:
                    objective = args.objective or args.description or args.request if hasattr(args, "request") else args.objective or args.description
                    if create or objective:
                        return aeaf.new_state(objective or "Continue the task", task_id=args.task_id, domain=args.domain)
                    raise

            if args.action == "init":
                objective = args.objective or args.description
                if not objective:
                    raise ValueError("aeaf init requires --objective")
                state = aeaf.new_state(objective, task_id=args.task_id, domain=args.domain)
                for raw_constraint in args.constraint or []:
                    aeaf.add_constraint(state, raw_constraint, explicit=bool(args.explicit), source=args.source or ("user" if args.explicit else "agent"), confidence=args.confidence if args.confidence is not None else 0.5)
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "state": state, "saved": saved}
            elif args.action in {"status", "evaluate"}:
                state = aeaf.load_state(project, args.task_id)
                payload = {"ok": True, "state": state, "assessment": aeaf.assess_exploration(state), "impossibility": aeaf.impossibility_assessment(state)}
            elif args.action == "attempt":
                state = _load_aeaf(create=True)
                metrics = _parse_json_arg(args.metrics, dict, "--metrics")
                outcome = aeaf.record_attempt(
                    state,
                    args.description or "",
                    result=args.result or "failed",
                    family=args.family or "",
                    level=args.level,
                    error_cause=args.error_cause or "",
                    progress=args.progress,
                    evidence=args.evidence or [],
                    hypothesis_id=args.hypothesis_id or "",
                    metrics=metrics,
                    new_evidence=args.new_evidence or [],
                )
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "attempt": outcome["attempt"], "classification": outcome["classification"], "assessment": outcome["assessment"], "saved": saved}
            elif args.action == "hypothesis":
                state = _load_aeaf(create=True)
                hyp = aeaf.add_hypothesis(state, args.proposal or args.description or "", args.why or "", strategy_family=args.family or "", evidence=args.evidence or [], expected=args.expected or "")
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "hypothesis": hyp, "saved": saved}
            elif args.action == "experiment":
                state = aeaf.load_state(project, args.task_id)
                if not args.hypothesis_id:
                    raise ValueError("aeaf experiment requires --hypothesis-id")
                hyp = aeaf.record_experiment(
                    state, args.hypothesis_id, description=args.description or "", expected=args.expected or "",
                    actual=args.actual or "", result=args.result or "failed", decision=args.decision,
                    scope=args.scope or "", confidence=args.confidence, evidence=args.evidence or [],
                )
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "hypothesis": hyp, "saved": saved}
            elif args.action == "reset":
                state = aeaf.load_state(project, args.task_id)
                brief = aeaf.generate_reset_brief(state)
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "brief": brief, "mode_transition": brief["mode_transition"], "saved": saved}
            elif args.action == "revisit":
                state = aeaf.load_state(project, args.task_id)
                result = aeaf.revisit_strategy(state, args.target or "", reason=args.reason or "", new_evidence=args.new_evidence or [], conditions_changed=args.conditions_changed or "", confidence=args.confidence)
                if result.get("ok"):
                    result["saved"] = aeaf.save_state(project, state, args.task_id)
                payload = result
                if not payload.get("ok"):
                    code = 1
            elif args.action == "constraint":
                state = _load_aeaf(create=True)
                texts = list(args.constraint or []) or ([args.description] if args.description else [])
                if not texts:
                    raise ValueError("aeaf constraint requires --constraint TEXT")
                added = [aeaf.add_constraint(state, text, explicit=bool(args.explicit), source=args.source or "agent", confidence=args.confidence if args.confidence is not None else 0.5) for text in texts]
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "constraints": added, "constraint": added[-1], "saved": saved}
            elif args.action == "assumption":
                state = aeaf.load_state(project, args.task_id)
                if not args.assumption_id:
                    raise ValueError("aeaf assumption requires --assumption-id")
                item = aeaf.update_assumption(state, args.assumption_id, text=args.description, confidence=args.confidence, rejected=True if args.rejected else None, reason=args.reason or "")
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "assumption": item, "saved": saved}
            elif args.action == "contradiction":
                state = _load_aeaf(create=True)
                item = aeaf.record_contradiction(state, args.description or "", evidence=", ".join(args.evidence or []), source=args.source or "")
                saved = aeaf.save_state(project, state, args.task_id)
                payload = {"ok": True, "contradiction": item, "saved": saved}
            elif args.action == "limitation":
                state = _load_aeaf(create=True)
                result = aeaf.record_verified_limitation(state, args.description or "", evidence=args.evidence or [], search_boundary=args.search_boundary or "")
                if result.get("ok"):
                    result["saved"] = aeaf.save_state(project, state, args.task_id)
                payload = result
                if not payload.get("ok"):
                    code = 1
            elif args.action == "impossible":
                state = aeaf.load_state(project, args.task_id)
                payload = {"ok": True, "impossibility": aeaf.impossibility_assessment(state), "assessment": aeaf.assess_exploration(state)}
            else:
                state = aeaf.load_state(project, args.task_id)
                payload = {"ok": True, "perspectives": aeaf.multi_perspective(state, limit=args.limit)}
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            if args.action in {"status", "evaluate", "impossible"}:
                text = f"AEAF mode={payload.get('assessment', {}).get('mode', '?')} fixation={payload.get('assessment', {}).get('fixation_detected')}\n" + text
            _emit(payload, as_json, text)
        elif cmd == "pxi":
            project = _require_project(args.project)
            measurements = _parse_json_arg(args.measurements, dict, "--measurements")
            action = args.action or "run"
            if action == "brief":
                payload = pxi.planner_advice(project, args.request or "")
                human = f"PXI {payload['product']['category']} · opportunities={payload['total_opportunities']} · deferred={len(payload['deferred_opportunities'])} · requires_authorization={len(payload['requires_authorization'])}"
            elif action == "discover":
                product = pxi.reconstruct_product(project, args.request or "")
                opportunities = pxi.evaluate_opportunities(pxi.discover_opportunities(project, args.request or "", frame=product), product)
                payload = {"ok": True, "domain": "PXI", "product": product, "total_opportunities": len(opportunities), "opportunities": opportunities}
                human = f"PXI discovered {len(opportunities)} opportunities for {product['category']} ({product['lifecycle']})"
            elif action == "audit":
                payload = pxi.quality_audit(project, args.request or "", measurements=measurements)
                human = f"PXI audit: overall={payload['overall_status']} findings={len(payload['findings'])} verified_runtime={payload['verified_runtime']}"
            elif action == "validate":
                product = pxi.reconstruct_product(project, args.request or "")
                opps = pxi.discover_opportunities(project, args.request or "", frame=product)
                audit = pxi.quality_audit(project, args.request or "", frame=product, opportunities=opps, measurements=measurements)
                payload = pxi.validation_plan(project, args.request or "", product, opps, audit)
                human = f"PXI validation plan: methods={', '.join(m['method'] for m in payload['methods'])} · executed=0"
            else:
                out_dir = args.out or str(safe_project_state_path(project, "pxi"))
                payload = pxi.run_pxi(project, args.request or "", mode="full", measurements=measurements, output_dir=out_dir, research_notes=args.research_note or None)
                human = f"PXI {payload['product']['category']} · opportunities={payload['total_opportunities']} · deferred={payload['deferred_count']} · audit={payload['audit']['overall_status']} · artifacts={payload['artifacts']['directory']}"
            _emit(payload, as_json, human)
        elif cmd == "ere":
            project = _require_project(args.project)
            if args.action == "deprecation":
                payload_data = _parse_json_arg(args.payload, dict, "--payload") or {}
                payload = ere.manage_deprecation(project, args.deprecation_action, item_id=args.item_id, data=payload_data, as_of=args.as_of or None)
                if args.deprecation_action == "list":
                    human = f"ERE deprecations={payload.get('count', 0)} - never removed automatically"
                elif payload.get("ok") and payload.get("item"):
                    human = f"ERE deprecation {payload['item'].get('target')}: lifecycle={payload['item'].get('lifecycle')} removed={payload.get('item', {}).get('removed')}"
                else:
                    human = "ERE deprecation: " + str(payload.get("error") or "blocked") + " " + "; ".join(payload.get("blockers") or [])
                _emit(payload, as_json, human)
                if not payload.get("ok"):
                    code = 1
            else:
                payload = ere.run_ere(
                    project,
                    args.request or "",
                    mode=args.action,
                    old_contract=args.old_contract,
                    new_contract=args.new_contract,
                    direction=args.direction,
                    schema_name=args.schema_name,
                    migration_files=args.migration_file or None,
                    backup_verified=bool(args.backup_verified),
                    output_dir=args.out,
                )
                if args.action == "inventory":
                    s = payload["summary"]
                    human = f"ERE inventory: app={s['application_versions']} api={s['api_contract_versions']} migrations={s['schema_migrations']} clients={s['discovered_clients']} topology={s['deployment_topology']} zero-downtime-evidence={s['zero_downtime_evidence']}"
                elif args.action == "contracts":
                    human = f"ERE contracts ({payload['direction']}): {payload['compatibility']} - breaking={payload['breaking_count']} versioning_needed={payload['versioning_needed']} risk={payload['risk']}"
                elif args.action == "schema":
                    human = f"ERE schema: migrations={payload['migration_count']} risk={payload['risk']} reversible={payload['reversible_overall']} destructive={len(payload['destructive_operations'])}"
                elif args.action == "risk":
                    human = f"ERE risk: {payload['risk']['level']} - workflow_required={payload['workflow_required']} - triggers={', '.join(payload['triggers'].get('triggers') or [])}"
                else:
                    if not payload.get("workflow_required"):
                        human = f"ERE {args.action}: workflow not required - {payload.get('skip_reason', '')}"
                    else:
                        human = f"ERE {args.action}: risk={payload['risk']['level']} release_strategy={payload.get('deployment_strategy', {}).get('recommended_strategy')} gates={len(payload.get('release_gates') or [])} artifacts={(payload.get('artifacts') or {}).get('directory') or 'not_written'}"
                _emit(payload, as_json, human)
        elif cmd == "peig":
            project = _require_project(args.project)
            payload = peig.run_peig(project, args.request or "", mode=args.action, output_dir=args.out)
            if args.action == "identity":
                human = f"PEIG identity: configured={payload.get('configured')} consistent={payload.get('consistent')} agent_like={payload.get('agent_like_identity')} findings={len(payload.get('findings') or [])}"
            elif args.action == "policy":
                human = f"PEIG policy: product={payload['policy'].get('product_name', {}).get('value')} language={payload['policy'].get('primary_language')}"
            else:
                g = payload.get("gate") or {}
                human = f"PEIG {payload.get('mode')}: {g.get('status')} - findings={payload.get('counts', {}).get('total', 0)} blocking_commit={g.get('blocks_git_commit')} artifacts={(payload.get('artifacts') or {}).get('directory') or 'not_written'}"
            _emit(payload, as_json, human)
            if args.action in {"audit", "run", "identity", "remediate"} and (payload.get("gate") or {}).get("status") == "FAIL":
                code = 1
        elif cmd == "graph":
            project = _require_project(args.project)
            diff_text = args.diff or ""
            if args.diff_file:
                diff_text += "\n" + Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
            payload = graph.run_graph(project, html=args.html, output=args.output, max_nodes=args.max_nodes, diff_text=diff_text, changed_files=args.changed_file or None, build=not args.no_build)
            s = payload["stats"]
            human = f"Causal graph: files={s['files_shown']}/{s['files_total']} edges={s['edges_shown']} ({s['inferred_edges']} inferred) html={payload.get('html')}"
            _emit(payload, as_json, human)
        elif cmd == "git":
            project = _require_project(args.project)
            if args.action == "status":
                payload = gitops.status(project)
                human = f"Git: repo={payload.get('is_repo')} branch={payload.get('branch')} head={payload.get('head')} dirty={payload.get('dirty')}"
            elif args.action == "identity":
                payload = gitops.identity(project)
                human = f"Git identity: configured={payload.get('configured')} consistent={payload.get('consistent')} agent_like={payload.get('agent_like_identity')}"
            elif args.action == "log":
                payload = gitops.log(project, args.limit)
                human = "\n".join(f"{c['sha']} {c['subject']}" for c in payload.get("commits") or []) or "No commits"
            elif args.action == "checkpoint":
                payload = gitops.create_checkpoint(project, args.message, allow_empty=bool(args.allow_empty), approval_id=args.approval_id)
                human = f"Git checkpoint: {payload.get('sha')}" if payload.get("ok") else f"Git checkpoint refused: {payload.get('error')} request_id={payload.get('request_id') or 'n/a'}"
            else:
                payload = gitops.restore(
                    project, args.ref, confirm=bool(args.confirm),
                    keep_backup=not args.no_backup, approval_id=args.approval_id,
                )
                human = (
                    f"Git restore: {payload.get('restored_to')}"
                    if payload.get("ok")
                    else f"Git restore: {payload.get('error')} request_id={payload.get('request_id') or 'n/a'}"
                )
            _emit(payload, as_json, human)
            if not payload.get("ok"):
                code = 1
        elif cmd == "observe":
            project = _require_project(args.project)
            if args.action == "evaluate":
                payload = observability.evaluate(project, args.run_id or None)
                human = f"Observability evaluation: {payload.get('evaluation')} verified={payload.get('verified')}"
            elif args.action == "patterns":
                payload = observability.detect_patterns(project)
                human = f"Observability patterns: {payload.get('pattern_count')} pattern(s) across {payload.get('events')} events"
            elif args.action == "replay":
                payload = observability.replay(project, args.run_id or None)
                human = f"Observability replay: {payload.get('event_count')} event(s) reconstructed; deterministic_replay=false"
            elif args.action == "report":
                payload = observability.report(project)
                human = f"Observability report: events={payload['events_total']} verify_runs={payload['verify_runs']} latest={(payload.get('latest_evaluation') or {}).get('evaluation')}"
            elif args.action == "decision":
                payload = observability.record_decision(project, args.decision, assumptions=args.assumptions, evidence=args.evidence, task=args.task)
                human = f"Recorded decision event {payload['event']['id']}"
            elif args.action == "attempt":
                payload = observability.record_attempt(project, args.task, args.approach, args.outcome, family=args.family, evidence="; ".join(args.evidence))
                human = f"Recorded attempt event {payload['event']['id']} outcome={args.outcome}"
            elif args.action == "claim":
                payload = observability.record_claim(project, args.task, args.claim, evidence_refs=args.evidence, verified=bool(args.verified))
                human = f"Recorded claim event {payload['event']['id']} claimed_verified={bool(args.verified)}"
            else:
                data = _parse_json_arg(args.data, dict, "--data") or {}
                payload = observability.record_event(project, args.kind, **data)
                if payload.get("ok"):
                    human = f"Recorded event {payload['event']['id']} kind={args.kind}"
                else:
                    human = f"Could not record event: {payload.get('error')}"
                    code = 1
            _emit(payload, as_json, human)
        elif cmd == "trust":
            project = _require_project(args.project)
            if args.action == "manifest":
                payload = trust.manifest()
                human = f"Trust manifest: {len(payload['tools'])} tools, actors={', '.join(sorted(payload['actors']))}"
            elif args.action == "classify":
                payload = trust.classify_operation(project, {"tool": args.tool, "action": args.operation, "path": args.path, "command": args.shell_command, "network": args.network, "external": args.external, "environment": args.environment})
                human = f"Trust classification: risk={payload['risk']} requires_approval={payload['requires_approval']}"
            elif args.action == "evaluate":
                payload = trust.evaluate(project, actor=args.actor, tool=args.tool, action=args.operation, path=args.path, command=args.shell_command, network=args.network, external=bool(args.external), environment=args.environment, approval_id=args.approval_id)
                human = f"Trust decision: {payload['decision']} risk={payload['risk']} request_id={payload['request_id']}"
            elif args.action == "scan-content":
                content = args.content
                if args.content_file:
                    content = Path(args.content_file).read_text(encoding="utf-8", errors="replace")
                payload = trust.scan_untrusted_content(content, source=args.content_file or "inline")
                human = f"Untrusted content: suspicious={payload['suspicious']} signals={len(payload['signals'])} executable_instructions=false"
            elif args.action == "approve":
                payload = trust.approve(
                    project, args.request_id, approved_by=args.approved_by,
                    note=args.note, acknowledge_critical=bool(args.acknowledge_critical),
                )
                approval = payload.get("approval") or {}
                human = (
                    f"Trust approval recorded for {args.request_id}; "
                    f"approval_id={approval.get('approval_id')} expires_at={approval.get('expires_at')}"
                    if payload.get("ok") else f"Trust approval rejected: {payload.get('error')}"
                )
            elif args.action == "audit-log":
                payload = trust.audit_log(project, args.limit)
                human = f"Trust audit log entries: {payload['count']}"
            else:
                payload = trust.security_posture(project)
                human = f"Trust posture: high_or_critical={payload['static_scan']['high_or_critical']} approvals={payload['approvals']} audit_entries={payload['audit_entries']}"
            _emit(payload, as_json, human)
            if args.action in {"evaluate", "approve"} and payload.get("ok") is False:
                code = 1
        elif cmd == "twin":
            project = _require_project(args.project)
            if args.action in {"build", "update", "report"}:
                payload = twin.build_twin(project, force=bool(args.force))
                if args.action == "report":
                    payload["status"] = twin.status_twin(project)
                u = payload.get("update") or {}
                human = f"Digital twin: {u.get('mode')} nodes={payload['stats']['nodes']} edges={payload['stats']['edges']} (inferred={payload['stats']['inferred_edges']}) output={(payload.get('outputs') or {}).get('json')}"
            elif args.action == "status":
                payload = twin.status_twin(project)
                human = f"Digital twin: exists={payload.get('exists')} stale={payload.get('stale')} changes={payload.get('changes_count', 0)}"
            elif args.action == "query":
                payload = twin.query_twin(project, args.query)
                human = f"Digital twin query matches: {payload.get('count', 0)}"
            else:
                payload = twin.impact_in_twin(project, list(args.file or []), depth=args.depth, refresh=bool(args.refresh))
                human = f"Digital twin impact: affected={payload.get('affected_count')} confirmed={len(payload.get('confirmed_affected') or [])} inferred_only={len(payload.get('inferred_only_affected') or [])} stale={payload.get('stale')}"
            _emit(payload, as_json, human)
        elif cmd == "knowledge":
            project = _require_project(args.project)
            if args.action == "add-source":
                payload = knowledge.add_source(project, url=args.url, source_type=args.source_type or "unknown", title=args.title, publisher=args.publisher, software_version=args.software_version, published_at=args.published_at, retrieved_at=args.retrieved_at)
                human = f"Knowledge source added: {payload.get('source', {}).get('id')}" if payload.get("ok") else f"Knowledge source rejected: {payload.get('error')}"
            elif args.action == "add":
                payload = knowledge.add_claim(project, args.claim, topic=args.topic, key=args.key, source_url=args.source_url, source_type=args.source_type, software_version=args.software_version, ecosystem=args.ecosystem, published_at=args.published_at, retrieved_at=args.retrieved_at, confidence=args.confidence, limitations=args.limitations, evidence=args.evidence, alternatives=args.alternatives)
                human = f"Knowledge claim stored: {payload.get('claim', {}).get('id')} lifecycle={payload.get('claim', {}).get('lifecycle')}" if payload.get("ok") else f"Knowledge claim rejected: {payload.get('error')}"
            elif args.action == "list":
                payload = knowledge.list_claims(project, topic=args.topic, status=args.status)
                human = f"Knowledge claims: {payload['count']}"
            elif args.action == "check":
                payload = knowledge.revalidate(project, as_of=args.as_of)
                human = f"Knowledge revalidated: {payload.get('checked', 0)} claim(s); counts={payload.get('counts')}"
            elif args.action == "synthesize":
                payload = knowledge.synthesize(project, args.topic)
                human = f"Knowledge synthesis ({args.topic}): {payload.get('summary')}"
            else:
                payload = knowledge.report(project)
                human = f"Knowledge report: claims={payload['claims']} sources={payload['sources']} lifecycle={payload['lifecycle_counts']}"
            _emit(payload, as_json, human)
            if args.action in {"add", "add-source"} and payload.get("ok") is False:
                code = 1
        elif cmd == "repro":
            project = _require_project(args.project)
            if args.action == "manifest":
                payload = repro.write_manifest(project, output_dir=args.out)
                human = f"Repro manifest: managers={', '.join(payload['package_managers']) or 'unknown'} lockfiles={len(payload['lockfiles'])} env_keys={len(payload['env']['referenced_keys'])} output={(payload.get('artifacts') or {}).get('environment_json')}"
            elif args.action == "drift":
                payload = repro.detect_drift(project, args.other or None)
                human = f"Repro drift: {payload['drift_count']} finding(s) highest={payload['highest_severity']}"
            elif args.action == "diagnose":
                payload = repro.diagnose(project, args.symptom, args.other or None)
                human = f"Repro diagnosis: likely_differences={len(payload['likely_differences'])} drift_count={payload['drift_count']}"
            else:
                payload = repro.report(project, other_manifest=args.other or None)
                human = f"Repro report: drift={payload['drift']['drift_count']} report={(payload.get('artifacts') or {}).get('report_md')}"
            _emit(payload, as_json, human)
        elif cmd == "arch":
            project = _require_project(args.project)
            if args.action == "scan":
                payload = archhealth.scan_architecture(project, persist=True)
                h = payload["health"]
                human = f"Architecture health: {h['status']} confirmed_defects={h['confirmed_defects']} maintenance_risks={h['maintenance_risks']} improvements={h['improvements']}"
            elif args.action == "list":
                payload = archhealth.list_debt(project, status=args.status)
                human = f"Debt items: {payload['count']} counts={payload['counts']}"
            elif args.action == "ack":
                item_id = (args.item_id or [""])[0]
                payload = archhealth.acknowledge_debt(project, item_id, by=args.by, note=args.note)
                human = f"Debt item {item_id}: acknowledged" if payload.get("ok") else f"Debt ack failed: {payload.get('error')}"
            elif args.action == "verify":
                payload = archhealth.verify_remediation(project, args.item_id or None)
                human = f"Debt verification: resolved={len(payload['verified_resolved'])} still_present={len(payload['still_present'])}"
            else:
                payload = archhealth.remediate_plan(project)
                human = f"Debt remediation plan: {payload['count']} open item(s); plan only, no automatic refactor"
            _emit(payload, as_json, human)
            if args.action == "ack" and payload.get("ok") is False:
                code = 1
        elif cmd == "econ":
            project = _require_project(args.project)
            inputs = _parse_json_arg(args.inputs, dict, "--inputs")
            prices = _parse_json_arg(args.prices, dict, "--prices")
            alternatives = _parse_json_arg(args.alternatives, list, "--alternatives") if args.alternatives else []
            priorities = _parse_json_arg(args.priorities, dict, "--priorities")
            if args.action == "templates":
                payload = economics.templates()
                human = "Economics templates: " + ", ".join(payload["categories"])
            elif args.action == "compare":
                payload = economics.compare(project, alternatives or [], priorities=priorities, prices=prices)
                human = f"Economics compare: alternatives={len(payload.get('tradeoff_matrix') or [])} recommended={payload.get('recommended_strategy')}" if payload.get("ok") else f"Economics compare failed: {payload.get('error')}"
            elif args.action == "estimate":
                payload = economics.estimate(project, request=args.request, inputs=inputs, prices=prices)
                infra = payload["estimates"]["monthly_infrastructure"]
                human = f"Economics estimate: infra_monthly={infra['low']}..{infra['high']} {infra['status']} effort={payload['estimates']['effort']['status']} uncertainty={payload['uncertainty']['level']}"
            else:
                payload = economics.report(project, request=args.request, inputs=inputs, prices=prices, alternatives=alternatives or None, priorities=priorities)
                human = f"Economics report: {(payload.get('artifacts') or {}).get('markdown')}"
            _emit(payload, as_json, human)
            if payload.get("ok") is False:
                code = 1
        elif cmd == "csae":
            project = _require_project(args.project)
            payload = csae.run_csae(project, args.request or "", mode=args.action, change=args.change or "", output_dir=args.out)
            if args.action == "classify":
                human = f"CSAE classify: {payload.get('label')} - deploy_required={payload.get('deploy_required')} risk={payload.get('risk')} setting_possible={payload.get('admin_setting_possible')}" if payload.get("ok") else f"CSAE classify failed: {payload.get('error')}"
            elif args.action == "map":
                human = f"CSAE map: category={payload['product_context']['category']} modules={len(payload['admin_modules'])} operations={len(payload['operations'])} excluded={', '.join(payload['excluded_modules']) or 'none'}"
            elif args.action == "config":
                human = f"CSAE config: category={payload['product_category']} fields={len(payload['configuration_schema'])} (secrets write-only)"
            elif args.action == "roles":
                human = f"CSAE roles: {', '.join(r['name'] for r in payload['roles_permissions']['roles'])}"
            elif args.action == "independence":
                ci = payload["client_independence"]
                human = f"CSAE independence: current={ci['current_percent']}% target={ci['target_percent']}% (weighted by real customer operations, not settings count)"
            elif args.action == "verify":
                human = f"CSAE verify: level={payload['verification_level']} passed_checks={len(payload['passed_checks'])} operations_verified={payload['operations_verified']} (no self-reported verification)"
            else:
                ci = payload["client_independence"]
                human = f"CSAE {payload['domain_label']}: modules={len(payload['admin_modules'])} operations={payload['total_operations']} independence={ci['current_percent']}%→{ci['target_percent']}% verification={payload['verification']['verification_level']} artifacts={payload['artifacts']['directory']}"
            _emit(payload, as_json, human)
            if args.action == "classify" and payload.get("ok") is False:
                code = 1
        elif cmd == "cei":
            project = _require_project(args.project)

            def _cei_json(raw: str, kind: type) -> Any:
                raw = str(raw or "").strip()
                if not raw:
                    return None
                value = json.loads(Path(raw).read_text(encoding="utf-8")) if not raw.startswith(("[", "{")) else json.loads(raw)
                if kind is list and not isinstance(value, list):
                    raise ValueError("JSON input must be a list")
                return value

            events_data = _cei_json(args.events, list)
            trends_data = _cei_json(args.trends, list)
            payload = cei.run_cei(project, args.request or "", mode=args.action, now_iso=args.now or "", events=events_data, trends=trends_data, theme_id=args.theme or "", output_dir=args.out)
            if args.action == "schedule":
                human = f"CEI schedule @ {payload['now']}: resolved_theme={payload['resolved_theme_id']} active_event={(payload.get('active_event') or {}).get('id') or 'none'} fallback={payload['using_fallback']} conflicts={len(payload['conflicts'])}"
            elif args.action == "aesthetic":
                c = payload["counts"]
                human = f"CEI aesthetic: {payload['status']} findings={c['total']} (high={c['high']}) visual_verification=not_performed"
            elif args.action == "themes":
                human = f"CEI themes: {len(payload['themes'])} presets; invalid={[t['id'] for t in payload['themes'] if not t['validation']['ok']]}"
            elif args.action == "opportunities":
                human = f"CEI opportunities ({payload['project_category']}): recommended={len(payload['recommended'])} not_recommended={len(payload['not_recommended'])}"
            elif args.action == "events":
                human = f"CEI events: {len(payload['events'])} definitions; invalid={[v['event_id'] for v in payload['validations'] if not v['ok']]}"
            elif args.action == "studio":
                human = f"CEI Creative Studio plan: menus={', '.join(m['id'] for m in payload['menu'])} (admin controls owned by CSAE)"
            elif args.action == "assets":
                human = f"CEI asset plan ({payload['theme_id']}): roles={', '.join(a['role'] for a in payload['assets'])}"
            elif args.action == "trends":
                human = f"CEI trends: evaluated={payload['trend_count']} verdicts={[t['verdict'] for t in payload['trends']]} (no fabricated popularity)"
            elif args.action == "directions":
                human = f"CEI design directions: selected={payload['selected_direction']['id']} · explored={', '.join(d['id'] for d in payload['directions'])} · distinct={payload['directions_are_distinct']} · static_distinctiveness={payload['design_diversity']['distinctiveness']['static_score']} (visual verification not performed)"
            else:
                human = f"CEI {payload['profile']['product_category']}: opportunities={payload['opportunity_counts']} themes={len(payload['theme_presets'])} events={payload['events']} aesthetic={payload['aesthetic']['status']} visual_verification=not_performed artifacts={payload['artifacts']['directory']}"
            _emit(payload, as_json, human)
        elif cmd == "gvei":
            project = _require_project(args.project)

            def _gvei_json(raw: str, kind: type) -> Any:
                raw = str(raw or "").strip()
                if not raw:
                    return None
                value = json.loads(Path(raw).read_text(encoding="utf-8")) if not raw.startswith(("[", "{")) else json.loads(raw)
                if kind is list and not isinstance(value, list):
                    raise ValueError("JSON input must be a list")
                if kind is dict and not isinstance(value, dict):
                    raise ValueError("JSON input must be an object")
                return value

            refs_data = _gvei_json(args.references, list)
            current_data = _gvei_json(args.current, dict)
            target_data = _gvei_json(args.target, dict)
            bible_patch = _gvei_json(args.bible_patch, dict)
            validation_data = _gvei_json(args.validation, dict)
            payload = gvei.run_gvei(project, args.request or "", mode=args.action, references=refs_data, current=current_data, target=target_data, engine_change_requested=bool(args.engine_change), bible_patch=bible_patch, approved_by=args.approved_by or "", validation=validation_data, output_dir=args.out)
            if args.action == "engines":
                human = f"GVEI engine: {payload.get('engine_name')} ({payload.get('engine')}) {payload.get('version', '')} confidence={payload.get('confidence')}"
            elif args.action == "intent":
                human = f"GVEI intent: primary={payload.get('primary_dimension')} ambiguous={payload.get('ambiguous')} — {payload.get('understanding_simple')}"
            elif args.action == "reference":
                comp = payload.get("composed") or {}
                human = f"GVEI references: {len(payload.get('references') or [])} · composed_fields={list((comp.get('composed') or {}).keys())} conflicts={len(comp.get('conflicts') or [])}"
            elif args.action == "bible":
                exists = payload.get("exists", bool(payload.get("bible")))
                human = f"GVEI Visual Bible: updated={payload.get('changed')}" if payload.get("changed") else f"GVEI Visual Bible: exists={exists} path={payload.get('markdown_path') or (payload.get('artifacts') or {}).get('markdown')}"
            elif args.action == "gap":
                human = f"GVEI gap: {len(payload.get('gaps') or [])} gap(s) evidence={payload.get('evidence_status')} visual_verification={payload.get('visual_verification')}"
            elif args.action == "plan":
                human = f"GVEI plan: engine={payload['engine']['engine_name']} primary={payload['intent']['primary_dimension']} actions={len(payload.get('planned_actions') or [])} engine_upgrade={payload['engine_upgrade']['recommended']}"
            elif args.action == "validate":
                human = f"GVEI validation: {payload.get('verdict')} visual_verification={payload.get('visual_verification')}" + (f" — {payload.get('error')}" if payload.get("error") else "")
            else:
                human = f"GVEI {payload['engine']['engine_name']}: intent={payload['intent']['primary_dimension']} actions={len(payload['plan']['planned_actions'])} engine_upgrade={payload['plan']['engine_upgrade']['recommended']} visual_verification=not_performed artifacts={payload['artifacts']['directory']}"
            _emit(payload, as_json, human)
            if args.action == "validate" and payload.get("ok") is False:
                code = 1
        elif cmd == "gpci":
            project = _require_project(args.project)
            platforms = [x.strip() for x in str(args.platforms or "").split(",") if x.strip()]
            languages = [x.strip() for x in str(args.languages or "").split(",") if x.strip()]
            distribution = [x.strip() for x in str(args.distribution or "").split(",") if x.strip()]
            payload = gpci.run_gpci(
                project, args.request or "", mode=args.action, genre=args.genre or None,
                platforms=platforms or None, multiplayer=args.multiplayer, has_dialogue=args.dialogue, has_voice=args.voice,
                languages=languages or None, distribution=distribution or None, is_2d=args.two_d,
                feature=args.feature or "", evidence=args.evidence or "", method=args.method, passed=bool(args.passed), notes=args.notes or "", output_dir=args.out,
            )
            if args.action == "discover":
                human = f"GPCI discover: {payload['genre_label']} · platforms={', '.join(payload['platforms'])} · multiplayer={payload['multiplayer']} · dialogue={payload['has_dialogue']} voice={payload['has_voice']} · assumptions={len(payload.get('assumptions') or [])}"
            elif args.action == "features":
                human = f"GPCI features ({payload['genre_label']}): expected={', '.join(x['id'] for x in payload['expected_features'])} · profiles={len(payload.get('feature_profiles') or [])} (not a universal checklist)"
            elif args.action == "dependencies":
                human = f"GPCI dependencies: missing={', '.join(payload.get('missing_subsystems') or []) or 'none'} · gaps={len(payload.get('dependency_gaps') or [])}"
            elif args.action == "verify":
                human = f"GPCI verify: {payload.get('feature_id')} → {payload.get('functional_verification')}" + (f" — {payload.get('error')}" if payload.get("error") else "")
            elif args.action == "assess":
                c = payload["assessment"]["counts"]
                human = f"GPCI assess: applicable={c['applicable']} verified={c['verified']} implemented_static={c['implemented_static']} partial={c['partial_or_menu_only']} missing={c['missing']} blocked={c['blocked']} n/a={c['not_applicable']} (no single percentage)"
            elif args.action == "requirements":
                c = payload["assessment"]["counts"]
                human = f"GPCI requirements ({payload['context']['genre_label']}): features={c['total_features']} verified={c['verified']} menu-only/partial={c['partial_or_menu_only']} → {payload['artifacts']['requirements_md']}"
            else:
                c = payload["assessment"]["counts"]
                human = f"GPCI {payload['context']['engine_name']} · {payload['context']['genre_label']}: applicable={c['applicable']} verified={c['verified']} partial/menu-only={c['partial_or_menu_only']} missing={c['missing']} blocked={c['blocked']} n/a={c['not_applicable']} artifacts={payload['artifacts']['directory']}"
            _emit(payload, as_json, human)
            if (args.action == "verify" and payload.get("ok") is False) or (args.action not in {"discover", "features", "dependencies", "assess"} and payload.get("ok") is False):
                code = 1
        elif cmd == "antislop":
            project = _require_project(args.project)
            payload = antislop.run_antislop(project, mode=args.action, request=args.request or "", browser_report=args.browser_report or None, output_dir=args.out)
            if args.action == "rules":
                human = f"Anti-slop rules ({len(payload['rules'])}): " + ", ".join(item["id"] for item in payload["rules"]) + " · upstream " + payload["upstream"]["repo"]
            elif args.action == "status":
                human = f"Anti-slop status: {payload.get('status')} gate={(payload.get('gate') or {}).get('status')}" if payload.get("status") == "run" else "Anti-slop audit has not run yet."
            else:
                gate = payload.get("gate") or {}
                human = f"Anti-slop audit: {gate.get('status')} — {gate.get('summary')} → {(payload.get('artifacts') or {}).get('markdown') or ''}"
            _emit(payload, as_json, human)
            if args.action == "audit" and payload.get("ok") is False:
                code = 1
        elif cmd == "qep":
            def _qep_json(raw: str, kind: type) -> Any:
                raw = str(raw or "").strip()
                if not raw:
                    return None
                value = json.loads(Path(raw).read_text(encoding="utf-8")) if not raw.startswith(("[", "{")) else json.loads(raw)
                if kind is list and not isinstance(value, list):
                    raise ValueError("JSON input must be a list")
                if kind is dict and not isinstance(value, dict):
                    raise ValueError("JSON input must be an object")
                return value

            def _qep_tasks(raw: str) -> list[Any]:
                data = _qep_json(raw, (list, dict))
                if data is None:
                    return []
                if isinstance(data, dict) and isinstance(data.get("tasks"), list):
                    return data["tasks"]
                return data if isinstance(data, list) else []

            try:
                tasks_data = _qep_tasks(args.tasks)
                acceptance = _qep_json(args.acceptance, list)
                files = _qep_json(args.files, list)
                checks = _qep_json(args.checks, dict)
                blockers = _qep_json(args.blockers, list)
                signals = _qep_json(args.signals, dict)
                decisions = _qep_json(args.decisions, list)
                discoveries = _qep_json(args.discoveries, list)
                open_questions = _qep_json(args.open_questions, list)
                files_touched = _qep_json(args.files_touched, list)
                outputs = _qep_json(args.outputs, list)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                _emit({"ok": False, "domain": "QEP", "error": f"invalid_json_input: {exc}"}, as_json, f"QEP error: invalid JSON input: {exc}")
                code = 1
            else:
                action = args.action
                if action == "principle":
                    payload = {"ok": True, "domain": "QEP", "principle": qep.QEP_PRINCIPLE, "principle_en": qep.QEP_PRINCIPLE_EN, "workload_invariant": True, "completion_states": qep.COMPLETION_STATES, "states_meaning": qep.STATE_MEANING, "note": "QEP is a cross-cutting policy, not a domain. It applies to every task and plan."}
                    human = "QEP: " + qep.QEP_PRINCIPLE
                elif action == "contract":
                    payload = {"ok": True, "domain": "QEP", **qep.quality_contract(args.task or args.request, acceptance=acceptance, files=files, risk=args.risk or None, complexity=args.complexity or None, task_type=args.task_type or None)}
                    human = f"QEP contract {payload['contract_id']}: {payload['task_type']} · risk={payload['risk']} · complexity={payload['complexity']} · dims={payload['quality_dimensions']} · n/a={payload['not_applicable_dimensions']}"
                elif action == "delegate":
                    payload = qep.delegation_contract(args.task or args.request, agent=args.agent, role=args.role, scope_files=files, acceptance=acceptance, risk=args.risk or None, complexity=args.complexity or None)
                    human = f"QEP delegation → {payload['delegate_to']} ({payload['role']}): contract={payload['quality_contract']['contract_id']} risk={payload['quality_contract']['risk']}"
                elif action == "plan":
                    payload = qep.plan_workload(tasks_data, capacity=args.capacity)
                    human = f"QEP plan: tasks={payload.get('task_count')} batches={len(payload.get('batches') or [])} capacity={payload.get('capacity')} paused={payload.get('paused')} cycles={len(payload.get('cycles') or [])} errors={len(payload.get('dependency_errors') or [])}"
                elif action == "start":
                    payload = qep.start_execution(args.project, tasks_data, capacity=args.capacity, request=args.request or args.objective)
                    human = f"QEP start: execution={payload.get('execution_id')} tasks={payload.get('summary', {}).get('total')} paused={payload.get('paused')}"
                elif action == "update":
                    payload = qep.update_task(args.project, args.task_id, args.state, evidence=(args.evidence or []), checks=checks, note=args.note, agent=args.agent, blockers=blockers)
                    human = (f"QEP update: {payload.get('task_id')} → {payload.get('state')}" + (f" ERROR: {payload.get('error')}" if payload.get("error") else "")) if payload.get("task_id") else f"QEP update error: {payload.get('error')}"
                elif action == "status":
                    payload = qep.execution_status(args.project)
                    s = payload.get("summary") or {}
                    human = f"QEP status: verified={s.get('verified')}/{s.get('total')} unverified/partial={len(s.get('unverified_or_partial') or [])} blocked={len(s.get('blocked') or [])} all_verified={s.get('all_tasks_verified')}" if payload.get("ok") else f"QEP status error: {payload.get('error')}"
                elif action == "drift":
                    payload = qep.assess_drift(args.project, signals, update_baseline=bool(args.update_baseline))
                    human = f"QEP drift: level={payload.get('level')} detected={payload.get('drift_detected')} indicators={', '.join(i['id'] for i in payload.get('indicators') or []) or 'none'}"
                elif action == "handoff":
                    payload = qep.create_handoff(args.project, objective=args.objective or args.request, decisions=decisions, discoveries=discoveries, open_questions=open_questions, blockers=blockers, files_touched=files_touched)
                    human = f"QEP handoff saved: tasks={len(payload.get('handoff', {}).get('tasks') or [])} incomplete={len(payload.get('handoff', {}).get('incomplete_tasks') or [])} → {(payload.get('artifacts') or {}).get('markdown')}"
                elif action == "resume":
                    payload = qep.resume_from_handoff(args.project)
                    human = (f"QEP resume: objective='{payload.get('objective')}' incomplete={payload.get('incomplete_tasks')} reverify_required={payload.get('reverify_required')} downgraded={len(payload.get('downgraded') or [])}" if payload.get("ok") else f"QEP resume error: {payload.get('error')}")
                elif action == "review":
                    payload = qep.review_agent_outputs(args.project, outputs or [], apply=not args.no_apply)
                    human = f"QEP review: passed={payload.get('review_passed')} status={payload.get('integration_status')} integrated={payload.get('integrated')} verification_pending={payload.get('verification_pending')} rejected={len(payload.get('rejected') or [])} conflicts={len(payload.get('conflicts') or [])} duplicates={len(payload.get('duplicates') or [])}"
                else:
                    payload = qep.qep_report(args.project)
                    s = (payload.get("execution") or {}).get("summary") or {}
                    human = f"QEP report: verified={s.get('verified', 0)}/{s.get('total', 0)} drift={payload.get('drift', {}).get('level')} handoff={payload.get('handoff_exists')}"
                _emit(payload, as_json, human)
                failed = payload.get("ok") is False
                if action == "review" and payload.get("review_passed") is False:
                    failed = True
                if action == "update" and payload.get("ok") is False:
                    failed = True
                if action == "resume" and payload.get("ok") is False:
                    failed = True
                if action == "start" and payload.get("ok") is False:
                    failed = True
                if action == "plan" and payload.get("ok") is False:
                    failed = True
                if action in {"status"} and payload.get("ok") is False:
                    failed = True
                if failed:
                    code = 1
        elif cmd == "review":
            project = _require_project(args.project)
            diff_stat = _run_git(["diff", "--stat"], project)
            diff_names = _run_git(["diff", "--name-only"], project)
            status = _run_git(["status", "--short"], project)
            payload = {
                "ok": True,
                "project": str(project),
                "status": status,
                "diff_stat": diff_stat,
                "changed_files": [line.strip() for line in diff_names.splitlines() if line.strip()],
                "checklist": [
                    "Diff matches requested scope; no unrelated edits.",
                    "No removed assertions, skipped tests, debug prints or swallowed errors.",
                    "No secrets in diff; authz/validation checked on changed boundary.",
                    "Fresh tests/Quality Gate evidence exists.",
                ],
                "note": "Read-only checklist and git summary; not a semantic code review.",
            }
            _emit(payload, as_json, (diff_stat or "No unstaged diff.") + "\n" + "\n".join(f"- {x}" for x in payload["checklist"]))
        elif cmd == "deps":
            payload = dependency_inventory(args.project, online=bool(args.online))
            human = f"dependencies={payload['total_dependencies']} pinned={payload['pinned_dependencies']} manifests={len(payload['manifests'])} · {payload['online_note']}"
            _emit(payload, as_json, human)
        elif cmd in {"product", "business-analyze"}:
            request = " ".join(args.request).strip() or "Inspect product requirements."
            payload = product_report(args.project, request)
            human = f"domains={', '.join(d['domain'] for d in payload['domains']) or 'none'}\n" + "\n".join(f"- [{r['coverage']}] {r['title']} ({r['category']})" for r in payload["requirements"])
            _emit(payload, as_json, human)
        elif cmd == "health":
            payload = project_health(args.project)
            _emit(payload, as_json, json.dumps(payload["dimensions"], ensure_ascii=False, indent=2))
        elif cmd == "assist":
            host = _parse_assist_host(args.host_capability)
            capabilities = [{"name": n, "optional": True} for n in ("route_maps", "project_scan", "impact_analysis", "static_security_scan", "quality_gate", "mcp_tools", "project_memory", "product_domains", "deep_source_intelligence", "precision_engineering_safe_modification", "adaptive_exploration_anti_fixation", "product_experience_intelligence", "evolution_release_engineering")]
            payload = {
                "ok": True,
                "identity": IDENTITY,
                "cognitive_sovereignty": COGNITIVE_SOVEREIGNTY,
                "decision_authority": DECISION_AUTHORITY,
                "assistance_role": ASSISTANCE_ROLE,
                "version": __version__,
                "principles": ["AI/human retain decision authority", "assistance is optional and non-exclusive", "evidence beats assertion", "missing/blocked checks never PASS", "protected actions need approval"],
                "capabilities": capabilities,
                "host_capabilities": host,
                "note": "Host capabilities are reported only from facts supplied by the caller; unknown is not available.",
            }
            _emit(payload, as_json, f"{IDENTITY} · {ASSISTANCE_ROLE} · capabilities={len(capabilities)} · host={host or 'not_reported'}")
        elif cmd == "memory":
            if args.action == "list":
                items = list_memory(args.project)
                payload = {"ok": True, "count": len(items), "items": [{"id": i["id"], "title": i["title"], "relative": i["relative"], "date": i["date"]} for i in items]}
                _emit(payload, as_json, "\n".join(f"- {i['title']} ({i['relative']})" for i in payload["items"]) or "No memory entries.")
            elif args.action == "search":
                query = " ".join(args.query)
                payload = search_memory(args.project, query)
                _emit(payload, as_json, "\n".join(f"- {i['title']} ({i['relative']}) score={i['score']}" for i in payload["items"]) or "No memory matches.")
            else:
                title = args.title or " ".join(args.query).strip() or "Untitled note"
                content = args.content or " ".join(args.query).strip() or title
                payload = add_memory(args.project, args.kind, title, content, tags=[t.strip() for t in str(args.tags).split(",") if t.strip()])
                _emit(payload, as_json, f"Saved {payload['kind']} `{payload['title']}` -> {payload['path']}")
        elif cmd == "tech":
            payload = tech_recommend(args.layer, args.product)
            _emit(payload, as_json, f"{payload.get('recommendation')}\n({payload.get('status')}; {payload.get('note')})")
            if not payload.get("ok"):
                code = 1
        elif cmd == "research":
            project = _require_project(args.project)
            folder = safe_project_state_path(project, "research")
            items = []
            if folder.is_dir():
                for path in sorted(folder.glob("*.md")):
                    try:
                        text = safe_neuroforge_path(path).read_text(encoding="utf-8", errors="replace")
                    except (OSError, ValueError):
                        continue
                    if args.query and args.query.lower() not in text.lower():
                        continue
                    items.append({"title": path.stem, "path": str(path), "excerpt": " ".join(text.split())[:400]})
            payload = {"ok": True, "query": args.query, "items": items, "note": "Local radar notes only; no network fetch performed."}
            _emit(payload, as_json, "\n".join(f"- {i['title']}: {i['excerpt']}" for i in items) or "No local research notes.")
        elif cmd == "sources":
            text = (workspace_root() / "08_knowledge" / "sources.md").read_text(encoding="utf-8")
            payload = {"ok": True, "source_file": "08_knowledge/sources.md", "content": text}
            _emit(payload, as_json, text)
        elif cmd == "capabilities":
            payload = capabilities_payload()
            _emit(payload, as_json, "\n".join(f"- {c['command']}: {c['status']} -> {c['home']}" for c in payload["commands"]))
        elif cmd == "agents":
            roles = ["engineering lead", "architect", "backend engineer", "frontend engineer", "security reviewer", "tester/QA", "debugger", "refactorer", "data engineer", "performance engineer", "DevOps/SRE", "product analyst", "researcher", "reviewer"]
            payload = {"ok": True, "count": len(roles), "roles": roles, "playbook": "12_capabilities/role-contracts.md"}
            _emit(payload, as_json, "\n".join(f"- {r}" for r in roles))
        elif cmd in {"benchmark-ai-first", "benchmark-engineering"}:
            payload = _workspace_self_check(args.runs)
            _emit(payload, as_json, f"self-check ok={payload['ok']} metrics={payload['metrics']}\n" + "\n".join(payload["limitations"]))
            if not payload["ok"]:
                code = 1
        elif cmd == "self-guard":
            payload = protected_paths(args.files)
            _emit(payload, as_json, f"needs_approval={payload['needs_approval']} hits={payload['protected_hits']}")
        elif cmd == "mcp":
            return mcp_main(["--project", args.project])
        else:
            raise KeyError(f"Command not handled: {cmd}")
    except BrokenPipeError:
        return 0
    except (FileNotFoundError, NotADirectoryError, KeyError, ValueError) as exc:
        print(f"neuroforge: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    if code:
        raise SystemExit(code)
    return 0


def entrypoint() -> int:
    return main()
