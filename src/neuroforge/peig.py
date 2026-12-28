"""PEIG · Product Experience & Identity Governance (NF-19).

Evidence-based, context-aware governance for what real users see and who gets credited:
user-facing content, information exposure, identity/attribution, product-native behavior,
brand consistency, metadata, error handling and release readiness. Static analysis and
planning only: PEIG never silently edits product copy, git identity or legal attribution.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from . import gitops, security
from .analyzer import scan_project
from .nfutil import (
    clip,
    is_test_file,
    line_of,
    now,
    read,
    rel,
    safe_neuroforge_path,
    safe_project_state_path,
    walk_files,
    write_json,
)

PEIG_MODES = ["audit", "policy", "identity", "remediate", "run"]

DIMENSIONS: list[tuple[str, str]] = [
    ("user_facing_content_quality", "User-Facing Content Quality"),
    ("product_native_behavior", "Product-Native Behavior"),
    ("information_exposure_control", "Information Exposure Control"),
    ("identity_attribution_integrity", "Identity & Attribution Integrity"),
    ("brand_consistency", "Brand Consistency"),
    ("frontend_polish", "Frontend Polish"),
    ("metadata_quality", "Metadata Quality"),
    ("error_handling_quality", "Error Handling Quality"),
    ("accessibility_localization", "Accessibility & Localization"),
    ("production_readiness", "Production Readiness"),
]
DIM_NAMES = dict(DIMENSIONS)

UI_EXTS = {".html", ".htm", ".jsx", ".tsx", ".js", ".mjs", ".vue", ".svelte", ".ejs", ".hbs", ".jinja", ".jinja2", ".twig", ".dart", ".erb"}
TEMPLATE_DIR_MARKERS = {"templates", "template", "pages", "views", "screens", "components", "frontend", "web", "public", "static", "src", "app", "lib", "ui", "widgets"}
PUBLIC_CONTEXT_DIRS = {"admin", "dashboard", "panel", "settings", "internal", "ops", "tests", "test", "__tests__", "node_modules", "vendor", "fixtures", "examples", "__mocks__", "docs"}
LEGAL_HINTS = re.compile(r"(?i)(license|copyright|third[- ]party|attribution|trademark|apache|mit license|all rights reserved|notice)")
ADMIN_PATH_HINTS = re.compile(r"(?i)(admin|panel|dashboard|manage|internal|ops|console|settings|login|auth)")

# (rule_key, dimension, category, severity, gate_effect, pattern, message, why, remediation, safety)
CONTENT_RULES: list[dict[str, Any]] = [
    {"key": "framework_boilerplate", "dim": "user_facing_content_quality", "category": "framework_boilerplate", "severity": "MEDIUM", "gate": "warning",
     "pattern": r"(?i)(click on the vite and react logos|get started by editing|edit <code>src/App|welcome to react|count is \{?count|read the docs|it worked!\s*</?h1|congratulations on your first django-powered page|flutter demo home page|you have pushed the button this many times|nuxt welcome|sveltekit demo|create next app|powered by create react app|webpack app|parcel app)",
     "message": "Framework starter/boilerplate text is visible in a user-facing file.",
     "why": "Default framework pages make a product look unfinished and expose the development scaffold.",
     "remediation": "Replace starter text with real product copy and a branded first-run experience.",
     "safety": "safe_auto_fix_when_confirmed_public"},
    {"key": "placeholder_text", "dim": "user_facing_content_quality", "category": "unfinished_placeholder", "severity": "MEDIUM", "gate": "warning",
     "pattern": r"(?i)\b(lorem ipsum dolor|dolor sit amet|coming soon!*|under construction|placeholder text|your tagline here|insert .{0,20}here)\b",
     "message": "Placeholder or 'coming soon' copy is visible to users.",
     "why": "Placeholders in public interfaces reduce trust and can ship accidentally.",
     "remediation": "Write product-specific copy or hide the unfinished surface until it is ready.",
     "safety": "context_dependent_auto_fix"},
    {"key": "test_or_demo_account", "dim": "user_facing_content_quality", "category": "demo_content", "severity": "MEDIUM", "gate": "warning",
     "pattern": r"(?i)\b(test user|demo account|demo user|sample user|john doe|jane doe|demo@example\.com|test@example\.com)\b",
     "message": "Test/demo identity appears in a user-facing file.",
     "why": "Demo credentials or fake users in the product UI look unprofessional and can become real auth holes.",
     "remediation": "Remove demo accounts from production surfaces; keep fixtures in tests or documentation only.",
     "safety": "context_dependent_auto_fix"},
    {"key": "todo_fixme_public", "dim": "user_facing_content_quality", "category": "unfinished_marker", "severity": "LOW", "gate": "warning",
     "pattern": r"(?i)(?://|/\*|<!--|#\s*)\s*(TODO|FIXME|HACK|XXX)\b|>(?:\s*)(TODO|FIXME)\b",
     "message": "TODO/FIXME/HACK marker present in a public-facing source file.",
     "why": "Unfinished markers in shipped UI code signal incomplete work; critical-journey placeholders matter more than internal notes.",
     "remediation": "Resolve or track the item; remove it from public UI bundles and rendered comments.",
     "safety": "manual_review"},
    {"key": "dev_oriented_message", "dim": "user_facing_content_quality", "category": "developer_oriented_copy", "severity": "MEDIUM", "gate": "warning",
     "pattern": r"(?i)(will be reviewed (?:by|on) the server|reviewed by the server|submitted and will be reviewed|api response\s*:?\s*\d{3}|status\s*:\s*200\b|server responded with|internal server error|error code \d{3}|raw server response|awaiting server validation|queued on the server)",
     "message": "Message describes server/internal mechanics instead of the user's outcome.",
     "why": "Users should read what happened in product language; mentioning 'the server' or status codes leaks implementation detail and reads as boilerplate.",
     "remediation": "Replace with outcome-focused product copy that matches real backend state (e.g. 'Your request was submitted successfully').",
     "safety": "context_dependent_auto_fix"},
    {"key": "exposed_stack_trace", "dim": "error_handling_quality", "category": "internal_error_details", "severity": "HIGH", "gate": "fail",
     "pattern": r"(?i)(Traceback \(most recent call last\)|NullReferenceException|Unhandled Exception|at\s+[\w.$]+\([\w]+\.(?:java|kt|cs|js|ts):\d+\)|File \"[^\"]+\", line \d+, in )",
     "message": "Internal stack trace / exception detail appears in a user-facing file or response.",
     "why": "Stack traces expose internal paths, library versions and architecture to attackers and users.",
     "remediation": "Return a friendly product error and log diagnostics server-side with a correlation id.",
     "safety": "manual_review_security"},
    {"key": "raw_exception_response", "dim": "error_handling_quality", "category": "internal_error_details", "severity": "HIGH", "gate": "fail",
     "pattern": r"(?i)(?:JsonResponse|JSONResponse|HTTPException|Response|jsonify|return\s+\(?|make_response)\s*[^\n]{0,100}\bstr\((?:e|exc|err|error|ex)\)|traceback\.format_exc\(\)[^\n]{0,80}(?:return|Response|content|message)",
     "message": "Backend response appears to return raw exception text to the client.",
     "why": "Raw exception messages leak SQL, file paths, model names and secrets; they are not a product error experience.",
     "remediation": "Return a stable user-facing message and keep the exception in server logs only.",
     "safety": "manual_review_security"},
    {"key": "debug_flag_enabled", "dim": "error_handling_quality", "category": "debug_exposure", "severity": "HIGH", "gate": "fail",
     "pattern": r"(?m)^\s*DEBUG\s*=\s*True\b|APP_DEBUG\s*=\s*true\b",
     "message": "Debug mode is hard-coded to True/true in source.",
     "why": "Debug pages expose stack traces, settings and environment details to anyone who triggers an error.",
     "remediation": "Read DEBUG from the environment and default to False in production.",
     "safety": "owner_approval_for_config_change"},
    {"key": "localhost_in_public", "dim": "error_handling_quality", "category": "debug_exposure", "severity": "LOW", "gate": "warning",
     "pattern": r"(?i)(https?://localhost:\d+|https?://127\.0\.0\.1:\d+|http://0\.0\.0\.0:\d+)",
     "message": "Loopback development URL appears in user-facing code.",
     "why": "Localhost URLs break for real users and reveal the development environment.",
     "remediation": "Use environment-based API base URLs and relative paths.",
     "safety": "context_dependent_auto_fix"},
    {"key": "ai_generated_signature", "dim": "identity_attribution_integrity", "category": "unwanted_ai_signature", "severity": "MEDIUM", "gate": "warning",
     "pattern": r"(?i)\b(generated (?:by|with) (?:ai|chatgpt|claude|gpt[-\w]*|neuroforge|copilot)|built (?:by|with) (?:chatgpt|claude|ai|neuroforge)|made (?:by|with) ai|created (?:by|with) (?:ai|chatgpt|claude)|powered by neuroforge|autogenerated (?:by|with))\b",
     "message": "Unsolicited AI/tool signature found in a user-facing surface or public documentation.",
     "why": "The product must carry the owner's identity, not the tool's; accidental signatures look unprofessional and can misstate authorship.",
     "remediation": "Remove the unsolicited signature; keep only legally required or owner-approved attribution.",
     "safety": "context_dependent_auto_fix"},
    {"key": "provider_signature", "dim": "identity_attribution_integrity", "category": "unwanted_ai_signature", "severity": "LOW", "gate": "warning",
     "pattern": r"(?i)(?:assistant|agent|bot)\s+(?:by|from)\s+(?:openai|anthropic|claude|deepseek|google|gemini|opencode)|(?:built|powered|generated|created)\s+(?:by|with)\s+(?:openai|anthropic|claude|deepseek|gemini|opencode)",
     "message": "Provider/agent branding appears as a product signature.",
     "why": "Provider branding is only appropriate when it is an intentional, owner-approved product feature or legal attribution.",
     "remediation": "Confirm with the owner; remove unapproved provider signatures.",
     "safety": "requires_owner_approval"},
    {"key": "dead_link", "dim": "product_native_behavior", "category": "non_functional_element", "severity": "LOW", "gate": "warning",
     "pattern": r"href\s*=\s*[\"'](?:#|javascript:void\(0\);?|javascript:;)[\"']",
     "message": "Link points to '#' / javascript:void(0) — a decorative or non-functional control.",
     "why": "Dead links and decorative buttons break user flows and feel unfinished.",
     "remediation": "Wire the control to a real route/action or render it as non-interactive text.",
     "safety": "manual_review"},
    {"key": "alert_dialog", "dim": "product_native_behavior", "category": "default_browser_dialog", "severity": "LOW", "gate": "warning",
     "pattern": r"(?<![\w.])(?:window\.)?alert\s*\(",
     "message": "Native browser alert() is used in user-facing code.",
     "why": "Default browser alerts ignore the product design system and block the interaction flow.",
     "remediation": "Use the product's toast/inline message or modal component.",
     "safety": "manual_review"},
    {"key": "console_debug", "dim": "frontend_polish", "category": "debug_output", "severity": "LOW", "gate": "warning",
     "pattern": r"^\s*console\.(?:log|debug|warn)\s*\(|^\s*print\s*\(\s*[\"'](?:debug|todo)",
     "message": "Debug logging remains in public-facing source.",
     "why": "Debug output in shipped bundles is noisy and signals unfinished code.",
     "remediation": "Remove debug logs or gate them behind a development flag.",
     "safety": "safe_auto_fix_when_confirmed_public"},
]

ADMIN_LINK_RE = re.compile(r"""(?i)(?:href|to)\s*=\s*["'`][^"'`]*(?:/admin|/wp-admin|/django-admin|/manage|/dashboard/admin|/administrator)[^"'`]*["'`]""")
ADMIN_TEXT_RE = re.compile(r"(?i)(admin (?:login|panel|dashboard)|ورود مدیر|پنل مدیریت|مدیریت سایت)")
SITEMAP_TEXT_RE = re.compile(r"(?i)(?:>\s*(?:sitemap|نقشه سایت|نقشهٔ سایت)\s*<|href=[\"'][^\"']*sitemap[^\"']*[\"'][^>]*>\s*(?:sitemap|نقشه سایت))")
META_DESC_RE = re.compile(r"(?is)<meta\s+[^>]*name\s*=\s*[\"']description[\"'][^>]*>")
TITLE_RE = re.compile(r"(?is)<title[^>]*>(.*?)</title>")
HTML_LANG_RE = re.compile(r"(?is)<html[^>]*\blang\s*=\s*[\"']([^\"']+)[\"']")
OG_RE = re.compile(r"(?is)<meta\s+[^>]*property\s*=\s*[\"']og:(?:title|description|image)[\"']")
CANONICAL_RE = re.compile(r"(?is)<link\s+[^>]*rel\s*=\s*[\"']canonical[\"'][^>]*>")
PLACEHOLDER_HOST_RE = re.compile(r"(?i)(example\.(?:com|org|net)|your-?domain|yoursite\.com|your-site\.com|placeholder|changeme)")


def _finding(
    dimension: str,
    category: str,
    severity: str,
    file: str,
    line_number: int | None,
    evidence: str,
    why: str,
    remediation: str,
    safety: str,
    *,
    gate: str = "warning",
    rule: str = "",
    confidence: str = "high",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": "",
        "dimension": dimension,
        "dimension_name": DIM_NAMES.get(dimension, dimension),
        "category": category,
        "rule": rule,
        "severity": severity,
        "gate_effect": gate,
        "status": "open",
        "file": file,
        "line": line_number,
        "evidence": clip(evidence, 220),
        "why_it_matters": why,
        "remediation": remediation,
        "remediation_safety": safety,
        "confidence": confidence,
        "verification_status": "verified_by_static_rule",
    }
    if extra:
        item.update(extra)
    return item


def _is_public_context(rel_path: str) -> bool:
    parts = [p.lower() for p in Path(rel_path).parts]
    if any(p in PUBLIC_CONTEXT_DIRS for p in parts[:-1]):
        return False

    if is_test_file(rel_path):
        return False
    return True


def _ui_files(files: list[str]) -> list[str]:
    out: list[str] = []
    for f in files:
        p = Path(f)
        if is_test_file(f) or p.suffix.lower() not in UI_EXTS:
            continue
        if f.lower().startswith(("docs/", "doc/", "documentation/")):
            continue
        out.append(f)
    return out


def _public_ui_files(files: list[str]) -> list[str]:
    return [f for f in _ui_files(files) if _is_public_context(f)]


def _backend_files(files: list[str]) -> list[str]:
    out = []
    for f in files:
        ext = Path(f).suffix.lower()
        if ext not in {".py", ".js", ".ts", ".php", ".rb", ".go", ".java", ".kt", ".cs"}:
            continue
        if is_test_file(f) or ext in {".jsx", ".tsx"}:
            continue
        out.append(f)
    return out


def _scan_rules(project: Path, files: list[str], rules: list[dict[str, Any]], *, public_only: bool = True, skip_legal_lines: bool = False) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    targets = _public_ui_files(files) if public_only else files
    for f in targets:
        text = read(project / f, 260_000)
        if not text:
            continue
        low = f.lower()
        is_legal_file = any(tag in low for tag in ("license", "notice", "third_party", "third-party", "copying"))
        if is_legal_file and skip_legal_lines:
            continue
        lines = text.splitlines()
        for rule in rules:
            pattern = re.compile(rule["pattern"], re.MULTILINE if "(?m)" in rule["pattern"] else 0)
            for match in pattern.finditer(text):
                ln = line_of(text, match.start())
                line_text = lines[ln - 1] if 0 < ln <= len(lines) else ""
                if skip_legal_lines and LEGAL_HINTS.search(line_text or ""):
                    continue
                if rule["key"] == "console_debug" and Path(f).suffix.lower() not in {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte"}:
                    continue
                evidence = line_text.strip() if len(line_text.strip()) <= 180 else text[max(0, match.start() - 70): match.end() + 90].strip()
                findings.append(_finding(
                    rule["dim"], rule["category"], rule["severity"], f, ln, evidence or match.group(0),
                    rule["why"], rule["remediation"], rule["safety"], gate=rule["gate"], rule=rule["key"],
                ))
                break
    return findings


def _scan_admin_and_sitemap(project: Path, files: list[str]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for f in _public_ui_files(files):
        text = read(project / f, 260_000)
        if not text:
            continue
        lines = text.splitlines()
        for m in ADMIN_LINK_RE.finditer(text):
            ln = line_of(text, m.start())
            line_text = lines[ln - 1] if ln <= len(lines) else ""
            evidence = line_text.strip() if len(line_text.strip()) <= 180 else text[max(0, m.start() - 70): m.end() + 90].strip()
            findings.append(_finding(
                "information_exposure_control", "admin_surface_exposure", "MEDIUM", f, ln, evidence,
                "An administrative route is advertised in public-facing navigation/markup; hiding it is only presentation, backend auth must enforce access.",
                "Remove the public link unless the owner intended it; verify the admin route enforces authentication/authorization on the backend.",
                "context_dependent_auto_fix", rule="public_admin_link",
            ))
            break
        for m in ADMIN_TEXT_RE.finditer(text):
            if ADMIN_LINK_RE.search(text):
                break
            ln = line_of(text, m.start())
            line_text = lines[ln - 1] if ln <= len(lines) else ""
            if re.search(r"(?i)(login|sign in|href|link|route|navigate)", line_text):
                findings.append(_finding(
                    "information_exposure_control", "admin_surface_exposure", "MEDIUM", f, ln, line_text.strip(),
                    "Administrative login/panel wording appears in a public-facing file.",
                    "Keep admin entry points out of public navigation/descriptions and rely on real backend authorization.",
                    "requires_owner_approval", rule="public_admin_text",
                ))
                break
        for m in SITEMAP_TEXT_RE.finditer(text):
            ln = line_of(text, m.start())
            findings.append(_finding(
                "metadata_quality", "sitemap_in_navigation", "LOW", f, ln, m.group(0),
                "A 'Sitemap' link is presented as ordinary user navigation; sitemap.xml itself is legitimate SEO infrastructure, but it is not a product feature.",
                "Remove the user-facing link from navigation; keep sitemap.xml referenced in robots.txt.",
                "safe_auto_fix_when_confirmed_public", rule="sitemap_in_ui",
            ))
            break
    return findings


def _scan_ui_behavior(project: Path, files: list[str]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for f in _public_ui_files(files):
        ext = Path(f).suffix.lower()
        if ext not in {".jsx", ".tsx", ".js", ".vue", ".svelte", ".html", ".dart"}:
            continue
        text = read(project / f, 260_000)
        if not text:
            continue
        is_markup = ext in {".jsx", ".tsx", ".js", ".vue", ".svelte", ".html"}
        if is_markup:
            for m in re.finditer(r"<img\b[^>]*>", text, re.I):
                tag = m.group(0)
                if "alt=" not in tag.lower():
                    ln = line_of(text, m.start())
                    findings.append(_finding(
                        "accessibility_localization", "image_missing_alt", "LOW", f, ln, tag,
                        "Image lacks alt text; screen readers cannot describe it.",
                        "Add meaningful alt text or alt=\"\" for purely decorative images.",
                        "context_dependent_auto_fix", rule="img_missing_alt",
                    ))
            if ext in {".jsx", ".tsx", ".vue", ".svelte"}:
                deps = re.search(r"\.map\s*\(\s*\(?\s*(\w+)[^)]*\)?\s*=>", text)
                if deps:
                    has_empty = bool(re.search(r"(?i)(length\s*===?\s*0|\.length\s*\?|!\w+\.length|No (?:items|results|data|records|messages|orders|notifications)|EmptyState|<Empty|isEmpty|is_empty|empty state)", text))
                    if not has_empty:
                        ln = line_of(text, deps.start())
                        findings.append(_finding(
                            "product_native_behavior", "missing_empty_state", "LOW", f, ln, deps.group(0),
                            "A rendered list (.map) has no visible empty-state handling in this file.",
                            "Show a designed empty state explaining what is happening and the next action (no raw API talk).",
                            "manual_review", rule="missing_empty_state", confidence="medium",
                        ))
                form_wired = r"(?:onSubmit|@submit(?:\.[\w-]+)*|v-on:submit(?:\.[\w-]+)*|on:submit(?:\|[\w-]+)*|action\s*=)"
                if re.search(rf"<form\b(?![^>]*{form_wired})", text, re.I):
                    m = re.search(rf"<form\b(?![^>]*{form_wired})[^>]*>", text, re.I)
                    if m:
                        ln = line_of(text, m.start())
                        findings.append(_finding(
                            "product_native_behavior", "form_not_wired", "MEDIUM", f, ln, m.group(0),
                            "A form element has no onSubmit/action handler; it may look functional but do nothing.",
                            "Wire the form to real submit logic with validation, loading and error/success states.",
                            "manual_review", rule="form_not_wired", confidence="medium",
                        ))
        if text.count("{") + 5 < text.count("("):
            pass
    return findings


def _scan_backend_quality(project: Path, files: list[str]) -> list[dict[str, Any]]:
    extra_rules = [
        {"key": "debug_flag_enabled", "dim": "error_handling_quality", "category": "debug_exposure", "severity": "HIGH", "gate": "fail",
         "pattern": r"(?m)^\s*DEBUG\s*=\s*True\b|^\s*APP_DEBUG\s*=\s*true\b",
         "message": "Debug mode is hard-coded to True/true in backend source.",
         "why": "Debug pages expose stack traces, settings and environment details to anyone who triggers an error.",
         "remediation": "Read DEBUG from the environment and default to False in production.",
         "safety": "owner_approval_for_config_change"},
        {"key": "silent_exception", "dim": "error_handling_quality", "category": "silent_failure", "severity": "LOW", "gate": "warning",
         "pattern": r"except\s+(?:Exception|BaseException)?\s*(?:as\s+\w+)?\s*:\s*(?:\n[ \t]+)?pass\b",
         "message": "Exception is swallowed silently (except ...: pass).",
         "why": "Silent failure hides real errors from users and operators and can fake success.",
         "remediation": "Log the failure with context or return an honest error state.",
         "safety": "manual_review"},
    ]
    findings: list[dict[str, Any]] = []
    for f in _backend_files(files):
        text = read(project / f, 260_000)
        if not text:
            continue
        lines = text.splitlines()
        for rule in extra_rules:
            m = re.search(rule["pattern"], text, re.MULTILINE)
            if m:
                ln = line_of(text, m.start())
                line_text = lines[ln - 1] if 0 < ln <= len(lines) else m.group(0)
                findings.append(_finding(rule["dim"], rule["category"], rule["severity"], f, ln, line_text, rule["why"], rule["remediation"], rule["safety"], gate=rule["gate"], rule=rule["key"], confidence="medium"))
        for m in re.finditer(r"(?i)(return\s+.*\bstr\((?:e|exc|error|err)\)|traceback\.format_exc\(\))", text):
            ln = line_of(text, m.start())
            line_text = lines[ln - 1] if ln <= len(lines) else m.group(0)
            if re.search(r"(?i)(response|json|http|content|message|return)", line_text):
                findings.append(_finding(
                    "error_handling_quality", "internal_error_details", "HIGH", f, ln, line_text.strip(),
                    "Exception text is returned to callers; this can expose SQL, file paths and internals.",
                    "Return a generic product error message and log the exception server-side with a request id.",
                    "manual_review_security", gate="fail", rule="raw_exception_response",
                ))
                break
    return findings


def _html_files(files: list[str]) -> list[str]:
    return [f for f in files if Path(f).suffix.lower() in {".html", ".htm"} and not is_test_file(f) and not f.lower().startswith(("docs/", "doc/", "node_modules/", "vendor/"))]


def _scan_metadata(project: Path, files: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    htmls = _html_files(files)
    info: dict[str, Any] = {"html_files": htmls[:20], "title": "", "has_description": False, "has_lang": False, "has_open_graph": False, "sitemap_xml": (project / "sitemap.xml").is_file() or any(Path(f).name == "sitemap.xml" for f in files), "robots_txt": (project / "robots.txt").is_file() or any(Path(f).name == "robots.txt" for f in files)}
    findings: list[dict[str, Any]] = []
    root_html = [f for f in htmls if len(Path(f).parts) <= 2]
    candidates = root_html or htmls
    if not candidates:
        return findings, info
    primary = next((f for f in candidates if Path(f).name.lower() in {"index.html", "index.htm", "base.html", "layout.html", "main.html"}), candidates[0])
    text = read(project / primary, 250_000)
    title_m = TITLE_RE.search(text)
    title = clip(re.sub(r"\s+", " ", title_m.group(1)) if title_m else "", 120)
    info["primary_html"] = primary
    info["title"] = title
    if not title:
        findings.append(_finding("metadata_quality", "missing_title", "MEDIUM", primary, line_of(text, title_m.start()) if title_m else 1, "<title> is missing or empty", "Search engines and browser tabs cannot identify the product.", "Add a concise product title (<title>Product — value proposition</title>).", "context_dependent_auto_fix", rule="missing_title"))
    elif re.search(r"(?i)^(vite \+ react|react app|document|home|untitled|app|my app|frontend|django|flask|fastapi|webpack app|parcel app|new project)$", title.strip()) or "vite + react" in title.lower():
        findings.append(_finding("metadata_quality", "placeholder_title", "MEDIUM", primary, line_of(text, title_m.start()) if title_m else 1, title, "Placeholder/default title does not represent the product.", "Set a product-specific title and description.", "safe_auto_fix_when_confirmed_public", rule="placeholder_title"))
    has_desc = bool(META_DESC_RE.search(text))
    info["has_description"] = has_desc
    if not has_desc:
        findings.append(_finding("metadata_quality", "missing_meta_description", "LOW", primary, 1, "No <meta name=\"description\">", "Search snippets and link previews fall back to random page text.", "Add a concise product-specific meta description.", "context_dependent_auto_fix", rule="missing_meta_description"))
    lang_m = HTML_LANG_RE.search(text)
    info["has_lang"] = bool(lang_m and lang_m.group(1).strip())
    info["lang"] = lang_m.group(1).strip() if lang_m else ""
    if not info["has_lang"]:
        findings.append(_finding("accessibility_localization", "missing_html_lang", "LOW", primary, 1, "<html> element has no lang attribute", "Screen readers and search engines need the document language.", "Add lang=\"fa\"/\"en\" etc. matching the product language.", "safe_auto_fix_when_confirmed_public", rule="missing_html_lang"))
    info["has_open_graph"] = bool(OG_RE.search(text))
    if not info["has_open_graph"]:
        findings.append(_finding("metadata_quality", "missing_open_graph", "LOW", primary, 1, "No og:title/description/image meta tags", "Social shares show a bare link without a branded preview.", "Add Open Graph tags with a real product image.", "context_dependent_auto_fix", rule="missing_open_graph"))
    if PLACEHOLDER_HOST_RE.search(text):
        m = PLACEHOLDER_HOST_RE.search(text)
        findings.append(_finding("metadata_quality", "placeholder_url", "MEDIUM", primary, line_of(text, m.start()), text[max(0, m.start() - 80): m.end() + 40], "Placeholder host/domain is published in canonical/social metadata.", "Replace example.com/your-domain with the real product URL or remove the tag.", "context_dependent_auto_fix", rule="placeholder_url"))
    return findings, info


def _brand_names(project: Path, files: list[str], meta: dict[str, Any]) -> dict[str, Any]:
    names: dict[str, str] = {}
    pkg = project / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(read(pkg, 80_000))
            if data.get("name"):
                names["package.json name"] = str(data["name"]).split("/")[-1]
            if isinstance(data.get("author"), str) and data["author"]:
                names["package.json author"] = data["author"]
            elif isinstance(data.get("author"), dict) and data["author"].get("name"):
                names["package.json author"] = str(data["author"]["name"])
        except Exception:
            pass
    pyproj = project / "pyproject.toml"
    if pyproj.is_file():
        text = read(pyproj, 80_000)
        m = re.search(r"(?m)^\s*name\s*=\s*['\"]([^'\"]+)['\"]", text)
        if m:
            names["pyproject name"] = m.group(1)
        a = re.search(r"(?m)^\s*authors\s*=\s*\[\s*\{[^}]*name\s*=\s*['\"]([^'\"]+)['\"]", text)
        if a:
            names["pyproject author"] = a.group(1)
    for name in ("pubspec.yaml",):
        path = project / name
        if path.is_file():
            m = re.search(r"(?m)^name:\s*([^\s#]+)", read(path, 40_000))
            if m:
                names["pubspec name"] = m.group(1)
    if meta.get("title"):
        raw = meta["title"]
        head = re.split(r"\s+[|–—\-·:]\s+", raw)[0].strip()
        names["html title"] = head or raw
    for manifest in ("public/manifest.json", "manifest.json", "public/manifest.webmanifest", "manifest.webmanifest"):
        p = project / manifest
        if p.is_file():
            try:
                data = json.loads(read(p, 60_000))
                if data.get("short_name") or data.get("name"):
                    names["web manifest"] = str(data.get("short_name") or data.get("name"))
            except Exception:
                pass
    for readme in ("README.md", "readme.md", "README.rst"):
        p = project / readme
        if p.is_file():
            m = re.search(r"(?m)^#\s+(.+)$", read(p, 20_000))
            if m:
                names["README heading"] = clip(re.sub(r"[*_`]", "", m.group(1)), 80)
            break
    def norm(s: str) -> str:
        return re.sub(r"[^a-z0-9\u0600-\u06FF]+", "", str(s).lower())
    product_keys = ["package.json name", "pyproject name", "pubspec name", "html title", "web manifest"]
    product_names = {k: v for k, v in names.items() if k in product_keys}
    normalized = {k: norm(v) for k, v in product_names.items() if norm(v)}
    # Union names that are prefixes/contained (e.g. package slug "northwind" vs title "Northwind Inventory").
    groups: list[set[str]] = [{k} for k in normalized]
    changed = True
    while changed:
        changed = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if groups[i] and groups[j]:
                    a = normalized[next(iter(groups[i]))]
                    b = normalized[next(iter(groups[j]))]
                    if a.startswith(b) or b.startswith(a):
                        groups[i] |= groups[j]
                        groups[j] = set()
                        changed = True
        groups = [g for g in groups if g]
    clusters: dict[str, list[str]] = {}
    for group in groups:
        sample = normalized[next(iter(group))]
        clusters[sample] = sorted(group)
    return {"names": names, "product_names": product_names, "clusters": clusters, "consistent": len(clusters) <= 1}


def _identity_findings(project: Path, brand: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    ident = gitops.identity(project)
    findings: list[dict[str, Any]] = []
    for key, value in (brand.get("product_names") or {}).items():
        if PLACEHOLDER_HOST_RE.search(str(value)) or re.search(r"(?i)\b(your name|your-name|my app|my-app|app-name|project-name|untitled)\b", str(value)):
            findings.append(_finding(
                "identity_attribution_integrity", "placeholder_attribution", "LOW", key, None, f"{key}: {value}",
                "Project metadata still carries placeholder attribution.", "Set the real owner/author metadata confirmed by the project owner.",
                "requires_owner_approval", rule="placeholder_attribution", confidence="medium",
            ))
    authors = {k: v for k, v in (brand.get("names") or {}).items() if "author" in k}
    for k, v in authors.items():
        if re.search(r"(?i)(your name|example\.com|changeme|placeholder)", str(v)):
            findings.append(_finding(
                "identity_attribution_integrity", "placeholder_author", "MEDIUM", k, None, f"{k}: {v}",
                "Package author metadata is a placeholder.", "Replace with the project owner's approved identity; never invent a name.",
                "requires_owner_approval", rule="placeholder_author",
            ))
    if ident.get("is_repo", True) and not ident.get("is_remote"):
        pass
    if ident.get("configured") is False and gitops.is_repo(project):
        findings.append(_finding(
            "identity_attribution_integrity", "git_identity_missing", "HIGH", ".git/config", None, "git user.name / user.email is not configured",
            "Commits would fail or inherit an unrelated identity; NeuroForge never invents one.",
            "Ask the project owner to configure repository-local user.name and user.email (Author). Committer may differ intentionally.",
            "requires_owner_approval", gate="block_action", rule="git_identity_missing", extra={"blocks_git_commit": True, "identity": ident},
        ))
    if ident.get("last_commit_agent_like") and (ident.get("agent_like_identity") or not ident.get("consistent")):
        findings.append(_finding(
            "identity_attribution_integrity", "git_identity_mismatch", "HIGH", ".git/config", None, f"Effective identity: {ident.get('effective')} · last commit: {ident.get('last_commit')}",
            "Recent commits use an AI/agent identity or the configured identity differs from the last commit; owner attribution may be wrong.",
            "Report to the owner before the next commit; use the verified repository identity. Never rewrite historical commits without explicit approval.",
            "requires_owner_approval", gate="block_action", rule="git_identity_mismatch", extra={"blocks_git_commit": True, "identity": ident},
        ))
    elif ident.get("agent_like_identity") and ident.get("is_repo"):
        m = re.search(r"(?i)(neuroforge|opencode|claude|anthropic|copilot|openai|chatgpt)", f"{ident.get('effective', {}).get('name', '')} {ident.get('effective', {}).get('email', '')}")
        findings.append(_finding(
            "identity_attribution_integrity", "agent_git_identity", "HIGH", ".git/config", None, f"Configured git identity looks agent-owned: {ident.get('effective')}",
            "Committing as the tool's account instead of the project owner misattributes ownership.",
            "Confirm the intended repository identity with the owner before committing; set repository-local user.name/email to the approved owner identity (never NeuroForge's own).",
            "requires_owner_approval", gate="block_action", rule="agent_git_identity", extra={"blocks_git_commit": True, "identity": ident, "matched": m.group(1) if m else ""},
        ))
    for note in ident.get("findings") or []:
        if "differ" in note.lower() and "author" in note.lower():
            findings.append(_finding(
                "identity_attribution_integrity", "git_identity_inconsistent", "MEDIUM", ".git/config", None, note,
                "Configured identity does not match repository history; attribution could change silently.",
                "Review Author vs Committer intentionally; do not alter history without owner approval.",
                "requires_owner_approval", gate="block_action", rule="git_identity_inconsistent", extra={"blocks_git_commit": True, "identity": ident},
            ))
            break
    return findings, ident


def _scan_secrets(project: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    try:
        sec = security.security_scan(project)
    except Exception:
        return findings
    for item in sec.get("findings") or []:
        sev = str(item.get("severity") or "medium").upper()
        if sev not in {"CRITICAL", "HIGH", "MEDIUM"}:
            continue
        internal = item.get("title") in {"Dynamic code execution", "Shell execution with shell=True", "OS command construction", "Unsafe HTML injection sink", "Interpolated SQL string"}
        if internal:
            continue
        findings.append(_finding(
            "information_exposure_control", "secret_exposure", "CRITICAL" if sev in {"CRITICAL", "HIGH"} else "MEDIUM",
            str(item.get("file") or ""), item.get("line"), f"{item.get('title')}: {item.get('excerpt')}",
            "Secrets or credentials in public/source-visible artifacts can be extracted by anyone; frontend bundles are fully public.",
            "Remove from code, rotate the credential, and load it from environment/secret storage at runtime.",
            "manual_review_security", gate="fail" if sev in {"CRITICAL", "HIGH"} else "warning", rule="secret_exposure", extra={"secret_title": item.get("title")},
        ))
    return findings


def _dedupe(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    out: list[dict[str, Any]] = []
    for f in findings:
        key = (f.get("rule"), f.get("file"), f.get("category"), (f.get("evidence") or "")[:60])
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    out.sort(key=lambda x: (sev_rank.get(x.get("severity", ""), 9), x.get("dimension", ""), x.get("file") or "", x.get("line") or 0))
    for index, item in enumerate(out, 1):
        item["id"] = f"PEIG-{index:03d}"
    return out


def audit_product(project_path: str | Path, request: str = "", *, write: bool = True, output_dir: str | Path | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    # include documentation/branding files not in the code scanner
    try:
        for p in walk_files(project, include_tests=False, max_files=6000):
            r = rel(project, p)
            if p.suffix.lower() in {".md", ".txt", ".html", ".htm", ".json"} and r not in files and not r.startswith((".neuroforge/", "node_modules/")):
                if len(Path(r).parts) <= 3 and not r.endswith("package-lock.json"):
                    files.append(r)
    except Exception:
        pass
    findings: list[dict[str, Any]] = []
    findings += _scan_rules(project, files, CONTENT_RULES, public_only=True, skip_legal_lines=True)
    findings += _scan_admin_and_sitemap(project, files)
    findings += _scan_ui_behavior(project, files)
    findings += _scan_backend_quality(project, files)
    meta_findings, meta = _scan_metadata(project, files)
    findings += meta_findings
    brand = _brand_names(project, files, meta)
    id_findings, identity = _identity_findings(project, brand)
    findings += id_findings
    findings += _scan_secrets(project)
    if not brand.get("consistent") and len(brand.get("product_names") or {}) >= 2:
        clusters = [" + ".join(keys) for keys in brand["clusters"].values() if keys]
        if len(clusters) >= 2:
            findings.append(_finding(
                "brand_consistency", "inconsistent_product_names", "LOW", ", ".join(sorted((brand.get("product_names") or {}).keys())), None,
                " · ".join(f"{k}={v}" for k, v in (brand.get("product_names") or {}).items()),
                "Different product names appear across package/manifest/title metadata; users and search engines see an inconsistent brand.",
                "Confirm the canonical owner-approved product name and align metadata.", "requires_owner_approval", rule="inconsistent_product_names", confidence="medium",
            ))
    findings = _dedupe(findings)
    ui_files = _public_ui_files(files)
    has_ui = bool(ui_files or _html_files(files) or any(f.endswith("pubspec.yaml") for f in files) or any("manifest.json" in f for f in files))
    backend = _backend_files(files)
    dims: dict[str, Any] = {}
    for key, label in DIMENSIONS:
        related = [f for f in findings if f["dimension"] == key]
        if key == "identity_attribution_integrity":
            applicable = True
            if related and any(f.get("gate_effect") in {"fail", "block_action"} for f in related):
                status = "FAIL"
            elif related:
                status = "WARNING"
            elif gitops.is_repo(project):
                status = "PASS"
            else:
                status = "UNVERIFIED"
        elif key in {"user_facing_content_quality", "product_native_behavior", "frontend_polish", "metadata_quality", "accessibility_localization", "brand_consistency", "production_readiness"}:
            applicable = has_ui or key == "production_readiness"
            if not applicable:
                status = "NOT_APPLICABLE"
            elif any(f.get("gate_effect") == "fail" for f in related):
                status = "FAIL"
            elif related:
                status = "WARNING"
            else:
                status = "PASS"
        elif key in {"information_exposure_control", "error_handling_quality"}:
            applicable = bool(backend or has_ui)
            if not applicable:
                status = "NOT_APPLICABLE"
            elif any(f.get("gate_effect") == "fail" for f in related):
                status = "FAIL"
            elif related:
                status = "WARNING"
            else:
                status = "PASS"
        else:
            applicable = True
            status = "PASS" if not related else ("WARNING" if all(f.get("gate_effect") != "fail" for f in related) else "FAIL")
        dims[key] = {
            "dimension": key, "label": label, "status": status, "applicable": status != "NOT_APPLICABLE",
            "findings": [f["id"] for f in related], "findings_count": len(related),
            "highest_severity": related[0]["severity"] if related else None,
            "note": "" if status != "UNVERIFIED" else "No Git repository/history to verify attribution; identity remains unverified.",
        }
    hard_fail = any(f.get("gate_effect") == "fail" for f in findings)
    blocking = [f["id"] for f in findings if f.get("blocks_git_commit")]
    warnings = [f for f in findings if f.get("gate_effect") in {"warning"}]
    gate_status = "FAIL" if hard_fail else ("WARNING" if warnings or blocking else "PASS")
    gate_summary = (
        "Critical/high product-readiness findings require fixes before release." if hard_fail
        else ("No release-blocking failure; open warnings and identity checks remain." if gate_status == "WARNING" else "No PEIG findings in the scanned public surfaces.")
    )
    audit = {
        "ok": True,
        "domain": "PEIG",
        "project": str(project),
        "request": request,
        "generated_at": now(),
        "engine": "neuroforge-v2-peig",
        "policy": "Static, context-aware audit of user-facing surfaces. PEIG never auto-modifies identity, legal attribution, Git history or production authorization.",
        "surfaces": {"ui_files": len(ui_files), "html_files": len(meta.get("html_files") or []), "backend_files": len(backend), "has_user_facing_surface": has_ui},
        "dimensions": dims,
        "findings": findings,
        "counts": {"total": len(findings), **{k.lower(): v for k, v in Counter(f["severity"] for f in findings).items()}},
        "gate": {"status": gate_status, "summary": gate_summary, "blocking_findings": blocking, "blocks_git_commit": bool(blocking), "failed_findings": [f["id"] for f in findings if f.get("gate_effect") == "fail"]},
        "metadata": meta,
        "brand": {"names": brand.get("names"), "consistent": brand.get("consistent"), "clusters": brand.get("clusters")},
        "identity": identity,
        "sitemap_infrastructure": {"sitemap_xml": bool(meta.get("sitemap_xml")), "robots_txt": bool(meta.get("robots_txt")), "note": "sitemap.xml and robots.txt are legitimate SEO infrastructure and are not findings by themselves."},
        "source_modified": False,
        "remediation": remediation_plan(findings),
        "limitations": [
            "Static heuristics only: no browser rendering or backend authorization probe was executed; 'hidden admin link' does not prove authorization is enforced.",
            "Public/unauthenticated surfaces are assumed for files outside admin/dashboard/internal folders; verify your routing before acting.",
            "Runtime behavior, visual design quality and localization completeness require real browser/device checks.",
        ],
    }
    audit["readiness"] = product_readiness(audit)
    if write:
        out_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "peig")
        audit["artifacts"] = write_peig_artifacts(out_dir, audit, project, request)
    return audit


def remediation_plan(findings: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, list[str]] = {
        "safe_automatic_fix": [], "context_dependent_automatic_fix": [], "requires_owner_approval": [],
        "requires_additional_evidence": [], "cannot_be_safely_automated": [],
    }
    mapping = {
        "safe_auto_fix_when_confirmed_public": "safe_automatic_fix",
        "context_dependent_auto_fix": "context_dependent_automatic_fix",
        "manual_review": "context_dependent_automatic_fix",
        "owner_approval_for_config_change": "requires_owner_approval",
        "requires_owner_approval": "requires_owner_approval",
        "manual_review_security": "requires_additional_evidence",
    }
    items: list[dict[str, Any]] = []
    for f in findings:
        bucket = mapping.get(str(f.get("remediation_safety")), "context_dependent_automatic_fix")
        if f.get("category") in {"unwanted_ai_signature", "sitemap_in_navigation"} and bucket == "requires_owner_approval":
            bucket = "safe_automatic_fix"
        buckets[bucket].append(f["id"])
        items.append({"finding_id": f["id"], "strategy": bucket, "remediation": f["remediation"], "auto_applied": False, "requires_verification_after_fix": True})
    return {"buckets": buckets, "items": items, "auto_applied": False, "note": "PEIG produces a permission-aware remediation plan only; identity, legal attribution, git history and authorization policy changes always require the owner."}


def product_readiness(audit: dict[str, Any]) -> dict[str, Any]:
    dims = audit.get("dimensions") or {}
    return {
        "overall_status": (audit.get("gate") or {}).get("status", "INCOMPLETE"),
        "summary": (audit.get("gate") or {}).get("summary", ""),
        "dimensions": {k: v.get("status") for k, v in dims.items()},
        "unverified": [k for k, v in dims.items() if v.get("status") == "UNVERIFIED"],
        "not_applicable": [k for k, v in dims.items() if v.get("status") == "NOT_APPLICABLE"],
        "findings": [
            {"id": f["id"], "severity": f["severity"], "category": f["category"], "dimension": f["dimension"], "file": f.get("file"), "line": f.get("line"), "evidence": f.get("evidence"), "remediation": f.get("remediation"), "remediation_safety": f.get("remediation_safety"), "verification": f.get("verification_status")}
            for f in audit.get("findings") or []
        ],
        "blocking_git_commit": bool((audit.get("gate") or {}).get("blocks_git_commit")),
    }


def build_policy(project_path: str | Path, request: str = "") -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    meta_findings, meta = _scan_metadata(project, files)
    brand = _brand_names(project, files, meta)
    readme = ""
    for name in ("README.md", "readme.md", "README.rst"):
        if (project / name).is_file():
            readme = read(project / name, 30_000)
            break
    persian = bool(re.search(r"[\u0600-\u06FF]", request + " " + readme))
    stack = scanned["public"]["architecture"].get("stack") or []
    names = brand.get("product_names") or {}
    inferred_name = next(iter(names.values()), "") if names else (project.name or "the product")
    has_public_web = bool(_html_files(files) or any(f.endswith(("App.tsx", "main.tsx", "main.dart")) for f in files) or any(Path(f).suffix.lower() in {".jsx", ".tsx", ".vue", ".svelte"} for f in files) or bool(meta.get("html_files")))
    policy = {
        "ok": True,
        "domain": "PEIG",
        "project": str(project),
        "request": request,
        "generated_at": now(),
        "product_name": {"value": inferred_name, "source": "inferred_from_project_metadata", "owner_approved": False},
        "primary_language": "fa" if persian else "en",
        "supported_languages": ["fa", "en"] if persian else ["en"],
        "audience": {"public_users": has_public_web, "authenticated_users": True, "operators": True, "note": "Derived from the detected surface; confirm real roles before release."},
        "tone": {"style": "concise, natural, outcome-focused product language", "avoid": ["server/API/status-code wording", "framework boilerplate", "AI/tool signatures", "placeholder and demo content"]},
        "stack_evidence": stack,
        "information_boundaries": {
            "PUBLIC": ["Product features and value proposition", "Public docs, help and contact info", "User-facing status of their own actions"],
            "AUTHENTICATED": ["Personal dashboards and account data", "User-specific history and restricted resources"],
            "OPERATIONAL": ["Admin routes and dashboards", "Deployment/processing internals", "Logs and diagnostics (authorized staff only)"],
            "SENSITIVE": ["API keys, tokens, passwords and private keys", "Unredacted stack traces and database internals", "Private user data"],
        },
        "rules": [
            "Never show admin/operator routes or debug information in public navigation or public page descriptions; enforce authorization on the backend.",
            "Keep sitemap.xml, robots.txt, canonical URLs and API docs when intentional; do not advertise them as user navigation.",
            "Every success/error/empty/loading state must match the real backend state and read like product copy, not a server message.",
            "Never show framework starter text, Lorem ipsum, demo accounts, TODO/FIXME or raw exception details to end users.",
            "Do not add 'Generated by AI' or tool/agent/provider signatures; keep owner-approved attribution and legally required third-party notices.",
            "Use the owner-confirmed Git identity; never commit as an AI agent account, never rewrite history without explicit approval.",
            "Interactive controls must do something real; style empty/error/loading states within the product's design system.",
        ],
        "metadata_policy": {"title_required": True, "meta_description_required": True, "html_lang_required": True, "open_graph_recommended": True, "canonical_when_public": True, "sitemap_xml_allowed": True},
        "attribution_policy": {"git_identity": "repository/owner-approved identity only", "author_vs_committer": "known to differ; preserve intentional distinction", "agent_signatures": "forbidden unless the product itself is explicitly an AI assistant and the owner approved the wording", "legal_notices": "preserve license and third-party attribution"},
        "validation_plan": [
            "Run `neuroforge peig audit --project <path> --json` and resolve FAIL findings.",
            "Render public pages in a real browser and check visible copy, navigation, admin link exposure, empty/loading/error states and mobile layout.",
            "Probe representative API error responses to confirm they never include stack traces, SQL or secrets.",
            "Verify admin routes require authentication and authorization on the backend (not only hidden links).",
            "Re-run `neuroforge git identity` and, before committing, confirm Author/Committer match the verified owner identity.",
        ],
        "release_gates": ["No exposed secrets", "No exposed stack traces/debug output", "No public admin links unless intentional", "Identity verified before consequential commits", "Warnings reviewed by the owner"],
        "sources": {"code_scan": "fresh analyzer scan", "request": bool(request), "readme": bool(readme)},
        "owner_approval_required_for": ["product name and legal attribution", "git identity changes", "removing third-party credits", "changing production authorization policies", "publishing organization identity or business claims"],
    }
    return policy


def write_peig_artifacts(out_dir: Path, audit: dict[str, Any], project: Path, request: str = "") -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    policy = build_policy(project, request)
    readiness = audit.get("readiness") or product_readiness(audit)
    lines = [
        "# Product Readiness Report (PEIG)", "",
        f"- Project: `{project}`", f"- Generated: {audit['generated_at']}", f"- Overall: **{readiness['overall_status']}** — {readiness['summary']}", "",
        "## Dimensions", "", "| Dimension | Status | Findings |", "|---|---|---|",
    ]
    for _key, item in audit["dimensions"].items():
        lines.append(f"| {item['label']} | {item['status']} | {item['findings_count']} |")
    lines += ["", "## Detected issues", ""]
    if not audit["findings"]:
        lines.append("- No findings in scanned static surfaces.")
    for f in audit["findings"]:
        loc = f"{f.get('file') or 'n/a'}:{f.get('line') or '-'}"
        lines += [
            f"### {f['id']} · [{f['severity']}] {f['category']} — `{loc}`",
            f"- Evidence: `{f.get('evidence')}`",
            f"- Why it matters: {f['why_it_matters']}",
            f"- Remediation ({f['remediation_safety']}): {f['remediation']}",
            f"- Verification: {f['verification_status']}",
            "",
        ]
    lines += ["## Not verified by static analysis", ""] + [f"- {item}" for item in audit.get("limitations") or []]
    lines += ["", "## Identity", "", f"- Configured: {audit.get('identity', {}).get('configured')} · consistent: {audit.get('identity', {}).get('consistent')} · agent-like: {audit.get('identity', {}).get('agent_like_identity')}", "- Git identity is never changed by PEIG.", ""]
    safe_neuroforge_path(out_dir / "PRODUCT_READINESS_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    write_json(out_dir / "PRODUCT_READINESS_REPORT.json", audit)
    write_json(out_dir / "PRODUCT_EXPERIENCE_POLICY.json", policy)
    safe_neuroforge_path(out_dir / "PRODUCT_EXPERIENCE_POLICY.md").write_text(
        "# Product Experience Policy\n\n" + "\n".join(f"- **{k}**: {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}" for k, v in policy.items() if k not in {"ok", "domain", "generated_at", "project"}) + "\n",
        encoding="utf-8",
    )
    write_json(out_dir / "IDENTITY_POLICY.json", {"git_identity": audit.get("identity"), "brand": audit.get("brand"), "policy": policy.get("attribution_policy")})
    safe_neuroforge_path(out_dir / "IDENTITY_POLICY.md").write_text(
        "# Identity & Attribution Policy\n\n- Use only the project owner's approved identity for commits, packages, publishers and credits.\n- Author and Committer are distinct roles; preserve intentional differences.\n- Never commit as an AI agent account, never invent names/emails, never rewrite history without explicit owner approval.\n- Do not add unsolicited 'Generated by AI' signatures; keep legal and third-party notices.\n\n"
        + f"## Current identity evidence\n\n```json\n{json.dumps(audit.get('identity'), ensure_ascii=False, indent=2)}\n```\n",
        encoding="utf-8",
    )
    info = {"classification": policy["information_boundaries"], "note": "Hiding a UI element is not authorization; backend authentication/authorization must enforce access to admin and sensitive resources."}
    write_json(out_dir / "INFORMATION_CLASSIFICATION_POLICY.json", info)
    safe_neuroforge_path(out_dir / "INFORMATION_CLASSIFICATION_POLICY.md").write_text(
        "# Information Classification Policy\n\n" + "\n".join(f"## {k}\n" + "\n".join(f"- {x}" for x in v) for k, v in policy["information_boundaries"].items())
        + "\n\n**Security principle:** hiding a route/link in the frontend is not access control. Verify authentication and authorization on the backend.\n",
        encoding="utf-8",
    )
    write_json(out_dir / "REMEDIATION_PLAN.json", audit.get("remediation"))
    safe_neuroforge_path(out_dir / "REMEDIATION_PLAN.md").write_text(
        "# REmediation Plan\n\n".replace("REmediation", "Remediation")
        + "\n".join(f"- **{bucket}**: {', '.join(ids) if ids else '—'}" for bucket, ids in (audit.get("remediation") or {}).get("buckets", {}).items())
        + "\n\nPEIG never auto-applies identity, legal or authorization changes; safe fixes still require re-running the audit.\n",
        encoding="utf-8",
    )
    return {"directory": str(out_dir), "readiness_report": str(out_dir / "PRODUCT_READINESS_REPORT.md"), "readiness_json": str(out_dir / "PRODUCT_READINESS_REPORT.json"), "policy": str(out_dir / "PRODUCT_EXPERIENCE_POLICY.md"), "identity_policy": str(out_dir / "IDENTITY_POLICY.md"), "information_classification": str(out_dir / "INFORMATION_CLASSIFICATION_POLICY.md"), "remediation_plan": str(out_dir / "REMEDIATION_PLAN.md")}


def run_peig(project_path: str | Path, request: str = "", *, mode: str = "run", output_dir: str | Path | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    mode = mode if mode in PEIG_MODES else "run"
    out_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "peig")
    if mode == "policy":
        policy = build_policy(project, request)
        out_dir.mkdir(parents=True, exist_ok=True)
        write_json(out_dir / "PRODUCT_EXPERIENCE_POLICY.json", policy)
        return {"ok": True, "domain": "PEIG", "mode": mode, "policy": policy, "artifact": str(out_dir / "PRODUCT_EXPERIENCE_POLICY.json")}
    if mode == "identity":
        audit = audit_product(project, request, write=True, output_dir=out_dir)
        ident = audit["identity"]
        ident["mode"] = mode
        ident["findings"] = [f for f in audit["findings"] if f["dimension"] == "identity_attribution_integrity"]
        ident["artifacts"] = {"identity_policy": str(out_dir / "IDENTITY_POLICY.md")}
        return ident
    audit = audit_product(project, request, write=True, output_dir=out_dir)
    if mode == "audit":
        audit["mode"] = mode
    elif mode == "remediate":
        audit["mode"] = mode
        audit["applied"] = False
        audit["remediation"]["applied"] = False
    else:
        audit["mode"] = mode
    return audit


def detect_triggers(project: str | Path | None, request: str) -> dict[str, Any]:
    project_obj = Path(project).expanduser().resolve() if project else None
    req = str(request or "").lower()
    public_keywords = [
        "ui", "frontend", "front-end", "page", "pages", "website", "landing", "react", "next.js", "nextjs", "vue", "svelte", "flutter", "django",
        "template", "copy", "copywriting", "toast", "error message", "success message", "empty state", "loading", "placeholder", "label", "form", "onboarding",
        "admin link", "admin panel", "admin login", "sitemap", "seo", "metadata", "og tags", "open graph", "branding", "brand", "readme", "package metadata",
        "footer", "header", "hero", "signup", "sign in", "login page", "dashboard", "mobile app", "pwa", "manifest", "favicon", "localization", "i18n",
        "صفحه", "رابط کاربری", "فرانت", "سایت", "وب", "متن", "پیام", "برند", "متادیتا", "فوتر", "هدایت",
    ]
    identity_keywords = ["commit", "git ", "git identity", "author", "committer", "attribution", "credit", "publisher", "maintainer", "copyright", "release", "publish", "package author", "کامیت", "نویسنده", "انتشار"]
    release_keywords = ["release", "publish", "before shipping", "ship ", "production", "launch", "handoff", "deliver", "انتشار", "تحویل", "ریلیز"]
    surface_ui = False
    if project_obj and project_obj.is_dir():
        try:
            scanned = scan_project(project_obj)
            files = [str(f) for f in scanned["files"]]
            surface_ui = bool(_html_files(files) or any(Path(f).suffix.lower() in {".tsx", ".jsx", ".vue", ".svelte", ".dart"} for f in files) or any(f.endswith("pubspec.yaml") for f in files))
        except Exception:
            surface_ui = False
    public_hits = [kw for kw in public_keywords if kw in req]
    identity_hits = [kw for kw in identity_keywords if kw in req]
    release_hits = [kw for kw in release_keywords if kw in req]
    internal_only = any(kw in req for kw in ("internal algorithm", "refactor internal", "microservice", "only backend logic", "database index", "query optimization", "unit test only")) and not public_hits
    apply = bool(identity_hits or release_hits or public_hits or (surface_ui and re.search(r"(?i)\b(add|build|create|implement|change|update|fix|redesign|improve|make)\b", req) and any(kw in req for kw in ("app", "site", "page", "screen", "feature", "product", "dashboard", "form", "ui", "کاربری", "صفحه"))))
    triggers = (["user_facing_surface"] if public_hits or (surface_ui and apply) else []) + (["identity_attribution"] if identity_hits else []) + (["release_decision"] if release_hits else [])
    if apply and not triggers:
        triggers = ["user_facing_surface"]
    if internal_only and not identity_hits:
        apply = False
        triggers = []
    depth = "light"
    if release_hits or "admin" in " ".join(h for h in ("admin link", "admin login", "admin panel") if h in req) or "seo" in req or "metadata" in req:
        depth = "standard"
    if surface_ui and re.search(r"(?i)\b(new|build|create|website|landing|redesign|complete|whole|full)\b", req):
        depth = "deep"
    if identity_hits and release_hits:
        depth = "critical"
    return {"apply": apply, "triggers": triggers, "depth": depth, "evidence": {"request_hits": sorted(set(public_hits + identity_hits + release_hits))[:14], "project_has_ui_surface": surface_ui, "internal_only_hint": internal_only}, "identity_keywords": identity_hits}


def planner_advice(project_path: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    trig = detect_triggers(project if project.is_dir() else None, request)
    base = {
        "available": True, "domain": "PEIG", "mode": "Design-Time + Implementation-Time + Release-Time governance",
        "route_card": "18_product_experience_identity_governance/CONTEXT.md",
        "command": "neuroforge peig run --project <path> --request <request> --json",
        "principles": ["Users should see the product, not its development environment.", "Hiding a link is not authorization.", "Never replace the owner's identity with the tool's.", "Match copy to real backend state.", "Preserve legal and third-party attribution."],
    }
    if not trig["apply"]:
        return {**base, "apply": False, "depth": "not_needed", "triggers": [], "why_not": "No user-facing, metadata, identity/attribution or release surface was evidenced; avoid unnecessary product audit overhead for internal-only work.", "trigger_evidence": trig["evidence"]}
    identity_required = bool(trig["identity_keywords"]) or "release_decision" in trig["triggers"]
    return {
        **base,
        "apply": True,
        "depth": trig["depth"],
        "triggers": trig["triggers"],
        "trigger_evidence": trig["evidence"],
        "identity_gate_required": identity_required,
        "design_time": ["Load product policy (name, languages, audience, public/operational/sensitive boundaries, attribution rules) before generating UI/content."],
        "implementation_time": ["Use product-native copy, real loading/empty/error/success states, no framework boilerplate, no admin/debug leaks, no AI signature."],
        "release_time": ["Run `neuroforge peig audit --project <path> --json` (or `neuroforge verify --peig`) and fix FAIL findings; verify admin auth in backend; check git identity before commit."],
        "policy": "Static audit + advisory only; no automatic identity/legal/authorization changes. Admin-link hiding never substitutes for backend access control.",
    }


__all__ = ["DIMENSIONS", "PEIG_MODES", "audit_product", "build_policy", "detect_triggers", "planner_advice", "product_readiness", "remediation_plan", "run_peig", "write_peig_artifacts"]
