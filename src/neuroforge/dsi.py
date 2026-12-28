from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import IDENTITY, __version__
from .analyzer import CODE_EXTS, LANG_BY_EXT, SKIP_DIRS, scan_project
from .security import security_scan

DSI_MODES = ("understand", "discover", "compare", "transfer", "full", "continuous")
MAX_FILE_BYTES = 1_500_000
MAX_FILES = 20_000
TEXT_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".dart", ".go", ".rs", ".java", ".kt", ".kts",
    ".php", ".rb", ".cs", ".vue", ".svelte", ".html", ".htm", ".css", ".scss", ".sass", ".less", ".sql",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".md", ".txt", ".sh", ".ps1", ".bat", ".cmd",
    ".xml", ".graphql", ".gql", ".proto", ".c", ".h", ".cpp", ".hpp", ".swift", ".m",
}
MANIFEST_NAMES = {"package.json", "requirements.txt", "pyproject.toml", "pubspec.yaml", "go.mod", "Cargo.toml", "composer.json"}
EXTRA_SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock", "pubspec.lock"}
MANIFEST_MANAGER = {
    "package.json": "npm", "requirements.txt": "pip", "pyproject.toml": "pip", "pubspec.yaml": "pub",
    "go.mod": "go modules", "Cargo.toml": "cargo", "composer.json": "composer",
}
FRAMEWORK_SIGNALS = {
    "django": "Django", "fastapi": "FastAPI", "flask": "Flask", "sqlalchemy": "SQLAlchemy",
    "pytest": "pytest", "react": "React", "next": "Next.js", "vue": "Vue", "vite": "Vite",
    "express": "Express", "typescript": "TypeScript", "flutter": "Flutter", "celery": "Celery",
    "redis": "Redis", "kafka": "Kafka", "graphql": "GraphQL", "pydantic": "Pydantic",
}
EVIDENCE_LEVELS = {"direct_static", "static_inference", "documentation_only", "runtime_confirmed", "unknown"}
FEATURE_CATEGORIES = {
    "core", "advanced", "hidden", "configuration", "optional_feature", "plugin_extension", "automation",
    "security", "performance", "reliability", "observability", "developer_experience", "administration",
    "integration", "scalability", "testing", "maintenance", "accessibility", "ux", "data", "documentation_claim",
}
DOC_SKIP_HEADINGS = {"readme", "demo source", "installation", "install", "usage", "quick start", "license", "contributing", "examples", "example", "api", "overview", "table of contents", "guide"}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _slug(value: str, limit: int = 48) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "_", str(value or "item")).strip("_").lower()
    return (slug[:limit] or "item")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _humanize(value: str) -> str:
    return re.sub(r"[_-]+", " ", value).strip().title() or "Module"


def _safe_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _iter_files(root: Path, max_files: int | None = None) -> tuple[list[Path], dict[str, Any]]:
    found: list[Path] = []
    skipped_dirs: list[str] = []
    skipped_large: list[str] = []
    limit = max(1, min(int(max_files or MAX_FILES), MAX_FILES))
    for current, dirs, names in os.walk(root):
        base = Path(current)
        rel_dir = _rel(base, root)
        kept: list[str] = []
        for name in sorted(dirs):
            if name.startswith(".") or name in SKIP_DIRS or name in {"vendor", "generated", "coverage", "target"}:
                skipped = rel_dir + "/" + name
                while skipped.startswith("./"):
                    skipped = skipped[2:]
                skipped_dirs.append(skipped)
            else:
                kept.append(name)
        dirs[:] = kept
        for name in sorted(names):
            path = base / name
            try:
                if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
                    if path.is_file() and path.stat().st_size > MAX_FILE_BYTES:
                        skipped_large.append(_rel(path, root))
                    continue
            except OSError:
                continue
            if name in EXTRA_SKIP_NAMES:
                continue
            if path.suffix.lower() in TEXT_EXTS or name in {*MANIFEST_NAMES, "Dockerfile", "Makefile", "Procfile", ".env", ".gitmodules"}:
                found.append(path)
            if len(found) >= limit:
                return sorted(found), {"skipped_directories": sorted(set(skipped_dirs)), "skipped_large_files": sorted(skipped_large), "truncated": True, "limit": limit}
    return sorted(found), {"skipped_directories": sorted(set(skipped_dirs)), "skipped_large_files": sorted(skipped_large), "truncated": False, "limit": limit}


def _validate_remote_git_url(raw: str) -> str:
    """Accept only canonical public GitHub HTTPS repository URLs.

    Arbitrary Git transports/hosts are rejected because git clone is a network
    client and cannot safely inherit a caller-controlled destination.
    """
    value = str(raw or "").strip()
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Remote Git URL contains control characters.")
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise ValueError("Invalid remote Git URL.") from exc
    if (
        parsed.scheme.lower() != "https"
        or parsed.hostname is None
        or parsed.hostname.lower() != "github.com"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port is not None
        or parsed.query
        or parsed.fragment
        or "%" in parsed.path
    ):
        raise ValueError("Only canonical https://github.com/OWNER/REPOSITORY[.git] URLs are allowed; custom hosts, credentials, ports, query strings, fragments and alternate transports are blocked.")
    if not re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?", parsed.path):
        raise ValueError("Remote URL must identify exactly one GitHub owner/repository path.")
    parts = parsed.path.strip("/").removesuffix(".git").split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Remote URL contains an invalid repository path.")
    return f"https://github.com/{parts[0]}/{parts[1]}" + (".git" if parsed.path.rstrip("/").endswith(".git") else "")


def _clone_destination(normalized_source: str, clone_dir: str | Path | None = None) -> Path:
    base = Path(clone_dir).expanduser().resolve() if clone_dir else (Path.home() / ".neuroforge" / "sources").resolve()
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", normalized_source.split("/")[-1].removesuffix(".git")) or "source"
    identity = hashlib.sha256(normalized_source.lower().encode("utf-8")).hexdigest()[:12]
    return (base / f"{slug}-{identity}").resolve()


def _sanitized_git_env() -> dict[str, str]:
    """Do not inherit Git URL rewrites, custom transports, proxies or prompts."""
    git_env = os.environ.copy()
    for key in list(git_env):
        upper = key.upper()
        if (
            key.startswith("GIT_CONFIG_KEY_")
            or key.startswith("GIT_CONFIG_VALUE_")
            or upper in {
                "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_DIR", "GIT_WORK_TREE",
                "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                "GIT_ASKPASS", "SSH_ASKPASS", "GIT_SSH", "GIT_SSH_COMMAND",
                "GIT_SSL_NO_VERIFY", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
            }
        ):
            git_env.pop(key, None)
    git_env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": "https",
    })
    return git_env


def acquire_source(source: str | Path, *, clone_dir: str | Path | None = None, allow_clone: bool = False, approval_id: str = "", trust_project: str | Path | None = None) -> dict[str, Any]:
    raw = str(source or "").strip()
    if not raw:
        raise ValueError("A local repository path or Git URL is required.")
    if re.match(r"^(?:https?://|git@|ssh://)", raw, re.I):
        if not allow_clone:
            return {
                "ok": False,
                "status": "approval_required",
                "kind": "remote",
                "source": raw,
                "reason": "Cloning a remote repository is a network/external action. Re-run with explicit allow_clone/--allow-clone after confirming the source URL.",
                "security_note": "No network request was made and no source code was executed.",
            }
        normalized_source = _validate_remote_git_url(raw)
        target = _clone_destination(normalized_source, clone_dir)
        base = target.parent
        from . import trust as trust_policy

        decision = trust_policy.evaluate(
            Path(trust_project).expanduser().resolve() if trust_project else Path.cwd().resolve(),
            actor="ai_agent", tool="external.api", action="clone remote source repository",
            path=str(target), network=raw, external=True, approval_id=approval_id,
        )
        if not decision.get("allowed"):
            return {
                "ok": False,
                "status": "approval_required" if decision.get("decision") == "require_approval" else "blocked",
                "kind": "remote", "source": raw, "request_id": decision.get("request_id"),
                "trust_decision": decision,
                "reason": "Remote cloning is blocked until this exact network operation is approved through the local Trust workflow.",
                "security_note": "No network request was made and no source code was executed.",
            }
        git_env = _sanitized_git_env()
        # The exact clone destination is part of the Trust approval fingerprint.
        if target.exists():
            try:
                remote = subprocess.run(
                    ["git", "-C", str(target), "remote", "get-url", "origin"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
                    env=git_env,
                )
            except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
                return {"ok": False, "status": "git_unavailable", "source": raw, "path": str(target), "error": f"Could not inspect cached clone: {type(exc).__name__}"}
            actual = (remote.stdout or "").strip().rstrip("/")
            expected = normalized_source.rstrip("/")
            if actual.lower().removesuffix(".git") != expected.lower().removesuffix(".git"):
                return {"ok": False, "status": "source_identity_mismatch", "source": raw, "path": str(target), "error": "Cached clone origin does not match the requested source; refusing to reuse it."}
            return {"ok": True, "kind": "git", "source": raw, "path": str(target), "cloned": False, "reused": True}
        base.mkdir(parents=True, exist_ok=True)
        try:
            completed = subprocess.run(
                ["git", "-c", "http.followRedirects=false", "clone", "--depth", "1", "--", normalized_source, str(target)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                env=git_env,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
            shutil.rmtree(target, ignore_errors=True)
            return {"ok": False, "status": "clone_failed", "source": raw, "error": f"git clone failed: {type(exc).__name__}", "security_note": "No source code was executed."}
        if completed.returncode != 0:
            shutil.rmtree(target, ignore_errors=True)
            return {"ok": False, "status": "clone_failed", "source": raw, "error": (completed.stderr or completed.stdout or "git clone failed")[:500], "security_note": "No source code was executed."}
        return {"ok": True, "kind": "git", "source": raw, "path": str(target), "cloned": True, "reused": False}
    path = Path(raw).expanduser().resolve()
    if not path.is_dir():
        raise FileNotFoundError(f"Source directory not found: {path}")
    return {"ok": True, "kind": "local", "source": raw, "path": str(path), "cloned": False, "reused": True}


def _detect_license(root: Path) -> dict[str, Any]:
    candidates: list[Path] = []
    if root.is_dir():
        try:
            entries = sorted(root.iterdir())
        except OSError:
            entries = []
        for p in entries:
            if p.is_symlink() or not p.is_file() or p.name.upper().split(".")[0] not in {"LICENSE", "LICENCE", "COPYING", "NOTICE"}:
                continue
            try:
                if p.stat().st_size <= 200_000:
                    candidates.append(p)
            except OSError:
                continue
    texts: list[tuple[str, str]] = []
    for path in candidates:
        texts.append((path.relative_to(root).as_posix(), _safe_text(path)))
    spdx = ""
    source_file = texts[0][0] if texts else ""
    marker = ""
    if texts:
        joined = "\n".join(text for _, text in texts)
        upper = joined.upper()
        if "GNU AFFERO GENERAL PUBLIC LICENSE" in upper:
            spdx, marker = "AGPL-3.0", "AGPL"
        elif "GNU LESSER GENERAL PUBLIC LICENSE" in upper:
            spdx, marker = "LGPL", "LGPL"
        elif "GNU GENERAL PUBLIC LICENSE" in upper:
            spdx, marker = ("GPL-3.0" if "VERSION 3" in upper else "GPL-2.0"), "GPL"
        elif "MIT LICENSE" in upper or "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in upper:
            spdx, marker = "MIT", "MIT"
        elif "APACHE LICENSE" in upper and "2.0" in upper:
            spdx, marker = "Apache-2.0", "Apache-2.0"
        elif "MOZILLA PUBLIC LICENSE" in upper:
            spdx, marker = "MPL-2.0", "MPL-2.0"
        elif "BSD " in upper and "REDISTRIBUTION" in upper:
            spdx, marker = "BSD", "BSD"
        elif "ISC LICENSE" in upper or "PERMISSION TO USE, COPY, MODIFY, AND/OR DISTRIBUTE" in upper:
            spdx, marker = "ISC", "ISC"
    if not texts:
        for manifest in ("pyproject.toml", "package.json"):
            path = root / manifest
            if path.is_symlink() or not path.is_file():
                continue
            text = _safe_text(path)
            if manifest == "package.json":
                try:
                    value = str((json.loads(text) or {}).get("license") or "")
                except Exception:
                    value = ""
            else:
                match = re.search(r"(?im)^\s*license\s*=\s*[\"']?([^\"'\n]+)", text)
                value = match.group(1).strip() if match else ""
            low = value.lower()
            if low:
                source_file = manifest
                if "mit" in low:
                    spdx, marker = "MIT", "MIT"
                elif "apache" in low:
                    spdx, marker = "Apache-2.0", "Apache-2.0"
                elif "agpl" in low:
                    spdx, marker = "AGPL-3.0", "AGPL"
                elif "lgpl" in low:
                    spdx, marker = "LGPL", "LGPL"
                elif "gpl" in low:
                    spdx, marker = "GPL", "GPL"
                elif "bsd" in low:
                    spdx, marker = "BSD", "BSD"
                elif "isc" in low:
                    spdx, marker = "ISC", "ISC"
                break
    if marker in {"MIT", "Apache-2.0", "BSD", "ISC"}:
        category, redistribution = "permissive", "allowed_with_notice"
        obligations = ["Preserve copyright and license notice in redistributed copies"]
    elif marker in {"MPL-2.0", "LGPL"}:
        category, redistribution = "weak_copyleft", "review_required"
        obligations = ["Weak copyleft obligations apply; review file-level/relinking duties before transfer"]
    elif marker in {"GPL", "AGPL"}:
        category, redistribution = "copyleft", "review_required"
        obligations = ["Copyleft obligations require legal review; do not copy code into a differently licensed target without approval"]
    else:
        spdx, category, redistribution = spdx or "UNKNOWN", "unknown", "review_required"
        obligations = ["No clear permissive license was identified; treat reuse as blocked until provenance/license is verified"]
    return {
        "ok": True,
        "spdx": spdx,
        "category": category,
        "redistribution": redistribution,
        "obligations": obligations,
        "source_file": source_file,
        "detected_files": [name for name, _ in texts],
        "confidence": "high" if texts and spdx != "UNKNOWN" else ("medium" if source_file else "low"),
        "evidence_level": "direct_static" if texts or source_file else "unknown",
        "note": "Static license-file/manifest detection only; not legal advice.",
    }


def _git_metadata(root: Path) -> dict[str, Any]:
    meta: dict[str, Any] = {"is_git_repo": (root / ".git").exists(), "commit": "", "remote": "", "branch": ""}
    if not meta["is_git_repo"]:
        return meta
    git_env = _sanitized_git_env()
    for key, args in (("commit", ["rev-parse", "HEAD"]), ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]), ("remote", ["remote", "get-url", "origin"])):
        try:
            completed = subprocess.run(["git", *args], cwd=str(root), capture_output=True, timeout=15, text=True, encoding="utf-8", errors="replace", env=git_env)
            meta[key] = completed.stdout.strip() if completed.returncode == 0 else ""
        except Exception:
            meta[key] = ""
    return meta


def inventory_source(root: Path) -> dict[str, Any]:
    files, scan_meta = _iter_files(root)
    rels = [_rel(path, root) for path in files]
    languages: Counter[str] = Counter()
    managers: set[str] = set()
    frameworks: set[str] = set()
    build_systems: set[str] = set()
    entry_points: list[str] = []
    docs: list[str] = []
    manifests: list[str] = []
    tests: list[str] = []
    generated_or_vendored: list[str] = list(scan_meta["skipped_directories"])
    submodules: list[str] = []
    nested_repos: list[str] = []
    sizes: dict[str, int] = {}
    digest = hashlib.sha256()
    for path, rel in zip(files, rels, strict=False):
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        sizes[rel] = len(raw)
        digest.update(rel.encode("utf-8") + b"\0" + _sha256_bytes(raw).encode("ascii") + b"\n")
        suffix = path.suffix.lower()
        if suffix in LANG_BY_EXT:
            languages[LANG_BY_EXT[suffix]] += 1
        elif suffix in {".md", ".txt"}:
            languages["Documentation"] += 1
        if path.name in MANIFEST_MANAGER:
            managers.add(MANIFEST_MANAGER[path.name])
            manifests.append(rel)
        if path.name in {"pyproject.toml", "package.json", "Makefile", "CMakeLists.txt", "Dockerfile", "build.gradle", "pom.xml", "Cargo.toml", "go.mod"}:
            build_systems.add(path.name)
        if path.name in {"cli.py", "main.py", "app.py", "manage.py", "server.py", "index.js", "index.ts", "main.go", "main.rs", "Main.java", "main.dart"}:
            entry_points.append(rel)
        if suffix in {".md", ".txt"}:
            docs.append(rel)
        if path.name.startswith("test_") or path.name.endswith(("_test.py", ".test.ts", ".test.tsx", ".test.js", ".spec.ts", ".spec.js")) or "/tests/" in f"/{rel}":
            tests.append(rel)
        if path.name == ".gitmodules":
            try:
                submodules.extend(line.split("=", 1)[1].strip() for line in _safe_text(path).splitlines() if line.strip().startswith("path") and "=" in line)
            except Exception:
                pass
        sub = path.parent
        while sub != root:
            if (sub / ".git").exists():
                rel_sub = _rel(sub, root)
                if rel_sub not in nested_repos:
                    nested_repos.append(rel_sub)
                break
            sub = sub.parent
    # Framework/manifest signals from raw text (bounded).
    for path, rel in zip(files, rels, strict=False):
        if path.name in MANIFEST_NAMES or path.suffix.lower() == ".py":
            low = _safe_text(path).lower()
            for signal, label in FRAMEWORK_SIGNALS.items():
                if re.search(rf"\b{re.escape(signal)}\b", low):
                    frameworks.add(label)
        if path.suffix.lower() == ".py" and "if __name__ == \"__main__\"" in _safe_text(path) and rel not in entry_points:
            entry_points.append(rel)
    packages = sorted({m.name for m in (root / "packages").glob("*")}) if (root / "packages").is_dir() else []
    return {
        "root": str(root),
        "files": rels,
        "file_count": len(rels),
        "file_sizes": sizes,
        "digest": digest.hexdigest(),
        "languages": dict(languages),
        "package_managers": sorted(managers),
        "frameworks": sorted(frameworks),
        "build_systems": sorted(build_systems),
        "manifests": sorted(manifests),
        "entry_points": sorted(set(entry_points)),
        "test_files": sorted(set(tests)),
        "doc_files": sorted(docs),
        "packages": packages,
        "generated_or_vendored": generated_or_vendored,
        "submodules": submodules,
        "nested_repos": nested_repos,
        "skipped_large_files": scan_meta["skipped_large_files"],
        "truncated": scan_meta["truncated"],
        "scan_limit": scan_meta["limit"],
    }


def _decorator_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_decorator_name(node.value)}.{node.attr}".strip(".")
    if isinstance(node, ast.Call):
        return _decorator_name(node.func)
    return ""


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _call_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Subscript):
        return _call_name(node.value)
    return ""


def _is_public(name: str) -> bool:
    return bool(name) and not name.startswith("_")


def _function_args(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    args = node.args
    out = [a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
    if args.vararg:
        out.append("*" + args.vararg.arg)
    if args.kwarg:
        out.append("**" + args.kwarg.arg)
    return out


def _walk_no_nested(node: ast.AST):
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for child in ast.iter_child_nodes(current):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            stack.append(child)


def _parse_python_ast(rel: str, text: str) -> dict[str, Any]:
    parsed: dict[str, Any] = {
        "file": rel, "language": "Python", "parse_mode": "ast", "imports": [], "classes": [], "functions": [],
        "calls": [], "assignments": [], "data_refs": [], "routes": [], "exports": [], "symbols": [], "parse_error": "",
    }
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        parsed["parse_mode"] = "lexical"
        parsed["parse_error"] = f"SyntaxError: {exc.msg} at line {exc.lineno or 0}"
        for match in re.finditer(r"^\s*(?:def|class)\s+([A-Za-z_]\w*)", text, re.M):
            parsed["symbols"].append(match.group(1))
            if match.group(0).lstrip().startswith("def "):
                parsed["functions"].append({"name": match.group(1), "line": text.count("\n", 0, match.start()) + 1, "args": [], "decorators": [], "is_public": _is_public(match.group(1))})
        return parsed

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parsed["imports"].append({"module": alias.name, "names": [alias.name], "line": node.lineno})
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * int(node.level or 0)
            module = prefix + (node.module or "")
            parsed["imports"].append({"module": module, "names": [a.name for a in node.names], "line": node.lineno})
    if isinstance(tree.body, list):
        for node in tree.body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name) and target.id == "__all__":
                        value = getattr(node, "value", None)
                        if isinstance(value, (ast.List, ast.Tuple)):
                            parsed["exports"] = [elt.value for elt in value.elts if isinstance(elt, ast.Constant) and isinstance(elt.value, str)]

    def collect_calls(scope: ast.AST, caller: str, parsed_local: dict[str, Any]) -> None:
        assigned_at: dict[str, int] = {}
        nodes = list(_walk_no_nested(scope))
        for child in nodes:
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        assigned_at[target.id] = child.lineno
                        parsed_local["assignments"].append({"caller": caller, "target": target.id, "line": child.lineno})
        for child in nodes:
            if isinstance(child, ast.Call):
                callee = _call_name(child.func)
                if not callee or callee in {"print", "len", "str", "int", "dict", "list", "set", "tuple"}:
                    if callee:
                        parsed_local["calls"].append({"caller": caller, "callee": callee, "line": child.lineno})
                    continue
                parsed_local["calls"].append({"caller": caller, "callee": callee, "line": child.lineno})
                names: set[str] = set()
                for arg in [*child.args, *[kw.value for kw in child.keywords]]:
                    for sub in ast.walk(arg):
                        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id in assigned_at and assigned_at[sub.id] <= child.lineno:
                            names.add(sub.id)
                for var in sorted(names):
                    parsed_local["data_refs"].append({"caller": caller, "var": var, "callee": callee, "line": child.lineno})

    # Module-level statements (top-level expressions/assignments) for calls.
    module_nodes = [node for node in tree.body if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    if module_nodes:
        for node in module_nodes:
            collect_calls(node, "<module>", parsed)

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            item = {
                "name": node.name, "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
                "args": _function_args(node), "decorators": [_decorator_name(d) for d in node.decorator_list],
                "is_public": _is_public(node.name), "async": isinstance(node, ast.AsyncFunctionDef),
            }
            parsed["functions"].append(item)
            parsed["symbols"].append(node.name)
            collect_calls(node, node.name, parsed)
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and _decorator_name(dec.func).split(".")[-1].lower() in {"get", "post", "put", "patch", "delete", "route"}:
                    if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                        parsed["routes"].append({"method": _decorator_name(dec.func).split(".")[-1].upper(), "path": dec.args[0].value, "line": node.lineno})
        elif isinstance(node, ast.ClassDef):
            bases = []
            for base in node.bases:
                name = _call_name(base)
                if name:
                    bases.append(name)
            cls = {
                "name": node.name, "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno) or node.lineno,
                "bases": bases, "decorators": [_decorator_name(d) for d in node.decorator_list], "is_public": _is_public(node.name), "methods": [],
            }
            parsed["symbols"].append(node.name)
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method = {
                        "name": child.name, "line": child.lineno, "end_line": getattr(child, "end_lineno", child.lineno) or child.lineno,
                        "args": _function_args(child), "decorators": [_decorator_name(d) for d in child.decorator_list],
                        "is_public": _is_public(child.name),
                    }
                    cls["methods"].append(method)
                    qname = f"{node.name}.{child.name}"
                    parsed["symbols"].append(qname)
                    collect_calls(child, qname, parsed)
                    for dec in child.decorator_list:
                        if isinstance(dec, ast.Call) and _decorator_name(dec.func).split(".")[-1].lower() in {"get", "post", "put", "patch", "delete", "route"}:
                            if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                                parsed["routes"].append({"method": _decorator_name(dec.func).split(".")[-1].upper(), "path": dec.args[0].value, "line": child.lineno})
            parsed["classes"].append(cls)
    parsed["public_api"] = [name for name in parsed["symbols"] if _is_public(name.split(".")[-1])]
    return parsed


JS_CLASS_RE = re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)(?:\s+extends\s+([A-Za-z_$][\w$.]*))?", re.M)
JS_FUNC_RE = re.compile(r"\b(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)\s*=>|function)", re.M)
JS_IMPORT_RE = re.compile(r"(?:import\s+(?:[^'\"]*?\s+from\s+)?|export\s+[^'\"]*?\s+from\s+|require\s*\(\s*)['\"]([^'\"]+)['\"]")
JS_CALL_RE = re.compile(r"(?<![\w$.])([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*\(", re.M)
JS_KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return", "export", "import", "new", "typeof", "await", "async", "super", "constructor"}


def _parse_lexical_file(rel: str, text: str, suffix: str) -> dict[str, Any]:
    language = LANG_BY_EXT.get(suffix, "Unknown")
    parsed: dict[str, Any] = {
        "file": rel, "language": language, "parse_mode": "lexical", "imports": [], "classes": [], "functions": [],
        "calls": [], "assignments": [], "data_refs": [], "routes": [], "exports": [], "symbols": [], "parse_error": "",
        "public_api": [],
    }
    if suffix in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}:
        for match in JS_IMPORT_RE.finditer(text):
            parsed["imports"].append({"module": match.group(1), "names": [], "line": text.count("\n", 0, match.start()) + 1})
        for match in JS_CLASS_RE.finditer(text):
            base = match.group(2) or ""
            line = text.count("\n", 0, match.start()) + 1
            parsed["classes"].append({"name": match.group(1), "line": line, "end_line": line, "bases": [base] if base else [], "decorators": [], "is_public": True, "methods": []})
            parsed["symbols"].append(match.group(1))
        for match in JS_FUNC_RE.finditer(text):
            name = match.group(1) or match.group(2)
            line = text.count("\n", 0, match.start()) + 1
            parsed["functions"].append({"name": name, "line": line, "end_line": line, "args": [], "decorators": [], "is_public": True, "async": "async" in match.group(0)})
            parsed["symbols"].append(name)
        for match in re.finditer(r"@(?:app|router|server|api)\.(get|post|put|patch|delete|route)\(\s*['\"]([^'\"]+)['\"]", text):
            parsed["routes"].append({"method": match.group(1).upper(), "path": match.group(2), "line": text.count("\n", 0, match.start()) + 1})
        for match in JS_CALL_RE.finditer(text):
            callee = match.group(1)
            if callee in JS_KEYWORDS or callee.split(".")[-1] in {"if", "for", "while", "switch", "catch", "function"}:
                continue
            parsed["calls"].append({"caller": "<module>", "callee": callee, "line": text.count("\n", 0, match.start()) + 1})
        parsed["exports"] = sorted(set(re.findall(r"\bexport\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|var)\s+([A-Za-z_$][\w$]*)", text)))
        parsed["public_api"] = list(parsed["exports"])
    elif suffix == ".dart":
        for match in re.finditer(r"\b(?:class|mixin|enum|typedef|extension)\s+([A-Za-z_]\w*)|\b(?:Future<[^>]+>|void|bool|int|double|String|dynamic|[A-Z]\w*(?:<[^>]+>)?)\s+([a-z_]\w*)\s*\(", text):
            name = match.group(1) or match.group(2)
            if name:
                parsed["symbols"].append(name)
                parsed["functions"].append({"name": name, "line": text.count("\n", 0, match.start()) + 1, "end_line": 0, "args": [], "decorators": [], "is_public": not name.startswith("_")})
        for match in re.finditer(r"^\s*(?:import|export|part)\s+['\"]([^'\"]+)['\"]", text, re.M):
            parsed["imports"].append({"module": match.group(1), "names": [], "line": text.count("\n", 0, match.start()) + 1})
        parsed["public_api"] = [s for s in parsed["symbols"] if not s.startswith("_")]
    else:
        for match in re.finditer(r"\b(?:func|function|fn|fun|class|interface|struct|enum|type)\s+([A-Za-z_]\w*)", text):
            name = match.group(1)
            parsed["symbols"].append(name)
            parsed["functions"].append({"name": name, "line": text.count("\n", 0, match.start()) + 1, "end_line": 0, "args": [], "decorators": [], "is_public": not name.startswith("_")})
            parsed["public_api"].append(name)
        for match in re.finditer(r'^\s*(?:import|use|package)\s+"?([^"\s;]+)"?', text, re.M):
            parsed["imports"].append({"module": match.group(1), "names": [], "line": text.count("\n", 0, match.start()) + 1})
    parsed["symbols"] = sorted(set(parsed["symbols"]))
    return parsed


def _parse_file(rel: str, path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".py":
        return _parse_python_ast(rel, _safe_text(path))
    if suffix in CODE_EXTS:
        return _parse_lexical_file(rel, _safe_text(path), suffix)
    text = _safe_text(path)
    language = "Markdown" if suffix == ".md" else "Text"
    return {
        "file": rel, "language": language, "parse_mode": "text", "imports": [], "classes": [], "functions": [],
        "calls": [], "assignments": [], "data_refs": [], "routes": [], "exports": [], "symbols": [], "parse_error": "",
        "public_api": [], "headings": re.findall(r"^(#{1,6})\s+(.+)$", text, re.M),
    }


def _load_cache(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"version": 1, "files": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("files"), dict):
            return data
    except Exception:
        pass
    return {"version": 1, "files": {}}


def analyze_code(root: str | Path, *, cache_dir: str | Path | None = None, max_files: int | None = None) -> dict[str, Any]:
    project = Path(root).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Source directory not found: {project}")
    files, _ = _iter_files(project, max_files=max_files)
    rels = [_rel(path, project) for path in files]
    cache_path = Path(cache_dir).expanduser().resolve() / "analysis_cache.json" if cache_dir else None
    old_cache = _load_cache(cache_path) if cache_path else {"files": {}}
    old_files: dict[str, Any] = old_cache.get("files") or {}
    new_files: dict[str, Any] = {}
    analyzed: list[str] = []
    cache_hits: list[str] = []
    changed: list[str] = []
    added: list[str] = []
    parsed_files: dict[str, dict[str, Any]] = {}
    for path, rel in zip(files, rels, strict=False):
        try:
            raw_hash = _sha256_file(path)
        except OSError:
            raw_hash = ""
        old = old_files.get(rel)
        if old and old.get("sha256") == raw_hash and isinstance(old.get("parsed"), dict):
            parsed = old["parsed"]
            cache_hits.append(rel)
        else:
            parsed = _parse_file(rel, path)
            analyzed.append(rel)
            if old:
                changed.append(rel)
            else:
                added.append(rel)
        parsed["parse_mode"] = parsed.get("parse_mode") or "lexical"
        parsed_files[rel] = parsed
        new_files[rel] = {"sha256": raw_hash, "parsed": parsed}
    removed = sorted(rel for rel in old_files if rel not in rels)
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps({"version": 1, "files": new_files}, ensure_ascii=False), encoding="utf-8")

    scan = scan_project(project)
    symbol_nodes: list[dict[str, Any]] = []
    symbol_by_id: dict[str, dict[str, Any]] = {}
    for rel in rels:
        parsed = parsed_files.get(rel) or {}
        if parsed.get("parse_mode") == "text":
            continue
        for cls in parsed.get("classes") or []:
            sid = f"{rel}::{cls['name']}"
            node = {"id": sid, "name": cls["name"], "qualname": cls["name"], "kind": "class", "file": rel, "line": cls["line"], "language": parsed.get("language"), "parse_mode": parsed.get("parse_mode"), "public": bool(cls.get("is_public")), "bases": cls.get("bases") or []}
            symbol_nodes.append(node)
            symbol_by_id[sid] = node
            for method in cls.get("methods") or []:
                mid = f"{sid}.{method['name']}"
                mnode = {"id": mid, "name": method["name"], "qualname": f"{cls['name']}.{method['name']}", "kind": "method", "class": cls["name"], "file": rel, "line": method["line"], "language": parsed.get("language"), "parse_mode": parsed.get("parse_mode"), "public": bool(method.get("is_public"))}
                symbol_nodes.append(mnode)
                symbol_by_id[mid] = mnode
        for func in parsed.get("functions") or []:
            fid = f"{rel}::{func['name']}"
            if fid in symbol_by_id:
                continue
            fnode = {"id": fid, "name": func["name"], "qualname": func["name"], "kind": "function", "file": rel, "line": func["line"], "language": parsed.get("language"), "parse_mode": parsed.get("parse_mode"), "public": bool(func.get("is_public"))}
            symbol_nodes.append(fnode)
            symbol_by_id[fid] = fnode

    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in symbol_nodes:
        by_name[node["name"]].append(node)

    def resolve_call(caller_file: str, callee: str) -> tuple[str, str, str]:
        last = callee.split(".")[-1]
        candidates = by_name.get(last) or []
        same_file = [item for item in candidates if item["file"] == caller_file]
        if same_file:
            return same_file[0]["id"], "high", "direct_static"
        if len(candidates) == 1:
            return candidates[0]["id"], "medium", "static_inference"
        if len(candidates) > 1:
            return candidates[0]["id"], "low", "static_inference"
        return f"external::{last}", "medium", "direct_static"

    module_nodes = [{"id": rel, "file": rel, "language": parsed_files.get(rel, {}).get("language", "Unknown")} for rel in rels]
    module_edges = [{"source": src, "target": dst, "kind": "imports", "file": src, "line": 0, "evidence_level": "direct_static", "confidence": "high"} for src, dst in scan.get("edges") or []]
    define_edges = [{"source": node["file"], "target": node["id"], "kind": "defines", "file": node["file"], "line": node["line"], "evidence_level": "direct_static", "confidence": "high"} for node in symbol_nodes]
    inheritance_edges: list[dict[str, Any]] = []
    for node in symbol_nodes:
        if node["kind"] != "class":
            continue
        for base in node.get("bases") or []:
            base_name = base.split(".")[-1]
            candidates = [item for item in by_name.get(base_name, []) if item["kind"] == "class"]
            target = candidates[0]["id"] if candidates else f"external::{base}"
            inheritance_edges.append({"source": node["id"], "target": target, "kind": "inherits", "file": node["file"], "line": node["line"], "evidence_level": "direct_static" if candidates else "static_inference", "confidence": "high" if candidates else "medium"})

    call_edges: list[dict[str, Any]] = []
    data_edges: list[dict[str, Any]] = []
    for rel in rels:
        parsed = parsed_files.get(rel) or {}
        if parsed.get("parse_mode") == "text":
            continue
        local_class_methods = {f"{cls['name']}.{m['name']}" for cls in parsed.get("classes") or [] for m in cls.get("methods") or []}
        local_funcs = {f["name"] for f in parsed.get("functions") or []}
        for call in parsed.get("calls") or []:
            caller = str(call.get("caller") or "<module>")
            if caller == "<module>":
                caller_id = rel
            else:
                caller_id = f"{rel}::{caller}"
                if not any(node["id"] == caller_id for node in symbol_nodes):
                    if caller in local_class_methods or caller in local_funcs:
                        caller_id = f"{rel}::{caller}"
                    else:
                        caller_id = rel
            target_id, confidence, evidence_level = resolve_call(rel, str(call.get("callee") or ""))
            call_edges.append({"source": caller_id, "target": target_id, "kind": "calls", "callee": call.get("callee"), "file": rel, "line": int(call.get("line") or 1), "evidence_level": evidence_level, "confidence": confidence})
        for ref in parsed.get("data_refs") or []:
            caller = str(ref.get("caller") or "<module>")
            caller_id = f"{rel}::{caller}" if any(node["id"] == f"{rel}::{caller}" for node in symbol_nodes) else rel
            target_id, _, _ = resolve_call(rel, str(ref.get("callee") or ""))
            data_edges.append({"source": f"{caller_id}:{ref.get('var')}", "target": target_id, "kind": "data_flow", "variable": ref.get("var"), "file": rel, "line": int(ref.get("line") or 1), "evidence_level": "direct_static", "confidence": "medium"})

    parse_errors = [{"file": rel, "error": parsed.get("parse_error")} for rel, parsed in parsed_files.items() if parsed.get("parse_error")]
    total = len(rels)
    return {
        "root": str(project),
        "files": rels,
        "parsed_files": parsed_files,
        "symbols": symbol_nodes,
        "parse_errors": parse_errors,
        "graphs": {
            "module": {"nodes": module_nodes, "edges": module_edges},
            "symbols": {"nodes": symbol_nodes, "edges": define_edges},
            "inheritance": {"nodes": [n for n in symbol_nodes if n["kind"] == "class"], "edges": inheritance_edges},
            "calls": {"nodes": symbol_nodes, "edges": call_edges},
            "data_flow": {"nodes": [], "edges": data_edges},
        },
        "incremental": {
            "analyzed_files": sorted(analyzed),
            "cache_hit_files": sorted(cache_hits),
            "changed_files": sorted(changed),
            "added_files": sorted(added),
            "removed_files": removed,
            "cache_enabled": bool(cache_path),
            "coverage": {"examined_files": total, "total_files": total, "ratio": 1.0 if total else 0.0, "parse_errors": len(parse_errors)},
        },
        "coverage": {"examined_files": total, "total_files": total, "ratio": 1.0 if total else 0.0, "parse_errors": len(parse_errors)},
        "stages": ["inventory", "per_file_parse", "relationship_graphs", "evidence_annotation"],
    }


def _pattern_hits(parsed_files: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = defaultdict(list)
    for rel, parsed in parsed_files.items():
        text = "\n".join([json.dumps(parsed.get("imports") or []), " ".join(parsed.get("symbols") or []), " ".join(cls["name"] for cls in parsed.get("classes") or [])])
        if re.search(r"(?i)plugin|extension|hook|entry_point|importlib", text):
            hits["extension"].append(rel)
        if re.search(r"(?i)auth|login|permission|security|token|policy", text):
            hits["security"].append(rel)
        if re.search(r"(?i)cache|redis|memo|performance|optim", text):
            hits["performance"].append(rel)
        if re.search(r"(?i)test|pytest|assert", text):
            hits["testing"].append(rel)
        if any(call.get("callee", "").split(".")[-1] == "add_parser" for call in parsed.get("calls") or []):
            hits["cli"].append(rel)
        if parsed.get("routes"):
            hits["routes"].append(rel)
    return hits


def reconstruct_architecture(root: str | Path, analysis: dict[str, Any], inventory: dict[str, Any], license_report: dict[str, Any] | None = None) -> dict[str, Any]:
    parsed_files = analysis.get("parsed_files") or {}
    groups: dict[str, list[str]] = defaultdict(list)
    for rel in analysis.get("files") or []:
        parts = Path(rel).parts
        group = parts[0] if len(parts) > 1 and parts[0] not in {"src", "lib"} else (parts[1] if len(parts) > 2 else (parts[0] if len(parts) > 1 else "(root)"))
        groups[group].append(rel)
    module_edges = (analysis.get("graphs") or {}).get("module", {}).get("edges") or []
    in_edges: Counter[str] = Counter()
    out_edges: Counter[str] = Counter()
    for edge in module_edges:
        out_edges[edge["source"]] += 1
        in_edges[edge["target"]] += 1
    subsystems: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    for group, files in sorted(groups.items()):
        symbols = [node for node in analysis.get("symbols") or [] if node["file"] in files]
        langs = sorted({parsed_files.get(rel, {}).get("language", "Unknown") for rel in files})
        outgoing = sum(out_edges[rel] for rel in files)
        incoming = sum(in_edges[rel] for rel in files)
        entry = [rel for rel in inventory.get("entry_points") or [] if rel in files]
        subsystems.append({
            "name": group,
            "files": files,
            "file_count": len(files),
            "languages": langs,
            "symbol_count": len(symbols),
            "public_symbols": sorted({node["qualname"] for node in symbols if node.get("public")})[:16],
            "incoming_imports": incoming,
            "outgoing_imports": outgoing,
            "entry_points": entry,
            "description": f"{group}: {len(files)} file(s), {len(symbols)} symbol(s), languages {', '.join(langs) or 'unknown'}; {outgoing} outgoing / {incoming} incoming internal import edges.",
            "evidence_level": "direct_static",
        })
        first = files[0] if files else ""
        evidence.append({
            "component": group,
            "claim": f"{group} contains {len(files)} analyzed file(s) and {len(symbols)} declared symbol(s)",
            "refs": [[rel, 1] for rel in files[:4]],
            "evidence_level": "direct_static",
            "confidence": "high",
            "sample_file": first,
        })
    extension_points: list[str] = []
    for rel, parsed in parsed_files.items():
        if parsed.get("parse_mode") == "text":
            continue
        blob = " ".join(parsed.get("symbols") or []) + " " + " ".join(cls["name"] for cls in parsed.get("classes") or []) + " " + " ".join(imp["module"] for imp in parsed.get("imports") or [])
        if re.search(r"(?i)plugin|load_plugin|extension|entry_point|hook|importlib", blob):
            line = 1
            for func in parsed.get("functions") or []:
                if re.search(r"(?i)plugin|load|hook", func["name"]):
                    line = func["line"]
                    break
            extension_points.append(f"plugin/extension mechanism: {rel}:{line}")
        if any(call.get("callee", "").split(".")[-1] == "add_parser" for call in parsed.get("calls") or []):
            extension_points.append(f"CLI command surface via argparse: {rel}:1")
        if parsed.get("classes") and any(cls.get("bases") for cls in parsed["classes"]):
            inheritance_files = sorted({cls["name"] for cls in parsed["classes"] if cls.get("bases")})
            if inheritance_files:
                extension_points.append(f"class extension/inheritance: {rel} ({', '.join(inheritance_files[:4])})")
    mutual: list[str] = []
    edge_set = {(edge["source"], edge["target"]) for edge in module_edges}
    for src, dst in sorted(edge_set):
        if (dst, src) in edge_set and src < dst:
            mutual.append(f"{src} <-> {dst}")
    hubs = [{"file": rel, "incoming": in_edges[rel], "outgoing": out_edges[rel], "score": in_edges[rel] + out_edges[rel]} for rel in analysis.get("files") or []]
    hubs = sorted((item for item in hubs if item["score"] > 0), key=lambda item: (-item["score"], item["file"]))[:8]
    patterns: list[str] = []
    inventory_stack = set(inventory.get("frameworks") or [])
    if parsed_files and any(rel.endswith(".py") for rel in parsed_files):
        patterns.append("Python modules with explicit import graph")
    if any(parsed.get("routes") for parsed in parsed_files.values()):
        patterns.append("HTTP route/controller layer detected from decorators")
    if any("CLI command surface" in item for item in extension_points):
        patterns.append("CLI entry point with subcommands")
    if any("plugin/extension" in item for item in extension_points):
        patterns.append("Plugin/extension registry")
    if any("model" in json.dumps(parsed.get("classes") or []).lower() for parsed in parsed_files.values()):
        patterns.append("Model/domain class layer")
    if (inventory.get("test_files") or []):
        patterns.append("Automated test suite present")
    if not patterns:
        patterns.append("No strong architectural pattern inferred; inspect module graph directly")
    reachable = set()
    if extension_points:
        reachable.add("extension_points")
    return {
        "subsystems": subsystems,
        "entry_points": inventory.get("entry_points") or [],
        "extension_points": extension_points,
        "communication": [
            {"from": edge["source"], "to": edge["target"], "kind": edge["kind"], "evidence": f"{edge['source']} -> {edge['target']}"}
            for edge in module_edges[:200]
        ],
        "coupling": {"hub_files": hubs, "mutual_imports": mutual},
        "reusable_components": [
            {"name": sub["name"], "files": sub["files"], "reason": f"low external coupling ({sub['outgoing_imports']} outgoing imports) and {sub['symbol_count']} symbol(s)"}
            for sub in subsystems
            if sub["file_count"] > 0 and sub["outgoing_imports"] <= 2
        ][:8],
        "architecture_patterns": patterns + ([f"framework: {name}" for name in sorted(inventory_stack)] if inventory_stack else []),
        "tightly_coupled": mutual,
        "evidence": evidence,
        "license_summary": {"spdx": (license_report or {}).get("spdx", "UNKNOWN"), "category": (license_report or {}).get("category", "unknown")},
        "confidence": "medium" if (analysis.get("symbols") or []) else "low",
        "note": "Reconstructed from static source evidence (AST for Python, lexical for other languages); documentation claims are tracked separately and are not proof of implementation.",
        "unexamined": ["runtime behavior (not executed)", "dynamic imports/reflection", "external services"],
    }


def _feature_category(text: str, rel: str = "") -> str:
    blob = f"{text} {rel}".lower()
    checks = [
        ("plugin_extension", r"(?i)\bplugins?\b|plugin_|_plugin\b|extensions?\b|entry_points?|hooks?\b|importlib|registry"),
        ("security", r"auth|login|permission|security|token|policy|sanitize|csrf|rate.?limit"),
        ("performance", r"cache|memo|performance|optim|redis|index|pool"),
        ("configuration", r"config|getenv|feature_flag|env\b|settings|option"),
        ("testing", r"test|pytest|fixture|assert|mock"),
        ("automation", r"cli|command|argparse|add_parser|script|sync|serve"),
        ("integration", r"route|endpoint|api|client|webhook|http|socket|connector"),
        ("reliability", r"retry|backoff|circuit|health|timeout|recover|job|worker|queue"),
        ("observability", r"log|metric|trace|telemetry|monitor|audit"),
        ("accessibility", r"aria|a11y|accessib|focus|keyboard|screen.?reader"),
        ("ux", r"ux|ui|component|theme|layout|style|render"),
        ("data", r"model|schema|migration|database|sql|repository|entity"),
        ("administration", r"admin|dashboard|manage|user"),
        ("scalability", r"shard|distributed|cluster|replica|parallel|async"),
        ("developer_experience", r"lint|format|build|dev|cli|generator|scaffold"),
    ]
    for category, pattern in checks:
        if re.search(pattern, blob):
            return category
    return "core"


def _feature_description(parsed: dict[str, Any], rel: str) -> tuple[str, list[dict[str, Any]]]:
    names: list[str] = []
    locations: list[dict[str, Any]] = []
    for func in parsed.get("functions") or []:
        if not func.get("is_public"):
            continue
        names.append(func["name"] + "()")
        locations.append({"file": rel, "line": func["line"], "symbol": func["name"]})
    for cls in parsed.get("classes") or []:
        names.append(cls["name"])
        locations.append({"file": rel, "line": cls["line"], "symbol": cls["name"]})
        for method in cls.get("methods") or []:
            if method.get("is_public"):
                names.append(f"{cls['name']}.{method['name']}()")
    if not locations:
        locations.append({"file": rel, "line": 1, "symbol": ""})
    desc = f"Module `{rel}` exposes: " + (", ".join(names[:12]) if names else "no public symbols detected")
    if len(names) > 12:
        desc += f" (+{len(names) - 12} more)"
    return desc, locations


def discover_features(root: str | Path, analysis: dict[str, Any], inventory: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    project = Path(root).expanduser().resolve()
    parsed_files = analysis.get("parsed_files") or {}
    features: list[dict[str, Any]] = []
    used_ids: set[str] = set()

    def add_feature(name: str, description: str, *, category: str, locations: list[dict[str, Any]], modules: list[str], evidence_kind: str, evidence_level: str, confidence: str, optional: bool = False, hidden: bool = False, verified: bool = True) -> dict[str, Any]:
        base = f"feat_{_slug(name)}"
        fid = base
        counter = 2
        while fid in used_ids:
            fid = f"{base}_{counter}"
            counter += 1
        used_ids.add(fid)
        ev = []
        for loc in locations:
            ev.append({"kind": evidence_kind, "ref": f"{loc['file']}:{loc.get('line') or 1}", "level": evidence_level})
        item = {
            "id": fid, "name": name, "description": description, "category": category if category in FEATURE_CATEGORIES else "core",
            "source_locations": locations, "modules": sorted(set(modules)), "evidence": ev,
            "evidence_level": evidence_level, "confidence": confidence, "optional": optional, "hidden": hidden,
            "verified_in_code": verified, "documentation_only": evidence_level == "documentation_only",
        }
        features.append(item)
        return item

    for rel in sorted(parsed_files):
        parsed = parsed_files[rel]
        if parsed.get("parse_mode") == "text":
            continue
        if not (parsed.get("classes") or parsed.get("functions") or parsed.get("routes") or parsed.get("exports")):
            # Still catalog runnable code with no public symbol, but avoid empty config noise.
            if Path(rel).suffix.lower() in {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".dart", ".kt", ".php", ".rb", ".cs"}:
                add_feature(f"{_humanize(Path(rel).stem)} module", f"Source file `{rel}` has no parsed top-level symbols.", category=_feature_category(rel, rel), locations=[{"file": rel, "line": 1, "symbol": ""}], modules=[rel], evidence_kind="source_file", evidence_level="direct_static", confidence="medium")
            continue
        desc, locations = _feature_description(parsed, rel)
        name = f"{_humanize(Path(rel).stem)} module"
        add_feature(name, desc, category=_feature_category(desc + " " + rel), locations=locations, modules=[rel], evidence_kind="ast_symbol" if parsed.get("parse_mode") == "ast" else "lexical_symbol", evidence_level="direct_static" if parsed.get("parse_mode") == "ast" else "static_inference", confidence="high" if parsed.get("parse_mode") == "ast" else "medium")
        if parsed.get("routes"):
            add_feature(
                f"HTTP API routes in {rel}",
                "Detected route definitions: " + ", ".join(f"{r['method']} {r['path']}" for r in parsed["routes"][:8]),
                category="integration", locations=[{"file": rel, "line": r["line"], "symbol": f"{r['method']} {r['path']}"} for r in parsed["routes"]],
                modules=[rel], evidence_kind="route", evidence_level="direct_static", confidence="high",
            )

    # CLI subcommands, env flags, plugin loaders and explicit optional/hidden capabilities.
    for rel in sorted(parsed_files):
        parsed = parsed_files[rel]
        if parsed.get("parse_mode") == "text":
            continue
        try:
            text = _safe_text(project / rel)
        except Exception:
            text = ""
        for match in re.finditer(r"add_parser\(\s*['\"]([^'\"]+)['\"]", text):
            line = text.count("\n", 0, match.start()) + 1
            add_feature(f"CLI command: {match.group(1)}", f"CLI subcommand `{match.group(1)}` declared in `{rel}`.", category="automation", locations=[{"file": rel, "line": line, "symbol": match.group(1)}], modules=[rel], evidence_kind="cli_subcommand", evidence_level="direct_static", confidence="high")
        for match in re.finditer(r"(?:os\.getenv|os\.environ\.get|process\.env\.|ENV\[)\s*[\[(]?['\"]?([A-Z][A-Z0-9_]{2,})", text):
            flag = match.group(1)
            line = text.count("\n", 0, match.start()) + 1
            add_feature(f"Configuration flag: {flag}", f"Environment/configuration flag `{flag}` read in `{rel}`; optional runtime behavior.", category="configuration", locations=[{"file": rel, "line": line, "symbol": flag}], modules=[rel], evidence_kind="env_flag", evidence_level="direct_static", confidence="high", optional=True, hidden=True)
        if re.search(r"load_plugin|plugin_manager|entry_points|register_plugin|PLUGINS\s*=", text):
            line = 1
            match = re.search(r"load_plugin|plugin_manager|entry_points|register_plugin|PLUGINS\s*=", text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
            add_feature("Plugin extension mechanism", f"Dynamic plugin/extension loading pattern in `{rel}`.", category="plugin_extension", locations=[{"file": rel, "line": line, "symbol": "plugin_loader"}], modules=[rel], evidence_kind="plugin_pattern", evidence_level="direct_static", confidence="high", optional=True)

    # Registered entry points from package metadata and tests infrastructure.
    inv = inventory or {}
    if inv.get("test_files"):
        add_feature("Automated test suite", f"{len(inv['test_files'])} test file(s) detected: " + ", ".join(inv["test_files"][:6]), category="testing", locations=[{"file": rel, "line": 1, "symbol": ""} for rel in inv["test_files"][:6]], modules=list(inv["test_files"][:6]), evidence_kind="test_file", evidence_level="direct_static", confidence="high")

    # Documentation-only claims are catalogued separately and never promoted to verified features.
    code_blob = " ".join([f["name"] + " " + f["description"] for f in features]).lower()
    for rel in sorted(inv.get("doc_files") or []):
        text = _safe_text(project / rel)
        lines = text.splitlines()
        for index, line in enumerate(lines):
            heading = re.match(r"^#{2,4}\s+(.+?)\s*$", line)
            if not heading:
                continue
            title = re.sub(r"[*_`]", "", heading.group(1)).strip()
            if title.lower() in DOC_SKIP_HEADINGS or len(title) < 3:
                continue
            snippet_lines = []
            for follow in lines[index + 1 : index + 5]:
                if follow.strip().startswith("#"):
                    break
                if follow.strip():
                    snippet_lines.append(follow.strip())
            snippet = " ".join(snippet_lines)[:300]
            key_terms = [w for w in re.findall(r"[a-zA-Z]{4,}", title.lower()) if w not in {"with", "from", "that", "this", "your"}]
            implemented = bool(key_terms) and all(term in code_blob for term in key_terms)
            if implemented:
                continue
            add_feature(title, snippet or f"Documentation section in `{rel}`; no matching source implementation was found.", category="documentation_claim", locations=[{"file": rel, "line": index + 1, "symbol": title}], modules=[rel], evidence_kind="documentation", evidence_level="documentation_only", confidence="medium", optional=True, hidden=False, verified=False)
    return features


def evaluate_features(root: str | Path, features: list[dict[str, Any]], analysis: dict[str, Any], inventory: dict[str, Any] | None = None, *, license_report: dict[str, Any] | None = None, security_report: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    project = Path(root).expanduser().resolve()
    license_info = license_report or _detect_license(project)
    sec = security_report if security_report is not None else security_scan(project)
    parsed_files = analysis.get("parsed_files") or {}
    symbols_by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in analysis.get("symbols") or []:
        symbols_by_file[node["file"]].append(node)
    call_edges = (analysis.get("graphs") or {}).get("calls", {}).get("edges") or []
    findings_by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for finding in sec.get("findings") or []:
        findings_by_file[str(finding.get("file") or "")].append(finding)
    license_cat = str(license_info.get("category") or "unknown")
    licensing_constraints: list[str] = []
    if license_cat == "permissive":
        licensing_constraints = [f"{license_info.get('spdx', 'Permissive')} detected: keep copyright/license notice when reusing code"]
    elif license_cat == "copyleft":
        licensing_constraints = [f"{license_info.get('spdx', 'Copyleft')} detected: copyleft obligations require legal review before transfer"]
    elif license_cat == "weak_copyleft":
        licensing_constraints = [f"{license_info.get('spdx', 'Weak copyleft')} detected: review file-level/relinking obligations"]
    else:
        licensing_constraints = ["License is unknown or missing: do not redistribute/transfer code until provenance and license are verified"]
    evaluated: list[dict[str, Any]] = []
    for item in features:
        modules = list(item.get("modules") or [])
        deps: list[dict[str, str]] = []
        internal_modules: set[str] = set()
        external_names: set[str] = set()
        calls_count = 0
        for rel in modules:
            parsed = parsed_files.get(rel) or {}
            for imp in parsed.get("imports") or []:
                mod = str(imp.get("module") or "")
                if not mod:
                    continue
                is_internal = any(other != rel and (mod.lstrip(".").replace(".", "/") in other or other.removesuffix(".py").endswith(mod.lstrip(".").replace(".", "/"))) for other in parsed_files)
                if is_internal:
                    internal_modules.add(mod)
                else:
                    external_names.add(mod.split(".")[0])
            calls_count += sum(1 for edge in call_edges if edge.get("file") == rel)
        for mod in sorted(internal_modules):
            deps.append({"name": mod, "kind": "internal"})
        for mod in sorted(external_names):
            deps.append({"name": mod, "kind": "external"})
        sym_count = sum(len(symbols_by_file.get(rel) or []) for rel in modules)
        complexity = "low" if sym_count <= 4 and calls_count <= 6 else ("medium" if sym_count <= 15 and calls_count <= 30 else "high")
        security_implications: list[str] = []
        for rel in modules:
            for finding in findings_by_file.get(rel) or []:
                security_implications.append(f"{finding.get('severity')}: {finding.get('title')} at {finding.get('file')}:{finding.get('line')}")
        if item.get("category") in {"security"}:
            security_implications.append("Security-sensitive feature: review authentication/authorization boundaries, inputs and secrets handling")
        if item.get("category") in {"plugin_extension"}:
            security_implications.append("Dynamic/plugin loading is a trust boundary; untrusted plugins can execute code")
        if not security_implications:
            security_implications = ["No static risky-pattern match inside this feature's modules; runtime review still required"]
        category = item.get("category") or "core"
        performance_notes = ["Benchmark against target workload before adopting; measure query/latency/memory impact"] if category in {"performance", "scalability"} else ["No specific performance claim verified; measure after integration"]
        benefits_map = {
            "core": ["Adds primary product behavior"], "performance": ["May reduce latency/resource use when measured"], "security": ["May harden auth/input boundaries"],
            "testing": ["Improves regression coverage and confidence"], "automation": ["Reduces manual steps and enables repeatable workflows"],
            "plugin_extension": ["Adds an extension point without rewriting core"], "configuration": ["Allows optional runtime behavior"], "integration": ["Connects systems or exposes APIs"],
        }
        benefits = benefits_map.get(category, [f"Potential {category} improvement; validate with target requirements"])
        tier = "essential" if category in {"core", "security"} else ("infrastructure" if category in {"testing", "configuration", "developer_experience"} else "high_value")
        if item.get("evidence_level") == "documentation_only":
            tier = "optional_enhancement"
        elif item.get("optional"):
            tier = "optional_enhancement"
        if licensing_constraints and license_cat in {"copyleft", "weak_copyleft", "unknown"}:
            tier = "requires_prerequisite"
        if security_implications and any(not s.startswith("No static") for s in security_implications):
            tier = "requires_prerequisite"
        if category in {"ux", "accessibility", "maintenance", "observability", "reliability", "administration", "integration"} and tier == "high_value":
            tier = "high_value"
        non_clean_security = any(not s.startswith("No static") for s in security_implications)
        if non_clean_security:
            recommendation = "security_review_required"
        elif item.get("evidence_level") == "documentation_only":
            recommendation = "verify_claim_before_transfer"
        elif license_cat in {"copyleft", "weak_copyleft", "unknown"}:
            recommendation = "license_review_required"
        else:
            recommendation = "candidate"
        item.update({
            "description": item.get("description") or "",
            "dependencies": deps,
            "complexity": complexity,
            "integration_requirements": [
                "Understand target architecture and existing conventions with DSI/PESM before editing",
                "Map source interfaces/data models to target equivalents; do not copy blindly",
                f"Account for {len(deps)} detected dependency reference(s)",
            ],
            "security_implications": security_implications,
            "licensing_constraints": licensing_constraints,
            "performance_implications": performance_notes,
            "architectural_compatibility": "documentation_only_not_verified" if item.get("evidence_level") == "documentation_only" else "unknown_until_target_analysis",
            "expected_benefits": benefits,
            "potential_conflicts": ["May duplicate existing target capability; compare with target catalog first", "External dependencies or runtime assumptions may differ in target"],
            "required_adaptations": ["Redesign to target architecture, naming, error-handling and UI conventions", "Add tests and a PESM scope audit before claiming correctness"],
            "verification_strategy": ["Unit/integration tests for the new behavior and edge cases", "Run target test suite, regression checks and Quality Gate", "Perform PESM scope audit to preserve unrelated behavior"],
            "tier": tier,
            "transfer_recommendation": recommendation,
            "evaluated": True,
        })
        evaluated.append(item)
    return evaluated


def _feature_keywords(name: str) -> set[str]:
    stop = {"module", "feature", "features", "command", "configuration", "flag", "http", "api", "routes", "in", "the", "of", "and", "for", "mechanism", "automated", "test", "suite"}
    tokens = re.findall(r"[a-z0-9_]+", name.lower())
    return {t for t in tokens if len(t) >= 2 and t not in stop}


def map_capabilities(source_features: list[dict[str, Any]], target_root: str | Path, *, source_root: str | Path | None = None) -> dict[str, Any]:
    target = Path(target_root).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"Target directory not found: {target}")
    target_inventory = inventory_source(target)
    target_analysis = analyze_code(target)
    target_features = discover_features(target, target_analysis, target_inventory)
    items: list[dict[str, Any]] = []
    counts = Counter()
    for source_feature in source_features:
        src_tokens = _feature_keywords(source_feature.get("name", ""))
        src_modules = {Path(m).stem.lower() for m in source_feature.get("modules") or []}
        best: dict[str, Any] | None = None
        best_score = 0.0
        for target_feature in target_features:
            tgt_tokens = _feature_keywords(target_feature.get("name", ""))
            tgt_modules = {Path(m).stem.lower() for m in target_feature.get("modules") or []}
            token_score = len(src_tokens & tgt_tokens) / max(1, len(src_tokens | tgt_tokens)) if (src_tokens or tgt_tokens) else 0.0
            module_score = len(src_modules & tgt_modules) / max(1, len(src_modules | tgt_modules)) if (src_modules or tgt_modules) else 0.0
            score = max(token_score, module_score) if not (token_score and module_score) else 0.5 * token_score + 0.5 * module_score
            if score > best_score:
                best_score, best = score, target_feature
        if best_score >= 0.65:
            status = "matched"
        elif best_score >= 0.28:
            status = "partial"
        else:
            status = "missing"
        if source_feature.get("transfer_recommendation") == "security_review_required":
            compatibility = "conflict_requires_security_review"
        elif status == "matched":
            compatibility = "compatible"
        elif status == "partial":
            compatibility = "requires_adaptation"
        else:
            compatibility = "no_target_counterpart"
        target_evidence = {
            "matched_feature_id": best.get("id") if best and best_score > 0 else None,
            "matched_feature_name": best.get("name") if best and best_score > 0 else None,
            "score": round(best_score, 3),
            "locations": (best or {}).get("source_locations") or [],
            "note": "No target implementation matched this feature in the static scan" if status == "missing" else "Matched by static token/module similarity; review manually",
        }
        suggestion = "adapt_existing" if status in {"matched", "partial"} else "reimplement_or_design_equivalent"
        items.append({
            "source_feature_id": source_feature.get("id"),
            "source_feature_name": source_feature.get("name"),
            "status": status,
            "compatibility": compatibility,
            "similarity": round(best_score, 3),
            "target_evidence": target_evidence,
            "suggested_strategy": suggestion,
            "source_modules": source_feature.get("modules") or [],
            "source_evidence_level": source_feature.get("evidence_level"),
            "source_locations": source_feature.get("source_locations") or [],
        })
        counts[status] += 1
    return {
        "ok": True,
        "source_root": str(Path(source_root).expanduser().resolve()) if source_root else None,
        "target_root": str(target),
        "target_feature_count": len(target_features),
        "items": items,
        "summary": {"total": len(items), **{key: counts.get(key, 0) for key in ("matched", "partial", "missing")}},
        "note": "Static feature-name/module similarity only; semantic review is still required before transfer.",
        "evidence_level": "static_inference",
    }


def build_transfer_plan(source_root: str | Path, target_root: str | Path, features: list[dict[str, Any]], selected_ids: list[str], license_report: dict[str, Any], *, mapping: dict[str, Any] | None = None) -> dict[str, Any]:
    source = Path(source_root).expanduser().resolve()
    target = Path(target_root).expanduser().resolve()
    by_id = {item["id"]: item for item in features}
    mapping_by_source = {item["source_feature_id"]: item for item in (mapping or {}).get("items") or []}
    license_cat = str(license_report.get("category") or "unknown")
    license_gate = "allowed_with_notice" if license_cat == "permissive" else "review_required"
    items: list[dict[str, Any]] = []
    for feature_id in selected_ids:
        feature = by_id.get(feature_id)
        if not feature:
            items.append({"feature_id": feature_id, "ok": False, "error": "Unknown feature id", "ready_for_implementation": False})
            continue
        mapping_item = mapping_by_source.get(feature_id) or {}
        target_match = mapping_item.get("status", "missing") if mapping_item else "missing"
        if feature.get("transfer_recommendation") == "security_review_required":
            strategy = "redesign"
            security_gate = "review_required"
        elif target_match in {"matched", "partial"}:
            strategy = "adapt"
            security_gate = "allowed"
        else:
            strategy = "reimplement"
            security_gate = "allowed"
        if feature.get("evidence_level") == "documentation_only":
            ready = False
            strategy = "verify_claim_first"
        else:
            ready = license_gate == "allowed_with_notice" and security_gate == "allowed"
        first_loc = (feature.get("source_locations") or [{"file": "?", "line": 1}])[0]
        dependencies = feature.get("dependencies") or []
        items.append({
            "feature_id": feature_id,
            "name": feature.get("name"),
            "ok": True,
            "source_locations": feature.get("source_locations") or [],
            "dependencies": dependencies,
            "target_mapping_status": target_match,
            "strategy": strategy,
            "license_gate": license_gate,
            "security_gate": security_gate,
            "license_constraints": feature.get("licensing_constraints") or [],
            "security_implications": feature.get("security_implications") or [],
            "ready_for_implementation": ready,
            "blocking_reasons": ([] if ready else [reason for reason in [("license review required" if license_gate != "allowed_with_notice" else ""), ("security review required" if security_gate != "allowed" else ""), ("documentation-only claim must be verified" if strategy == "verify_claim_first" else "")] if reason]),
            "target_integration_points": [str(target / "README.md")],
            "implementation_steps": [
                f"Read the source implementation at {first_loc.get('file')}:{first_loc.get('line')} and its dependency chain",
                "Map source interfaces/data structures to target conventions without blind copying",
                f"Apply {strategy} strategy inside PESM minimal scope; preserve unrelated target behavior",
                "Add focused tests for edge cases and run the target test suite",
                "Run PESM scope audit and NeuroForge verify Quality Gate; report limitations honestly",
            ],
            "verification_strategy": feature.get("verification_strategy") or ["Run tests and Quality Gate"],
            "provenance": {"source_root": str(source), "source_file": first_loc.get("file"), "source_line": first_loc.get("line"), "license": license_report.get("spdx")},
        })
    return {
        "ok": True,
        "source_root": str(source),
        "target_root": str(target),
        "selected_feature_ids": list(selected_ids),
        "items": items,
        "license": {"spdx": license_report.get("spdx"), "category": license_cat, "redistribution": license_report.get("redistribution")},
        "source_modified": False,
        "target_modified": False,
        "status": "plan_ready_host_ai_executes_with_pesm",
        "note": "DSI runtime prepares evidence, mapping and transfer plan; it never edits source/target repositories. The host AI implements selected features under PESM and verifies them.",
    }


def _provenance(root: Path, inventory: dict[str, Any], license_report: dict[str, Any]) -> dict[str, Any]:
    git = _git_metadata(root)
    return {
        "source_root": str(root),
        "source_digest": inventory.get("digest"),
        "git": git,
        "license": {"spdx": license_report.get("spdx"), "source_file": license_report.get("source_file")},
        "generated_at": _now(),
        "files_indexed": inventory.get("file_count", 0),
        "analysis_environment": "isolated_offline_static_analysis_no_source_execution",
    }


def _dot_from_edges(edges: list[dict[str, Any]], *, title: str) -> str:
    lines = [f'digraph "{title.replace(chr(34), "")}" {{', "  rankdir=LR;", "  node [shape=box, fontname=\"Helvetica\"];"]
    seen_nodes: set[str] = set()
    for edge in edges[:600]:
        src = str(edge.get("source") or "")
        dst = str(edge.get("target") or "")
        if not src or not dst:
            continue
        label = str(edge.get("kind") or "edge")
        for node in (src, dst):
            if node not in seen_nodes:
                seen_nodes.add(node)
                safe = node.replace("\\", "\\\\").replace('"', '\\"')
                lines.append(f'  "{safe}";')
        s = src.replace("\\", "\\\\").replace('"', '\\"')
        d = dst.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'  "{s}" -> "{d}" [label="{label}"];')
    lines.append("}")
    return "\n".join(lines) + "\n"


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(cell).replace("|", "\\|").replace("\n", " ") for cell in row) + " |")
    return "\n".join(out)


def write_dsi_artifacts(output_dir: str | Path, bundle: dict[str, Any], *, render_svg: bool = False) -> dict[str, Any]:
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    md_paths: dict[str, str] = {}
    json_paths: dict[str, str] = {}
    dot_paths: dict[str, str] = {}
    svg_paths: dict[str, str] = {}

    def pair(name: str, payload: dict[str, Any], markdown: str) -> None:
        jp = out / f"{name}.json"
        mp = out / f"{name}.md"
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        mp.write_text(markdown.rstrip() + "\n", encoding="utf-8")
        json_paths[name] = str(jp)
        md_paths[name] = str(mp)

    inv = bundle.get("inventory") or {}
    pair(
        "SOURCE_INVENTORY",
        inv,
        "# Source Inventory\n\n"
        + _md_table(["Fact", "Value"], [
            ["Root", inv.get("root")], ["Files", inv.get("file_count")], ["Languages", json.dumps(inv.get("languages"), ensure_ascii=False)],
            ["Frameworks", ", ".join(inv.get("frameworks") or []) or "none detected"], ["Package managers", ", ".join(inv.get("package_managers") or []) or "none"],
            ["Entry points", ", ".join(inv.get("entry_points") or []) or "none"], ["Tests", len(inv.get("test_files") or [])],
            ["Skipped generated/vendored", ", ".join(inv.get("generated_or_vendored") or []) or "none"], ["Truncated", inv.get("truncated")],
        ]),
    )
    arch = bundle.get("architecture") or {}
    pair(
        "REPOSITORY_ARCHITECTURE",
        arch,
        "# Reconstructed Architecture\n\n"
        "Evidence level: static source analysis; documentation-only claims are tracked separately.\n\n"
        + _md_table(["Subsystem", "Files", "Symbols", "Languages", "Incoming", "Outgoing"], [
            [sub.get("name"), sub.get("file_count"), sub.get("symbol_count"), ", ".join(sub.get("languages") or []), sub.get("incoming_imports"), sub.get("outgoing_imports")]
            for sub in arch.get("subsystems") or []
        ])
        + "\n\n**Entry points:** " + (", ".join(arch.get("entry_points") or []) or "none") + "\n\n**Extension points:** " + ("; ".join(arch.get("extension_points") or []) or "none")
        + "\n\n**Patterns:** " + ", ".join(arch.get("architecture_patterns") or []),
    )
    graphs = (bundle.get("analysis") or {}).get("graphs") or {}
    module_graph = graphs.get("module") or {"nodes": [], "edges": []}
    pair("DEPENDENCY_GRAPH", module_graph, "# Dependency Graph\n\n" + _md_table(["From", "To", "Kind", "Evidence"], [[e.get("source"), e.get("target"), e.get("kind"), e.get("evidence_level")] for e in (module_graph.get("edges") or [])[:300]]) + f"\n\nEdges: {len(module_graph.get('edges') or [])}")
    relationship = {
        "inheritance": graphs.get("inheritance") or {"nodes": [], "edges": []},
        "calls": graphs.get("calls") or {"nodes": [], "edges": []},
        "data_flow": graphs.get("data_flow") or {"nodes": [], "edges": []},
    }
    pair("CODE_RELATIONSHIP_GRAPH", relationship, "# Code Relationship Graph\n\n" + _md_table(["Kind", "From", "To", "File:Line", "Evidence"], [[e.get("kind"), e.get("source"), e.get("target"), f"{e.get('file')}:{e.get('line')}", e.get("evidence_level")] for e in [*relationship["inheritance"]["edges"][:120], *relationship["calls"]["edges"][:240], *relationship["data_flow"]["edges"][:100]]]))
    for name, graph_data, title in (("DEPENDENCY_GRAPH", module_graph, "dependency"), ("CODE_RELATIONSHIP_GRAPH", [*relationship["inheritance"]["edges"], *relationship["calls"]["edges"], *relationship["data_flow"]["edges"]], "code_relationship")):
        dot_path = out / f"{name}.dot"
        graph_edges = graph_data if isinstance(graph_data, list) else (graph_data.get("edges") or [])
        dot_path.write_text(_dot_from_edges(graph_edges, title=title), encoding="utf-8")
        dot_paths[name] = str(dot_path)
        if render_svg and shutil.which("dot"):
            svg_path = out / f"{name}.svg"
            try:
                completed = subprocess.run(["dot", "-Tsvg", str(dot_path), "-o", str(svg_path)], capture_output=True, timeout=60)
                if completed.returncode == 0 and svg_path.is_file():
                    svg_paths[name] = str(svg_path)
            except Exception:
                pass
    features = bundle.get("features") or []
    catalog_payload = {
        "total_features": len(features),
        "features": features,
        "discovery_rule": "Discover broadly first, evaluate carefully afterward; never reject solely because a feature is not explicitly requested.",
        "evidence_levels": sorted(EVIDENCE_LEVELS),
    }
    feature_rows = [[f.get("id"), f.get("name"), f.get("category"), f.get("evidence_level"), f.get("tier"), f.get("transfer_recommendation"), ", ".join(f.get("modules") or [])] for f in features]
    pair("FEATURE_CATALOG", catalog_payload, "# Feature Catalog\n\n" + _md_table(["ID", "Feature", "Category", "Evidence", "Tier", "Transfer", "Modules"], feature_rows))
    eval_payload = {"total_evaluated": len(features), "features": features}
    pair("CAPABILITY_EVALUATION", eval_payload, "# Capability Evaluation\n\n" + _md_table(["Feature", "Tier", "Complexity", "Security", "License", "Recommendation", "Verification"], [[f.get("name"), f.get("tier"), f.get("complexity"), "; ".join(f.get("security_implications") or []), "; ".join(f.get("licensing_constraints") or []), f.get("transfer_recommendation"), "; ".join(f.get("verification_strategy") or [])] for f in features]))
    mapping = bundle.get("mapping")
    if mapping:
        pair("SOURCE_TO_TARGET_MAPPING", mapping, "# Source to Target Capability Mapping\n\n" + _md_table(["Source Feature", "Status", "Similarity", "Target Match", "Suggestion"], [[i.get("source_feature_name"), i.get("status"), i.get("similarity"), (i.get("target_evidence") or {}).get("matched_feature_name"), i.get("suggested_strategy")] for i in mapping.get("items") or []]))
    else:
        pair("SOURCE_TO_TARGET_MAPPING", {"ok": True, "items": [], "note": "No target project was supplied; mapping not run."}, "# Source to Target Capability Mapping\n\nNo target project was supplied; mapping not run.")
    plan = bundle.get("transfer_plan")
    if plan:
        pair("INTEGRATION_PLAN", plan, "# Integration Plan\n\n" + _md_table(["Feature", "Strategy", "License Gate", "Security Gate", "Ready", "Blocking Reasons"], [[i.get("name"), i.get("strategy"), i.get("license_gate"), i.get("security_gate"), i.get("ready_for_implementation"), "; ".join(i.get("blocking_reasons") or [])] for i in plan.get("items") or []]))
    else:
        pair("INTEGRATION_PLAN", {"ok": True, "selected_feature_ids": [], "note": "No feature selected for transfer; run with --select after evaluating the catalog."}, "# Integration Plan\n\nNo feature selected for transfer.")
    impl_payload = {"status": (plan or {}).get("status", "analysis_only"), "source_modified": False, "target_modified": False, "note": "The deterministic DSI runtime never edits source or target code. The host AI executes selected transfer items under PESM and must verify the result."}
    pair("IMPLEMENTATION_REPORT", impl_payload, "# Implementation Report\n\n- Status: " + impl_payload["status"] + "\n- Source modified: **false**\n- Target modified: **false**\n- Note: " + impl_payload["note"])
    verification_payload = {"status": "static_analysis_complete", "verified": ["inventory", "static_structure_graphs", "feature_catalog"], "not_verified": ["runtime behavior of source repository", "target capability transfer (no code edited by runtime)", "provider/LLM semantic judgment"], "next": ["Execute selected transfer plan under PESM", "Run target test suite and NeuroForge verify Quality Gate"]}
    pair("VERIFICATION_REPORT", verification_payload, "# Verification Report\n\n- Status: `static_analysis_complete`\n- Verified: " + ", ".join(verification_payload["verified"]) + "\n- Not verified: " + ", ".join(verification_payload["not_verified"]) + "\n- Next: " + "; ".join(verification_payload["next"]))
    license_payload = {"license": bundle.get("license") or {}, "provenance": bundle.get("provenance") or {}, "trust": bundle.get("trust") or {}, "security": bundle.get("security") or {}}
    pair("LICENSE_AND_PROVENANCE_REPORT", license_payload, "# License and Provenance Report\n\n" + _md_table(["Fact", "Value"], [["SPDX", (bundle.get("license") or {}).get("spdx")], ["Category", (bundle.get("license") or {}).get("category")], ["Redistribution", (bundle.get("license") or {}).get("redistribution")], ["Source", (bundle.get("provenance") or {}).get("source_root")], ["Git commit", ((bundle.get("provenance") or {}).get("git") or {}).get("commit") or "not a git repo"], ["Source digest", (bundle.get("provenance") or {}).get("source_digest")], ["Executes source", ((bundle.get("trust") or {}).get("executes_source_code"))]]) + "\n\n" + "\n".join(f"- {item}" for item in (bundle.get("license") or {}).get("obligations") or []))
    artifacts = {"directory": str(out), "markdown": md_paths, "json": json_paths, "dot": dot_paths, "svg": svg_paths, "graphviz_available": bool(shutil.which("dot")), "graphviz_svg_requested": bool(render_svg)}
    return artifacts


def _path_is_within(candidate: Path, root: Path) -> bool:
    """Resolve symlinks before checking whether a write path touches an analyzed project."""
    try:
        Path(candidate).expanduser().resolve(strict=False).relative_to(Path(root).expanduser().resolve(strict=False))
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def run_dsi(
    source: str | Path,
    *,
    target: str | Path | None = None,
    mode: str = "full",
    select: list[str] | None = None,
    output_dir: str | Path | None = None,
    cache_dir: str | Path | None = None,
    allow_clone: bool = False,
    approval_id: str = "",
    trust_project: str | Path | None = None,
    clone_dir: str | Path | None = None,
    render_svg: bool = False,
    max_files: int | None = None,
) -> dict[str, Any]:
    mode_norm = str(mode or "full").lower().strip()
    if mode_norm not in DSI_MODES:
        raise ValueError(f"Unsupported DSI mode: {mode}. Expected one of {', '.join(DSI_MODES)}.")
    target_path = Path(target).expanduser().resolve() if target else None
    out_path = Path(output_dir).expanduser().resolve() if output_dir else None
    cache_path = Path(cache_dir).expanduser().resolve() if cache_dir else None
    effective_cache = cache_path if cache_path is not None else (out_path / "cache" if out_path else None)
    raw_source = str(source or "").strip()
    is_remote_source = bool(re.match(r"^(?:https?://|git@|ssh://)", raw_source, re.I))
    if is_remote_source and allow_clone:
        normalized_source = _validate_remote_git_url(raw_source)
        clone_target = _clone_destination(normalized_source, clone_dir)
        preflight_writes = [("output_dir", out_path), ("cache_dir", cache_path)]
        if cache_path is None and effective_cache is not None:
            preflight_writes.append(("effective_cache", effective_cache))
        unsafe_preflight: list[str] = []
        if target_path is not None and _path_is_within(clone_target, target_path):
            unsafe_preflight.append("remote clone destination is inside the target project")
        for label, candidate in preflight_writes:
            if candidate is None:
                continue
            if target_path is not None and _path_is_within(candidate, target_path):
                unsafe_preflight.append(f"{label} is inside the target project")
            if _path_is_within(candidate, clone_target):
                unsafe_preflight.append(f"{label} is inside the remote source clone destination")
        if unsafe_preflight:
            return {
                "ok": False,
                "domain": "DSI",
                "mode": mode_norm,
                "error": "unsafe_output_path",
                "message": "DSI clone, artifact and cache paths must not overlap the target project or source clone; " + "; ".join(unsafe_preflight),
                "source": raw_source,
                "target": str(target_path) if target_path else None,
                "source_modified": False,
                "target_modified": False,
                "limitations": ["The unsafe remote clone/write paths were rejected before Trust approval or network access."],
            }
    acquired = acquire_source(source, clone_dir=clone_dir, allow_clone=allow_clone, approval_id=approval_id, trust_project=trust_project)
    if not acquired.get("ok"):
        return {"ok": False, "domain": "DSI", "mode": mode_norm, "acquisition": acquired, "limitations": ["Remote source was not cloned; explicit approval is required."]}
    src_path = Path(acquired["path"]).resolve()
    candidates = [("output_dir", out_path), ("cache_dir", cache_path)]
    if cache_path is None and effective_cache is not None:
        candidates.append(("effective_cache", effective_cache))
    unsafe_writes: list[str] = []
    for label, candidate in candidates:
        if candidate is None:
            continue
        if _path_is_within(candidate, src_path):
            unsafe_writes.append(f"{label} is inside the analyzed source")
        if target_path is not None and _path_is_within(candidate, target_path):
            unsafe_writes.append(f"{label} is inside the target project")
    if unsafe_writes:
        return {
            "ok": False,
            "domain": "DSI",
            "mode": mode_norm,
            "error": "unsafe_output_path",
            "message": "DSI artifacts and analysis cache must be outside both the source and target projects; " + "; ".join(unsafe_writes),
            "acquisition": acquired,
            "source": str(src_path),
            "target": str(target_path) if target_path else None,
            "source_modified": False,
            "target_modified": False,
            "limitations": ["The requested write path was rejected before analysis or artifact creation."],
        }
    inventory = inventory_source(src_path)
    analysis = analyze_code(src_path, cache_dir=effective_cache, max_files=max_files)
    license_report = _detect_license(src_path)
    security_report = {**security_scan(src_path), "executes_source": False, "source_execution_policy": "Static analysis only; untrusted source is never executed on the host."}
    scripts = [rel for rel in inventory["files"] if rel.endswith((".sh", ".ps1", ".bat", ".cmd", "setup.py", "Makefile")) or rel.endswith("package.json")]
    trust = {
        "untrusted_input": True,
        "executes_source_code": False,
        "network_used_for_analysis": False,
        "scripts_present": scripts,
        "isolation_policy": "Static-only analysis. Never execute repository code on the host; dynamic analysis must run in an isolated environment with explicit approval.",
        "secret_scan": {"findings_count": len(security_report.get("findings") or []), "high_or_critical": security_report.get("high_or_critical", 0)},
    }
    provenance = _provenance(src_path, inventory, license_report)
    architecture = reconstruct_architecture(src_path, analysis, inventory, license_report)
    features = discover_features(src_path, analysis, inventory)
    features = evaluate_features(src_path, features, analysis, inventory, license_report=license_report, security_report=security_report)
    selected_ids = [part.strip() for item in (select or []) for part in str(item).split(",") if part.strip()]
    mapping = None
    transfer_plan = None
    if target_path is not None:
        mapping = map_capabilities(features, target_path, source_root=src_path)
    if not selected_ids and mode_norm == "transfer" and target_path and features:
        selected_ids = [item["id"] for item in features[:3] if item.get("verified_in_code")]
    if selected_ids and target_path:
        transfer_plan = build_transfer_plan(src_path, target_path, features, selected_ids, license_report, mapping=mapping)
    elif selected_ids and not target_path:
        transfer_plan = {"ok": False, "selected_feature_ids": selected_ids, "items": [], "error": "Target project is required for a transfer plan.", "source_modified": False, "target_modified": False}
    bundle: dict[str, Any] = {
        "ok": True,
        "engine": "neuroforge-v2-icm",
        "engine_version": __version__,
        "identity": IDENTITY,
        "domain": "DSI",
        "generated_at": _now(),
        "mode": mode_norm,
        "acquisition": acquired,
        "source": {"requested": str(source), "path": str(src_path), "kind": acquired.get("kind")},
        "target": str(target_path) if target_path else None,
        "inventory": inventory,
        "analysis": analysis,
        "architecture": architecture,
        "features": features,
        "evaluation": {"total": len(features), "tiers": dict(Counter(item.get("tier") for item in features)), "recommendations": dict(Counter(item.get("transfer_recommendation") for item in features))},
        "license": license_report,
        "provenance": provenance,
        "trust": trust,
        "security": security_report,
        "mapping": mapping,
        "transfer_plan": transfer_plan,
        "evidence_policy": "Every important claim carries evidence_level and source locations; documentation is never treated as proof of implementation; no runtime behavior is claimed without execution.",
        "limitations": [
            "Static analysis only: repository code is never executed during DSI analysis.",
            "Python uses AST; JS/TS/Go/Dart/other languages use lexical/regex extraction with honest static_inference labels.",
            "Graph JSON/DOT is generated from extracted structural evidence; Graphviz rendering is optional and only used when explicitly requested and installed.",
            "Capability transfer is planned with license/security gates; the runtime never edits source or target code. The host AI implements selected items under PESM and verifies them.",
        ],
    }
    if out_path is not None:
        previous_catalog = out_path / "FEATURE_CATALOG.json"
        previous_names: set[str] = set()
        if mode_norm == "continuous" and previous_catalog.is_file():
            try:
                previous = json.loads(previous_catalog.read_text(encoding="utf-8"))
                previous_names = {str(item.get("name")) for item in previous.get("features") or []}
            except Exception:
                previous_names = set()
        current_names = {str(item.get("name")) for item in features}
        if mode_norm == "continuous":
            bundle["continuous_delta"] = {"added_features": sorted(current_names - previous_names), "removed_features": sorted(previous_names - current_names), "unchanged": len(current_names & previous_names)}
        bundle["artifacts"] = write_dsi_artifacts(out_path, bundle, render_svg=render_svg)
    return bundle
