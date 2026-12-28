from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__
from .analyzer import analyze_project
from .domains import discover_requirements
from .memory import list_memory
from .missions import latest_mission, list_missions
from .nfutil import safe_project_state_path
from .paths import workspace_root
from .security import security_scan
from .verify import _discover_test_command


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_project(project_path: str | Path, name: str | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    project.mkdir(parents=True, exist_ok=True)
    root = workspace_root()
    created: list[str] = []
    existing: list[str] = []
    nf = safe_project_state_path(project)
    for sub in ("memory/decisions", "memory/lessons", "memory/sessions", "memory/notes", "missions", "evidence"):
        target = safe_project_state_path(project, *Path(sub).parts)
        if not target.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            created.append(f".neuroforge/{sub}/")
    project_name = name or project.name
    ts = _now()
    state_path = safe_project_state_path(project, "state.json")
    if not state_path.is_file():
        state = {
            "version": "2",
            "engine_version": __version__,
            "identity": "AI-First, NeuroForge-Assisted",
            "project": project_name,
            "path": str(project),
            "created_at": ts,
            "updated_at": ts,
            "last_gate": "INCOMPLETE",
            "last_evidence": None,
        }
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        created.append(".neuroforge/state.json")
    else:
        existing.append(".neuroforge/state.json")
    config_path = safe_project_state_path(project, "config.json")
    if not config_path.is_file():
        cfg = {
            "version": 2,
            "identity": "AI-First, NeuroForge-Assisted",
            "workspace_map": str(root / "MAP.md"),
            "memory_enabled": True,
            "auto_scan": True,
        }
        config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        created.append(".neuroforge/config.json")
    else:
        existing.append(".neuroforge/config.json")
    code_path = project / ".neurocode"
    if code_path.is_symlink() or code_path.resolve(strict=False) != code_path:
        raise ValueError("Project .neurocode file must not be a symlink or junction.")
    if not code_path.is_file():
        template = (root / "_templates" / ".neurocode.template").read_text(encoding="utf-8")
        code = template.replace("{project_name}", project_name).replace("{project_path}", str(project)).replace("{created_at}", ts)
        code_path.write_text(code, encoding="utf-8", newline="\n")
        created.append(".neurocode")
    else:
        existing.append(".neurocode")
    return {
        "ok": True,
        "project": str(project),
        "project_name": project_name,
        "engine_version": __version__,
        "created": created,
        "existing": existing,
        "artifacts": [".neurocode", ".neuroforge/state.json", ".neuroforge/config.json", ".neuroforge/memory/", ".neuroforge/missions/", ".neuroforge/evidence/"],
        "next": [
            f'python -m neuroforge analyze --project "{project}" --json',
            f'python -m neuroforge plan --project "{project}" --json -- "describe the change"',
            f'python -m neuroforge verify --project "{project}" --label local --test-cmd "<test command>" --json',
        ],
    }


def project_status(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    analysis = analyze_project(project)
    state_path = safe_project_state_path(project, "state.json")
    state: dict[str, Any] = {}
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    latest = latest_mission(project)
    return {
        "ok": True,
        "project": str(project),
        "project_name": project.name,
        "engine_version": __version__,
        "identity": "AI-First, NeuroForge-Assisted",
        "initialized": (project / ".neurocode").is_file() and state_path.is_file(),
        "state": state,
        "memory_count": len(list_memory(project)),
        "missions_count": len(list_missions(project, limit=100)),
        "latest_mission": {"id": latest.get("id"), "kind": latest.get("kind"), "status": latest.get("status"), "mode": latest.get("mode")} if latest else None,
        "analysis": analysis,
    }


def project_maturity(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    analysis = analyze_project(project)
    languages = analysis["overview"].get("languages") or {}
    capabilities: dict[str, Any] = {}
    for lang, count in sorted(languages.items(), key=lambda item: (-item[1], item[0])):
        semantic = "L3_semantic_ast" if lang == "Python" else ("L2_lexical" if lang in {"JavaScript", "TypeScript", "Dart", "Vue", "Svelte"} else "L1_recognition")
        capabilities[lang] = {
            "files": count,
            "recognition": "L1_supported",
            "parsing": semantic,
            "native_execution": "not_run",
            "note": "AST-backed" if lang == "Python" else "Lexical patterns only; dynamic behavior not resolved.",
        }
    test_cmd = _discover_test_command(project)
    return {
        "ok": True,
        "project": str(project),
        "engine_version": __version__,
        "languages": capabilities,
        "test_runner": test_cmd or "not_detected",
        "native_probes_run": False,
        "levels": {"Python": "L3_semantic", "JavaScript/TypeScript/Dart": "L2_lexical", "other": "L1_recognition"},
        "honesty_note": "No native toolchain probes were executed by this command; L4/L5 are never claimed without executed evidence.",
    }


def project_health(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    analysis = analyze_project(project)
    sec = security_scan(project)
    overview = analysis["overview"]
    return {
        "ok": True,
        "project": str(project),
        "dimensions": {
            "tests": {"test_file_count": overview["test_file_count"], "note": "Presence only; run verify to know pass/fail."},
            "parse": {"parse_errors": len(overview["parse_errors"]), "items": overview["parse_errors"][:10]},
            "security_patterns": {"findings": len(sec["findings"]), "high_or_critical": sec["high_or_critical"]},
            "stack": analysis["architecture"]["stack"],
            "scale": {"files": overview["file_count"], "symbols": overview["symbol_count"], "edges": overview["edge_count"]},
        },
        "note": "Dimensions are separate facts. No magic aggregate score; final status comes from verify Quality Gate.",
    }


def product_report(project_path: str | Path | None, text: str) -> dict[str, Any]:
    result = discover_requirements(project_path, text, root=workspace_root())
    return {"ok": True, "project": str(Path(project_path).expanduser().resolve()) if project_path else None, "request": text, **result}


def capabilities_payload() -> dict[str, Any]:
    root = workspace_root()
    text = (root / "12_capabilities" / "legacy-command-map.md").read_text(encoding="utf-8")
    rows: list[dict[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("| `") or "---" in stripped:
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) >= 3:
            cmd = cells[0].strip("`")
            status = cells[1].strip("`").lower()
            home = cells[2]
            rows.append({"command": cmd, "status": status, "home": home})
    native = [
        {"command": "dsi", "mcp_tool": "dsi", "status": "runtime", "home": "13_deep_source_intelligence/CONTEXT.md"},
        {"command": "pesm", "mcp_tool": "pesm", "status": "runtime", "home": "14_precision_engineering/CONTEXT.md"},
        {"command": "aeaf", "mcp_tool": "aeaf", "status": "runtime", "home": "15_adaptive_exploration/CONTEXT.md"},
        {"command": "pxi", "mcp_tool": "pxi", "status": "runtime", "home": "16_product_experience_intelligence/CONTEXT.md"},
        {"command": "ere", "mcp_tool": "ere", "status": "runtime", "home": "17_evolution_release_engineering/CONTEXT.md"},
        {"command": "peig", "mcp_tool": "peig", "status": "runtime", "home": "18_product_experience_identity_governance/CONTEXT.md"},
        {"command": "graph", "mcp_tool": "graph", "status": "runtime", "home": "02_project_intelligence/CONTEXT.md"},
        {"command": "git", "mcp_tool": "git", "status": "runtime", "home": "12_capabilities/native-commands.md"},
        {"command": "observe", "mcp_tool": "observe", "status": "runtime", "home": "06_verification/CONTEXT.md"},
        {"command": "trust", "mcp_tool": "trust", "status": "runtime", "home": "11_operations/CONTEXT.md"},
        {"command": "twin", "mcp_tool": "twin", "status": "runtime", "home": "02_project_intelligence/CONTEXT.md"},
        {"command": "knowledge", "mcp_tool": "knowledge", "status": "runtime", "home": "08_knowledge/CONTEXT.md"},
        {"command": "repro", "mcp_tool": "repro", "status": "runtime", "home": "11_operations/CONTEXT.md"},
        {"command": "arch", "mcp_tool": "arch", "status": "runtime", "home": "05_implementation/CONTEXT.md"},
        {"command": "econ", "mcp_tool": "econ", "status": "runtime", "home": "11_operations/CONTEXT.md"},
        {"command": "csae", "mcp_tool": "csae", "status": "runtime", "home": "19_client_self_service_admin_experience/CONTEXT.md"},
        {"command": "cei", "mcp_tool": "cei", "status": "runtime", "home": "20_creative_experience_intelligence/CONTEXT.md"},
        {"command": "gvei", "mcp_tool": "gvei", "status": "runtime", "home": "21_game_visual_experience_intelligence/CONTEXT.md"},
        {"command": "gpci", "mcp_tool": "gpci", "status": "runtime", "home": "22_game_product_completeness_intelligence/CONTEXT.md"},
        {"command": "qep", "mcp_tool": "qep", "status": "runtime", "home": "12_capabilities/quality-equivalence-principle.md"},
    ]
    return {"ok": True, "engine_version": __version__, "command_count": len(rows), "commands": rows, "native_commands": native}
