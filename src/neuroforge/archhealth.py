"""Capability F · Technical Debt & Architecture Health.

Detectors for real architectural defects and maintenance risks using stdlib AST and the
fresh static scan: circular dependencies, excessive coupling, god objects, excessive
complexity, duplicate logic, dead-code candidates, missing tests, dependency risks and
workarounds. Classifies findings (confirmed_defect / maintenance_risk / improvement;
subjective preferences are never treated as defects), prioritizes them with a transparent
rubric and tracks a durable debt lifecycle under .neuroforge/arch/debt.json.
"""
from __future__ import annotations

import ast
import hashlib
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .analyzer import scan_project
from .nfutil import (
    CODE_EXTS,
    is_test_file,
    now,
    read,
    read_json,
    safe_neuroforge_path,
    safe_project_state_path,
    write_json,
)

CLASSIFICATIONS = ["confirmed_defect", "maintenance_risk", "improvement", "subjective_preference"]
DEPRECATED_PACKAGES = {
    "pycrypto": "unmaintained cryptographic library; use cryptography or PyNaCl",
    "python-jose": "low maintenance; prefer PyJWT/authlib",
    "request": "deprecated npm package",
    "request-promise": "deprecated npm package",
    "tslint": "deprecated; migrate to eslint",
    "node-sass": "deprecated; migrate to sass (dart-sass)",
    "enzyme": "archived React test utility",
    "moment": "legacy; prefer date-fns/Luxon/Intl",
    "left-pad": "trivial/archived package",
    "django-rest-framework": "renamed to djangorestframework",
}


def _git_churn(project: Path, rel_path: str) -> int:
    try:
        proc = subprocess.run(["git", "-C", str(project), "log", "--since=90 days ago", "--oneline", "--", rel_path], capture_output=True, timeout=6)
        if proc.returncode != 0:
            return 0
        return len([ln for ln in proc.stdout.decode("utf-8", "replace").splitlines() if ln.strip()])
    except Exception:
        return 0


def _complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
        elif hasattr(ast, "match_case") and isinstance(child, ast.match_case):
            score += 1
    return score


def _docstring_elided_body_dump(func: ast.AST) -> str:
    body = list(getattr(func, "body", []))
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
        body = body[1:]
    return ast.dump(ast.Module(body=body, type_ignores=[]), include_attributes=False)


def _tarjan_scc(nodes: list[str], adjacency: dict[str, list[str]]) -> list[list[str]]:
    index_counter = [0]
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    result: list[list[str]] = []

    def strongconnect(v: str) -> None:
        indices[v] = low[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in adjacency.get(v, []):
            if w not in indices:
                strongconnect(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], indices[w])
        if low[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                result.append(sorted(comp))

    for v in sorted(nodes):
        if v not in indices:
            strongconnect(v)
    return result


def _extract_python(path: Path, rel_path: str) -> dict[str, Any]:
    text = read(path, 500_000)
    out: dict[str, Any] = {"file": rel_path, "loc": len(text.splitlines()), "functions": [], "classes": [], "parse_error": "", "decorated": set()}
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        out["parse_error"] = f"SyntaxError line {exc.lineno}: {exc.msg}"
        return out
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            n_stmts = sum(isinstance(x, ast.stmt) for x in body)
            decorators = []
            for dec in node.decorator_list:
                try:
                    decorators.append(ast.unparse(dec))
                except Exception:
                    decorators.append("decorator")
            complexity = _complexity(node)
            out["functions"].append({
                "name": node.name, "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
                "complexity": complexity, "args": len(node.args.args) + len(node.args.kwonlyargs), "statements": n_stmts,
                "decorators": decorators, "is_private": node.name.startswith("_"), "body_dump": _docstring_elided_body_dump(node) if n_stmts >= 6 else "",
                "is_test": node.name.startswith("test_"), "lines": (getattr(node, "end_lineno", node.lineno) or node.lineno) - node.lineno + 1,
            })
        elif isinstance(node, ast.ClassDef):
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            out["classes"].append({
                "name": node.name, "line": node.lineno, "methods": len(methods), "lines": (getattr(node, "end_lineno", node.lineno) or node.lineno) - node.lineno + 1,
                "bases": [getattr(b, "id", getattr(b, "attr", "")) for b in node.bases],
            })
    out["source"] = text
    return out


def _priority(impact: int, likelihood: int, security: int, churn: int, effort: int, business: int) -> dict[str, Any]:
    """Transparent prioritization rubric (not a probability)."""
    raw = (impact * likelihood * 1.0 + security * 2.0 + min(5, churn) * 1.0 + business * 0.8) / max(1, effort)
    score = round(min(25.0, raw), 2)
    label = "HIGH" if score >= 9 else ("MEDIUM" if score >= 4.5 else "LOW")
    return {"priority_score": score, "priority": label, "formula": "(impact*likelihood + 2*security_implications + min(5,churn_90d) + 0.8*business_criticality) / remediation_effort", "factors": {"impact": impact, "likelihood": likelihood, "security_implications": security, "change_frequency_90d": churn, "remediation_effort": effort, "business_criticality": business}}


def _finding_id(rule: str, subject: str) -> str:
    return "debt-" + hashlib.sha1(f"{rule}|{subject}".encode()).hexdigest()[:10]


def scan_architecture(project_path: str | Path, *, persist: bool = True, rules: dict[str, int] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    cfg = {"complexity": 12, "god_methods": 15, "god_lines": 350, "coupling_fan_in": 12, "coupling_fan_out": 12, "duplicate_min_statements": 6}
    cfg.update(rules or {})
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    file_set = set(files)
    edges = [(str(a), str(b)) for a, b in scanned.get("edges") or [] if str(a) in file_set and str(b) in file_set]
    adjacency: dict[str, list[str]] = defaultdict(list)
    fan_out = Counter()
    fan_in = Counter()
    for a, b in edges:
        adjacency[a].append(b)
        fan_out[a] += 1
        fan_in[b] += 1
    routes_by_file = defaultdict(list)
    for r in scanned["public"].get("routes") or []:
        if r.get("file"):
            routes_by_file[str(r["file"])].append(str(r.get("path") or ""))
    models_by_file = defaultdict(list)
    for m in scanned["public"].get("models") or []:
        if m.get("file"):
            models_by_file[str(m["file"])].append(str(m.get("name") or ""))
    findings: list[dict[str, Any]] = []
    analyzed: dict[str, dict[str, Any]] = {}
    for f in files:
        if Path(f).suffix.lower() != ".py":
            continue
        analyzed[f] = _extract_python(project / f, f)

    def business_factor(f: str) -> int:
        low = f.lower()
        if routes_by_file.get(f) or models_by_file.get(f):
            return 5
        if any(k in low for k in ("auth", "payment", "billing", "security", "checkout", "order", "core")):
            return 5
        if is_test_file(f) or low.endswith(("__init__.py", "settings.py", "urls.py", "wsgi.py", "asgi.py")):
            return 2
        return 3

    def add(rule: str, classification: str, subject: str, file: str, line: int | None, severity: str, evidence: str, why: str, remediation: str, *, impact: int, likelihood: int, security: int = 0, effort: int = 2, remediation_safety: str = "manual_review", confidence: str = "high", extra: dict[str, Any] | None = None) -> None:
        item = {
            "id": _finding_id(rule, subject), "rule": rule, "classification": classification, "subject": subject,
            "file": file, "line": line, "severity": severity, "evidence": evidence, "why_it_matters": why,
            "remediation_proposal": remediation, "remediation_safety": remediation_safety, "confidence": confidence,
            "status": "open",
            **(_priority(impact, likelihood, security, _git_churn(project, file), effort, business_factor(file))),
        }
        if extra:
            item.update(extra)
        findings.append(item)

    # 1) circular dependencies -> confirmed defect
    for comp in _tarjan_scc(files, adjacency):
        cycle_edges = [f"{a} -> {b}" for a in comp for b in adjacency.get(a, []) if b in comp][:12]
        add("circular_dependency", "confirmed_defect", " -> ".join(comp[:6]) + (" -> …" if len(comp) > 6 else ""), comp[0], None, "high" if len(comp) >= 4 else "medium", "; ".join(cycle_edges), "Circular imports couple modules so they cannot be understood, tested or changed independently and can cause import-time failures.", "Extract shared contracts into a lower module, invert one dependency (interface/DI) or merge overly fragmented modules; verify imports in a clean interpreter.", impact=4, likelihood=4, security=1 if any("auth" in c.lower() or "security" in c.lower() for c in comp) else 0, effort=4, remediation_safety="requires_scope_analysis_and_regression", extra={"cycle_files": comp, "cycle_length": len(comp)})
    # 2) coupling
    for f in files:
        if fan_in.get(f, 0) >= cfg["coupling_fan_in"]:
            add("excessive_coupling", "maintenance_risk", f"fan-in:{f}", f, None, "medium", f"{fan_in[f]} project files import {f}; fan-out {fan_out.get(f, 0)}", "A module imported by many others is a change hotspot: every edit has a wide blast radius and stable abstractions are required.", "Check whether it mixes unrelated responsibilities; split into cohesive modules or provide a narrow public API; add tests around it before refactoring.", impact=4, likelihood=4, security=0, effort=3, remediation_safety="requires_scope_analysis_and_regression", extra={"fan_in": fan_in[f], "fan_out": fan_out.get(f, 0), "dependents_sample": sorted([a for a, b in edges if b == f])[:15]})
        if fan_out.get(f, 0) >= cfg["coupling_fan_out"]:
            add("excessive_coupling", "maintenance_risk", f"fan-out:{f}", f, None, "low", f"{f} imports {fan_out[f]} project files", "A module with many outgoing imports is doing too much and is fragile to dependency changes.", "Identify cohesive groups of imports and extract collaborators/façade modules.", impact=3, likelihood=3, security=0, effort=3, remediation_safety="requires_scope_analysis_and_regression", extra={"fan_in": fan_in.get(f, 0), "fan_out": fan_out[f], "dependencies_sample": sorted(adjacency.get(f, []))[:15]})
    # 3) per-Python-file metrics: god objects, complexity, dead code, workarounds
    all_text = {f: read(project / f, 300_000) for f in files if Path(f).suffix.lower() in CODE_EXTS}
    test_files = [f for f in files if is_test_file(f)]
    test_blob = "\n".join(all_text.get(f, "") for f in test_files)
    for f, data in analyzed.items():
        if data.get("parse_error"):
            add("parse_error", "confirmed_defect", f"parse:{f}", f, None, "high", data["parse_error"], "A source file cannot be parsed, so all static analysis and tooling for it is blind.", "Fix the syntax error; re-run `neuroforge arch scan`.", impact=5, likelihood=5, effort=1, remediation_safety="safe_when_obvious", extra={"classification_note": "syntax error blocks analysis"})
        if is_test_file(f):
            continue
        for cls in data["classes"]:
            if cls["methods"] > cfg["god_methods"] or cls["lines"] > cfg["god_lines"]:
                add("god_object", "maintenance_risk", f"{f}#{cls['name']}", f, cls["line"], "medium", f"class {cls['name']} has {cls['methods']} methods across {cls['lines']} lines", "A large class usually concentrates several responsibilities, making focused tests and safe changes harder.", "Group methods by responsibility and extract cohesive collaborators behind clear interfaces; add characterization tests first.", impact=4, likelihood=4, effort=4, remediation_safety="requires_scope_analysis_and_regression", extra={"methods": cls["methods"], "lines": cls["lines"], "bases": cls["bases"]})
        for fn in data["functions"]:
            if fn["complexity"] > cfg["complexity"]:
                add("excessive_complexity", "maintenance_risk", f"{f}#{fn['name']}", f, fn["line"], "high" if fn["complexity"] > cfg["complexity"] * 2 else "medium", f"{fn['name']} has cyclomatic complexity {fn['complexity']} (threshold {cfg['complexity']}) and {fn['lines']} lines", "High branch density multiplies paths that tests must cover and hides defects during review.", "Split by decision branches into named helpers, replace deep nesting with early returns, then run existing tests plus new branch tests.", impact=4, likelihood=4, security=1 if any(k in f.lower() for k in ("auth", "payment", "security")) else 0, effort=3, remediation_safety="requires_scope_analysis_and_regression", extra={"complexity": fn["complexity"], "function_lines": fn["lines"], "threshold": cfg["complexity"]})
            if not is_test_file(f) and not fn["is_private"] and fn["name"] not in {"main", "app", "handler", "lambda_handler", "create_app", "get_db"} and not fn["decorators"] and fn["name"] not in test_blob:
                pattern = re.compile(rf"\b{re.escape(fn['name'])}\b")
                external_hits = sum(1 for g, txt in all_text.items() if g != f and pattern.search(txt))
                own_hits = len(pattern.findall(data.get("source", "")))
                if external_hits == 0 and own_hits <= 1:
                    add("dead_code", "improvement", f"{f}#{fn['name']}", f, fn["line"], "low", f"public function {fn['name']} is defined but never referenced in project files or tests", "Unused code increases reading and maintenance cost; static heuristics can be wrong when frameworks call functions dynamically or via re-exports.", "Confirm it is not an entry point/plugin hook; if unused, remove it and rely on tests/build; never delete during production debugging without scope checks.", impact=2, likelihood=2, effort=1, remediation_safety="needs_confirmation_dynamic_entrypoints", confidence="medium", extra={"own_file_occurrences": own_hits, "external_file_occurrences": external_hits})
        for m in re.finditer(r"(?i)#\s*(workaround|hack|fixme|xxx|temporary\s+fix|band[- ]?aid)\b[^\n]*", data.get("source", "")):
            line_no = data["source"].count("\n", 0, m.start()) + 1
            add("repeated_workaround", "improvement", f"{f}:{line_no}", f, line_no, "low", m.group(0)[:180], "Tracked workarounds accumulate hidden fragility when they stay untracked in code comments.", "Convert to a tracked issue with a reproduction test and owner; remove once the root cause is fixed.", impact=2, likelihood=3, effort=1, remediation_safety="manual_review")
    # 4) duplicate logic (normalized AST dump for Python functions >= min statements)
    by_body: dict[str, list[tuple[str, int, str]]] = defaultdict(list)
    for f, data in analyzed.items():
        if is_test_file(f):
            continue
        for fn in data["functions"]:
            if fn["statements"] >= cfg["duplicate_min_statements"] and fn["body_dump"]:
                # include parameter count to avoid flagging unrelated wrappers with identical arg lists
                by_body[hashlib.sha1((fn["body_dump"] + f"|args={fn['args']}").encode()).hexdigest()].append((f, fn["line"], fn["name"]))
    for digest, items in by_body.items():
        if len(items) < 2:
            continue
        distinct = sorted({(f, ln, n) for f, ln, n in items})
        if len({f for f, _, _ in distinct}) < 2:
            continue  # duplicates inside one file are usually tiny helper patterns; require cross-file reuse
        first = distinct[0]
        add("duplicate_business_logic", "maintenance_risk", f"dup:{digest[:8]}", first[0], first[1], "medium", "identical normalized bodies (>=6 statements, same arity): " + ", ".join(f"{f}:{ln} {n}()" for f, ln, n in distinct[:6]), "When the same logic is copied across files, a fix applied to one copy silently misses the others.", "Confirm the copies implement the same business rule, extract one shared function/module, then re-run tests for all call sites.", impact=4, likelihood=3, effort=3, remediation_safety="requires_scope_analysis_and_regression", confidence="high", extra={"duplicates": [{"file": f, "line": ln, "function": n} for f, ln, n in distinct[:10]]})
    # 5) missing tests (by naming/import relation)
    tested_targets: set[str] = set()
    for a, b in edges:
        if is_test_file(a):
            tested_targets.add(b)
    test_names = " ".join(Path(f).name.lower() for f in test_files)
    if test_files:
        for f in files:
            if is_test_file(f) or Path(f).suffix.lower() != ".py":
                continue
            stem = Path(f).stem
            if stem in {"__init__", "setup", "conftest", "manage", "wsgi", "asgi", "settings"} or stem.startswith("test_"):
                continue
            if f in tested_targets or f"test_{stem.lower()}" in test_names or f"{stem.lower()}_test" in test_names or stem.lower() in test_names:
                continue
            loc = analyzed.get(f, {}).get("loc", 0)
            funcs = len(analyzed.get(f, {}).get("functions", []))
            if funcs == 0 and loc < 20:
                continue
            add("missing_tests", "maintenance_risk", f"tests:{f}", f, 1, "medium" if funcs >= 3 else "low", f"{f} ({loc} lines, {funcs} functions) has no matching test file or test import", "Untested modules regress silently; tests also serve as executable documentation of behavior.", "Add focused tests for the public behavior and failure paths; verify they fail before a fix where applicable.", impact=3, likelihood=4, security=1 if any(k in f.lower() for k in ("auth", "payment", "security")) else 0, effort=2, remediation_safety="safe_additive")
    # 6) dependency risks
    req = project / "requirements.txt"
    if req.is_file():
        for i, line in enumerate(read(req, 80_000).splitlines(), 1):
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("-"):
                continue
            name = re.split(r"[<>=!~;\[\s]", s, maxsplit=1)[0].strip().lower().replace("_", "-")
            if name in DEPRECATED_PACKAGES:
                add("dependency_risk", "maintenance_risk", f"dep:{name}", "requirements.txt", i, "medium", f"requirements.txt uses {name}: {DEPRECATED_PACKAGES[name]}", "Deprecated/unmaintained dependencies stop receiving security fixes and block runtime upgrades.", "Evaluate a maintained alternative, plan a migration and verify behavior with tests before replacing.", impact=3, likelihood=4, security=1, effort=3, remediation_safety="requires_owner_approval_for_major_dependency_change", extra={"package": name, "reason": DEPRECATED_PACKAGES[name]})
            if "==" not in s and "@" not in s and not s.startswith(("git+", "http")):
                add("dependency_risk", "maintenance_risk", f"unpinned:{name}", "requirements.txt", i, "low", f"unpinned requirement line: {s[:100]}", "Unpinned dependencies resolve differently over time, breaking reproducibility and surprise-upgrading transitive packages.", "Pin versions (==) or adopt a lockfile (uv/poetry/pip-tools).", impact=2, likelihood=3, effort=1, remediation_safety="safe_additive", extra={"package": name, "constraint": s[:100]})
    pkg = project / "package.json"
    if pkg.is_file():
        try:
            import json
            data = json.loads(read(pkg, 120_000))
            for section in ("dependencies", "devDependencies"):
                for name, ver in (data.get(section) or {}).items():
                    if name in DEPRECATED_PACKAGES:
                        add("dependency_risk", "maintenance_risk", f"dep:{name}", "package.json", None, "medium", f"package.json uses {name}: {DEPRECATED_PACKAGES[name]}", "Deprecated/unmaintained packages stop receiving fixes and block upgrades.", "Plan a maintained replacement with regression tests.", impact=3, likelihood=4, security=1, effort=3, remediation_safety="requires_owner_approval_for_major_dependency_change", extra={"package": name, "reason": DEPRECATED_PACKAGES[name]})
                    if str(ver).strip() in {"*", "latest", "x"}:
                        add("dependency_risk", "maintenance_risk", f"unpinned:{name}", "package.json", None, "low", f"{name}: '{ver}' allows any future major version", "Wildcard versions make installs non-reproducible.", "Pin a semver range with a lockfile committed (`npm ci`).", impact=2, likelihood=3, effort=1, remediation_safety="safe_additive", extra={"package": name})
        except Exception:
            pass
    # de-duplicate by id and sort
    unique: dict[str, dict[str, Any]] = {}
    for item in findings:
        unique.setdefault(item["id"], item)
    items = sorted(unique.values(), key=lambda x: (-x["priority_score"], x["rule"], x["file"]))
    counts = Counter(item["classification"] for item in items)
    severity = Counter(item["severity"] for item in items)
    for item in items:
        item["lifecycle"] = {"status": "open"}
    result = {
        "ok": True, "domain": "ArchitectureHealth", "project": str(project), "generated_at": now(),
        "rules": cfg, "files_analyzed": len(analyzed), "items": items,
        "health": {
            "confirmed_defects": counts.get("confirmed_defect", 0), "maintenance_risks": counts.get("maintenance_risk", 0),
            "improvements": counts.get("improvement", 0), "subjective_preferences_reported": 0,
            "severity_counts": dict(severity), "status": "at_risk" if counts.get("confirmed_defect") else ("needs_attention" if counts.get("maintenance_risk") else "healthy"),
        },
        "classification_model": {"confirmed_defect": "Demonstrated structural/parse defect (e.g. import cycle, syntax error).", "maintenance_risk": "Measured risk (complexity, coupling, duplication, missing tests, risky deps).", "improvement": "Potential improvement / heuristic candidate needing confirmation.", "subjective_preference": "Never emitted as a defect: naming, formatting or style preferences are excluded."},
        "prioritization": "priority_score = (impact*likelihood + 2*security + min(5, churn_90d) + 0.8*business_criticality) / remediation_effort; HIGH>=9, MEDIUM>=4.5, LOW otherwise. It is a deterministic rubric, not a probability.",
        "limitations": ["Python uses AST; other languages are skipped by metric detectors (import graph still covers JS/TS/Dart lexical edges).", "Dead-code and missing-test heuristics can be wrong for dynamic frameworks, entry points and reflection.", "No automatic refactoring is performed; remediation proposals require scope analysis and regression tests."],
        "source_modified": False,
    }
    if persist:
        result["debt"] = _sync_debt(project, items)
        write_json(safe_project_state_path(project, "arch") / "scan.json", {k: v for k, v in result.items() if k != "debt"})
        lines = ["# Architecture Health & Technical Debt", "", f"- Project: `{project}`", f"- Generated: {result['generated_at']}", f"- Health: **{result['health']['status']}** · confirmed defects {result['health']['confirmed_defects']} · maintenance risks {result['health']['maintenance_risks']} · improvements {result['health']['improvements']}", "", "| Priority | Class | Rule | Subject | File | Evidence |", "|---|---|---|---|---|---|"]
        for it in items[:40]:
            lines.append(f"| {it['priority']} ({it['priority_score']}) | {it['classification']} | {it['rule']} | {str(it['subject'])[:80]} | `{it['file']}:{it.get('line') or '-'}` | {str(it['evidence'])[:140]} |")
        lines += ["", "## Remediation safety", "", "No automatic refactoring is performed. Act only with sufficient evidence, scope analysis and regression verification.", ""]
        safe_neuroforge_path(safe_project_state_path(project, "arch") / "ARCHITECTURE_HEALTH.md").write_text("\n".join(lines), encoding="utf-8")
    return result


def _sync_debt(project: Path, items: list[dict[str, Any]]) -> dict[str, Any]:
    path = safe_project_state_path(project, "arch") / "debt.json"
    store = read_json(path, {"items": {}}) or {"items": {}}
    existing: dict[str, dict[str, Any]] = store.get("items") or {}
    ts = now()
    current_ids = {item["id"] for item in items}
    merged: dict[str, dict[str, Any]] = {}
    for item in items:
        prev = existing.get(item["id"]) or {}
        status = prev.get("status") if prev.get("status") in {"acknowledged", "open"} else "open"
        entry = dict(item)
        entry["first_seen"] = prev.get("first_seen") or ts
        entry["last_seen"] = ts
        entry["status"] = status
        entry["lifecycle"] = {"status": status, "first_seen": entry["first_seen"], "last_seen": ts}
        if status == "acknowledged":
            entry["acknowledged_by"] = prev.get("acknowledged_by", "")
            entry["acknowledged_at"] = prev.get("acknowledged_at", "")
            entry["ack_note"] = prev.get("ack_note", "")
        if prev.get("status") == "resolved":
            entry["reopened_at"] = ts
        merged[item["id"]] = entry
    for did, prev in existing.items():
        if did in current_ids:
            continue
        gone = dict(prev)
        if prev.get("status") != "resolved":
            gone["status"] = "resolved"
            gone["resolved_at"] = ts
            gone["resolved_evidence"] = "detector no longer reports this item in a fresh scan"
        merged[did] = gone
    store = {"schema_version": 1, "updated_at": ts, "items": merged}
    write_json(path, store)
    active = [i for i in merged.values() if i.get("status") in {"open", "acknowledged"}]
    return {
        "store": str(path), "open": sum(1 for i in merged.values() if i.get("status") == "open"),
        "acknowledged": sum(1 for i in merged.values() if i.get("status") == "acknowledged"),
        "resolved": sum(1 for i in merged.values() if i.get("status") == "resolved"),
        "active": len(active), "new_ids": [i["id"] for i in active if i.get("first_seen") == ts],
        "resolved_now": [i["id"] for i in merged.values() if i.get("status") == "resolved" and i.get("resolved_at") == ts],
    }


def list_debt(project_path: str | Path, *, status: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    store = read_json(safe_project_state_path(project, "arch") / "debt.json", {"items": {}}) or {"items": {}}
    items = list((store.get("items") or {}).values())
    if status:
        items = [i for i in items if i.get("status") == status]
    items.sort(key=lambda i: ({"open": 0, "acknowledged": 1, "resolved": 2}.get(i.get("status", ""), 9), -float(i.get("priority_score") or 0)))
    return {"ok": True, "domain": "ArchitectureHealth", "count": len(items), "counts": dict(Counter(i.get("status") for i in items)), "items": items, "store": str(safe_project_state_path(project, "arch") / "debt.json")}


def acknowledge_debt(project_path: str | Path, item_id: str, *, by: str, note: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not by.strip():
        return {"ok": False, "error": "acknowledged_by is required."}
    path = safe_project_state_path(project, "arch") / "debt.json"
    store = read_json(path, {"items": {}}) or {"items": {}}
    entry = (store.get("items") or {}).get(item_id)
    if not entry:
        return {"ok": False, "error": f"Debt item not found: {item_id}"}
    if entry.get("status") == "resolved":
        return {"ok": False, "error": "Resolved items cannot be acknowledged; re-scan if the issue returned."}
    entry["status"] = "acknowledged"
    entry["acknowledged_by"] = by.strip()
    entry["acknowledged_at"] = now()
    entry["ack_note"] = note[:300]
    entry.setdefault("lifecycle", {})["status"] = "acknowledged"
    store["updated_at"] = now()
    write_json(path, store)
    return {"ok": True, "domain": "ArchitectureHealth", "item_id": item_id, "status": "acknowledged", "acknowledged_by": entry["acknowledged_by"], "note": "Acknowledged debt stays visible and is re-detected on every scan; it is not silently removed."}


def verify_remediation(project_path: str | Path, item_ids: list[str] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    before = read_json(safe_project_state_path(project, "arch") / "debt.json", {"items": {}}) or {"items": {}}
    ids = list(item_ids or [i for i, v in (before.get("items") or {}).items() if v.get("status") != "resolved"])
    scan = scan_architecture(project, persist=True)
    after = read_json(safe_project_state_path(project, "arch") / "debt.json", {"items": {}}) or {"items": {}}
    items = after.get("items") or {}
    verified_resolved = [i for i in ids if (items.get(i) or {}).get("status") == "resolved"]
    still_open = [i for i in ids if (items.get(i) or {}).get("status") in {"open", "acknowledged"}]
    missing = [i for i in ids if i not in items]
    return {"ok": True, "domain": "ArchitectureHealth", "checked": len(ids), "verified_resolved": verified_resolved, "still_present": still_open, "unknown_ids": missing, "scan_generated_at": scan["generated_at"], "note": "An item counts as resolved only when a fresh scan no longer reports it."}


def remediate_plan(project_path: str | Path) -> dict[str, Any]:
    data = list_debt(project_path, status="open")
    items = data["items"]
    return {
        "ok": True, "domain": "ArchitectureHealth", "generated_at": now(), "count": len(items),
        "priority_order": [{"id": i["id"], "priority": i["priority"], "priority_score": i["priority_score"], "classification": i["classification"], "rule": i["rule"], "subject": i["subject"], "remediation": i["remediation_proposal"], "safety": i["remediation_safety"]} for i in items],
        "policy": "Plan only. No automatic refactor is applied; large refactors require evidence, scope analysis and regression verification.",
        "suggested_steps": ["Fix confirmed defects (cycles, parse errors) first with characterization tests.", "Add tests around high-coupling modules before splitting responsibilities.", "Schedule acknowledged debt explicitly; never hide it by deleting findings."],
    }


__all__ = ["CLASSIFICATIONS", "acknowledge_debt", "list_debt", "remediate_plan", "scan_architecture", "verify_remediation"]
