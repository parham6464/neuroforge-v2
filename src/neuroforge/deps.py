from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

MANIFEST_NAMES = ("package.json", "requirements.txt", "pyproject.toml", "pubspec.yaml", "go.mod", "Cargo.toml", "composer.json")


def _walk_manifests(project: Path) -> list[Path]:
    found: list[Path] = []
    for path in project.rglob("*"):
        if not path.is_file() or path.name not in MANIFEST_NAMES:
            continue
        parts = {p.lower() for p in path.relative_to(project).parts[:-1]}
        if parts & {"node_modules", ".venv", "venv", "dist", "build", ".git", "vendor", ".neuroforge"}:
            continue
        found.append(path)
    return sorted(found)


def _is_pinned(version: str) -> bool:
    value = str(version or "").strip()
    if not value or value in {"*", "latest"}:
        return False
    return not value.startswith(("^", "~", ">", "<", ">=", "<="))


def _parse_manifest(path: Path, rel: str) -> list[dict[str, Any]]:
    deps: list[dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return deps
    name = path.name
    if name == "package.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return deps
        for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            block = data.get(section)
            if isinstance(block, dict):
                for dep, version in block.items():
                    ver = str(version)
                    deps.append({"name": dep, "version": ver, "manifest": rel, "section": section, "pinned": _is_pinned(ver)})
    elif name == "requirements.txt":
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith(("#", "-", "--")):
                continue
            match = re.match(r"([A-Za-z0-9_.\-\[\]]+)\s*(.*)", line)
            if match:
                spec = match.group(2).split(";")[0].strip()
                deps.append({"name": match.group(1), "version": spec, "manifest": rel, "section": "requirements", "pinned": "==" in spec})
    elif name == "pyproject.toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            data = {}
        project = data.get("project") if isinstance(data, dict) else {}
        blocks: list[tuple[str, list[str]]] = []
        if isinstance(project, dict):
            blocks.append(("dependencies", list(project.get("dependencies") or [])))
            for extra, values in (project.get("optional-dependencies") or {}).items():
                blocks.append((f"optional:{extra}", list(values or [])))
        poetry = ((data.get("tool") or {}).get("poetry") or {}) if isinstance(data, dict) else {}
        if isinstance(poetry, dict):
            for section in ("dependencies", "dev-dependencies"):
                block = poetry.get(section) or {}
                if isinstance(block, dict):
                    for dep, version in block.items():
                        if dep.lower() == "python":
                            continue
                        deps.append({"name": dep, "version": str(version), "manifest": rel, "section": f"poetry:{section}", "pinned": _is_pinned(str(version))})
        for section, items in blocks:
            for item in items:
                match = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]+\])?\s*(.*)", str(item))
                if not match:
                    continue
                spec = match.group(3).split(";")[0].strip()
                deps.append({"name": match.group(1), "version": spec, "manifest": rel, "section": section, "pinned": "==" in spec})
    elif name == "pubspec.yaml":
        in_deps = False
        for raw in text.splitlines():
            if re.match(r"^(dependencies|dev_dependencies):", raw):
                in_deps = True
                section = raw.split(":", 1)[0]
                continue
            if in_deps and raw and not raw.startswith((" ", "\t")):
                in_deps = False
            if in_deps:
                match = re.match(r"^\s{2}([a-zA-Z0-9_]+):\s*(.+)$", raw)
                if match and not match.group(1).startswith("sdk"):
                    ver = match.group(2).strip()
                    deps.append({"name": match.group(1), "version": ver, "manifest": rel, "section": section, "pinned": not ver.startswith(("^", "any"))})
    elif name == "go.mod":
        for raw in text.splitlines():
            match = re.match(r"^\s*(?:require\s+)?([a-zA-Z0-9_.\-/]+)\s+(v[0-9][^\s]*)$", raw)
            if match:
                deps.append({"name": match.group(1), "version": match.group(2), "manifest": rel, "section": "require", "pinned": True})
    elif name == "Cargo.toml":
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            data = {}
        for section in ("dependencies", "dev-dependencies"):
            block = data.get(section) if isinstance(data, dict) else {}
            if isinstance(block, dict):
                for dep, version in block.items():
                    ver = str(version)
                    deps.append({"name": dep, "version": ver, "manifest": rel, "section": section, "pinned": _is_pinned(ver)})
    elif name == "composer.json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = {}
        for section in ("require", "require-dev"):
            block = data.get(section) if isinstance(data, dict) else {}
            if isinstance(block, dict):
                for dep, version in block.items():
                    if dep != "php":
                        ver = str(version)
                        deps.append({"name": dep, "version": ver, "manifest": rel, "section": section, "pinned": _is_pinned(ver)})
    return deps


def dependency_inventory(project_path: str | Path, online: bool = False) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    manifests = _walk_manifests(project)
    dependencies: list[dict[str, Any]] = []
    for path in manifests:
        dependencies.extend(_parse_manifest(path, path.relative_to(project).as_posix()))
    pinned = sum(1 for dep in dependencies if dep.get("pinned"))
    return {
        "ok": True,
        "project": str(project),
        "manifests": [p.relative_to(project).as_posix() for p in manifests],
        "dependencies": dependencies,
        "total_dependencies": len(dependencies),
        "pinned_dependencies": pinned,
        "unresolved_references": [],
        "online": bool(online),
        "online_note": "Online vulnerability lookup is not performed by the thin offline runtime; offline inventory never means clean." if online else "Offline inventory only; not a vulnerability verdict.",
    }
