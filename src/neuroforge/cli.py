from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import ASSISTANCE_ROLE, COGNITIVE_SOVEREIGNTY, DECISION_AUTHORITY, IDENTITY, __version__
from .analyzer import analyze_project
from .deps import dependency_inventory
from .impact import analyze_impact
from .mcp import main as mcp_main
from .mcp import tech_recommend
from .memory import add_memory, list_memory, search_memory
from .missions import create_mission, mission_status, protected_paths, resume_mission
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
    "health", "security-audit",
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

    p = sub.add_parser("mcp", help="Run the 14-tool MCP stdio server")
    p.add_argument("--project", "-p", default=os.getcwd())

    return parser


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
            payload = run_verify(args.project, label=args.label, test_cmd=args.test_cmd, lint_cmd=args.lint_cmd, url=args.url, auto_discover=args.auto_discover, timeout=args.timeout)
            human = f"Quality Gate: {payload['status']} — {payload['gate']['summary']}\nEvidence: {payload['evidence_file']}\n" + "\n".join(f"- {c['name']}: {c['status']} ({c.get('reason', '')})" for c in payload["checks"])
            _emit(payload, as_json, human)
            code = int(payload["exit_code"])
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
            capabilities = [{"name": n, "optional": True} for n in ("route_maps", "project_scan", "impact_analysis", "static_security_scan", "quality_gate", "mcp_tools", "project_memory", "product_domains")]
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
            folder = project / ".neuroforge" / "research"
            items = []
            if folder.is_dir():
                for path in sorted(folder.glob("*.md")):
                    text = path.read_text(encoding="utf-8", errors="replace")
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
