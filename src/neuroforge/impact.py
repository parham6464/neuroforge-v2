from __future__ import annotations

from pathlib import Path
from typing import Any

from . import ere
from .analyzer import is_test_path, scan_project


def _norm_rel(path: str, project: Path) -> str:
    raw = str(path or "").strip().replace("\\", "/")
    try:
        candidate = Path(raw)
        if candidate.is_absolute():
            raw = candidate.resolve().relative_to(project).as_posix()
    except Exception:
        pass
    while raw.startswith("./"):
        raw = raw[2:]
    return raw


def analyze_impact(project_path: str | Path, changed_files: list[str], symbols: list[str] | None = None, depth: int = 3) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    depth = max(1, min(int(depth or 3), 6))
    scanned = scan_project(project)
    analysis = scanned["public"]
    all_files = set(scanned["files"])
    reverse: dict[str, set[str]] = {}
    for src, targets in scanned["imports"].items():
        for spec in targets:
            # internal edges already resolved below via scanned['edges']; fallback raw match
            if spec in all_files:
                reverse.setdefault(spec, set()).add(src)
    for src, dst in scanned["edges"]:
        reverse.setdefault(dst, set()).add(src)
    changed: list[str] = []
    unknown: list[str] = []
    for raw in changed_files or []:
        rel = _norm_rel(raw, project)
        if rel and rel in all_files:
            changed.append(rel)
        elif rel:
            unknown.append(rel)
    # Symbol filter: if symbols supplied and no explicit files found, locate defining files.
    if symbols and not changed:
        for rel, names in scanned["symbols"].items():
            if any(sym in names for sym in symbols):
                changed.append(rel)
    changed = sorted(set(changed))
    direct: set[str] = set()
    frontier = set(changed)
    visited_depth = {item: 0 for item in changed}
    for _ in range(depth):
        next_frontier: set[str] = set()
        for target in frontier:
            for dependent in reverse.get(target, set()):
                if dependent in changed or dependent in visited_depth:
                    continue
                visited_depth[dependent] = visited_depth.get(target, 0) + 1
                direct.add(dependent) if _ == 0 else None
                next_frontier.add(dependent)
        if not next_frontier:
            break
        frontier = next_frontier
    transitive = set(visited_depth) - set(changed) - direct
    affected_tests = sorted(r for r in all_files if is_test_path(r) and (r in visited_depth or any(token in r for token in changed) or any(Path(changed_file).stem in r for changed_file in changed)))
    affected_routes = [route for route in analysis["routes"] if route.get("file") in visited_depth]
    affected_models = [model for model in analysis["models"] if model.get("file") in visited_depth]
    migration_required = bool(affected_models or any(route.get("file") in changed for route in analysis["routes"]))
    reasons: list[str] = []
    risk_score = 0
    if affected_routes:
        reasons.append(f"{len(affected_routes)} route(s) touch changed or dependent files")
        risk_score += 3
    if affected_models:
        reasons.append(f"{len(affected_models)} model(s) touch changed or dependent files; migration review required")
        risk_score += 3
    if len(direct) > 3:
        reasons.append(f"{len(direct)} direct dependents increase blast radius")
        risk_score += 2
    if affected_tests:
        reasons.append(f"{len(affected_tests)} test file(s) related to the change")
        risk_score += 1
    if unknown:
        reasons.append(f"{len(unknown)} path(s) are not in the indexed tree; impact unknown for them")
        risk_score += 2
    if not changed:
        reasons.append("No changed file matched the project index; run impact with real relative paths")
        risk_score += 2
    if not reasons:
        reasons.append("Only the changed file(s) are indexed; no dependents or tests were found, which may be an indexing limitation")
    risk = "high" if risk_score >= 5 else ("medium" if risk_score >= 2 else "low")
    risk_reasons = reasons
    evolution_impact = ere.quick_impact(project, changed + unknown)
    try:
        from . import twin as _twin

        twin_impact = _twin.impact_in_twin(project, changed + unknown, depth=depth, persist=False)
        twin_advisory = {
            "affected_count": twin_impact.get("affected_count"),
            "affected_routes": twin_impact.get("affected_routes"),
            "affected_models": twin_impact.get("affected_models"),
            "affected_tests": twin_impact.get("affected_tests"),
            "confirmed_affected": twin_impact.get("confirmed_affected"),
            "inferred_only_affected": twin_impact.get("inferred_only_affected"),
            "confidence": twin_impact.get("confidence"),
            "note": "Digital-twin advisory: EXTRACTED edges are statically confirmed; INFERRED links are heuristic cross-layer relations (persisted twin may add more edges).",
        }
    except Exception as exc:
        twin_advisory = {"error": f"{type(exc).__name__}: {exc}", "note": "Digital-twin advisory could not be computed."}
    return {
        "ok": True,
        "project": str(project),
        "changed_files": changed,
        "symbols": symbols or [],
        "unknown_files": unknown,
        "depth": depth,
        "direct_dependents": sorted(direct),
        "transitive_dependents": sorted(transitive),
        "affected_tests": affected_tests,
        "affected_routes": affected_routes,
        "affected_models": affected_models,
        "migration_required": migration_required,
        "risk": risk,
        "risk_reasons": risk_reasons,
        "evolution_impact": evolution_impact,
        "twin_impact": twin_advisory,
        "peig_hint": {"applies": bool(analysis["routes"] or analysis["models"]), "note": "If the change touches user-facing copy, pages, metadata, identity or release surfaces, run `neuroforge peig audit --project <path> --json`."},
        "note": "Static import graph only; dynamic imports/reflection/external consumers remain unknowns. Evolution impact is advisory and requires contract/migration evidence.",
    }
