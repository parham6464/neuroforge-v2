"""Causal code graph for NeuroForge v2.

Inspired by graphify's evidence-tagged knowledge graph (EXTRACTED vs INFERRED edges,
hubs/god nodes, report + JSON + interactive HTML), adapted to NeuroForge's dependency-free
deterministic runtime and long-standing blast-radius analysis. The generated index.html
is fully standalone (no CDN, no network) and works from a local file:// path.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict, deque
from html import escape as html_escape
from pathlib import Path
from typing import Any

from . import gitops
from .analyzer import scan_project
from .nfutil import (
    CONFIG_NAMES,
    clip,
    fingerprint,
    is_doc_file,
    is_test_file,
    now,
    read,
    read_json,
    safe_neuroforge_path,
    safe_project_state_path,
    write_json,
)

LANG_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".vue": "Vue", ".svelte": "Svelte", ".dart": "Dart",
    ".go": "Go", ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".php": "PHP", ".rb": "Ruby",
    ".cs": "C#", ".swift": "Swift", ".html": "HTML", ".css": "CSS", ".scss": "CSS", ".md": "Markdown",
}
API_CALL_RE = re.compile(r"""(?:fetch|axios\.(?:get|post|put|patch|delete)|http\.(?:get|post)|dio\.(?:get|post))\s*\(\s*[`'"]([^`'"]+)""")
ROUTE_LITERAL_RE = re.compile(r"""[`'"](/(?:api|v\d|auth|users?|orders?|products?|items?|admin|payments?|messages?|uploads?)[A-Za-z0-9_\-{}/:.]*)[`'"]""")


def _ext(path: str) -> str:
    return Path(path).suffix.lower()


def _label(path: str) -> str:
    parts = path.split("/")
    return "/".join(parts[-2:]) if len(parts) > 1 else path


def _communities(node_ids: list[str], undirected: dict[str, set[str]]) -> dict[str, int]:
    """Deterministic label propagation for cohesive groups (no external deps)."""
    labels = {node: index for index, node in enumerate(node_ids)}
    for _ in range(18):
        changed = False
        for node in node_ids:
            neighbors = undirected.get(node) or set()
            if not neighbors:
                continue
            counts = Counter(labels[n] for n in neighbors)
            best_count = max(counts.values())
            best = sorted(label for label, count in counts.items() if count == best_count)[0]
            if best != labels[node]:
                labels[node] = best
                changed = True
        if not changed:
            break
    remap: dict[int, int] = {}
    out: dict[str, int] = {}
    for node in node_ids:
        label = labels[node]
        if label not in remap:
            remap[label] = len(remap)
        out[node] = remap[label]
    return out


def _api_edges(project: Path, files: list[str], routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Infer frontend -> backend route calls from literal URL usage (INFERRED, never confirmed)."""
    route_signatures: list[tuple[str, str]] = []
    for route in routes:
        path = str(route.get("path") or "").split("?", 1)[0].rstrip("/")
        file = str(route.get("file") or "")
        if path and file:
            route_signatures.append((path, file))
    if not route_signatures:
        return []
    edges: dict[tuple[str, str], dict[str, Any]] = {}
    for rel_path in files:
        ext = _ext(rel_path)
        if ext not in {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".dart", ".html"}:
            continue
        text = read(project / rel_path, 220_000)
        if not text or "api" not in text.lower() and "/" not in text:
            continue
        candidates = set(API_CALL_RE.findall(text)) | set(ROUTE_LITERAL_RE.findall(text))
        for raw in candidates:
            literal = str(raw).split("?", 1)[0]
            literal = re.sub(r"^https?://[^/]+", "", literal)
            literal = re.sub(r"\$\{[^}]+\}|\{[^}]+\}|:[A-Za-z_]+|<[^>]+>", "*", literal).rstrip("/")
            if not literal.startswith("/"):
                continue
            for route_path, route_file in route_signatures:
                if route_file == rel_path:
                    continue
                pattern = re.sub(r"<[^>]+>|\{[^}]+\}|:[A-Za-z_]+|\*", "[^/]+", route_path.rstrip("/") or "/")
                try:
                    matched = bool(re.fullmatch(pattern, literal)) or bool(re.fullmatch(pattern + "/.*", literal))
                except re.error:
                    matched = route_path == literal
                if matched:
                    key = (rel_path, route_file)
                    edges[key] = {
                        "source": rel_path,
                        "target": route_file,
                        "kind": "calls_api",
                        "confidence": "INFERRED",
                        "evidence": f"URL literal {clip(str(raw), 80)} matches route {route_path}",
                        "weight": 0.6,
                    }
    return list(edges.values())


def build_graph(project_path: str | Path, *, max_nodes: int = 300, scanned: dict[str, Any] | None = None, persist: bool = False) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    scanned = scanned or scan_project(project)
    analysis = scanned["public"]
    all_files = [str(f).replace("\\", "/") for f in scanned["files"]]
    routes = analysis.get("routes") or []
    models = analysis.get("models") or []
    raw_edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for src, dst in scanned.get("edges") or []:
        if src == dst or src not in all_files or dst not in all_files:
            continue
        key = (src, dst, "imports")
        if key in seen:
            continue
        seen.add(key)
        raw_edges.append({"source": src, "target": dst, "kind": "imports", "confidence": "EXTRACTED", "weight": 1.0})
    for edge in _api_edges(project, all_files, routes):
        key = (edge["source"], edge["target"], edge["kind"])
        if key not in seen:
            seen.add(key)
            raw_edges.append(edge)
    # Rank nodes so that oversized repositories keep the most connected/central files.
    degree = Counter()
    for edge in raw_edges:
        degree[edge["source"]] += 1
        degree[edge["target"]] += 1
    limit = max(1, min(int(max_nodes or 300), 2000))
    ranked = sorted(all_files, key=lambda f: (-degree.get(f, 0), f))
    kept = sorted(ranked[:limit])
    kept_set = set(kept)
    edges = [e for e in raw_edges if e["source"] in kept_set and e["target"] in kept_set]
    indegree = Counter(e["target"] for e in edges)
    outdegree = Counter(e["source"] for e in edges)
    undirected: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        undirected[e["source"]].add(e["target"])
        undirected[e["target"]].add(e["source"])
    communities = _communities(kept, undirected)
    symbols = scanned.get("symbols") or {}
    routes_by_file: dict[str, list[str]] = defaultdict(list)
    for route in routes:
        if route.get("file") in kept_set and route.get("path"):
            routes_by_file[str(route["file"])].append(str(route["path"]))
    models_by_file: dict[str, list[str]] = defaultdict(list)
    for model in models:
        if model.get("file") in kept_set and model.get("name"):
            models_by_file[str(model["file"])].append(str(model["name"]))
    threshold = max(1, int(sorted(indegree.values())[-3] if len(indegree) >= 3 else 0))
    hot_ids = {f for f in kept if indegree.get(f, 0) >= threshold and indegree.get(f, 0) > 0}
    hot_ids = set(sorted(hot_ids, key=lambda f: (-indegree.get(f, 0), -outdegree.get(f, 0), f))[:12])
    nodes: list[dict[str, Any]] = []
    for f in kept:
        ext = _ext(f)
        name = Path(f).name
        kind = "test" if is_test_file(f) else ("config" if name in CONFIG_NAMES or ext in {".json", ".yaml", ".yml", ".toml"} else ("doc" if is_doc_file(f) else "source"))
        nodes.append({
            "id": f,
            "label": _label(f),
            "short": name,
            "kind": kind,
            "language": LANG_BY_EXT.get(ext, ext.lstrip(".") or "file"),
            "indegree": indegree.get(f, 0),
            "outdegree": outdegree.get(f, 0),
            "degree": indegree.get(f, 0) + outdegree.get(f, 0),
            "hot": f in hot_ids,
            "community": communities.get(f, 0),
            "symbols": (symbols.get(f) or [])[:30],
            "routes": sorted(routes_by_file.get(f, []))[:20],
            "models": sorted(models_by_file.get(f, []))[:20],
        })
    community_labels: dict[int, str] = {}
    members: dict[int, list[str]] = defaultdict(list)
    for node in nodes:
        members[node["community"]].append(node["id"])
    for cid, items in members.items():
        common = Counter("/".join(Path(i).parts[:2]) if len(Path(i).parts) > 2 else (Path(i).parts[0] if len(Path(i).parts) > 1 else ".") for i in items).most_common(1)
        community_labels[cid] = common[0][0] if common else f"group-{cid}"
    hot_ranked = [f for f in sorted(kept, key=lambda f: (-indegree.get(f, 0), -outdegree.get(f, 0), f)) if indegree.get(f, 0) > 0][:10]
    if not hot_ranked:
        hot_ranked = [f for f in sorted(kept, key=lambda f: (-degree.get(f, 0), f))[:6] if degree.get(f, 0) > 0]
    hot_files = [
        {"path": f, "label": _label(f), "indegree": indegree.get(f, 0), "outdegree": outdegree.get(f, 0), "community": communities.get(f, 0), "hot": f in hot_ids}
        for f in hot_ranked
    ]
    god_nodes = [{"id": f, "label": _label(f), "degree": degree.get(f, 0), "indegree": indegree.get(f, 0)} for f in ranked[:6] if degree.get(f, 0) > 0]
    digest, stats = fingerprint(project, all_files)
    languages = Counter(LANG_BY_EXT.get(_ext(f), _ext(f).lstrip(".") or "file") for f in kept)
    graph = {
        "ok": True,
        "domain": "Graph",
        "project": str(project),
        "generated_at": now(),
        "engine": "neuroforge-v2-icg",
        "graph_schema_version": 1,
        "approach": "graphify-inspired evidence-tagged file graph (EXTRACTED imports + INFERRED API calls); local deterministic, no LLM, no vector store",
        "stats": {
            "files_total": len(all_files),
            "files_scanned": len(all_files),
            "files_shown": len(kept),
            "edges_shown": len(edges),
            "max_nodes": limit,
            "truncated": len(all_files) > len(kept),
            "languages": dict(languages.most_common()),
            "communities": len(members),
            "extracted_edges": sum(1 for e in edges if e["confidence"] == "EXTRACTED"),
            "inferred_edges": sum(1 for e in edges if e["confidence"] == "INFERRED"),
        },
        "nodes": nodes,
        "edges": edges,
        "hot_files": hot_files,
        "god_nodes": god_nodes,
        "communities": [{"id": cid, "label": community_labels.get(cid, f"group-{cid}"), "size": len(items)} for cid, items in sorted(members.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
        "fingerprint": digest,
        "file_stats": stats,
        "blind_spots": [
            "Static imports and literal API URLs only; dynamic imports, reflection, dependency injection and runtime routing are inferred poorly or missed.",
            "Non-literal frontend URLs and ORM relations are not edges unless a matching route literal exists.",
        ],
        "note": "EXTRACTED edges come from resolved static imports; INFERRED edges are heuristic and carry lower confidence.",
    }
    if persist:
        out_dir = safe_project_state_path(project, "graph")
        _save_graph(out_dir, graph, scanned)
    return graph


infer_api_edges = _api_edges


def _save_graph(out_dir: Path, graph: dict[str, Any], scanned: dict[str, Any] | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    ship = {k: v for k, v in graph.items() if k != "file_stats"}
    write_json(out_dir / "graph.json", ship)
    write_json(out_dir / "fingerprint.json", {"fingerprint": graph["fingerprint"], "files": graph["file_stats"], "generated_at": graph["generated_at"]})
    safe_neuroforge_path(out_dir / "GRAPH_REPORT.md").write_text(render_report(graph), encoding="utf-8")


def render_report(graph: dict[str, Any]) -> str:
    s = graph["stats"]
    lines = [
        "# Causal Graph Report",
        "",
        f"- Project: `{graph['project']}`",
        f"- Generated: {graph['generated_at']}",
        f"- Files shown: **{s['files_shown']}** of {s['files_total']} (max {s['max_nodes']})",
        f"- Edges: **{s['edges_shown']}** ({s['extracted_edges']} EXTRACTED, {s['inferred_edges']} INFERRED)",
        f"- Languages: {', '.join(f'{k} {v}' for k, v in s['languages'].items()) or 'none detected'}",
        "- Interactive view: `.neuroforge/graph/index.html`",
        "",
        "## God nodes (most connected)",
        "",
    ]
    for item in graph.get("god_nodes") or []:
        lines.append(f"- `{item['id']}` — degree {item['degree']} (imported by {item['indegree']})")
    lines += ["", "## Hot files (highest indegree — load-bearing)", ""]
    for item in graph.get("hot_files") or []:
        lines.append(f"- `{item['path']}` — {item['indegree']} importer(s), {item['outdegree']} import(s)")
    if not graph.get("hot_files"):
        lines.append("- No import edges were found; graph may only contain isolated files.")
    lines += ["", "## Subsystems (label propagation)", ""]
    for group in (graph.get("communities") or [])[:12]:
        lines.append(f"- Group {group['id']} · `{group['label']}` · {group['size']} files")
    lines += ["", "## Blind spots", ""] + [f"- {item}" for item in graph.get("blind_spots") or []]
    lines += ["", "_Every edge is tagged EXTRACTED (explicit in source, resolved statically) or INFERRED (heuristic URL match). The graph is advisory evidence, not proof of runtime behavior._", ""]
    return "\n".join(lines)


def parse_diff_paths(text: str) -> list[str]:
    found: list[str] = []
    patterns = [
        re.compile(r"^diff --git a/(.+?) b/(.+)$"),
        re.compile(r"^\+\+\+ b/(.+)$"),
        re.compile(r"^--- a/(.+)$"),
        re.compile(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$"),
        re.compile(r"^Index: (.+)$"),
    ]
    for raw in str(text or "").splitlines():
        line = raw.rstrip("\r")
        for pattern in patterns:
            m = pattern.match(line)
            if not m:
                continue
            path = m.group(m.lastindex or 1).strip()
            if path == "/dev/null" or not path:
                continue
            path = path.replace("\\", "/")
            while path.startswith("./"):
                path = path[2:]
            if path not in found:
                found.append(path)
    return found


def _match_nodes(graph: dict[str, Any], candidates: list[str]) -> tuple[list[str], list[str]]:
    ids = {n["id"] for n in graph["nodes"]}
    by_base: dict[str, list[str]] = defaultdict(list)
    for node in graph["nodes"]:
        by_base[node["short"]].append(node["id"])
    matched: list[str] = []
    unknown: list[str] = []
    for raw in candidates:
        candidate = str(raw or "").replace("\\", "/")
        while candidate.startswith("./"):
            candidate = candidate[2:]
        if candidate in ids:
            matched.append(candidate)
        elif candidate.startswith("a/") or candidate.startswith("b/"):
            stripped = candidate[2:]
            (matched if stripped in ids else unknown).append(stripped)
        else:
            hits = by_base.get(Path(candidate).name, [])
            if len(hits) == 1:
                matched.append(hits[0])
            else:
                unknown.append(candidate)
    return sorted(set(matched)), sorted(set(unknown))


def blast_cone(graph: dict[str, Any], changed_files: list[str], *, depth: int = 6) -> dict[str, Any]:
    reverse: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in graph["edges"]:
        reverse[edge["target"]].append(edge)
    seeds, unknown = _match_nodes(graph, changed_files)
    cone: set[str] = set()
    used_edges: list[dict[str, Any]] = []
    queue: deque[tuple[str, int]] = deque((seed, 0) for seed in seeds)
    levels: dict[str, int] = {seed: 0 for seed in seeds}
    while queue:
        target, level = queue.popleft()
        if level >= depth:
            continue
        for edge in reverse.get(target, []):
            used_edges.append(edge)
            src = edge["source"]
            if src in levels:
                continue
            levels[src] = level + 1
            cone.add(src)
            queue.append((src, level + 1))
    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    affected_tests = sorted(f for f in cone if nodes_by_id.get(f, {}).get("kind") == "test" or is_test_file(f))
    affected_routes = sorted({r for f in cone | set(seeds) for r in (nodes_by_id.get(f, {}).get("routes") or [])})
    affected_models = sorted({m for f in cone | set(seeds) for m in (nodes_by_id.get(f, {}).get("models") or [])})
    if any(nodes_by_id.get(f, {}).get("kind") == "test" for f in seeds):
        affected_tests = sorted(set(affected_tests) | set(seeds))
    return {
        "ok": True,
        "seeds": seeds,
        "unknown_files": unknown,
        "blast_cone": sorted(cone),
        "levels": {k: v for k, v in levels.items() if k in cone},
        "edges": used_edges,
        "affected_tests": affected_tests,
        "affected_routes": affected_routes,
        "affected_models": affected_models,
        "risk": "high" if affected_routes or affected_models else ("medium" if cone else "low"),
        "depth": depth,
        "note": "Blast cone = files that transitively depend on the changed files. INFERRED edges are heuristic; dynamic imports may be missing.",
    }


def status(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    graph_file = safe_project_state_path(project, "graph") / "graph.json"
    fp_file = safe_project_state_path(project, "graph") / "fingerprint.json"
    if not graph_file.is_file():
        return {"ok": True, "exists": False, "stale": True, "project": str(project), "html": str(safe_project_state_path(project, "graph") / "index.html"), "note": "No causal graph has been built yet."}
    saved_fp = read_json(fp_file, {}) or {}
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    current_fp, _ = fingerprint(project, files)
    prior = saved_fp.get("files") or {}
    _, current_stats = fingerprint(project, files)
    added = sorted(set(current_stats) - set(prior))
    removed = sorted(set(prior) - set(current_stats))
    modified = sorted(f for f in set(prior) & set(current_stats) if prior[f] != current_stats[f])
    graph = read_json(graph_file, {}) or {}
    return {
        "ok": True,
        "exists": True,
        "stale": current_fp != saved_fp.get("fingerprint"),
        "project": str(project),
        "generated_at": graph.get("generated_at"),
        "stats": graph.get("stats"),
        "html": str(safe_project_state_path(project, "graph") / "index.html"),
        "json": str(graph_file),
        "added": added[:50],
        "removed": removed[:50],
        "modified": modified[:50],
        "changes_count": len(added) + len(removed) + len(modified),
    }


def write_html(graph: dict[str, Any], output: str | Path) -> str:
    out = safe_neuroforge_path(Path(output).expanduser())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(graph), encoding="utf-8")
    return str(out)


def build_and_write(project_path: str | Path, *, html: bool = True, output: str | Path | None = None, max_nodes: int = 300, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    graph = build_graph(project, max_nodes=max_nodes, scanned=scanned, persist=True)
    html_path = ""
    if html:
        html_path = write_html(graph, output or (safe_project_state_path(project, "graph") / "index.html"))
    graph["html"] = html_path
    graph["json"] = str(safe_project_state_path(project, "graph") / "graph.json")
    return graph


def auto_update(project_path: str | Path, *, html: bool = True) -> dict[str, Any]:
    """Refresh the saved graph only when a graph already exists and the tree changed."""
    project = Path(project_path).expanduser().resolve()
    st = status(project)
    if not st.get("exists"):
        return {"ok": True, "exists": False, "updated": False, "reason": "No graph has been built yet."}
    if not st.get("stale"):
        return {"ok": True, "exists": True, "updated": False, "reason": "Graph is up to date.", "status": st}
    graph = build_and_write(project, html=html)
    return {"ok": True, "exists": True, "updated": True, "changes": {"added": st["added"], "removed": st["removed"], "modified": st["modified"]}, "graph": {k: graph[k] for k in ("generated_at", "stats", "html", "json", "fingerprint")}}


def run_graph(
    project_path: str | Path,
    *,
    html: bool = True,
    output: str | Path | None = None,
    max_nodes: int = 300,
    diff_text: str = "",
    changed_files: list[str] | None = None,
    build: bool = True,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    if build:
        graph = build_and_write(project, html=html, output=output, max_nodes=max_nodes)
    else:
        graph = read_json(safe_project_state_path(project, "graph") / "graph.json", None)
        if not graph:
            graph = build_and_write(project, html=html, output=output, max_nodes=max_nodes)
        else:
            graph["html"] = str(safe_project_state_path(project, "graph") / "index.html")
    candidates = list(changed_files or [])
    if diff_text:
        candidates += parse_diff_paths(diff_text)
    payload = dict(graph)
    payload["html"] = graph.get("html") or str(output or (safe_project_state_path(project, "graph") / "index.html"))
    if candidates:
        payload["blast"] = blast_cone(graph, candidates)
    payload["git"] = {k: v for k, v in gitops.status(project).items() if k in {"is_repo", "branch", "head", "dirty", "clean", "changes"}}
    payload["auto_update"] = "Studio and `neuroforge graph` rebuild when the fingerprint changes; run `neuroforge graph --build` to create index.html for a project."
    return payload


_HTML_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Causal Graph · __PROJECT_NAME__</title>
<style>
:root{--bg:#070b14;--panel:#0e1523;--panel2:#111a2c;--line:#1d2a44;--txt:#e6edf8;--muted:#8ea1c2;--teal:#35d7c4;--teal2:#7ef4e6;--amber:#ffb454;--red:#ff6b5f;--sel:#ffd166}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:radial-gradient(1200px 700px at 55% 40%,#0d192c 0%,#070b14 70%);color:var(--txt);font:14px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--teal)}
.app{display:flex;flex-direction:column;height:100%;min-height:100vh}
header{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:18px 24px 12px}
.brand{display:flex;gap:12px;align-items:flex-start}
.mark{width:34px;height:34px;border-radius:10px;border:1px solid #1f3a52;background:#0d1b2a;display:grid;place-items:center;color:var(--teal);font-weight:800}
.eyebrow{font-size:11px;letter-spacing:.18em;color:var(--muted);font-weight:700;margin-bottom:2px}
h1{font-size:26px;line-height:1.15;margin:0 0 6px;font-weight:800;letter-spacing:-.01em}
.sub{color:var(--muted);font-size:12.5px;max-width:760px}
.live{display:inline-flex;align-items:center;gap:7px;border:1px solid #1d4b45;color:var(--teal2);background:#0a2320;padding:5px 12px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap}
.live i{width:7px;height:7px;border-radius:50%;background:var(--teal);display:inline-block;box-shadow:0 0 8px var(--teal)}
.grid{display:grid;grid-template-columns:260px minmax(0,1fr) 330px;gap:14px;padding:6px 24px 22px;flex:1;min-height:0}
.col{display:flex;flex-direction:column;gap:14px;min-width:0}
.card{background:linear-gradient(180deg,#101a2c,#0c1422);border:1px solid var(--line);border-radius:16px;padding:16px;box-shadow:0 10px 30px rgba(0,0,0,.25)}
.card h2{font-size:11px;letter-spacing:.16em;color:#b9c7e0;margin:0 0 10px;font-weight:800}
.stats{display:grid;gap:8px}.stat{display:flex;justify-content:space-between;color:var(--muted);font-size:13px}.stat b{color:#fff;font-size:15px}
.hot-list{display:flex;flex-direction:column;gap:3px;max-height:290px;overflow:auto}
.hot{display:flex;align-items:center;gap:8px;background:transparent;border:0;color:var(--txt);font:inherit;padding:6px 6px;border-radius:8px;cursor:pointer;text-align:left;width:100%}
.hot:hover{background:#132039}.hot .flame{color:var(--amber);width:14px;flex:0 0 auto}.hot .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:12.5px}.hot .ct{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.comm{display:flex;justify-content:space-between;gap:8px;font-size:12px;color:var(--muted);padding:3px 0}.comm b{color:#d7e3f8;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.stage{position:relative;min-height:560px;flex:1;overflow:hidden;padding:0;background:radial-gradient(600px 360px at 50% 45%,#0d1a2f 0%,#080e1a 75%)}
#graph{width:100%;height:100%;min-height:560px;display:block;cursor:grab}
#graph.dragging{cursor:grabbing}
.node circle{cursor:pointer;transition:stroke .12s,fill .12s}.node text{pointer-events:none;font-size:10px;fill:#c9d8ef;paint-order:stroke;stroke:#070b14;stroke-width:3px;stroke-linejoin:round;opacity:0;transition:opacity .15s}
.node.show-label text,.node.hot text,.node.selected text,.node.blast text,.node.seed text{opacity:1}
.edge{stroke:#2c4468;stroke-opacity:.55;stroke-width:1}.edge.inferred{stroke-dasharray:4 4;stroke:#3f6c8f}.edge.hot-edge{stroke:#4b86a8;stroke-opacity:.95}.edge.blast-edge{stroke:var(--amber);stroke-opacity:.95;stroke-width:1.7}.edge.dim{stroke-opacity:.12}
.legend{position:absolute;right:18px;bottom:18px;background:rgba(10,17,30,.92);border:1px solid var(--line);border-radius:12px;padding:11px 14px;font-size:11.5px;color:var(--muted);display:grid;gap:6px;min-width:190px}
.legend b{display:block;color:#dbe7fb;font-size:10px;letter-spacing:.12em;margin-bottom:2px}
.legend span{display:flex;align-items:center;gap:8px}.dot{width:9px;height:9px;border-radius:50%;display:inline-block}
.hint{position:absolute;left:16px;bottom:16px;color:#7185a6;font-size:11px}
.right h2{letter-spacing:.12em}
.empty{color:var(--muted);font-size:12.5px;line-height:1.65}
.kv{display:grid;gap:5px;font-size:12.5px}.kv div{display:flex;justify-content:space-between;gap:10px}.kv span{color:var(--muted)}
.path{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;color:var(--teal2);word-break:break-all;margin:4px 0 10px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}.chip{border:1px solid #24405c;background:#0e2033;color:#cde9f5;border-radius:999px;padding:3px 9px;font-size:11px;cursor:pointer}.chip:hover{border-color:var(--teal)}
.nbr{display:block;width:100%;text-align:left;background:transparent;border:0;color:#cfe0f5;padding:4px 6px;border-radius:7px;cursor:pointer;font:inherit;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.nbr:hover{background:#132039}
.arrow-in{color:var(--teal)}.arrow-out{color:#8fb7ff}
.blast textarea{width:100%;min-height:112px;background:#0a1322;border:1px solid #213350;border-radius:10px;color:#dbe7fb;padding:9px 10px;font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;resize:vertical}
.blast button.go{width:100%;margin-top:8px;background:linear-gradient(90deg,#1c8f86,#2bb7a6);border:0;color:#041514;font-weight:800;border-radius:10px;padding:9px;cursor:pointer}
.blast button.go:hover{filter:brightness(1.08)}
.steps{color:var(--muted);font-size:12.3px;line-height:1.65}.steps b{color:#e7f0ff}
.examples{display:grid;gap:6px;margin-top:10px}.ex{display:flex;justify-content:space-between;gap:8px;align-items:center;border:1px solid #1f3350;background:#0d1a2c;border-radius:10px;padding:8px 10px;color:#d9e6f7;font-size:12px;cursor:pointer;text-align:left;font-family:inherit}
.ex:hover{border-color:var(--teal)}.ex small{color:var(--muted);font-size:10.5px;white-space:nowrap}
.result{margin-top:10px;font-size:12px;color:#d7e5f8}.result .warn{color:var(--amber)}.result .ok{color:var(--teal2)}
.zoombar{position:absolute;left:16px;top:14px;display:flex;gap:6px}.zoombar button{background:rgba(12,21,36,.9);border:1px solid var(--line);color:#bcd0ea;border-radius:8px;width:28px;height:28px;cursor:pointer;font-weight:700}
@media (max-width:1100px){.grid{grid-template-columns:1fr}.stage{min-height:460px;order:-1}.hot-list{max-height:180px}}
</style>
</head>
<body>
<div class="app">
  <header>
    <div class="brand">
      <div class="mark">G</div>
      <div>
        <div class="eyebrow">NEUROFORGE · __PROJECT_NAME__</div>
        <h1>Causal graph</h1>
        <div class="sub">Every file and every import. Click a node to see its neighbors. Paste a diff to see the blast radius — the upstream cone of files that would be affected if the change introduced a regression. Edges are tagged EXTRACTED (static imports) or INFERRED (heuristic API calls).</div>
      </div>
    </div>
    <span class="live"><i></i> __GENERATED_AT__</span>
  </header>
  <div class="grid">
    <div class="col">
      <section class="card"><h2>STATS</h2>
        <div class="stats">
          <div class="stat"><span>Files</span><b id="s-files">__FILES__</b></div>
          <div class="stat"><span>Edges</span><b id="s-edges">__EDGES__</b></div>
          <div class="stat"><span>Shown</span><b id="s-shown">__SHOWN__</b></div>
          <div class="stat"><span>Inferred edges</span><b id="s-inf">__INFERRED__</b></div>
        </div>
      </section>
      <section class="card"><h2>HOT FILES</h2>
        <div class="steps" style="margin-bottom:8px">Highest indegree — the load-bearing ones.</div>
        <div class="hot-list" id="hot-list"></div>
      </section>
      <section class="card"><h2>SUBSYSTEMS</h2><div id="communities"></div></section>
    </div>
    <div class="card stage">
      <div class="zoombar"><button id="zoom-in" title="Zoom in">+</button><button id="zoom-out" title="Zoom out">−</button><button id="zoom-fit" title="Fit">⤢</button></div>
      <svg id="graph" viewBox="0 0 900 640" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Causal dependency graph"></svg>
      <div class="hint">Scroll to zoom · drag background to pan · click a node to inspect</div>
      <div class="legend"><b>LEGEND</b>
        <span><i class="dot" style="background:#35d7c4"></i> hot file (high indegree)</span>
        <span><i class="dot" style="background:#ffd166"></i> selected</span>
        <span><i class="dot" style="background:#ff9a4d"></i> blast cone</span>
        <span><i class="dot" style="background:#ff6b5f"></i> seed (diff touches)</span>
      </div>
    </div>
    <div class="col right">
      <section class="card" id="selected-card">
        <h2 id="sel-title">NOTHING SELECTED</h2>
        <div id="sel-body" class="empty">Click any node on the graph or a hot file on the left to see its neighbors. Or paste a diff below to see the blast radius.</div>
      </section>
      <section class="card blast">
        <h2>BLAST A DIFF</h2>
        <div class="steps">See which files would break if a change introduced a bug.<br><br><b>What this does:</b> paste a diff, and the graph highlights every file that depends on the changed files — the "blast cone" of potential breakage.<br><br><b>How to get a diff:</b> in your terminal, run <code>git diff</code> or <code>git diff HEAD~1</code> and copy the output.</div>
        <div class="examples" id="examples"></div>
        <textarea id="diff-box" aria-label="Paste a diff"></textarea>
        <button class="go" id="diff-go">Analyze diff</button>
        <div class="result" id="blast-result"></div>
      </section>
    </div>
  </div>
</div>
<script id="graph-data" type="application/json">__GRAPH_JSON__</script>
<script>
(function(){
  const G = JSON.parse(document.getElementById('graph-data').textContent);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const svg = document.getElementById('graph');
  const NS = 'http://www.w3.org/2000/svg';
  const W = 900, H = 640;
  const nodes = G.nodes.map((n,i)=>({...n,x: 0,y: 0,vx: 0,vy: 0,idx: i}));
  const byId = new Map(nodes.map(n=>[n.id,n]));
  const edges = G.edges.map(e=>({...e})).filter(e=>byId.has(e.source)&&byId.has(e.target));
  const adj = new Map(nodes.map(n=>[n.id,{out:[],in:[]}]));
  edges.forEach(e=>{adj.get(e.source).out.push(e);adj.get(e.target).in.push(e);});
  // deterministic initial layout: spiral by community
  nodes.forEach((n,i)=>{const a=i*2.399963; const r=22*Math.sqrt(i+1); n.x=W/2+Math.cos(a)*r*1.25; n.y=H/2+Math.sin(a)*r*0.82;});
  // force-directed layout (Fruchterman-Reingold style), deterministic
  const area = W*H; const k = Math.sqrt(area/Math.max(1,nodes.length))*(nodes.length<40?0.34:0.78);
  const gravity = nodes.length<40?0.06:0.012;
  const iterations = nodes.length>160?70:140;
  for(let it=0; it<iterations; it++){
    const temp = (1-it/iterations)*28+1;
    for(let i=0;i<nodes.length;i++){nodes[i].vx=0;nodes[i].vy=0;}
    for(let i=0;i<nodes.length;i++){
      const a=nodes[i];
      for(let j=i+1;j<nodes.length;j++){
        const b=nodes[j]; let dx=a.x-b.x, dy=a.y-b.y; let d2=dx*dx+dy*dy; if(d2<0.01){dx=((i*7+j)%5)-2+0.1;dy=((i*3+j)%7)-3+0.1;d2=dx*dx+dy*dy;}
        const d=Math.sqrt(d2); const rep=(k*k)/d;
        a.vx+=(dx/d)*rep; a.vy+=(dy/d)*rep; b.vx-=(dx/d)*rep; b.vy-=(dy/d)*rep;
      }
    }
    for(const e of edges){
      const a=byId.get(e.source), b=byId.get(e.target); let dx=b.x-a.x, dy=b.y-a.y; const d=Math.max(0.01,Math.sqrt(dx*dx+dy*dy));
      const att=(d*d)/k*(e.confidence==='INFERRED'?0.55:0.85);
      a.vx+=(dx/d)*att; a.vy+=(dy/d)*att; b.vx-=(dx/d)*att; b.vy-=(dy/d)*att;
    }
    for(const n of nodes){
      const cx=W/2, cy=H/2; n.vx+=(cx-n.x)*gravity; n.vy+=(cy-n.y)*gravity;
      const sp=Math.sqrt(n.vx*n.vx+n.vy*n.vy); const lim=Math.min(sp,temp);
      if(sp>0){n.x+=n.vx/sp*lim; n.y+=n.vy/sp*lim;}
      n.x=Math.max(34,Math.min(W-34,n.x)); n.y=Math.max(34,Math.min(H-34,n.y));
    }
  }
  const maxIn = Math.max(1,...nodes.map(n=>n.indegree));
  const radius = n => 3.4 + Math.sqrt(n.indegree/maxIn)*10 + Math.min(4, n.outdegree*0.35);
  const svgEl = (tag, attrs={}) => { const el=document.createElementNS(NS,tag); for(const [key,val] of Object.entries(attrs)) el.setAttribute(key,val); return el; };
  const view = {x:0,y:0,w:W,h:H};
  const applyView = () => svg.setAttribute('viewBox', `${view.x} ${view.y} ${view.w} ${view.h}`);
  const edgeLayer = svgEl('g'), nodeLayer = svgEl('g'); svg.append(edgeLayer, nodeLayer);
  const edgeEls = edges.map(e=>{const line=svgEl('line',{class:'edge'+(e.confidence==='INFERRED'?' inferred':''),'stroke-width': e.confidence==='INFERRED'?1:1.2}); edgeLayer.append(line); return line;});
  const nodeEls = new Map();
  for(const n of nodes){
    const g = svgEl('g',{class:'node'+(n.hot?' hot':''),'data-id':n.id});
    const c = svgEl('circle',{r:radius(n),fill:n.hot?'#35d7c4':'#4f86a8',stroke:'#08111f','stroke-width':1.5});
    const t = svgEl('text',{x:radius(n)+4,y:4}); t.textContent = n.label.length>34?('…'+n.label.slice(-33)):n.label;
    const title = svgEl('title'); title.textContent = n.id + '\nimports: '+n.outdegree+' · imported by: '+n.indegree;
    g.append(title,c,t); nodeLayer.append(g); nodeEls.set(n.id,g);
  }
  let selected=null, blast=null;
  function refresh(){
    for(const n of nodes){
      const g=nodeEls.get(n.id); const c=g.querySelector('circle'); g.setAttribute('transform','translate('+n.x.toFixed(1)+' '+n.y.toFixed(1)+')');
      let fill = n.hot?'#35d7c4':'#4f86a8', stroke='#08111f', sw=1.5, r=radius(n);
      if(blast){ if(blast.seeds.includes(n.id)){fill='#ff6b5f';stroke='#ffd7d3';sw=2.2;r=radius(n)+2;} else if(blast.cone.includes(n.id)){fill='#ff9a4d';stroke='#ffe0bd';sw=2;} else {fill='#2d425e';} }
      if(selected===n.id){fill='#ffd166';stroke='#fff4cf';sw=2.6;r=Math.max(r,radius(n)+2.5);}
      c.setAttribute('fill',fill); c.setAttribute('stroke',stroke); c.setAttribute('stroke-width',sw); c.setAttribute('r',r);
      g.classList.toggle('selected', selected===n.id);
      g.classList.toggle('seed', !!(blast&&blast.seeds.includes(n.id)));
      g.classList.toggle('blast', !!(blast&&blast.cone.includes(n.id)&&!blast.seeds.includes(n.id)));
    }
    const blastEdges = new Set((blast?blast.edges:[]).map(e=>e.source+'\u0000'+e.target));
    edges.forEach((e,i)=>{
      const el=edgeEls[i]; let cls='edge'+(e.confidence==='INFERRED'?' inferred':'');
      if(blast){ if(blastEdges.has(e.source+'\u0000'+e.target)){cls+=' blast-edge';} else if(selected && (e.source===selected||e.target===selected)){cls+=' hot-edge';} else {cls+=' dim';} }
      else if(selected && (e.source===selected||e.target===selected)){cls+=' hot-edge';}
      else if(e.source===selected||e.target===selected){cls+=' hot-edge';}
      el.setAttribute('class',cls); el.setAttribute('x1',byId.get(e.source).x); el.setAttribute('y1',byId.get(e.source).y); el.setAttribute('x2',byId.get(e.target).x); el.setAttribute('y2',byId.get(e.target).y);
    });
    document.getElementById('s-files').textContent = G.stats.files_total;
    document.getElementById('s-edges').textContent = edges.length;
    document.getElementById('s-shown').textContent = nodes.length + ' / ' + G.stats.max_nodes;
    document.getElementById('s-inf').textContent = edges.filter(e=>e.confidence==='INFERRED').length;
  }
  function draw(){ refresh(); }
  function selectNode(id){
    selected = selected===id?null:id;
    const card=document.getElementById('sel-title'), body=document.getElementById('sel-body');
    if(!selected){ card.textContent='NOTHING SELECTED'; body.className='empty'; body.textContent='Click any node on the graph or a hot file on the left to see its neighbors. Or paste a diff below to see the blast radius.'; draw(); return; }
    const n=byId.get(selected); const a=adj.get(selected);
    card.textContent = n.short.toUpperCase();
    body.className=''; body.innerHTML='';
    const path=document.createElement('div'); path.className='path'; path.textContent=n.id; body.append(path);
    const kv=document.createElement('div'); kv.className='kv';
    const subsystem = (G.communities.find(c=>c.id===n.community)||{}).label||('group '+n.community); kv.innerHTML=`<div><span>Imported by (dependents)</span><b>${esc(n.indegree)}</b></div><div><span>Imports (dependencies)</span><b>${esc(n.outdegree)}</b></div><div><span>Language / kind</span><b>${esc(n.language)} · ${esc(n.kind)}</b></div><div><span>Subsystem</span><b>${esc(subsystem)}</b></div><div><span>Hottest path</span><b>${n.hot?'yes':'no'}</b></div>`;
    body.append(kv);
    if(n.routes&&n.routes.length){const r=document.createElement('div');r.className='chips';n.routes.forEach(p=>{const s=document.createElement('span');s.className='chip';s.textContent=p;r.append(s);});body.append(r);}
    const addList=(title,list,arrow,cls)=>{ if(!list.length) return; const h=document.createElement('div'); h.style.cssText='margin-top:10px;color:#9db2d2;font-size:11px;letter-spacing:.08em;font-weight:700'; h.textContent=title; body.append(h); list.slice(0,18).forEach(e=>{const other=e.source===selected?e.target:e.source; const b=document.createElement('button'); b.className='nbr'; b.innerHTML=`<span class="${esc(cls)}">${esc(arrow)}</span> ${esc(other)} <span style="color:#6f86a8;font-size:10.5px"> (${esc(e.kind)}, ${esc(e.confidence)})</span>`; b.onclick=()=>selectNode(other); body.append(b);}); if(list.length>18){const m=document.createElement('div');m.className='empty';m.textContent='…and '+(list.length-18)+' more';body.append(m);} };
    addList('IMPORTED BY', a.in, '←', 'arrow-in');
    addList('IMPORTS', a.out, '→', 'arrow-out');
    draw();
  }
  // pan + zoom
  let dragging=false, moved=false, last={x:0,y:0};
  svg.addEventListener('pointerdown',ev=>{ if(ev.target.closest('.node')) return; dragging=true; moved=false; last={x:ev.clientX,y:ev.clientY}; svg.classList.add('dragging'); svg.setPointerCapture(ev.pointerId); });
  svg.addEventListener('pointermove',ev=>{ if(!dragging) return; const rect=svg.getBoundingClientRect(); const sx=view.w/Math.max(1,rect.width), sy=view.h/Math.max(1,rect.height); const dx=(ev.clientX-last.x)*sx, dy=(ev.clientY-last.y)*sy; if(Math.abs(dx)+Math.abs(dy)>0.5) moved=true; view.x-=dx; view.y-=dy; last={x:ev.clientX,y:ev.clientY}; applyView(); });
  svg.addEventListener('pointerup',()=>{dragging=false;svg.classList.remove('dragging');});
  svg.addEventListener('wheel',ev=>{ ev.preventDefault(); const f=ev.deltaY>0?1.12:0.89; const rect=svg.getBoundingClientRect(); const mx=view.x+(ev.clientX-rect.left)/Math.max(1,rect.width)*view.w; const my=view.y+(ev.clientY-rect.top)/Math.max(1,rect.height)*view.h; const nw=Math.max(180,Math.min(W*3,view.w*f)), nh=nw*H/W; view.x=mx-(mx-view.x)*(nw/view.w); view.y=my-(my-view.y)*(nh/view.h); view.w=nw; view.h=nh; applyView(); },{passive:false});
  document.getElementById('zoom-in').onclick=()=>{const f=0.82;const cx=view.x+view.w/2,cy=view.y+view.h/2;view.w*=f;view.h*=f;view.x=cx-view.w/2;view.y=cy-view.h/2;applyView();};
  document.getElementById('zoom-out').onclick=()=>{const f=1.22;const cx=view.x+view.w/2,cy=view.y+view.h/2;view.w*=f;view.h*=f;view.x=cx-view.w/2;view.y=cy-view.h/2;applyView();};
  document.getElementById('zoom-fit').onclick=()=>{view.x=0;view.y=0;view.w=W;view.h=H;applyView();};
  // hot list
  const hotList=document.getElementById('hot-list');
  (G.hot_files||[]).forEach(h=>{const b=document.createElement('button'); b.className='hot'; b.innerHTML=`<span class="flame">🔥</span><span class="nm" title="${esc(h.path)}">${esc(h.label)}</span><span class="ct">${esc(h.indegree)}</span>`; b.onclick=()=>{selectNode(h.path); if(!selected) return;}; hotList.append(b);});
  if(!(G.hot_files||[]).length){document.getElementById('hot-list').innerHTML='<div class="empty">No import edges found; the graph has isolated files only.</div>';}
  const comm=document.getElementById('communities'); (G.communities||[]).slice(0,10).forEach(c=>{const d=document.createElement('div'); d.className='comm'; d.innerHTML=`<b title="${esc(c.label)}">${esc(c.label)}</b><span>${esc(c.size)}</span>`; comm.append(d);});
  // examples
  const ex=document.getElementById('examples'); const exTitle=document.createElement('div'); exTitle.className='empty'; exTitle.style.marginTop='10px'; exTitle.innerHTML='<b style="color:#e7f0ff">TRY AN EXAMPLE (CLICK TO LOAD)</b>'; ex.append(exTitle);
  (G.hot_files||[]).slice(0,4).forEach(h=>{const b=document.createElement('button'); b.className='ex'; const date='diff --git a/'+h.path+' b/'+h.path+'\n--- a/'+h.path+'\n+++ b/'+h.path+'\n@@ -1 +1 @@\n-// old line\n+// changed line\n'; b.innerHTML=`<span>${esc(h.label)}</span><small>${esc(h.indegree)} importer${h.indegree===1?'':'s'} · click to load</small>`; b.onclick=()=>{document.getElementById('diff-box').value=date; analyzeDiff();}; ex.append(b);});
  function parseDiffPaths(text){
    const out=[]; for(const raw of text.split(/\r?\n/)){ let p=null; let m;
      if((m=raw.match(/^diff --git a\/(.+?) b\/(.+)$/))) p=m[2];
      else if((m=raw.match(/^\+\+\+ b\/(.+)$/))) p=m[1];
      else if((m=raw.match(/^--- a\/(.+)$/))) p=m[1];
      else if((m=raw.match(/^\*\*\* (?:Update|Add|Delete) File: (.+)$/))) p=m[1];
      else if((m=raw.match(/^Index: (.+)$/))) p=m[1];
      if(p && p!=='/dev/null'){ p=p.replace(/\\/g,'/').replace(/^\.\//,''); if(!out.includes(p)) out.push(p); }
    } return out;
  }
  function analyzeDiff(){
    const box=document.getElementById('diff-box'); const out=document.getElementById('blast-result');
    const paths=parseDiffPaths(box.value||''); if(!paths.length){out.innerHTML='<span class="warn">No file paths found. Paste a unified diff, or load an example above.</span>'; return;}
    const reverse=new Map(); for(const e of edges){ if(!reverse.has(e.target)) reverse.set(e.target,[]); reverse.get(e.target).push(e); }
    const ids=nodes.map(n=>n.id), idset=new Set(ids), byBase=new Map(); nodes.forEach(n=>{if(!byBase.has(n.short))byBase.set(n.short,[]);byBase.get(n.short).push(n.id);});
    const seeds=[], unknown=[];
    for(const p of paths){ const clean=p.replace(/^[ab]\//,''); if(idset.has(clean)){ if(!seeds.includes(clean)) seeds.push(clean); } else { const hits=byBase.get(clean.split('/').pop())||[]; if(hits.length===1){ if(!seeds.includes(hits[0])) seeds.push(hits[0]); } else unknown.push(p); } }
    if(!seeds.length){ blast=null; draw(); out.innerHTML='<span class="warn">Changed files are not in the graph index:</span> '+unknown.slice(0,8).map(x=>'<code>'+esc(x)+'</code>').join(', ')+(unknown.length>8?' …':''); return; }
    const cone=new Set(), levels=new Map(seeds.map(s=>[s,0])), q=seeds.slice(), used=[];
    while(q.length){ const t=q.shift(); const lv=levels.get(t); if(lv>=6) continue; for(const e of (reverse.get(t)||[])){ used.push(e); if(levels.has(e.source)) continue; levels.set(e.source,lv+1); cone.add(e.source); q.push(e.source); } }
    blast={seeds, cone:[...cone], edges:used};
    const affectedTests=[...cone].filter(f=>(byId.get(f).kind==='test')).concat(seeds.filter(f=>byId.get(f).kind==='test'));
    out.innerHTML=`<span class="ok"><b>${esc(seeds.length)} changed file(s)</b> → <b>${esc(cone.size)} dependent file(s)</b></span>`+(affectedTests.length?`<br>Related tests: ${[...new Set(affectedTests)].map(t=>'<code>'+esc(t)+'</code>').join(', ')}`:'')+(unknown.length?`<br><span class="warn">Not indexed:</span> ${unknown.slice(0,6).map(x=>'<code>'+esc(x)+'</code>').join(', ')}`:'')+'<br><span style="color:#8ea1c2">Red = diff seeds · orange = blast cone (files that depend on them)</span>';
    if(!selected) selectNode(null); draw();
  }
  document.getElementById('diff-go').onclick=analyzeDiff;
  svg.addEventListener('click',ev=>{ const g=ev.target.closest('.node'); if(g) selectNode(g.getAttribute('data-id')); });
  svg.addEventListener('pointerdown',()=>{ moved=false; });
  refresh();
  if(G.blast){ blast={seeds:G.blast.seeds,cone:G.blast.blast_cone,edges:G.blast.edges}; draw(); }
})();
</script>
</body>
</html>
"""


def render_html(graph: dict[str, Any]) -> str:
    payload = {k: v for k, v in graph.items() if k not in {"file_stats", "html"}}
    data_json = (
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    project_name = html_escape(re.sub(r"\s+", " ", Path(graph.get("project") or "project").name or "project"), quote=True)
    s = graph["stats"]
    return (
        _HTML_TEMPLATE
        .replace("__PROJECT_NAME__", project_name)
        .replace("__GENERATED_AT__", html_escape(str(graph.get("generated_at") or "")[:19].replace("T", " ") + " UTC", quote=True))
        .replace("__FILES__", html_escape(str(s["files_total"]), quote=True))
        .replace("__EDGES__", html_escape(str(s["edges_shown"]), quote=True))
        .replace("__SHOWN__", html_escape(str(s["files_shown"]) + " / " + str(s["max_nodes"]), quote=True))
        .replace("__INFERRED__", html_escape(str(s["inferred_edges"]), quote=True))
        .replace("__GRAPH_JSON__", data_json)
    )


__all__ = ["blast_cone", "build_and_write", "build_graph", "auto_update", "parse_diff_paths", "render_html", "render_report", "run_graph", "status", "write_html"]
