from __future__ import annotations

import ast
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .analyzer import CODE_EXTS, is_test_path, iter_project_files, scan_project
from .impact import analyze_impact
from .nfutil import safe_project_state_path

PESM_PRINCIPLE = "Understand Everything. Change Only What Is Necessary. Preserve Everything Else."
PESM_WORKFLOW = ["UNDERSTAND", "TRACE", "MAP", "ASSESS", "PLAN", "MODIFY", "VERIFY", "AUDIT"]
STRICT_BOUNDARIES = [
    "Do not rewrite working modules unnecessarily.",
    "Do not redesign unrelated components or rename unrelated symbols.",
    "Do not reformat unrelated files or perform opportunistic cleanup.",
    "Do not introduce unnecessary abstractions, dependencies or duplicate functionality.",
    "Do not change public interfaces without a justified requirement.",
    "Document unrelated problems; do not silently fix them.",
    "Scale analysis depth to task risk, complexity and impact.",
]
ADDITIONAL_CHANGE_CONDITIONS = [
    "The requested change cannot function correctly without the additional modification.",
    "An existing component is incompatible with the requested change.",
    "The new modification would otherwise break existing functionality.",
    "A required architectural invariant would be violated.",
    "A security or data-integrity issue is directly introduced or exposed by the requested change.",
    "A necessary integration point requires adjustment.",
    "A necessary dependent adjustment has been identified, minimized and verified; report it explicitly.",
]
SQL_OR_MODEL_RE = re.compile(r"(?i)model|schema|migration|alembic|\.sql$|repository|entity|dto|serializer")
ROUTE_RE = re.compile(r"(?i)route|router|controller|endpoint|api\.|views?\.|handler|urls?\.|serializer")
UI_EXTS = {".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".sass", ".less"}
UI_NAME_RE = re.compile(r"(?i)component|page|modal|dialog|theme|style|layout|template|\.html$")
BACKGROUND_RE = re.compile(r"(?i)task|worker|celery|queue|cron|scheduler|job|background|consumer")
SECURITY_RE = re.compile(r"(?i)auth|login|session|permission|security|token|policy|rbac|acl|password")
CONCURRENCY_RE = re.compile(r"(?i)lock|mutex|thread|async|await|concurrent|transaction|race|semaphore|queue")
DEPLOY_RE = re.compile(r"(?i)docker|compose|\.github|deploy|k8s|helm|terraform|requirements|pyproject|package\.json|Procfile|Makefile")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(value or "default")).strip("-")
    return slug[:60] or "default"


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
    return raw.lstrip("/")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _normalize_scope(scope: list[str] | None) -> list[str]:
    out: list[str] = []
    for raw in scope or []:
        value = str(raw or "").strip().replace("\\", "/")
        while value.startswith("./"):
            value = value[2:]
        value = value.lstrip("/")
        if value:
            out.append(value)
    return out


def _scope_glob_to_regex(pattern: str) -> re.Pattern[str]:
    normalized = str(pattern or "").replace("\\", "/").casefold()
    out: list[str] = ["^"]
    index = 0
    while index < len(normalized):
        char = normalized[index]
        if char == "*":
            if index + 1 < len(normalized) and normalized[index + 1] == "*":
                index += 2
                if index < len(normalized) and normalized[index] == "/":
                    out.append("(?:.*/)?")
                    index += 1
                else:
                    out.append(".*")
                continue
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        elif char == "[":
            end = normalized.find("]", index + 1)
            if end == -1:
                out.append(re.escape(char))
            else:
                body = normalized[index + 1:end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body + "]")
                index = end
        else:
            out.append(re.escape(char))
        index += 1
    out.append("$")
    return re.compile("".join(out))


def _in_scope(rel: str, patterns: list[str]) -> bool:
    target = str(rel or "").replace("\\", "/").casefold()
    while target.startswith("./"):
        target = target[2:]
    target = target.lstrip("/")
    for pattern in patterns:
        raw = str(pattern or "").replace("\\", "/").casefold()
        while raw.startswith("./"):
            raw = raw[2:]
        raw = raw.lstrip("/")
        if raw in {"**", "*", "**/*"}:
            return True
        if any(char in raw for char in "*?["):
            if _scope_glob_to_regex(raw).match(target):
                return True
            continue
        pat = raw.rstrip("/")
        if target == pat or target.startswith(pat + "/"):
            return True
    return False


def detect_conventions(project_path: str | Path, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    scanned = scanned or scan_project(project)
    public = (scanned.get("public") or {}) if isinstance(scanned, dict) else {}
    rel_files: list[str] = list(scanned.get("files") or []) if isinstance(scanned, dict) and "files" in scanned else []
    if not rel_files:
        rel_files = [p.relative_to(project).as_posix() for p in iter_project_files(project)]
    indents: Counter[str] = Counter()
    quotes: Counter[str] = Counter()
    func_names: list[str] = []
    class_names: list[str] = []
    annotated = 0
    total_funcs = 0
    docstrings = 0
    relative_imports = 0
    absolute_imports = 0
    evidence: list[dict[str, Any]] = []
    for rel in rel_files:
        path = project / rel
        if path.suffix.lower() == ".py":
            text = _read(path)
            for line in text.splitlines():
                if not line.strip() or line.lstrip().startswith(("#", "@")):
                    continue
                prefix = line[: len(line) - len(line.lstrip())]
                if prefix:
                    if "\t" in prefix:
                        indents["tabs"] += 1
                    else:
                        indents[f"{len(prefix)} spaces" if len(prefix) <= 4 else "mixed/continuation"] += 1
                    break
            quotes["single"] += len(re.findall(r"(?<![A-Za-z])'(?:[^'\\]|\\.)*'", text))
            quotes["double"] += len(re.findall(r'(?<![A-Za-z])"(?:[^"\\]|\\.)*"', text))
            try:
                tree = ast.parse(text)
            except SyntaxError:
                tree = None
            if tree is not None:
                if ast.get_docstring(tree) or any(ast.get_docstring(node) for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))):
                    docstrings += 1
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        total_funcs += 1
                        func_names.append(node.name)
                        if node.returns is not None or any(arg.annotation is not None for arg in [*node.args.args, *node.args.kwonlyargs]):
                            annotated += 1
                    elif isinstance(node, ast.ClassDef):
                        class_names.append(node.name)
                    elif isinstance(node, ast.ImportFrom):
                        if (node.level or 0) > 0:
                            relative_imports += 1
                        else:
                            absolute_imports += 1
                if len(evidence) < 6 and (func_names or class_names):
                    line = 1
                    if func_names:
                        match = re.search(rf"def\s+{re.escape(func_names[-1])}\b", text)
                        line = text.count("\n", 0, match.start()) + 1 if match else 1
                    evidence.append({"area": "python_style", "file": rel, "line": line, "sample": (func_names[-1] if func_names else class_names[-1])})
        elif path.suffix.lower() in UI_EXTS:
            text = _read(path)
            tokens = sorted(set(re.findall(r"--[a-zA-Z0-9_-]+", text)))[:30]
            if tokens and len(evidence) < 10:
                evidence.append({"area": "frontend_tokens", "file": rel, "line": 1, "sample": ", ".join(tokens[:8])})
    indentation = "tabs" if indents["tabs"] > sum(v for k, v in indents.items() if k != "tabs") else ("4 spaces" if indents["4 spaces"] >= max(1, sum(v for k, v in indents.items() if k not in {"tabs", "4 spaces"})) else (indents.most_common(1)[0][0] if indents else "unknown"))
    snake = sum(1 for n in func_names if re.fullmatch(r"[a-z_][a-z0-9_]*", n) and not n.isupper())
    function_naming = "snake_case" if func_names and snake >= len(func_names) / 2 else ("camelCase" if func_names else "not_detected")
    pascal = sum(1 for n in class_names if re.fullmatch(r"[A-Z][A-Za-z0-9]*", n))
    class_naming = "PascalCase" if class_names and pascal >= len(class_names) / 2 else ("mixed" if class_names else "not_detected")
    quote_style = "double" if quotes["double"] >= quotes["single"] else "single" if quotes["single"] else "not_detected"
    ui_files = [rel for rel in rel_files if Path(rel).suffix.lower() in UI_EXTS or UI_NAME_RE.search(rel)]
    css_tokens: list[str] = []
    for rel in rel_files:
        if Path(rel).suffix.lower() in {".css", ".scss", ".sass", ".less"}:
            for token in re.findall(r"--[a-zA-Z0-9_-]+", _read(project / rel)):
                if token not in css_tokens:
                    css_tokens.append(token)
    frontend_files = [rel for rel in rel_files if Path(rel).suffix.lower() in UI_EXTS]
    if any(rel.endswith((".tsx", ".jsx")) for rel in frontend_files):
        component_style = "React/TSX function components"
    elif any(rel.endswith(".vue") for rel in frontend_files):
        component_style = "Vue single-file components"
    elif any(rel.endswith(".svelte") for rel in frontend_files):
        component_style = "Svelte components"
    elif frontend_files:
        component_style = "frontend components with project CSS"
    else:
        component_style = "not_detected"
    test_framework = "not_detected"
    manifests = "\n".join(_read(project / name).lower() for name in ("requirements.txt", "pyproject.toml", "package.json") if (project / name).is_file())
    if "pytest" in manifests or any("import pytest" in _read(project / rel) for rel in rel_files if rel.endswith(".py")):
        test_framework = "pytest"
    elif (project / "package.json").is_file():
        test_framework = "npm test"
    stack = list((public.get("architecture") or {}).get("stack") or [])
    return {
        "stack": stack,
        "python": {
            "indentation": indentation,
            "quote_style": quote_style,
            "function_naming": function_naming,
            "class_naming": class_naming,
            "type_annotations": bool(total_funcs and annotated / total_funcs >= 0.4),
            "annotated_function_ratio": round(annotated / total_funcs, 2) if total_funcs else 0.0,
            "docstring_ratio": round(docstrings / max(1, len(rel_files)), 2),
            "import_style": "relative" if relative_imports > absolute_imports else "absolute" if absolute_imports else "not_detected",
            "test_framework": test_framework,
        },
        "frontend": {
            "component_style": component_style,
            "css_tokens": css_tokens,
            "ui_file_count": len(ui_files),
        },
        "evidence": evidence,
        "note": "Observed from the current source tree only; follow these conventions unless the requested change requires a justified, reviewed update.",
    }


def _infer_related_files(project: Path, request: str, scanned: dict[str, Any]) -> list[str]:
    tokens = {t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", request.lower()) if t not in {"the", "and", "add", "fix", "for", "with", "this", "that", "from", "into", "new", "safe", "change", "update", "feature"}}
    found: list[str] = []
    for rel in scanned.get("files") or []:
        stem_tokens = {t.lower() for t in re.split(r"[_\-./]+", rel) if len(t) >= 3}
        sym_tokens = {str(s).lower() for s in (scanned.get("symbols") or {}).get(rel, [])}
        if tokens & (stem_tokens | sym_tokens):
            found.append(rel)
    return sorted(found)[:12]


def build_change_map(
    project_path: str | Path,
    request: str,
    *,
    files: list[str] | None = None,
    symbols: list[str] | None = None,
    allowed_scope: list[str] | None = None,
    scanned: dict[str, Any] | None = None,
    depth: int = 3,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    scanned = scanned or scan_project(project)
    public = scanned["public"]
    all_files = set(scanned["files"])
    normalized: list[str] = []
    unknown: list[str] = []
    for raw in files or []:
        rel = _norm_rel(raw, project)
        if rel in all_files:
            if rel not in normalized:
                normalized.append(rel)
        elif rel:
            unknown.append(rel)
    symbol_list = list(symbols or [])
    if symbol_list and not normalized:
        for rel, names in (scanned.get("symbols") or {}).items():
            if any(sym in names for sym in symbol_list):
                normalized.append(rel)
    if not normalized and not symbol_list and request:
        normalized = _infer_related_files(project, request, scanned)
    impact = analyze_impact(project, normalized, symbols=symbol_list, depth=depth)
    directly_required = sorted(set(impact.get("changed_files") or normalized))
    technically_dependent = sorted(
        set(impact.get("direct_dependents") or [])
        | {route.get("file") for route in (impact.get("affected_routes") or []) if route.get("file")}
        | {model.get("file") for model in (impact.get("affected_models") or []) if model.get("file")}
    )
    indirectly_affected = sorted(set(impact.get("transitive_dependents") or []) | set(impact.get("affected_tests") or []))
    related = set(directly_required) | set(technically_dependent) | set(indirectly_affected)
    unrelated = sorted(rel for rel in all_files if rel not in related and not is_test_path(rel))
    touched = directly_required + technically_dependent
    touched_text = "\n".join(_read(project / rel)[:20000] for rel in touched if rel in all_files and Path(rel).suffix.lower() in CODE_EXTS)
    db_hit = bool(impact.get("affected_models") or impact.get("migration_required")) or any(SQL_OR_MODEL_RE.search(rel) for rel in touched)
    api_hit = bool(impact.get("affected_routes")) or any(ROUTE_RE.search(rel) for rel in touched)
    ui_hit = any(Path(rel).suffix.lower() in UI_EXTS or UI_NAME_RE.search(rel) for rel in touched)
    background_hit = any(BACKGROUND_RE.search(rel) for rel in touched) or bool(re.search(r"(?i)celery|background_task|cron|scheduler|queue", touched_text))
    security_hit = any(SECURITY_RE.search(rel) for rel in touched) or bool(re.search(r"(?i)\b(auth|permission|csrf|token|password)\b", touched_text))
    concurrency_hit = any(CONCURRENCY_RE.search(rel) for rel in touched) or bool(re.search(r"(?i)\block|mutex|thread|concurrent|transaction|async\b", touched_text))
    deploy_hit = any(DEPLOY_RE.search(rel) for rel in touched)
    migration_required = bool(impact.get("migration_required") or db_hit and any(rel.endswith(".sql") or "migration" in rel.lower() for rel in touched))
    production_impacts = {
        "database": {
            "review_required": db_hit,
            "migration_review_required": migration_required,
            "notes": [
                "Inspect models, migrations, constraints, indexes, nullable/defaults and existing records; avoid destructive migrations.",
                "Prepare an explicit rollback and data-preservation check before applying a schema change.",
            ] if db_hit else ["No database model/migration file identified in the change scope."],
        },
        "api": {
            "review_required": api_hit,
            "notes": ["Preserve existing request/response contracts, status codes, auth and validation; consider external consumers and versioning."] if api_hit else ["No route/API contract file identified in scope."],
        },
        "ui": {
            "review_required": ui_hit,
            "notes": ["Reuse existing design tokens, spacing, typography, interaction, loading/empty/error states and accessibility; verify in a real browser."] if ui_hit else ["No frontend/template file identified in scope."],
        },
        "background_jobs": {
            "review_required": background_hit,
            "notes": ["Check retries, idempotency, ordering, failure recovery and shutdown behavior."] if background_hit else ["No background job/worker file identified in scope."],
        },
        "security": {
            "review_required": security_hit,
            "notes": ["Review authentication/authorization boundaries, validation and secret handling; run the security scan."] if security_hit else ["No auth/security-specific file identified; still run static security checks."],
        },
        "concurrency": {
            "review_required": concurrency_hit,
            "notes": ["Check race conditions, lock ordering, transaction boundaries and idempotency under concurrent use."] if concurrency_hit else ["No explicit concurrency primitive detected in scope."],
        },
        "deployment": {
            "review_required": deploy_hit,
            "notes": ["Review dependency/config/build/deploy order and rollback path before release."] if deploy_hit else ["No deployment/build manifest directly changed."],
        },
    }
    existing_impl = [
        {"file": rel, "symbols": (scanned.get("symbols") or {}).get(rel, [])[:16], "reason": "Directly named or resolved from the requested symbols"}
        for rel in directly_required
    ]
    conventions = detect_conventions(project, scanned=scanned)
    scope_default = _normalize_scope(allowed_scope) if allowed_scope is not None else sorted(set(directly_required) | set(impact.get("affected_tests") or []))
    must_preserve = [
        f"Existing behavior covered by {public['overview']['test_file_count']} indexed test file(s); preserve and extend tests.",
        "Existing public API routes and response shapes unless the request explicitly changes them.",
        "Existing data records, migrations and model constraints unless explicitly part of the request.",
        "Existing UI design language, navigation, accessibility and user settings on touched surfaces.",
        "Unrelated modules and user workflows: understand them, but do not modify them.",
    ]
    verification_requirements = [
        "Capture a PESM baseline before editing and audit the final change scope against it.",
        "Run directly relevant tests and add/update regression tests for the requested behavior.",
        "Run affected integration tests and the broader project test suite where practical.",
        "Run NeuroForge verify Quality Gate; a local test pass is necessary but not proof of production safety.",
        "Review the complete diff and classify every changed file; document unrelated findings instead of fixing them.",
    ]
    if ui_hit:
        verification_requirements.append("Verify UI consistency and accessibility in a real browser at desktop/mobile sizes.")
    if db_hit:
        verification_requirements.append("Test data preservation, migration safety and rollback plan for existing records.")
    if api_hit:
        verification_requirements.append("Check API compatibility against existing clients/tests before merging.")
    return {
        "ok": True,
        "domain": "PESM",
        "project": str(project),
        "request": request,
        "principle": PESM_PRINCIPLE,
        "workflow": list(PESM_WORKFLOW),
        "default_behavior": {
            "automatic_for_modification_requests": True,
            "sequence": "UNDERSTAND -> TRACE -> MAP -> ASSESS -> PLAN -> MODIFY -> VERIFY -> AUDIT",
            "scope_note": "Understanding the whole system does not mean changing the whole system.",
            "scale_depth_to_risk": True,
        },
        "explicit_requirements": [request] if request else [],
        "expected_new_behavior": request,
        "existing_implementation": existing_impl,
        "directly_required": directly_required,
        "technically_dependent": technically_dependent,
        "indirectly_affected": indirectly_affected,
        "unrelated_observations": unrelated[:40],
        "unrelated_observations_note": "Observations are read-only context; do not silently change them.",
        "impacted_tests": impact.get("affected_tests") or [],
        "impact": impact,
        "affected_routes": impact.get("affected_routes") or [],
        "affected_models": impact.get("affected_models") or [],
        "migration_required": migration_required,
        "risk": impact.get("risk"),
        "risk_reasons": impact.get("risk_reasons") or [],
        "allowed_scope": scope_default,
        "must_preserve": must_preserve,
        "verification_requirements": verification_requirements,
        "production_impacts": production_impacts,
        "production_safety": {
            "claims_production_safe": False,
            "note": "Treat the target as production-critical: real users, data and external contracts. Local tests passing never proves a production system is safe by itself.",
            "review_risk": impact.get("risk"),
            "risk_reasons": impact.get("risk_reasons") or [],
        },
        "conventions": conventions,
        "strict_boundaries": list(STRICT_BOUNDARIES),
        "additional_change_conditions": list(ADDITIONAL_CHANGE_CONDITIONS),
        "change_classification": ["requested", "necessary_dependent", "required_compatibility", "required_safety", "unrelated_observed"],
        "rollback": "Keep the change isolated; capture a baseline before editing and revert/rework any edit that fails required checks or exceeds justified scope.",
        "unknown_files": unknown,
    }


def _file_metrics(path: Path, rel: str) -> dict[str, Any]:
    text = _read(path)
    is_test = is_test_path(rel)
    return {
        "sha256": _sha256_file(path),
        "size": path.stat().st_size,
        "is_test": is_test,
        "skipped_tests": len(re.findall(r"@pytest\.mark\.skip|@unittest\.skip|pytest\.mark\.skipif|unittest\.skip|\b(?:test|it|describe)\.skip\s*\(|\bxit\s*\(", text)),
        "debug_prints": len(re.findall(r"(?m)^\s*(?:print|pprint)\s*\(|\bconsole\.log\s*\(", text)),
        "assert_count": len(re.findall(r"(?m)^\s*assert\b|\.assert_|expect\s*\(", text)) if is_test else 0,
    }


def _baseline_dir(project: Path) -> Path:
    return safe_project_state_path(project, "pesm")


def load_baseline(project_path: str | Path, baseline: str | Path | dict[str, Any] | None = None) -> dict[str, Any] | None:
    project = Path(project_path).expanduser().resolve()
    if isinstance(baseline, dict):
        return baseline
    folder = _baseline_dir(project)
    if baseline is None:
        latest = folder / "latest.json"
        if not latest.is_file():
            return None
        try:
            pointer = json.loads(latest.read_text(encoding="utf-8"))
            path = Path(str(pointer.get("baseline_file") or ""))
            if not path.is_absolute():
                path = folder / path.name
            if not path.is_file():
                path = folder / f"baseline-{_slug(str(pointer.get('label') or 'default'))}.json"
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        except Exception:
            return None
    raw = str(baseline)
    if raw in {"latest", ""}:
        return load_baseline(project, None)
    candidates = [Path(raw), folder / raw, folder / f"baseline-{_slug(raw)}.json"]
    for candidate in candidates:
        if candidate.is_file():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except Exception:
                return None
    return None


def capture_baseline(project_path: str | Path, *, allowed_scope: list[str] | None = None, label: str = "default") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    folder = _baseline_dir(project)
    folder.mkdir(parents=True, exist_ok=True)
    files: dict[str, Any] = {}
    for path in iter_project_files(project):
        rel = path.relative_to(project).as_posix()
        try:
            files[rel] = _file_metrics(path, rel)
        except OSError:
            continue
    scope = _normalize_scope(allowed_scope) or ["**"]
    baseline_file = folder / f"baseline-{_slug(label)}.json"
    record: dict[str, Any] = {
        "ok": True,
        "label": label,
        "project": str(project),
        "created_at": _now(),
        "allowed_scope": scope,
        "file_count": len(files),
        "files": files,
        "baseline_file": str(baseline_file),
        "note": "Baseline hashes and lightweight code-risk metrics only; no source contents are copied.",
    }
    baseline_file.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (folder / "latest.json").write_text(json.dumps({"label": label, "baseline_file": str(baseline_file), "created_at": record["created_at"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def audit_changes(project_path: str | Path, *, allowed_scope: list[str] | None = None, baseline: str | Path | dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    base = load_baseline(project, baseline)
    if not base:
        raise ValueError("No PESM baseline found. Capture one with `pesm baseline` before editing.")
    old_files: dict[str, Any] = base.get("files") or {}
    current: dict[str, Any] = {}
    for path in iter_project_files(project):
        rel = path.relative_to(project).as_posix()
        try:
            current[rel] = _file_metrics(path, rel)
        except OSError:
            continue
    added = sorted(rel for rel in current if rel not in old_files)
    deleted = sorted(rel for rel in old_files if rel not in current)
    modified = sorted(rel for rel in current if rel in old_files and current[rel]["sha256"] != old_files[rel].get("sha256"))
    unchanged = sorted(rel for rel in current if rel in old_files and current[rel]["sha256"] == old_files[rel].get("sha256"))
    changed = sorted(set(added) | set(modified) | set(deleted))
    scope = _normalize_scope(allowed_scope) if allowed_scope is not None else list(base.get("allowed_scope") or ["**"])
    out_of_scope = sorted(rel for rel in changed if not _in_scope(rel, scope))
    deleted_test_files = sorted(rel for rel in deleted if is_test_path(rel))
    new_skipped = sorted(rel for rel in added + modified if current[rel]["skipped_tests"] > old_files.get(rel, {}).get("skipped_tests", 0))
    new_debug = sorted(rel for rel in added + modified if current[rel]["debug_prints"] > old_files.get(rel, {}).get("debug_prints", 0))
    removed_asserts = sorted(rel for rel in deleted + modified if is_test_path(rel) and current.get(rel, {}).get("assert_count", 0) < old_files.get(rel, {}).get("assert_count", 0))
    from .missions import protected_paths  # local import avoids missions -> planner -> pesm cycle
    protected_hits = protected_paths(changed).get("protected_hits") or []
    code_changes = [rel for rel in added + modified if not is_test_path(rel) and Path(rel).suffix.lower() in CODE_EXTS]
    all_test_changes = [rel for rel in changed if is_test_path(rel)]
    code_without_test_change = code_changes if code_changes and not all_test_changes else []
    verification_gaps: list[str] = []
    if code_without_test_change:
        verification_gaps.append("Code changed/added without a corresponding test file change in the audited scope.")
    if new_skipped:
        verification_gaps.append("New skipped tests detected; skipped tests never prove behavior.")
    if removed_asserts:
        verification_gaps.append("Test assertions were removed or test files deleted.")
    suspicious = {
        "deleted_test_files": deleted_test_files,
        "new_skipped_tests": new_skipped,
        "new_debug_prints": new_debug,
        "removed_test_assertions": removed_asserts,
        "protected_paths": protected_hits,
        "code_changes_without_test_change": code_without_test_change,
    }
    risky = bool(out_of_scope or deleted_test_files or new_skipped or protected_hits)
    medium = bool(new_debug or verification_gaps)
    risk = "high" if risky else ("medium" if medium else "low")
    requires_approval = risky
    scope_compliance = not out_of_scope
    next_actions: list[str] = []
    if out_of_scope:
        next_actions.append("Revert out-of-scope files or obtain explicit approval with a justified dependent-change explanation.")
    if deleted_test_files:
        next_actions.append("Restore deleted test files unless deletion is explicitly requested and justified.")
    if new_skipped:
        next_actions.append("Remove new skip markers or replace them with a real test/fix.")
    if new_debug:
        next_actions.append("Remove debug print/log statements added outside the intended change or justify them.")
    if removed_asserts:
        next_actions.append("Restore removed assertions or explain the test replacement with equivalent coverage.")
    if not next_actions:
        next_actions.append("Run the required tests and Quality Gate; review the complete diff for accidental scope expansion.")
    return {
        "ok": True,
        "domain": "PESM",
        "project": str(project),
        "baseline_label": base.get("label"),
        "baseline_created_at": base.get("created_at"),
        "allowed_scope": scope,
        "changed_files": changed,
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "unchanged_files": unchanged[:200],
        "unchanged_count": len(unchanged),
        "out_of_scope_files": out_of_scope,
        "scope_compliance": scope_compliance,
        "suspicious_changes": suspicious,
        "verification_gaps": verification_gaps,
        "requires_approval": requires_approval,
        "risk": risk,
        "next_actions": next_actions,
        "scope_audit": {
            "passed": scope_compliance and not deleted_test_files and not new_skipped and not protected_hits,
            "note": "Audit checks scope and observable risk signals; it does not replace semantic diff review or production testing.",
        },
        "evidence_level": "direct_static",
        "note": "Baseline comparison only; local tests and scope compliance are not proof of production safety.",
    }
