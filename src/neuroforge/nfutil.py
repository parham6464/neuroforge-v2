"""Small shared helpers for the NeuroForge v2 native capability modules."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import threading
import uuid
from collections.abc import Iterable
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "dist", "build", "__pycache__",
    ".pytest_cache", ".ruff_cache", ".mypy_cache", ".next", ".nuxt", ".cache", ".tox", ".neuroforge",
    ".idea", ".vscode", "coverage", "runtime-dist", "release", ".dart_tool", ".gradle", "Pods",
    "vendor", "site-packages", "target",
}
CODE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".dart", ".go", ".rs",
    ".java", ".kt", ".kts", ".php", ".rb", ".cs", ".swift", ".scala", ".ex", ".exs", ".lua",
}
WEB_EXTS = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".js", ".ts", ".mjs", ".cjs"}
STYLE_EXTS = {".css", ".scss", ".sass", ".less"}
CONFIG_NAMES = {
    "package.json", "pyproject.toml", "requirements.txt", "Pipfile", "poetry.lock", "uv.lock",
    "pubspec.yaml", "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "composer.json",
    "Gemfile", "Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml",
}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock", "pubspec.lock", "poetry.lock", "uv.lock"}
SECRET_VALUE_RE = re.compile(
    r"(?i)(?:api[_-]?key|secret|token|password|passwd|pwd|authorization|bearer)\s*[:=]\s*['\"]?([A-Za-z0-9_\-\.]{12,})['\"]?"
)


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def read(path: Path, limit: int = 400_000) -> str:
    try:
        raw = path.read_bytes()[:limit]
    except OSError:
        return ""
    return raw.decode("utf-8", errors="replace")


def rel(project: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except Exception:
        return path.name


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, max(0, index)) + 1


def clip(text: str, limit: int = 160) -> str:
    clean = " ".join(str(text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


def redact(text: str, limit: int = 4000) -> str:
    value = str(text or "")
    value = re.sub(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_\-]{20,}|xox[baprs]-[A-Za-z0-9\-]{12,}|AKIA[0-9A-Z]{16})\b", "[REDACTED]", value)
    value = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", "[REDACTED PRIVATE KEY]", value, flags=re.S)
    value = SECRET_VALUE_RE.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED]"), value)
    return value[:limit]


def walk_files(project: Path, *, include_tests: bool = True, include_docs: bool = True, max_files: int = 25_000) -> list[Path]:
    out: list[Path] = []
    for root, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (d.startswith(".") and d not in {".github", ".well-known"}))
        for name in sorted(files):
            if name in SKIP_NAMES:
                continue
            path = Path(root) / name
            if path.is_symlink():
                continue
            relp = path.relative_to(project).as_posix()
            parts = [part.lower() for part in Path(relp).parts]
            if not include_tests and any(part in {"tests", "test", "__tests__", "spec", "e2e"} for part in parts[:-1]):
                continue
            if not include_docs and (parts[0] in {"docs", "doc", "documentation"} or path.suffix.lower() in {".md", ".rst"}):
                continue
            out.append(path)
            if len(out) >= max_files:
                return out
    return out


def is_test_file(rel_path: str) -> bool:
    p = Path(rel_path)
    parts = [part.lower() for part in p.parts]
    name = p.name.lower()
    return (
        any(part in {"tests", "test", "__tests__", "spec", "e2e"} for part in parts[:-1])
        or name.startswith("test_")
        or name.endswith(("_test.py", ".test.js", ".test.ts", ".test.tsx", ".spec.js", ".spec.ts", ".spec.tsx", "_test.dart", "_test.go"))
    )


def is_doc_file(rel_path: str) -> bool:
    p = Path(rel_path)
    return p.suffix.lower() in {".md", ".mdx", ".rst", ".txt", ".adoc"} or p.parts and p.parts[0].lower() in {"docs", "doc", "documentation"}


def package_version(project: Path) -> str:
    for name in ("pyproject.toml", "package.json", "pubspec.yaml", "VERSION"):
        path = project / name
        if not path.is_file():
            continue
        text = read(path, 60_000)
        if name == "package.json":
            try:
                data = json.loads(text)
                if data.get("version"):
                    return str(data["version"])
            except Exception:
                pass
        if name == "pyproject.toml":
            m = re.search(r"(?m)^\s*version\s*=\s*['\"]([^'\"]+)['\"]", text)
            if m:
                return m.group(1)
        if name == "pubspec.yaml":
            m = re.search(r"(?m)^version:\s*([^\s#]+)", text)
            if m:
                return m.group(1)
        if name == "VERSION":
            return text.strip().splitlines()[0] if text.strip() else ""
    return ""


def fingerprint(project: Path, rels: Iterable[str] | None = None) -> tuple[str, dict[str, dict[str, Any]]]:
    stats: dict[str, dict[str, Any]] = {}
    if rels is None:
        rels = [rel(project, p) for p in walk_files(project)]
    for rel_path in sorted(set(rels)):
        try:
            st = (project / rel_path).stat()
        except OSError:
            continue
        stats[rel_path] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    digest = hashlib.sha1(json.dumps(stats, sort_keys=True).encode("utf-8")).hexdigest()
    return digest, stats


def _is_symlink_or_junction(path: Path) -> bool:
    if path.is_symlink():
        return True
    if os.name == "nt":
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            return False
        reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        return bool(getattr(metadata, "st_file_attributes", 0) & reparse_attribute)
    return False


def safe_project_state_path(project: str | Path, *parts: str | Path) -> Path:
    """Return a project-local .neuroforge path, rejecting symlink/junction escapes."""
    root = Path(project).expanduser().resolve()
    state_root = root / ".neuroforge"
    if _is_symlink_or_junction(state_root):
        raise ValueError("Project .neuroforge state directory must not be a symlink or junction.")
    if state_root.exists() and not state_root.is_dir():
        raise ValueError("Project .neuroforge state path exists but is not a directory.")
    target = state_root
    for raw_part in parts:
        part_path = Path(raw_part)
        if part_path.is_absolute() or any(part in {"", ".", ".."} for part in part_path.parts):
            raise ValueError("Project state paths must use safe relative components.")
        for component in part_path.parts:
            target = target / component
            if _is_symlink_or_junction(target):
                raise ValueError(f"Project state path contains a symlink or junction: {target}")
    return target


def _neuroforge_index(parts: tuple[str, ...]) -> int | None:
    """Locate the state directory component case-insensitively (Windows paths are case-insensitive)."""
    return next((index for index, part in enumerate(parts) if part.lower() == ".neuroforge"), None)


def _validate_neuroforge_path(path: Path) -> Path:
    """Reject any existing symlink/junction below a .neuroforge path before I/O.

    Also reject paths that lexically enter a ``.neuroforge`` directory and then
    escape it through ``..`` (the normalized absolute path no longer contains
    ``.neuroforge``, which previously bypassed containment validation).
    """
    raw = Path(path)
    absolute = Path(os.path.abspath(raw))
    raw_parts = raw.parts
    raw_index = _neuroforge_index(raw_parts)
    if raw_index is not None:
        raw_state_root = Path(os.path.abspath(Path(*raw_parts[: raw_index + 1])))
        try:
            absolute.relative_to(raw_state_root)
        except ValueError:
            raise ValueError("Path escapes the project .neuroforge state directory.") from None
    index = _neuroforge_index(absolute.parts)
    if index is None:
        return absolute
    state_root = Path(*absolute.parts[: index + 1])
    if _is_symlink_or_junction(state_root):
        raise ValueError("Project .neuroforge state directory must not be a symlink or junction.")
    cursor = state_root
    for component in absolute.parts[index + 1 :]:
        cursor = cursor / component
        if _is_symlink_or_junction(cursor):
            raise ValueError(f"Project state path contains a symlink or junction: {cursor}")
    return absolute


def safe_neuroforge_path(path: str | Path) -> Path:
    """Validate a complete NeuroForge state path, including its final file component."""
    return _validate_neuroforge_path(Path(path))


def write_json(path: Path, data: Any) -> str:
    """Atomically replace a JSON document while serializing writers across processes."""
    path = _validate_neuroforge_path(Path(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with _APPEND_JSONL_THREAD_LOCK, _append_jsonl_process_lock(path):
            try:
                existing_mode = stat.S_IMODE(path.stat().st_mode)
            except OSError:
                existing_mode = None
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if existing_mode is not None:
                os.chmod(temporary, existing_mode)
            temporary.replace(path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
    return str(path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        path = _validate_neuroforge_path(Path(path))
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def semver_tuple(value: str) -> tuple[int, int, int] | None:
    m = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(value or ""))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0)


# A process-local guard is needed in addition to OS locks because Windows byte-range
# locks do not serialize threads in the same process.
_APPEND_JSONL_THREAD_LOCK = threading.RLock()


@contextmanager
def _append_jsonl_process_lock(path: Path):
    lock_path = _validate_neuroforge_path(path.with_name(path.name + ".lock"))
    with lock_path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write(b"\0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    """Append one complete JSONL record, serialized across threads and processes."""
    path = _validate_neuroforge_path(Path(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with _APPEND_JSONL_THREAD_LOCK, _append_jsonl_process_lock(path):
        with path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()


def read_jsonl(path: Path, limit: int = 5000) -> list[dict[str, Any]]:
    """Read only the newest ``limit`` valid JSON objects with bounded line-buffer memory."""
    from collections import deque

    path = _validate_neuroforge_path(Path(path))
    bounded_limit = max(0, int(limit))
    if bounded_limit == 0 or not path.is_file():
        return []
    tail: deque[str] = deque(maxlen=bounded_limit)
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            tail.append(line)
    rows: list[dict[str, Any]] = []
    for line in tail:
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except Exception:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def nested_get(data: Any, dotted: str, default: Any = None) -> Any:
    cur = data
    for part in str(dotted or "").split("."):
        if not part:
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    return cur
