"""Anti-Slop UI/copy review for NeuroForge v2 (NF-24).

This module integrates the MIT-licensed anti-slop rulebook by Miqdad Badjuber
(https://github.com/miqdadbadjuber/anti-slop) as an evidence-based NeuroForge v2
capability. The upstream rulebook is vendored for agents in
``23_anti_slop/vendor/anti-slop/``; this runtime turns its most mechanically
checkable rules into a deterministic, honest static audit and accepts real
browser measurements as first-class evidence.

It is a filter, not a style guide: findings cite the upstream rule they map to,
the gate fails only on HIGH findings, and a PASS only means "no HIGH static
finding was detected" — it is never a claim that a page looks good or was
visually verified. Real rendered checks (contrast, overflow, keyboard) come from
the browser evidence report passed with ``browser_report``.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .nfutil import safe_neuroforge_path, safe_project_state_path

ANTISLOP_VERSION = "1.0.0"
ANTISLOP_MODES = ("audit", "rules", "status")
UPSTREAM = {
    "name": "anti-slop",
    "author": "Miqdad Badjuber (antislop)",
    "repo": "https://github.com/miqdadbadjuber/anti-slop",
    "license": "MIT",
    "vendored_at": "23_anti_slop/vendor/anti-slop",
}
SKIP_DIRS = {
    ".git", ".neuroforge", ".venv", "venv", "node_modules", "dist", "build", ".next", ".nuxt",
    "coverage", "runtime", "runtime-dist", "release", "vendor", "__pycache__", ".pytest_cache",
    ".ruff_cache", "site-packages", ".idea", ".vscode", "target", "out",
}
UI_EXTS = {".html", ".htm", ".css", ".scss", ".jsx", ".tsx", ".vue", ".svelte"}
MAX_FILES = 900
MAX_FILE_BYTES = 450_000

RULES: list[dict[str, str]] = [
    {"id": "AS-01", "upstream": "R-25 / R-34", "severity": "high", "title": "Declared text/background contrast below 4.5:1", "gate": "WCAG AA contrast in a rule that declares both colors."},
    {"id": "AS-02", "upstream": "R-03 / R-25", "severity": "medium", "title": "Very small text (below 10px / arbitrary text-[9px])", "gate": "Tiny text becomes unreadable on phones and at default zoom."},
    {"id": "AS-03", "upstream": "R-02 / R-38", "severity": "high", "title": "Placeholder or lorem-ipsum copy in user-facing source", "gate": "Real content or an honest state is required; fake filler copy is slop."},
    {"id": "AS-04", "upstream": "R-16 / R-36", "severity": "low", "title": "Generic AI marketing buzzword copy", "gate": "Advisory copy review; not a failing gate on its own."},
    {"id": "AS-05", "upstream": "R-32 / R-39", "severity": "medium", "title": "Outline removed without any :focus-visible replacement in the file", "gate": "Keyboard users lose the visible focus indicator."},
    {"id": "AS-06", "upstream": "R-39 / R-32", "severity": "high", "title": "Viewport blocks zoom (user-scalable=no or maximum-scale=1)", "gate": "Users must be able to zoom; disabling zoom is an accessibility failure."},
    {"id": "AS-07", "upstream": "R-19 / R-40", "severity": "medium", "title": "Animations/transitions without a prefers-reduced-motion rule", "gate": "Motion must respect the user's reduced-motion preference."},
    {"id": "AS-08", "upstream": "R-01 / R-06", "severity": "medium", "title": "Gradient text technique (background-clip: text)", "gate": "Technique is allowed only with a stated purpose; review it manually."},
    {"id": "AS-09", "upstream": "R-25 / R-34", "severity": "high", "title": "Rendered contrast failure reported by real browser evidence", "gate": "Computed contrast under 4.5:1 (3:1 for large text) in the actual rendered page."},
]
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

_PLACEHOLDER_RE = re.compile(
    r"lorem\s+ipsum|dolor\s+sit\s+amet|your\s+company(?:\s+name)?|acme\s+(?:corp|inc|company)|john\s+doe|jane\s+doe|"
    r"placeholder\s+text|insert\s+(?:your\s+)?text\s+here|لورم\s+ایپسوم|متن\s+نمونه|توضیحات\s+خود\s+را\s+اینجا|نام\s+شرکت\s+شما",
    re.IGNORECASE,
)
_BUZZWORD_RE = re.compile(
    r"unlock\s+(?:the\s+)?(?:full\s+)?power|elevate\s+your|seamlessly(?:\s+integrat\w*)?|game[\s-]?changer|revolutionary\s+(?:platform|solution|app)|"
    r"in\s+today'?s\s+fast[\s-]paced|dive\s+into|unleash\s+your|cutting[\s-]edge\s+(?:technology|solution)|next[\s-]level\s+(?:experience|solution)|"
    r"empower(?:ing)?\s+your|world[\s-]class\s+(?:solution|platform)|state[\s-]of[\s-]the[\s-]art\s+(?:solution|platform)",
    re.IGNORECASE,
)
_UI_TEXT_HINT_RE = re.compile(r"[\u0600-\u06FF]|[A-Za-z]{3,}")
_CSS_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
_HEX_RE = re.compile(r"#([0-9a-fA-F]{3,8})\b")
_RGB_RE = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)", re.IGNORECASE)
_NAMED = {"white": (255, 255, 255), "black": (0, 0, 0)}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, max(0, index)) + 1


def _rel(project: Path, path: Path) -> str:
    try:
        return str(path.relative_to(project)).replace("\\", "/")
    except ValueError:
        return str(path)


def _parse_color(value: str) -> tuple[tuple[int, int, int], float] | None:
    raw = str(value or "").strip().lower()
    if not raw or "gradient" in raw or "url(" in raw or "var(" in raw or "inherit" in raw or "currentcolor" in raw:
        return None
    if raw in _NAMED:
        return _NAMED[raw], 1.0
    hex_match = _HEX_RE.search(raw)
    if hex_match:
        digits = hex_match.group(1)
        alpha = 1.0
        if len(digits) in {3, 4}:
            r, g, b = (int(ch * 2, 16) for ch in digits[:3])
            if len(digits) == 4:
                alpha = int(digits[3] * 2, 16) / 255
        elif len(digits) in {6, 8}:
            r, g, b = int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)
            if len(digits) == 8:
                alpha = int(digits[6:8], 16) / 255
        else:
            return None
        return (r, g, b), alpha
    rgb_match = _RGB_RE.search(raw)
    if rgb_match:
        r, g, b = (max(0, min(255, int(rgb_match.group(i)))) for i in (1, 2, 3))
        try:
            alpha = float(rgb_match.group(4)) if rgb_match.group(4) is not None else 1.0
        except ValueError:
            return None
        return (r, g, b), alpha
    return None


def _luminance(rgb: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        srgb = value / 255.0
        return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(foreground: tuple[int, int, int], background: tuple[int, int, int]) -> float:
    l1, l2 = _luminance(foreground), _luminance(background)
    lighter, darker = max(l1, l2), min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _finding(rule_id: str, file: str, line: int, message: str, *, severity: str | None = None, snippet: str = "", selector: str = "") -> dict[str, Any]:
    rule = next((item for item in RULES if item["id"] == rule_id), None) or {"upstream": "", "severity": "medium", "title": rule_id}
    return {
        "rule_id": rule_id,
        "upstream_rule": rule["upstream"],
        "severity": severity or rule["severity"],
        "title": rule["title"],
        "file": file,
        "line": int(line or 0),
        "selector": selector[:160],
        "message": message[:500],
        "snippet": " ".join(str(snippet or "").split())[:220],
    }


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction):
        try:
            return bool(is_junction())
        except OSError:
            return True
    return False


def _iter_files(project: Path) -> list[Path]:
    files: list[Path] = []
    for current, dirs, names in os.walk(project, followlinks=False):
        base = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not _is_link(base / d))
        for name in sorted(names):
            path = base / name
            if path.suffix.lower() not in UI_EXTS or _is_link(path) or not path.is_file():
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            files.append(path)
            if len(files) >= MAX_FILES:
                return files
    return files


def _scan_css_rule(rel: str, text: str, selector: str, body: str, body_offset: int) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    sel = " ".join(selector.split())
    color_match = re.search(r"(?<![\w-])color\s*:\s*([^;}{]+)", body)
    bg_match = re.search(r"background(?:-color)?\s*:\s*([^;}{]+)", body)
    if color_match and bg_match:
        fg = _parse_color(color_match.group(1))
        bg = _parse_color(bg_match.group(1))
        if fg and bg and fg[1] >= 0.5 and bg[1] >= 0.5:
            ratio = contrast_ratio(fg[0], bg[0])
            if ratio < 4.5:
                findings.append(_finding(
                    "AS-01", rel, _line_of(text, body_offset + color_match.start()),
                    f"Declared pair contrast {ratio}:1 is below 4.5:1 (text {color_match.group(1).strip()}, background {bg_match.group(1).strip()}).",
                    snippet=body, selector=sel,
                ))
    size_match = re.search(r"font-size\s*:\s*([0-9.]+)px", body)
    size_px: float | None = None
    if size_match:
        try:
            size_px = float(size_match.group(1))
        except ValueError:
            size_px = None
    if size_match and size_px is not None and size_px < 10.0:
        findings.append(_finding(
            "AS-02", rel, _line_of(text, body_offset + size_match.start()),
            f"font-size {size_match.group(1)}px is below 10px; use at least 11-12px for readable UI text.",
            snippet=body, selector=sel,
        ))
    if re.search(r"background-clip\s*:\s*text|-webkit-background-clip\s*:\s*text", body) and "gradient" in body:
        findings.append(_finding(
            "AS-08", rel, _line_of(text, body_offset),
            "Gradient text detected; keep it only if it serves a stated hierarchy/brand purpose.",
            snippet=body, selector=sel,
        ))
    return findings


def _scan_css(text: str, rel: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    has_focus_visible = bool(re.search(r":focus-visible", text))
    for match in _CSS_RULE_RE.finditer(text):
        selector, body = match.group(1), match.group(2)
        if selector.lstrip().startswith("@"):
            continue
        findings.extend(_scan_css_rule(rel, text, selector, body, match.start(2)))
    for match in re.finditer(r"outline\s*:\s*(?:none|0)(?:\s*!important)?\s*[;}]", text):
        if not has_focus_visible:
            findings.append(_finding(
                "AS-05", rel, _line_of(text, match.start()),
                "outline is removed and this file has no :focus-visible replacement; keyboard focus becomes invisible.",
                snippet=text[max(0, match.start() - 60): match.end() + 40],
            ))
            break
    return findings


def _scan_markup(text: str, rel: str, ext: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for match in _PLACEHOLDER_RE.finditer(text):
        findings.append(_finding(
            "AS-03", rel, _line_of(text, match.start()),
            f"Placeholder text '{match.group(0)}' appears in a user-facing file; replace it with real product copy or an honest empty state.",
            snippet=text[max(0, match.start() - 50): match.end() + 50],
        ))
    seen_buzz: set[str] = set()
    for match in _BUZZWORD_RE.finditer(text):
        token = match.group(0).lower()
        if token in seen_buzz:
            continue
        seen_buzz.add(token)
        findings.append(_finding(
            "AS-04", rel, _line_of(text, match.start()),
            f"Generic marketing phrase '{match.group(0)}' — say what the product actually does instead.",
            snippet=text[max(0, match.start() - 40): match.end() + 40],
        ))
        if len(seen_buzz) >= 5:
            break
    if ext in {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte"}:
        viewport = re.search(r"<meta[^>]+name=[\"']viewport[\"'][^>]*>", text, re.IGNORECASE)
        if viewport and re.search(r"user-scalable\s*=\s*(?:no|0)|maximum-scale\s*=\s*1(?:\.0)?\b", viewport.group(0), re.IGNORECASE):
            findings.append(_finding(
                "AS-06", rel, _line_of(text, viewport.start()),
                "Viewport disables zooming; remove user-scalable=no / maximum-scale=1 so people can zoom.",
                snippet=viewport.group(0),
            ))
        for match in re.finditer(r"style=\{\{[^}]*color\s*:\s*['\"]([^'\"]+)['\"][^}]*background(?:Color)?\s*:\s*['\"]([^'\"]+)['\"]", text):
            fg, bg = _parse_color(match.group(1)), _parse_color(match.group(2))
            if fg and bg and fg[1] >= 0.5 and bg[1] >= 0.5:
                ratio = contrast_ratio(fg[0], bg[0])
                if ratio < 4.5:
                    findings.append(_finding(
                        "AS-01", rel, _line_of(text, match.start()),
                        f"Inline style contrast {ratio}:1 is below 4.5:1.", snippet=match.group(0),
                    ))
    for match in re.finditer(r"(?:className|class)=[\"'][^\"']*\btext-\[(9|10)px\]", text):
        findings.append(_finding(
            "AS-02", rel, _line_of(text, match.start()),
            f"Arbitrary tiny text class ({match.group(0)[:60]}); keep readable text at 11px or more.",
            snippet=match.group(0),
        ))
    return findings


def _has_animation(text: str) -> bool:
    return bool(re.search(r"@keyframes\b|animation(?:-name)?\s*:|transition\s*:", text))


def _load_browser_report(project: Path, report: str | Path | dict[str, Any] | list[Any] | None) -> tuple[list[dict[str, Any]], str]:
    if not report:
        return [], ""
    try:
        if isinstance(report, (str, Path)):
            raw = str(report)
            candidate = Path(raw)
            if not candidate.is_absolute():
                candidate = project / candidate
            data = json.loads(candidate.read_text(encoding="utf-8"))
            source = str(candidate)
        else:
            data = report
            source = "inline"
    except Exception as exc:  # noqa: BLE001
        return [], f"Browser report could not be read ({type(exc).__name__}: {exc}); no rendered evidence was applied."
    items = data.get("findings") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return [], "Browser report has no findings list; no rendered evidence was applied."
    findings: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("rule") or item.get("kind") or item.get("type") or "").lower()
        severity = str(item.get("severity") or "").lower()
        ratio = item.get("ratio") or item.get("contrast")
        try:
            item_line = int(item.get("line") or 0)
        except (TypeError, ValueError):
            item_line = 0
        if kind in {"contrast", "as-09"} or (isinstance(ratio, (int, float)) and not isinstance(ratio, bool) and ratio < 4.5):
            findings.append(_finding(
                "AS-09", str(item.get("file") or item.get("url") or "browser"),
                item_line,
                f"{item.get('message') or item.get('detail') or 'Rendered contrast below 4.5:1'}"
                + (f" (ratio {ratio}:1)" if isinstance(ratio, (int, float)) and not isinstance(ratio, bool) else ""),
                severity="high",
                selector=str(item.get("selector") or ""),
                snippet=str(item.get("text") or item.get("snippet") or ""),
            ))
        elif severity in {"high", "medium", "low"} and kind:
            findings.append(_finding(
                "AS-09", str(item.get("file") or item.get("url") or "browser"),
                item_line,
                f"{kind}: {item.get('message') or item.get('detail') or 'browser finding'}",
                severity="high" if severity == "high" else severity,
                selector=str(item.get("selector") or ""),
                snippet=str(item.get("text") or item.get("snippet") or ""),
            ))
    return findings, source


def audit_project(
    project: str | Path,
    *,
    browser_report: str | Path | dict[str, Any] | list[Any] | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(project).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Project directory not found: {root}")
    findings: list[dict[str, Any]] = []
    files = _iter_files(root)
    css_texts: list[str] = []
    ui_texts: list[tuple[str, str, str]] = []
    for path in files:
        try:
            raw = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = _rel(root, path)
        ext = path.suffix.lower()
        if ext in {".css", ".scss"}:
            css_texts.append(raw)
            findings.extend(_scan_css(raw, rel))
        elif ext in {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte"}:
            ui_texts.append((rel, raw, ext))
            findings.extend(_scan_markup(raw, rel, ext))
    any_css = "\n".join(css_texts)
    if css_texts and _has_animation(any_css) and "prefers-reduced-motion" not in any_css:
        first_css = next((p for p in files if p.suffix.lower() in {".css", ".scss"}), None)
        findings.append(_finding(
            "AS-07", _rel(root, first_css) if first_css else "styles", 1,
            "CSS animates or transitions something, but no stylesheet in this project contains @media (prefers-reduced-motion: reduce).",
        ))
    browser_findings, browser_source = _load_browser_report(root, browser_report)
    browser_applied = bool(browser_source) and "could not be read" not in browser_source.lower() and "no findings list" not in browser_source.lower()
    findings.extend(browser_findings)
    # Deduplicate identical findings and sort by severity, then file/line.
    unique: dict[tuple[Any, ...], dict[str, Any]] = {}
    for item in findings:
        key = (item["rule_id"], item["file"], item["line"], item["message"][:120], item.get("selector", "")[:80])
        unique.setdefault(key, item)
    ordered = sorted(unique.values(), key=lambda item: (SEVERITY_ORDER.get(item["severity"], 3), item["file"], item["line"], item["rule_id"]))
    counts = {severity: sum(1 for item in ordered if item["severity"] == severity) for severity in ("high", "medium", "low")}
    gate = "PASS" if counts["high"] == 0 else "FAIL"
    summary = (
        f"{counts['high']} HIGH, {counts['medium']} medium, {counts['low']} low findings across {len(files)} UI files. "
        + ("Static filter passed; this does not claim visual perfection." if gate == "PASS" else "Fix every HIGH finding before calling the UI done.")
    )
    artifact_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(root, "antislop")
    artifact_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "ok": gate == "PASS",
        "feature": "anti-slop UI & copy review",
        "domain": "NF-24",
        "antislop_version": ANTISLOP_VERSION,
        "upstream": UPSTREAM,
        "generated_at": _now(),
        "project": str(root),
        "gate": {"status": gate, "high": counts["high"], "medium": counts["medium"], "low": counts["low"], "summary": summary},
        "counts": counts,
        "files_scanned": len(files),
        "browser_evidence": {"applied": browser_applied, "source": browser_source, "findings": len(browser_findings)},
        "rules": RULES,
        "findings": ordered,
        "artifacts": {"directory": str(artifact_dir), "json": str(artifact_dir / "audit.json"), "markdown": str(artifact_dir / "ANTISLOP_REPORT.md")},
        "limits": "Static scan inspects source declarations only; rendered contrast, overflow, focus order and visual judgement require real browser evidence (--browser-report).",
    }
    safe_neuroforge_path(artifact_dir / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Anti-Slop UI Review (NF-24)",
        "",
        f"- Gate: **{gate}** — {summary}",
        f"- Files scanned: {len(files)}",
        f"- Browser evidence: {'applied from ' + browser_source if browser_applied else ('not applied: ' + browser_source if browser_source else 'not supplied (static only)')}",
        f"- Upstream: [{UPSTREAM['name']}]({UPSTREAM['repo']}) by {UPSTREAM['author']} ({UPSTREAM['license']})",
        "",
        "## Findings",
        "",
    ]
    if not ordered:
        lines.append("No static findings. This is a filter result, not a visual quality guarantee.")
    for index, item in enumerate(ordered, 1):
        lines += [
            f"### {index}. [{item['severity'].upper()}] {item['rule_id']} ({item['upstream_rule']}) — {item['title']}",
            f"- Where: `{item['file']}:{item['line']}`" + (f" — `{item['selector']}`" if item.get("selector") else ""),
            f"- Why: {item['message']}",
        ]
        if item.get("snippet"):
            lines.append(f"- Snippet: `{item['snippet']}`")
        lines.append("")
    safe_neuroforge_path(artifact_dir / "ANTISLOP_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    return report


def planner_advice(project: Path, text: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    lowered = str(text or "").lower()
    triggers = [token for token in (
        "anti-slop", "antislop", "anti slop", "ui", "ux", "frontend", "front-end", "interface", "design", "css",
        "tailwind", "component", "layout", "accessibility", "a11y", "contrast", "readab", "dark mode", "dark theme",
        "رابط کاربری", "طراحی", "صفحه", "استایل", "پالت", "کنتراست", "خوانا", "تم", "دارک", "لایت", "انیمیشن", "اسلاپ",
    ) if token in lowered]
    return {
        "apply": bool(triggers),
        "triggers": triggers[:10],
        "command": "neuroforge antislop audit --project <path> --json [--browser-report <report.json>]",
        "policy": "Anti-slop is a filter, not a style guide: no HIGH static finding may ship; rendered contrast/accessibility claims require real browser evidence; never hide a failure with a global override.",
    }


def rules_payload() -> dict[str, Any]:
    return {"ok": True, "domain": "NF-24", "upstream": UPSTREAM, "antislop_version": ANTISLOP_VERSION, "rules": RULES, "modes": list(ANTISLOP_MODES)}


def run_antislop(
    project: str | Path,
    *,
    mode: str = "audit",
    request: str = "",
    browser_report: str | Path | dict[str, Any] | list[Any] | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    mode = str(mode or "audit").lower()
    if mode not in ANTISLOP_MODES:
        return {"ok": False, "error": f"Unknown anti-slop mode: {mode}. Use one of {', '.join(ANTISLOP_MODES)}."}
    root = Path(project).expanduser().resolve()
    if mode == "rules":
        return rules_payload()
    if mode == "status":
        report_path = safe_project_state_path(root, "antislop", "audit.json")
        if not report_path.is_file():
            return {"ok": True, "status": "not_run", "domain": "NF-24", "upstream": UPSTREAM, "command": "neuroforge antislop audit --project <path> --json"}
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if not isinstance(report, dict):
                raise ValueError("audit report must be a JSON object")
        except (OSError, ValueError) as exc:
            return {
                "ok": False,
                "status": "invalid_report",
                "domain": "NF-24",
                "error": f"Existing anti-slop audit.json is unreadable ({type(exc).__name__}); re-run audit.",
                "artifact": str(report_path),
            }
        return {"ok": report.get("gate", {}).get("status") == "PASS", "status": "run", "gate": report.get("gate"), "generated_at": report.get("generated_at"), "artifact": str(report_path)}
    report = audit_project(root, browser_report=browser_report, output_dir=output_dir)
    if request:
        report["request"] = str(request)[:500]
    return report
