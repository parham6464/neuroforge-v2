from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "dist", "build", "__pycache__",
    ".pytest_cache", ".ruff_cache", ".mypy_cache", ".next", ".nuxt", ".cache", ".tox", ".neuroforge",
    "tests", "test", "__tests__", "examples", "example", "fixtures", "docs", "vendor", "runtime-dist", "release",
}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock", "pubspec.lock"}
CODE_EXTS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".dart", ".go", ".rs", ".java", ".kt", ".php",
    ".rb", ".cs", ".vue", ".svelte", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".sh", ".ps1",
    ".bat", ".cmd", ".txt", ".html",
}

PATTERNS: list[tuple[str, str, re.Pattern[str], str]] = [
    ("critical", "Private key material", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"), "Remove private key material from source and rotate it."),
    ("high", "AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "Move credentials to a secret manager and rotate."),
    ("high", "GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), "Revoke the token and store it outside source."),
    ("high", "Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b"), "Revoke the token and use secret storage."),
    ("high", "Provider API secret pattern", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{24,}\b"), "Revoke the key and load it from environment/secret storage."),
    ("medium", "Hardcoded credential assignment", re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b\s*[:=]\s*['\"]([^'\"\s]{6,})['\"]"), "If this is a real credential, move it to secret storage and rotate; placeholders are fine."),
    ("medium", "Dynamic code execution", re.compile(r"\b(?:eval|exec)\s*\("), "Review whether untrusted input can reach dynamic execution; prefer explicit parsing."),
    ("medium", "Shell execution with shell=True", re.compile(r"subprocess\.[A-Za-z_]+\([^\n]*shell\s*=\s*True"), "Prefer argument lists and shell=False; validate any unavoidable shell use."),
    ("medium", "OS command construction", re.compile(r"\bos\.system\s*\("), "Prefer subprocess with an argument list and no shell."),
    ("medium", "Unsafe HTML injection sink", re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*="), "Sanitize or avoid raw HTML injection."),
    ("medium", "Interpolated SQL string", re.compile(r"(?i)(?:execute|query)\s*\(\s*f['\"][^'\"]*(?:SELECT|INSERT|UPDATE|DELETE)"), "Use parameterized queries instead of string interpolation."),
]
PLACEHOLDER_RE = re.compile(r"^(?:changeme|change_me|example|placeholder|dummy|test|fake|your[_-]|<.*>|\$\{.*\}|os\.environ|process\.env|env\.)", re.I)


def _iter_files(project: Path) -> list[Path]:
    out: list[Path] = []
    for root, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and (not d.startswith(".") or d in {".github", ".gitlab"}))
        for name in sorted(files):
            path = Path(root) / name
            if name in SKIP_NAMES or path.is_symlink():
                continue
            suffix = path.suffix.lower()
            if suffix not in CODE_EXTS and name not in {"Dockerfile", "Makefile", ".env"} and not name.startswith(".env."):
                continue
            try:
                if path.stat().st_size > 800_000:
                    continue
            except OSError:
                continue
            out.append(path)
    return out


def security_scan(project_path: str | Path) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    findings: list[dict[str, Any]] = []
    files_scanned = 0
    for path in _iter_files(project):
        rel = path.relative_to(project).as_posix()
        lower_parts = [part.lower() for part in Path(rel).parts]
        if any(part in {"tests", "test", "__tests__", "examples", "fixtures"} for part in lower_parts[:-1]):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        files_scanned += 1
        is_code = path.suffix.lower() in CODE_EXTS
        if not is_code and path.name not in {".env", "Dockerfile"} and not path.name.startswith(".env."):
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            for severity, title, pattern, advice in PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                if title == "Hardcoded credential assignment":
                    captured = (match.group(1) if match.lastindex else "").strip()
                    if PLACEHOLDER_RE.match(captured) or captured.startswith(("$", "{", "%", "<")):
                        continue
                if title in {"Dynamic code execution", "Unsafe HTML injection sink", "OS command construction", "Shell execution with shell=True"} and stripped.startswith(("#", "//", "*")):
                    continue
                value = match.group(0)
                if len(value) > 18 and severity in {"critical", "high"}:
                    redacted = value[:6] + "…[redacted]"
                else:
                    redacted = title if title == "Hardcoded credential assignment" else value[:120]
                findings.append({"severity": severity, "title": title, "file": rel, "line": lineno, "rule": advice, "excerpt": redacted})
    findings.sort(key=lambda item: ({"critical": 0, "high": 1, "medium": 2, "low": 3}.get(item["severity"], 9), item["file"], item["line"]))
    counts: dict[str, int] = {}
    for item in findings:
        counts[item["severity"]] = counts.get(item["severity"], 0) + 1
    return {
        "ok": True,
        "project": str(project),
        "files_scanned": files_scanned,
        "findings": findings,
        "counts": counts,
        "high_or_critical": counts.get("critical", 0) + counts.get("high", 0),
        "note": "Static pattern scan only. Clean output is not proof of absence of vulnerabilities; tests/examples/docs/vendor were skipped.",
    }
