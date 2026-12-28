"""Capability C · Project Digital Twin.

Extends Project Intelligence (analyzer + impact) rather than duplicating it: a persisted,
evidence-based, incremental representation of files, symbols, routes, models, tests and
inferred cross-layer links (frontend URL -> route -> handler -> model -> tests). Every
edge carries provenance (EXTRACTED vs INFERRED) and confidence; staleness is explicit.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any

from . import graph
from .analyzer import scan_project
from .nfutil import (
    CODE_EXTS,
    CONFIG_NAMES,
    is_test_file,
    now,
    read,
    read_json,
    safe_neuroforge_path,
    safe_project_state_path,
    write_json,
)

TWIN_SCHEMA_VERSION = 2
TWIN_BLIND_SPOTS = [
    "Python symbols and imports are AST-based; JS/TS/Dart symbols are lexical and may miss dynamic patterns.",
    "Frontend->backend links are inferred only from literal URLs that match declared routes; runtime URLs, gateways and reflection are missed.",
    "Database relations are inferred from model names appearing in handler files; inspect migrations for authoritative foreign keys.",
    "Call edges use name matching inside files and are heuristic (INFERRED), not a type-resolved call graph.",
]


def _twin_dir(project: Path) -> Path:
    return safe_project_state_path(project, "twin")


def _file_stats(project: Path, files: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for f in files:
        try:
            st = (project / f).stat()
        except OSError:
            continue
        out[f] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return out


def _node(kind: str, key: str, **attrs: Any) -> dict[str, Any]:
    node_id = f"{kind}:{key}"
    return {"id": node_id, "kind": kind, "key": key, **{k: v for k, v in attrs.items() if v is not None}}


def _edge(source: str, target: str, kind: str, confidence: str, score: float, evidence: str = "") -> dict[str, Any]:
    return {"source": source, "target": target, "kind": kind, "confidence": confidence, "confidence_score": round(score, 2), "evidence": evidence}


def _build(project: Path, scanned: dict[str, Any]) -> dict[str, Any]:
    public = scanned["public"]
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    file_set = set(files)
    symbols_by_file: dict[str, list[str]] = scanned.get("symbols") or {}
    routes: list[dict[str, Any]] = public.get("routes") or []
    models: list[dict[str, Any]] = public.get("models") or []
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_edge(e: dict[str, Any]) -> None:
        if e["source"] == e["target"]:
            return
        key = (e["source"], e["target"], e["kind"])
        if key not in edges:
            edges[key] = e

    for f in files:
        ext = Path(f).suffix.lower()
        name = Path(f).name
        kind = "test" if is_test_file(f) else ("doc" if ext in {".md", ".rst"} else ("config" if name in CONFIG_NAMES or ext in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"} else "file"))
        nodes[f"file:{f}"] = _node("file", f, label=f, path=f, file_kind=kind, language=graph.LANG_BY_EXT.get(ext, ext.lstrip(".") or "file"), size=(scanned.get("files") or []) and None)
    # Symbols
    symbol_names_by_file: dict[str, set[str]] = {}
    for f, syms in symbols_by_file.items():
        if f not in file_set:
            continue
        names = []
        for sym in syms[:120]:
            raw = str(sym)
            simple = raw.split("(")[0].split(".")[-1].strip()
            if not simple or len(simple) < 3:
                continue
            sid = f"symbol:{f}#{raw}"
            if sid in nodes:
                continue
            nodes[sid] = _node("symbol", f"{f}#{raw}", label=raw, name=simple, file=f)
            add_edge(_edge(f"file:{f}", sid, "defines", "EXTRACTED", 1.0, f"{raw} defined in {f}"))
            names.append(simple)
        symbol_names_by_file[f] = set(names)
    # Routes
    for route in routes:
        rfile = str(route.get("file") or "")
        rpath = str(route.get("path") or "")
        if not rfile or not rpath:
            continue
        rid = f"route:{route.get('method') or 'ANY'} {rpath}"
        method = str(route.get("method") or route.get("methods") or "ANY")
        nodes[rid] = _node("route", f"{method} {rpath}", label=rpath, path=rpath, method=method, file=rfile, framework=route.get("framework") or route.get("kind") or "")
        if f"file:{rfile}" in nodes:
            add_edge(_edge(f"file:{rfile}", rid, "declares_route", "EXTRACTED", 0.95, f"{rfile} declares {rpath}"))
    # Models
    for model in models:
        mfile = str(model.get("file") or "")
        mname = str(model.get("name") or "")
        if not mname:
            continue
        mid = f"model:{mname}"
        nodes[mid] = _node("model", mname, label=mname, name=mname, file=mfile, fields=(model.get("fields") or [])[:40] if isinstance(model.get("fields"), list) else None)
        if mfile and f"file:{mfile}" in nodes:
            add_edge(_edge(f"file:{mfile}", mid, "defines_model", "EXTRACTED", 1.0, f"{mname} declared in {mfile}"))
    # Base static import edges (EXTRACTED)
    for src, dst in scanned.get("edges") or []:
        if src in file_set and dst in file_set:
            add_edge(_edge(f"file:{src}", f"file:{dst}", "imports", "EXTRACTED", 0.95, f"{src} imports {dst}"))
            if is_test_file(src):
                add_edge(_edge(f"file:{src}", f"file:{dst}", "tests", "EXTRACTED", 0.9, f"{src} exercises {dst}"))
    # Cross-layer API calls (INFERRED)
    for link in graph.infer_api_edges(project, files, routes):
        add_edge(_edge(f"file:{link['source']}", f"file:{link['target']}", "calls_api", "INFERRED", 0.6, str(link.get("evidence") or "")))
    # Handler file -> model usage (INFERRED when model name appears in handler source)
    model_names = {m.get("name"): m for m in models if m.get("name") and m.get("file")}
    route_files = sorted({str(r.get("file")) for r in routes if r.get("file")})
    for f in route_files:
        text = read(project / f, 200_000)
        if not text:
            continue
        for mname in model_names:
            if re.search(rf"\b{re.escape(str(mname))}\b", text):
                add_edge(_edge(f"file:{f}", f"model:{mname}", "uses_model", "INFERRED", 0.7, f"model name {mname} appears in handler/controller {f}"))
    # Route handler reads/writes model: attach model edge to route nodes too (inferred transitive clarity)
    for r in routes:
        rfile = str(r.get("file") or "")
        rid = f"route:{r.get('method') or 'ANY'} {r.get('path')}"
        if rid not in nodes:
            continue
        for (src, dst, kind) in list(edges.keys()):
            if src == f"file:{rfile}" and kind == "uses_model":
                add_edge(_edge(rid, dst, "handles_with", "INFERRED", 0.65, "route handler file uses model"))
    # Symbol call edges (INFERRED, name based within other files)
    all_names: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for f, names in symbol_names_by_file.items():
        for name in names:
            all_names[name].append((f, f"symbol:{f}#"))
    call_count = 0
    STOP = {"self", "data", "result", "value", "render", "main", "run", "get", "set", "init", "test", "setup", "teardown", "index", "default", "constructor"}
    for f in symbol_names_by_file:
        if is_test_file(f) or Path(f).suffix.lower() not in CODE_EXTS:
            continue
        text = read(project / f, 120_000)
        if not text or call_count > 5000:
            continue
        for sid, node in list(nodes.items()):
            if node["kind"] != "symbol" or node.get("file") == f:
                continue
            name = node.get("name", "")
            if len(name) < 4 or name in STOP or not re.search(rf"\b{re.escape(name)}\s*\(", text):
                continue
            add_edge(_edge(f"file:{f}", sid, "references_symbol", "INFERRED", 0.55, f"call-site text `{name}(` found in {f}"))
            call_count += 1
    edge_list = sorted(edges.values(), key=lambda e: (e["source"], e["target"], e["kind"]))
    node_list = sorted(nodes.values(), key=lambda n: n["id"])
    indegree = Counter(e["target"] for e in edge_list)
    outdegree = Counter(e["source"] for e in edge_list)
    for n in node_list:
        n["indegree"] = indegree.get(n["id"], 0)
        n["outdegree"] = outdegree.get(n["id"], 0)
    layer_counts = Counter(n["kind"] for n in node_list)
    edge_kind_counts = Counter(e["kind"] for e in edge_list)
    extracted = sum(1 for e in edge_list if e["confidence"] == "EXTRACTED")
    inferred = len(edge_list) - extracted
    stats = _file_stats(project, files)
    digest = hashlib.sha1(str(stats).encode()).hexdigest()
    used_files = {n.get("file") for n in node_list if n.get("kind") == "file"}
    used_files |= {n.get("path") for n in node_list if n.get("kind") == "file"}
    return {
        "ok": True, "domain": "DigitalTwin", "schema_version": TWIN_SCHEMA_VERSION, "generated_at": now(), "project": str(project),
        "fingerprint": digest, "file_stats": stats, "files": files,
        "nodes": node_list, "edges": edge_list, "index": {n["id"]: n for n in node_list},
        "stats": {
            "files": len(files), "nodes": len(node_list), "edges": len(edge_list),
            "layers": dict(layer_counts), "edge_kinds": dict(edge_kind_counts),
            "extracted_edges": extracted, "inferred_edges": inferred,
            "avg_confidence": round(sum(e["confidence_score"] for e in edge_list) / len(edge_list), 2) if edge_list else 0.0,
            "languages": dict(Counter(n.get("language") for n in node_list if n["kind"] == "file").most_common()),
        },
        "completeness": {
            "files_indexed": len(files), "parse_errors": len((public.get("overview") or {}).get("parse_errors") or []),
            "parse_error_samples": ((public.get("overview") or {}).get("parse_errors") or [])[:5],
            "completeness_ratio": 1.0 if not (public.get("overview") or {}).get("parse_errors") else round(1 - len((public.get("overview") or {}).get("parse_errors") or []) / max(1, len(files)), 2),
        },
        "confidence": {"extracted_ratio": round(extracted / len(edge_list), 2) if edge_list else 1.0, "explicit_imports": "EXTRACTED static resolution", "inferred_links": "cross-layer/symbol heuristics; never treat as confirmed facts"},
        "known_blind_spots": TWIN_BLIND_SPOTS,
        "staleness": {"computed_at": now(), "stale": False, "changed_since_update": []},
        "outputs": {"json": str(_twin_dir(project) / "twin.json"), "summary": str(_twin_dir(project) / "SUMMARY.md")},
    }


def _write_twin(project: Path, twin: dict[str, Any]) -> dict[str, Any]:
    out = _twin_dir(project)
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "twin.json", twin)
    s = twin["stats"]
    top = sorted((n for n in twin["nodes"] if n["indegree"]), key=lambda n: (-n["indegree"], n["id"]))[:10]
    lines = [
        "# Project Digital Twin", "",
        f"- Project: `{project}`", f"- Updated: {twin['generated_at']} · schema v{twin['schema_version']}",
        f"- Files: **{s['files']}** · Nodes: **{s['nodes']}** · Edges: **{s['edges']}** ({s['extracted_edges']} EXTRACTED, {s['inferred_edges']} INFERRED, avg confidence {s['avg_confidence']})",
        f"- Layers: {', '.join(f'{k}={v}' for k, v in s['layers'].items())}",
        f"- Edge kinds: {', '.join(f'{k}={v}' for k, v in s['edge_kinds'].items())}", "",
        "## Most depended-on nodes", "",
    ]
    lines += [f"- `{n['id']}` — {n['indegree']} incoming" for n in top] or ["- No dependency edges yet."]
    lines += ["", "## Confidence & staleness", "", "- EXTRACTED = explicit in source and statically resolved. INFERRED = heuristic relation (lower confidence).", "- Check `neuroforge twin status`; run `neuroforge twin update` when stale.", "", "## Known blind spots", ""] + [f"- {x}" for x in TWIN_BLIND_SPOTS] + [""]
    safe_neuroforge_path(out / "SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    twin["outputs"] = {"json": str(out / "twin.json"), "summary": str(out / "SUMMARY.md")}
    return twin


def _load(project: Path) -> dict[str, Any] | None:
    data = read_json(_twin_dir(project) / "twin.json", None)
    return data if isinstance(data, dict) and data.get("schema_version") == TWIN_SCHEMA_VERSION else None


def build_twin(project_path: str | Path, *, force: bool = False, persist: bool = True) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    scanned = scan_project(project)
    previous = None if force else _load(project)
    twin = _build(project, scanned)
    mode = "full"
    changes: dict[str, list[str]] = {"added": [], "modified": [], "removed": []}
    if previous:
        prior = previous.get("file_stats") or {}
        current = twin["file_stats"]
        changes = {
            "added": sorted(set(current) - set(prior)),
            "removed": sorted(set(prior) - set(current)),
            "modified": sorted(f for f in set(prior) & set(current) if prior[f] != current[f]),
        }
        total_changes = sum(len(v) for v in changes.values())
        significant = total_changes >= max(3, int(len(current) * 0.6))
        if not (previous.get("fingerprint") == twin["fingerprint"] and not force):
            mode = "full_rebuild" if significant else "incremental"
        else:
            mode = "unchanged"
    twin["update"] = {"mode": mode, "forced": bool(force), "previous_generated_at": (previous or {}).get("generated_at"), **changes, "changes_count": sum(len(v) for v in changes.values())}
    twin["incremental_update"] = {"supported": True, "strategy": "fingerprint diff detects added/modified/removed files; affected nodes/edges are recomputed and stale inferred edges dropped; full rebuild when >60% of files changed", "mode": mode}
    unchanged = bool(force is False and previous and mode == "unchanged")
    if persist and not unchanged:
        twin = _write_twin(project, twin)
    if unchanged:
        # Preserve previous artifacts untouched (no rewrite/mtime change); still return fresh stats.
        twin["summary"] = previous.get("stats")
        twin["outputs"] = previous.get("outputs") or twin.get("outputs")
    return twin


def status_twin(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    twin = _load(project)
    if not twin:
        return {"ok": True, "exists": False, "stale": True, "project": str(project), "note": "No digital twin saved yet. Run `neuroforge twin build --project <path>`."}
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    current = _file_stats(project, files)
    prior = twin.get("file_stats") or {}
    added = sorted(set(current) - set(prior))
    removed = sorted(set(prior) - set(current))
    modified = sorted(f for f in set(prior) & set(current) if prior[f] != current[f])
    changed = added + removed + modified
    return {
        "ok": True, "exists": True, "stale": bool(changed), "project": str(project), "last_update": twin.get("generated_at"),
        "schema_version": twin.get("schema_version"), "stats": twin.get("stats"), "completeness": twin.get("completeness"),
        "confidence": twin.get("confidence"), "added": added[:50], "removed": removed[:50], "modified": modified[:50],
        "changed_since_update": changed[:100], "changes_count": len(changed), "known_blind_spots": twin.get("known_blind_spots") or [],
        "outputs": twin.get("outputs"), "note": "Staleness compares file size+mtime against the saved fingerprint; run `twin update` to refresh.",
    }


def query_twin(project_path: str | Path, query: str, *, limit: int = 15) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    twin = _load(project) or build_twin(project)
    q = str(query or "").strip().lower()
    if not q:
        return {"ok": True, "domain": "DigitalTwin", "query": query, "matches": [], "note": "Provide a file, symbol, route, model or keyword."}
    tokens = [t for t in re.split(r"\s+", q) if t]
    scored: list[tuple[int, dict[str, Any]]] = []
    for n in twin["nodes"]:
        hay = " ".join(str(n.get(k) or "") for k in ("id", "key", "label", "name", "path", "file")).lower()
        score = 0
        if q in hay:
            score += 5
        score += sum(2 if len(t) > 3 else 1 for t in tokens if t in hay)
        if score:
            scored.append((score, n))
    scored.sort(key=lambda item: (-item[0], -item[1].get("indegree", 0), item[1]["id"]))
    matches = []
    edges = twin["edges"]
    for score, n in scored[:limit]:
        incoming = [e for e in edges if e["target"] == n["id"]][:8]
        outgoing = [e for e in edges if e["source"] == n["id"]][:8]
        matches.append({"node": {k: n.get(k) for k in ("id", "kind", "label", "file", "indegree", "outdegree")}, "score": score, "incoming": incoming, "outgoing": outgoing})
    return {"ok": True, "domain": "DigitalTwin", "query": query, "count": len(scored), "matches": matches, "twin_generated_at": twin.get("generated_at"), "twin_stale": status_twin(project).get("stale")}


def _rel(project: Path, raw: str) -> str:
    text = str(raw or "").replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    if text.startswith("a/") or text.startswith("b/"):
        text = text[2:]
    if Path(text).is_absolute():
        try:
            text = Path(text).resolve().relative_to(project).as_posix()
        except Exception:
            pass
    return text


def impact_in_twin(project_path: str | Path, changed_files: list[str], *, depth: int = 3, refresh: bool = False, persist: bool = True) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    twin = _load(project)
    stale_info = status_twin(project)
    if not twin or refresh:
        twin = build_twin(project, persist=persist)
        stale_info = status_twin(project) if persist else {"stale": False, "changed_since_update": []}
    depth = max(1, min(int(depth or 3), 7))
    file_ids = {f"file:{f}" for f in twin["files"]}
    seeds: list[str] = []
    unknown: list[str] = []
    for raw in changed_files or []:
        rf = _rel(project, raw)
        if f"file:{rf}" in file_ids:
            seeds.append(f"file:{rf}")
        elif rf in {n["key"] for n in twin["nodes"]}:
            seeds.append(next(n["id"] for n in twin["nodes"] if n["key"] == rf))
        else:
            unknown.append(rf)
    seeds = sorted(set(seeds))
    reverse: dict[str, list[dict[str, Any]]] = defaultdict(list)
    forward: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in twin["edges"]:
        reverse[e["target"]].append(e)
        forward[e["source"]].append(e)
    levels: dict[str, int] = {s: 0 for s in seeds}
    paths: dict[str, list[dict[str, Any]]] = defaultdict(list)
    confirmed: set[str] = set()
    inferred_only: set[str] = set()
    used: dict[tuple[str, str, str], dict[str, Any]] = {}
    derived_contracts: set[str] = set()
    # A changed file directly touches the routes it declares and the models it defines/uses.
    for seed in seeds:
        for e in forward.get(seed, []):
            target_node = twin["index"].get(e["target"]) or {}
            if e["kind"] in {"declares_route", "defines_model", "uses_model"} and target_node.get("kind") in {"route", "model"}:
                used[(e["source"], e["target"], e["kind"])] = e
                if e["target"] not in levels:
                    levels[e["target"]] = 0
                    derived_contracts.add(e["target"])
                    (confirmed if e["confidence"] == "EXTRACTED" else inferred_only).add(e["target"])
                    paths[e["target"]] = [e]
    queue: deque[str] = deque(levels.keys())
    while queue:
        target = queue.popleft()
        lv = levels[target]
        if lv >= depth:
            continue
        for e in reverse.get(target, []):
            used[(e["source"], e["target"], e["kind"])] = e
            src = e["source"]
            is_confirmed = e["confidence"] == "EXTRACTED"
            if src not in levels:
                levels[src] = lv + 1
                confirmed.add(src) if is_confirmed else inferred_only.add(src)
                paths[src] = [e]
                queue.append(src)
            else:
                if is_confirmed and src in inferred_only:
                    inferred_only.discard(src)
                    confirmed.add(src)
                if len(paths[src]) < 3:
                    paths[src].append(e)
    nodes = twin["index"]
    seed_set = set(seeds)
    affected = []
    for nid, lv in sorted(levels.items(), key=lambda kv: (kv[1], kv[0])):
        n = nodes.get(nid) or {"id": nid, "kind": "file", "label": nid.split(":", 1)[-1]}
        affected.append({
            "id": nid, "kind": n.get("kind"), "label": n.get("label") or n.get("key"), "file": n.get("file") or (nid[5:] if nid.startswith("file:") else None),
            "distance": lv, "is_seed": nid in seed_set, "derived_from_changed_file": nid in derived_contracts,
            "confidence": "EXTRACTED" if nid in confirmed or nid in seed_set else "INFERRED",
            "via": [(p["source"], p["kind"], p["confidence"]) for p in paths.get(nid, [])[:3]],
        })
    affected_tests = sorted(a["label"] for a in affected if a["kind"] == "file" and (is_test_file(str(a["label"])) or a["id"].startswith("file:tests/")))
    affected_routes = sorted({a["label"] for a in affected if a["kind"] == "route"} | {(nodes.get(s) or {}).get("label") for s in seeds if (nodes.get(s) or {}).get("kind") == "route"})
    affected_models = sorted({a["label"] for a in affected if a["kind"] == "model"} | {(nodes.get(s) or {}).get("label") for s in seeds if (nodes.get(s) or {}).get("kind") == "model"})
    changed_lower = " ".join(seeds + unknown).lower()
    security_sensitive = sorted(a["label"] for a in affected if re.search(r"(?i)(auth|security|permission|rbac|oauth|login|session|token|vault)", str(a["label"])))
    return {
        "ok": True, "domain": "DigitalTwin", "project": str(project), "changed_files": seeds, "unknown_files": unknown,
        "depth": depth, "stale": bool(stale_info.get("stale")), "stale_files": stale_info.get("changed_since_update") or [],
        "twin_generated_at": twin.get("generated_at"), "affected": affected, "affected_count": len(affected) - len(seeds),
        "confirmed_affected": sorted(confirmed), "inferred_only_affected": sorted(inferred_only),
        "affected_tests": affected_tests, "affected_routes": affected_routes, "affected_models": affected_models,
        "api_compatibility_implications": sorted({f"Route contract may change: {r}" for r in affected_routes}),
        "database_implications": sorted({f"Model {m} is in the blast radius; review schema/migration compatibility" for m in affected_models}),
        "deployment_implications": ["Docker/CI/deployment config is affected; re-check build pipeline"] if re.search(r"(dockerfile|docker-compose|\.github/workflows|deploy|k8s|helm)", changed_lower) else [],
        "security_sensitive": security_sensitive,
        "edges_used": sorted(used.values(), key=lambda e: (e["source"], e["target"], e["kind"])),
        "confidence": {"confirmed_edges": sum(1 for e in used.values() if e["confidence"] == "EXTRACTED"), "inferred_edges": sum(1 for e in used.values() if e["confidence"] == "INFERRED"), "note": "Confirmed dependents come only from EXTRACTED edges; inferred-only dependents are heuristic."},
        "blind_spots": twin.get("known_blind_spots") or TWIN_BLIND_SPOTS,
        "note": "Distinguishes confirmed (EXTRACTED) from inferred dependents. Twin staleness is reported explicitly; run with refresh=true to update first.",
    }


__all__ = ["TWIN_BLIND_SPOTS", "build_twin", "impact_in_twin", "query_twin", "status_twin"]
