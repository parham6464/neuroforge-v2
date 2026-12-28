from __future__ import annotations

import ast
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "dist", "build",
    "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".next", ".nuxt",
    ".cache", ".tox", ".idea", ".vscode", ".neuroforge", "runtime-dist", "release",
    "coverage", ".angular", ".svelte-kit", "vendor", "target",
}
TEXT_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".dart", ".go", ".rs", ".java", ".kt", ".kts",
    ".php", ".rb", ".cs", ".vue", ".svelte", ".html", ".htm", ".css", ".scss", ".sass", ".less", ".sql",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".md", ".txt", ".sh", ".ps1", ".bat", ".cmd",
    ".xml", ".graphql", ".gql", ".proto", ".c", ".h", ".cpp", ".hpp", ".swift", ".m",
}
CODE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".dart", ".go", ".rs", ".java", ".kt", ".php", ".rb", ".cs", ".vue", ".svelte", ".swift"}
LANG_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".dart": "Dart", ".go": "Go", ".rs": "Rust", ".java": "Java",
    ".kt": "Kotlin", ".php": "PHP", ".rb": "Ruby", ".cs": "C#", ".swift": "Swift", ".vue": "Vue", ".svelte": "Svelte",
}
MAX_FILE_BYTES = 1_500_000

ROUTE_PATTERNS = [
    re.compile(r"^\s*@\w+(?:\.\w+)?\.(get|post|put|patch|delete|route)\(\s*['\"]([^'\"]+)['\"]", re.M),
    re.compile(r"^\s*(?:app|router|server|api)\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)['\"]", re.M),
]
JS_CLASS_RE = re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)(?:\s+extends\s+([A-Za-z_$][\w$.]*))?", re.M)
JS_FUNC_RE = re.compile(r"\b(?:function\s+([A-Za-z_$][\w$]*)|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\(|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?function)", re.M)
JS_TS_TYPE_RE = re.compile(r"\b(?:interface|type|enum)\s+([A-Za-z_$][\w$]*)", re.M)
DART_SYMBOL_RE = re.compile(r"\b(?:class|mixin|enum|typedef|extension)\s+([A-Za-z_]\w*)|\b(?:Future<[^>]+>|void|bool|int|double|String|dynamic|[A-Z]\w*(?:<[^>]+>)?)\s+([a-z_]\w*)\s*\(", re.M)
IMPORT_JS_RE = re.compile(r"(?:import\s+(?:[^'\"]*?\s+from\s+)?|export\s+[^'\"]*?\s+from\s+|require\s*\(\s*)['\"]([^'\"]+)['\"]")
IMPORT_DART_RE = re.compile(r"^\s*(?:import|export|part)\s+['\"]([^'\"]+)['\"]", re.M)


def is_test_path(rel: str) -> bool:
    name = Path(rel).name.lower()
    parts = [p.lower() for p in Path(rel).parts]
    if name.startswith("test_") and name.endswith(".py"):
        return True
    if name.endswith("_test.py"):
        return True
    if re.match(r".+\.(?:test|spec)\.(?:[cm]?[jt]sx?)$", name):
        return True
    if name.endswith("_test.dart"):
        return True
    if name == "conftest.py":
        return True
    return any(part in {"tests", "test", "__tests__"} for part in parts[:-1]) and Path(rel).suffix.lower() in CODE_EXTS


def iter_project_files(project: Path) -> list[Path]:
    found: list[Path] = []
    for root, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and (not d.startswith(".") or d in {".github", ".gitlab"}))
        for name in sorted(files):
            path = Path(root) / name
            try:
                if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            if path.suffix.lower() in TEXT_EXTS or name in {"Dockerfile", "Makefile", "Procfile", ".env"}:
                found.append(path)
    return found


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
    except OSError:
        return ""


def _py_module_candidates(rel: str) -> list[str]:
    p = Path(rel)
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    candidates = [".".join(parts)] if parts else []
    if len(parts) > 1 and parts[0] in {"src", "lib", "app"}:
        candidates.append(".".join(parts[1:]))
    if len(parts) > 2 and parts[0] == "backend":
        candidates.append(".".join(parts[1:]))
    return candidates


def _resolve_js_target(source: Path, spec: str, project: Path, existing: set[Path]) -> Path | None:
    if not spec.startswith("."):
        return None
    base = (source.parent / spec).resolve()
    tries = [base]
    known_exts = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".dart", ".vue", ".svelte"}
    if base.suffix == "":
        for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".dart", ".vue", ".svelte"):
            tries.append(base.with_suffix(ext))
    else:
        # Dotted module stems such as ``./user.service`` keep their dots; append
        # the extension instead of replacing the last dot-suffix.
        for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".dart", ".vue", ".svelte"):
            tries.append(Path(str(base) + ext))
        if base.suffix in {".js", ".jsx", ".mjs", ".cjs"}:
            stem = base.with_suffix("")
            for ext in (".ts", ".tsx"):
                tries.append(Path(str(stem) + ext))
    if base.suffix == "" or base.suffix not in known_exts:
        for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"):
            tries.append(base / ("index" + ext))
    for candidate in tries:
        if candidate in existing:
            return candidate
    return None


def _detect_stack(project: Path, rels: list[str], texts: dict[str, str]) -> dict[str, Any]:
    stack: list[str] = []
    evidence: list[str] = []

    def add(name: str, why: str) -> None:
        if name not in stack:
            stack.append(name)
        evidence.append(f"{name}: {why}")

    filenames = {Path(r).name for r in rels}
    lowered = "\n".join(r.lower() for r in rels)
    if "pyproject.toml" in filenames or "requirements.txt" in filenames or any(r.endswith(".py") for r in rels):
        add("Python", "python files or manifests present")
    py_blob = "\n".join(texts.get(r, "") for r in rels if r.endswith((".py", ".toml", ".txt", ".cfg"))).lower()
    if "django" in py_blob and ("manage.py" in filenames or "django" in py_blob):
        add("Django", "manage.py or django dependency/import")
    if "fastapi" in py_blob:
        add("FastAPI", "fastapi dependency/import")
    if "flask" in py_blob:
        add("Flask", "flask dependency/import")
    if "sqlalchemy" in py_blob:
        add("SQLAlchemy", "sqlalchemy dependency/import")
    if "package.json" in filenames or any(r.endswith((".js", ".jsx", ".ts", ".tsx")) for r in rels):
        add("Node.js", "package.json or JS/TS files present")
        add("JavaScript", "JavaScript source files present")
    pkg_text = texts.get("package.json") or next((texts[r] for r in rels if r.endswith("package.json")), "")
    pkg: dict[str, Any] = {}
    if pkg_text:
        try:
            pkg = json.loads(pkg_text)
        except json.JSONDecodeError:
            pkg = {}
    deps: dict[str, Any] = {}
    if isinstance(pkg, dict):
        for section in ("dependencies", "devDependencies"):
            block = pkg.get(section)
            if isinstance(block, dict):
                deps.update(block)
    if deps:
        if "react" in deps:
            add("React", "react in package.json")
        if "next" in deps:
            add("Next.js", "next in package.json")
        if "vite" in deps:
            add("Vite", "vite in package.json")
        if "express" in deps:
            add("Express", "express in package.json")
        if "vue" in deps:
            add("Vue", "vue in package.json")
        if "typescript" in deps or any(r.endswith((".ts", ".tsx")) for r in rels):
            add("TypeScript", "typescript dependency or .ts/.tsx files")
    if "pubspec.yaml" in filenames or any(r.endswith(".dart") for r in rels):
        add("Dart", "pubspec.yaml or Dart files")
        add("Flutter", "Flutter/Dart project layout")
    if "go.mod" in filenames:
        add("Go", "go.mod present")
    if "Cargo.toml" in filenames:
        add("Rust", "Cargo.toml present")
    if "composer.json" in filenames:
        add("PHP", "composer.json present")
    if any(r.endswith(".csproj") for r in rels):
        add(".NET", "csproj present")
    if any(r.endswith(".sql") for r in rels):
        add("SQL", "SQL files present")
    if any(Path(r).name in {"Dockerfile", "docker-compose.yml", "docker-compose.yaml"} for r in rels):
        add("Docker", "Dockerfile/compose present")
    if any(r.endswith(".test.ts") or r.endswith(".test.tsx") or r.endswith(".spec.ts") or r.endswith(".test.js") for r in rels):
        add("Vitest/Jest", "JS/TS test files present")
    if any(r.endswith(".dart") for r in rels) and "integration_test" in lowered:
        add("Flutter integration_test", "integration_test present")
    return {"stack": stack, "evidence": evidence}


def _parse_python(rel: str, text: str, lines: list[str], errors: list[dict[str, Any]], imports: dict[str, set[str]], routes: list[dict[str, Any]], models: list[dict[str, Any]]) -> list[str]:
    symbols: list[str] = []
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        errors.append({"file": rel, "line": exc.lineno or 0, "error": f"SyntaxError: {exc.msg}"})
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbols.append(node.name)
                if isinstance(node, ast.ClassDef):
                    bases = []
                    for base in node.bases:
                        if isinstance(base, ast.Name):
                            bases.append(base.id)
                        elif isinstance(base, ast.Attribute):
                            bases.append(base.attr)
                    if any(re.search(r"(Model|BaseModel|Entity|Document|Schema|Table)$", b) for b in bases) or node.name.endswith(("Model", "Schema")):
                        models.append({"name": node.name, "file": rel, "line": node.lineno, "bases": bases})
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.setdefault(rel, set()).add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                prefix = "." * int(node.level or 0)
                module = prefix + (node.module or "")
                imports.setdefault(rel, set()).add(module)
                for alias in node.names:
                    if alias.name != "*":
                        imports.setdefault(rel, set()).add(module + "." + alias.name if module and not module.endswith(".") else module + alias.name)
    else:
        for m in re.finditer(r"^\s*(?:def|class)\s+([A-Za-z_]\w*)", text, re.M):
            symbols.append(m.group(1))
        for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", text, re.M):
            imports.setdefault(rel, set()).add(m.group(1) or m.group(2))
    for pattern in ROUTE_PATTERNS:
        for match in pattern.finditer(text):
            method = match.group(1).upper()
            path = match.group(2)
            line = text.count("\n", 0, match.start(1)) + 1
            routes.append({"method": method, "path": path, "file": rel, "line": line})
    return sorted(set(symbols))


def _parse_lexical(rel: str, ext: str, text: str, imports: dict[str, set[str]], routes: list[dict[str, Any]], models: list[dict[str, Any]]) -> list[str]:
    symbols: list[str] = []
    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}:
        for match in JS_CLASS_RE.finditer(text):
            symbols.append(match.group(1))
            base = match.group(2) or ""
            if re.search(r"(Model|Entity|Document|Schema)$", base) or match.group(1).endswith(("Model", "Schema")):
                models.append({"name": match.group(1), "file": rel, "line": text.count("\n", 0, match.start()) + 1, "bases": [base] if base else []})
        for match in JS_FUNC_RE.finditer(text):
            name = match.group(1) or match.group(2) or match.group(3)
            if name:
                symbols.append(name)
        for match in JS_TS_TYPE_RE.finditer(text):
            symbols.append(match.group(1))
        for match in IMPORT_JS_RE.finditer(text):
            imports.setdefault(rel, set()).add(match.group(1))
        for pattern in ROUTE_PATTERNS:
            for match in pattern.finditer(text):
                routes.append({"method": match.group(1).upper(), "path": match.group(2), "file": rel, "line": text.count("\n", 0, match.start(1)) + 1})
        if re.search(r"\bexport\s+default\s+function\s+\w+", text) and re.search(r"(pages|app)[\\/].*page\.(?:js|jsx|ts|tsx)$", rel):
            routes.append({"method": "PAGE", "path": "/" + re.sub(r"(^|.*?(?:pages|app)[\\/])|(page\.(?:js|jsx|ts|tsx)$)|(index\.(?:js|jsx|ts|tsx)$)|[\\/]page", "", rel).replace("\\", "/"), "file": rel, "line": 1})
    elif ext == ".dart":
        for match in DART_SYMBOL_RE.finditer(text):
            name = match.group(1) or match.group(2)
            if name:
                symbols.append(name)
        for match in IMPORT_DART_RE.finditer(text):
            imports.setdefault(rel, set()).add(match.group(1))
    else:
        for match in re.finditer(r"\b(?:func|function|fn|fun|class|interface|struct|enum|type)\s+([A-Za-z_]\w*)", text):
            symbols.append(match.group(1))
    return sorted(set(symbols))


def scan_project(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    files = iter_project_files(project)
    rels: list[str] = []
    texts: dict[str, str] = {}
    sizes: dict[str, int] = {}
    for path in files:
        rel = path.relative_to(project).as_posix()
        rels.append(rel)
        try:
            sizes[rel] = path.stat().st_size
        except OSError:
            sizes[rel] = 0
        if path.suffix.lower() in CODE_EXTS or path.name in {"package.json", "pubspec.yaml", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod", "composer.json", "manage.py"}:
            texts[rel] = read_text(path)
    imports: dict[str, set[str]] = {}
    errors: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    models: list[dict[str, Any]] = []
    symbols_by_file: dict[str, list[str]] = {}
    lang_counts: Counter[str] = Counter()
    for rel in rels:
        ext = Path(rel).suffix.lower()
        if ext not in CODE_EXTS:
            continue
        text = texts.get(rel, "")
        lang = LANG_BY_EXT.get(ext)
        if lang:
            lang_counts[lang] += 1
        if ext == ".py":
            syms = _parse_python(rel, text, text.splitlines(), errors, imports, routes, models)
        else:
            syms = _parse_lexical(rel, ext, text, imports, routes, models)
        if syms:
            symbols_by_file[rel] = syms
    # Resolve Python imports to internal files.
    py_map: dict[str, str] = {}
    for rel in rels:
        if rel.endswith(".py"):
            for candidate in _py_module_candidates(rel):
                py_map.setdefault(candidate, rel)
    edge_set: set[tuple[str, str]] = set()
    existing_paths = {f.resolve() for f in files}
    for rel, specs in imports.items():
        src = project / rel
        for spec in specs:
            target_rel: str | None = None
            if rel.endswith(".py"):
                if spec.startswith("."):
                    level = len(spec) - len(spec.lstrip("."))
                    rest = spec.lstrip(".").split(".")
                    parent_parts = list(Path(rel).parent.parts)
                    if parent_parts == ["."]:
                        parent_parts = []
                    keep = max(0, len(parent_parts) - max(0, level - 1))
                    base_parts = parent_parts[:keep] + [p for p in rest if p]
                    for cut in range(len(base_parts), 0, -1):
                        candidate = ".".join(base_parts[:cut])
                        if candidate in py_map:
                            target_rel = py_map[candidate]
                            break
                else:
                    parts = [p for p in spec.split(".") if p]
                    for cut in range(len(parts), 0, -1):
                        candidate = ".".join(parts[:cut])
                        if candidate in py_map:
                            target_rel = py_map[candidate]
                            break
            elif Path(rel).suffix.lower() in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}:
                resolved = _resolve_js_target(src, spec, project, existing_paths)
                if resolved:
                    try:
                        target_rel = resolved.relative_to(project).as_posix()
                    except ValueError:
                        target_rel = None
            elif Path(rel).suffix.lower() == ".dart" and spec.startswith("."):
                resolved = _resolve_js_target(src, spec, project, existing_paths)
                if resolved:
                    try:
                        target_rel = resolved.relative_to(project).as_posix()
                    except ValueError:
                        target_rel = None
            if target_rel and target_rel != rel:
                edge_set.add((rel, target_rel))
    test_files = sorted(r for r in rels if is_test_path(r))
    largest = sorted(({"file": rel, "size": sizes[rel]} for rel in rels), key=lambda item: (-item["size"], item["file"]))[:5]
    primary = lang_counts.most_common(1)[0][0] if lang_counts else "Unknown"
    arch = _detect_stack(project, rels, texts)
    if not arch["stack"]:
        arch["stack"] = [primary] if primary != "Unknown" else []
    style = "Unclassified project"
    if "Flutter" in arch["stack"]:
        style = "Flutter/Dart mobile or desktop app"
    elif "Django" in arch["stack"]:
        style = "Django server application"
    elif "FastAPI" in arch["stack"]:
        style = "FastAPI service"
    elif any("React" == s or s == "Next.js" or s == "Vue" for s in arch["stack"]):
        style = "Component-based web frontend" + (" with Next.js" if "Next.js" in arch["stack"] else "")
    elif "Node.js" in arch["stack"]:
        style = "Node.js/JavaScript project"
    summary = (
        f"{len(rels)} files, {sum(len(v) for v in symbols_by_file.values())} symbols, {len(edge_set)} internal import edges; "
        f"primary language {primary}; stack: {', '.join(arch['stack']) or 'not detected'}; "
        f"{len(routes)} routes, {len(models)} models, {len(test_files)} test files, {len(errors)} parse errors."
    )
    public = {
        "project": str(project),
        "project_name": project.name,
        "overview": {
            "file_count": len(rels),
            "symbol_count": sum(len(v) for v in symbols_by_file.values()),
            "edge_count": len(edge_set),
            "test_file_count": len(test_files),
            "route_count": len(routes),
            "model_count": len(models),
            "parse_errors": errors,
            "largest_files": largest,
            "languages": dict(lang_counts),
            "summary": summary,
        },
        "architecture": {
            "primary_language": primary,
            "stack": arch["stack"],
            "style": style,
            "evidence": arch["evidence"],
        },
        "routes": routes,
        "models": models,
        "test_files": test_files,
        "stats": {
            "files": len(rels),
            "symbols": sum(len(v) for v in symbols_by_file.values()),
            "edges": len(edge_set),
            "routes": len(routes),
            "models": len(models),
            "tests": len(test_files),
            "parse_errors": len(errors),
            "stack": arch["stack"],
            "primary_language": primary,
        },
    }
    return {"public": public, "imports": {k: sorted(v) for k, v in imports.items()}, "edges": sorted(edge_set), "symbols": symbols_by_file, "files": rels}


def analyze_project(project_path: str | Path) -> dict[str, Any]:
    return scan_project(project_path)["public"]
