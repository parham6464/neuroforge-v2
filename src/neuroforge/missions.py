from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .analyzer import analyze_project
from .nfutil import safe_neuroforge_path, safe_project_state_path
from .planner import build_plan


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def mission_dir(project_path: str | Path) -> Path:
    return safe_project_state_path(project_path, "missions")


_MISSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def _validate_mission_id(mission_id: Any) -> str:
    if not isinstance(mission_id, str):
        raise ValueError("mission_id must be a string.")
    if not _MISSION_ID_RE.fullmatch(mission_id) or ".." in mission_id:
        raise ValueError("mission_id must be a safe identifier without path separators or traversal.")
    return mission_id


def _mission_file(project: Path, mission_id: str) -> Path:
    safe_id = _validate_mission_id(mission_id)
    folder = mission_dir(project)
    path = safe_project_state_path(project, "missions", f"{safe_id}.json")
    try:
        path.resolve(strict=False).relative_to(folder.resolve())
    except (OSError, RuntimeError, ValueError):
        raise ValueError("Mission path escapes the project state directory.") from None
    return path


def create_mission(project_path: str | Path, kind: str, request: str, mode: str | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    plan = build_plan(project, request, mode=mode, command=kind)
    folder = mission_dir(project)
    folder.mkdir(parents=True, exist_ok=True)
    mission_id = f"mission-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
    record = {
        "id": mission_id,
        "kind": kind,
        "status": "planned",
        "mode": plan["mode"],
        "project": str(project),
        "request": request,
        "created_at": _now(),
        "updated_at": _now(),
        "blueprint": plan["blueprint"],
        "route_maps": plan["route"]["maps"],
        "gate": {"status": "INCOMPLETE", "summary": "Mission planned; no verified execution evidence yet."},
        "evidence": [],
        "tasks": [
            {"order": step["order"], "title": step["title"], "status": "pending", "map": step["map"], "check": step["done_when"]}
            for step in plan["blueprint"]["steps"]
        ],
    }
    safe_neuroforge_path(folder / f"{mission_id}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    latest = safe_neuroforge_path(folder / "latest.txt")
    latest.write_text(mission_id + "\n", encoding="utf-8")
    return {
        "ok": True,
        "mission": record,
        "note": "A mission is a checked work record. The host AI executes the mapped playbooks; the runtime does not autonomously edit source or claim completion.",
    }


def list_missions(project_path: str | Path, limit: int = 10) -> list[dict[str, Any]]:
    folder = mission_dir(project_path)
    if not folder.is_dir():
        return []
    missions: list[dict[str, Any]] = []
    for path in folder.glob("mission-*.json"):
        try:
            missions.append(json.loads(safe_neuroforge_path(path).read_text(encoding="utf-8")))
        except Exception:
            continue
    missions.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return missions[:limit]


def latest_mission(project_path: str | Path) -> dict[str, Any] | None:
    missions = list_missions(project_path, limit=1)
    return missions[0] if missions else None


def mission_status(project_path: str | Path, mission_id: str | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if mission_id is not None:
        if not isinstance(mission_id, str):
            raise ValueError("mission_id must be a string.")
        if not mission_id.strip():
            mission_id = None
    if mission_id:
        path = _mission_file(project, mission_id)
        if not path.is_file():
            raise KeyError(f"Mission not found: {mission_id}")
        try:
            mission = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Mission file is unreadable: {mission_id}") from exc
    else:
        mission = latest_mission(project)
    return {
        "ok": True,
        "project": str(project),
        "mission": mission,
        "missions_count": len(list_missions(project, limit=100)),
        "note": "No active mission" if mission is None else "Read mission.tasks, gate and evidence; planned is not completed.",
    }


def resume_mission(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    mission = latest_mission(project)
    analysis = analyze_project(project)
    if mission:
        mission["updated_at"] = _now()
        mission["rechecked_scan"] = analysis["overview"]["summary"]
        _mission_file(project, str(mission.get("id") or "")).write_text(json.dumps(mission, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "project": str(project),
        "mission": mission,
        "rechecked": analysis["overview"],
        "note": "Repository re-inspected before resuming; stale plan assumptions must be revalidated, never replayed blindly.",
    }


def protected_paths(files: list[str]) -> dict[str, Any]:
    protected = []
    for raw in files or []:
        rel = str(raw).replace("\\", "/").lstrip("/")
        while rel.startswith("./"):
            rel = rel[2:]
        if rel == ".neuroforge" or rel.startswith(".neuroforge/") or rel == "00_identity" or rel.startswith("00_identity/") or rel == "12_capabilities" or rel.startswith("12_capabilities/") or rel == "AGENTS.md" or rel == "MAP.md":
            protected.append(rel)
    return {"ok": True, "protected_hits": protected, "needs_approval": bool(protected), "note": "Protected workspace/state paths require explicit intent and review."}
