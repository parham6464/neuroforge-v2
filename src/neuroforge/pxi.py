from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import IDENTITY, __version__
from .analyzer import CODE_EXTS, iter_project_files, scan_project
from .security import security_scan

PXI_PRINCIPLE = "Requested Features != Complete Product"
PXI_MODES = ("brief", "understand", "discover", "audit", "full")
OPPORTUNITY_STATUSES = (
    "discovered", "under_investigation", "supported_by_evidence", "requires_validation",
    "ready_for_implementation", "in_progress", "implemented", "deferred", "rejected",
)
FINDING_STATUSES = ("verified_defect", "suspected_defect", "unverified_assumption")
CATEGORY_LABELS = {
    "chat_messaging": "Chat / messaging product",
    "file_manager": "File manager / explorer",
    "api_developer_platform": "API / developer platform",
    "game_interactive": "Game / interactive experience",
    "ecommerce_store": "E-commerce product",
    "fintech_trading": "Financial / trading product",
    "saas_dashboard": "SaaS / dashboard product",
    "unfamiliar": "Unfamiliar product category (adaptive framework)",
}
BASE_DIMENSIONS = ["correctness", "product_completeness", "ux_interaction", "reliability_security"]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def _slug(value: str, limit: int = 44) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "_", str(value or "item")).strip("_").lower()
    return (slug[:limit] or "item")


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _project_files(project: Path) -> list[str]:
    return [p.relative_to(project).as_posix() for p in iter_project_files(project)]


def _evidence_line(project: Path, rel: str, pattern: str | None = None, line: int = 1) -> dict[str, Any]:
    path = project / rel
    text = _read(path)
    lines = text.splitlines()
    if pattern:
        match = re.search(pattern, text, re.I)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            excerpt = lines[line - 1].strip()[:180] if 0 < line <= len(lines) else ""
            return {"file": rel, "line": line, "excerpt": excerpt, "kind": "source_match", "matched": True}
    excerpt = lines[line - 1].strip()[:180] if lines and 0 < line <= len(lines) else ""
    return {"file": rel, "line": line, "excerpt": excerpt, "kind": "fallback_context", "matched": False}


def _first_evidence(project: Path, patterns: list[str], fallback_file: str = "") -> list[dict[str, Any]]:
    for pattern in patterns:
        for path in iter_project_files(project):
            text = _read(path)
            match = re.search(pattern, text, re.I)
            if match:
                rel = path.relative_to(project).as_posix()
                line = text.count("\n", 0, match.start()) + 1
                lines = text.splitlines()
                excerpt = lines[line - 1].strip()[:180] if 0 < line <= len(lines) else ""
                return [{"file": rel, "line": line, "excerpt": excerpt, "kind": "source_match", "matched": True}]
    if fallback_file and (project / fallback_file).is_file():
        return [_evidence_line(project, fallback_file)]
    files = _project_files(project)
    return [{
        "kind": "static_scan_absence",
        "scope": "project_source",
        "patterns": patterns[:8],
        "files_scanned": len(files),
        "matched": False,
        "note": "No matching source marker was found; absence alone does not prove runtime behavior.",
    }]


def _detect_category(text: str, rels: list[str], blob: str) -> str:
    low = _norm(text)
    haystack = f"{low} {' '.join(rels).lower()}"
    rules = [
        ("chat_messaging", r"\bchat\b|chat page|chat app|messag(?:e|ing|es)|conversation|agent chat|team chat|چت|پیام|گفتگو|مکالم"),
        ("file_manager", r"file manager|file explorer|file browser|files page|folder tree|مدیریت فایل|فایل منیجر|مرور فایل|پوشه"),
        ("game_interactive", r"\bgame\b|gameplay|platformer|player|level design|unity|godot|بازی"),
        ("api_developer_platform", r"\bapi\b|rest api|endpoint|developer platform|sdk|webhook|openapi|وب سرویس"),
        ("ecommerce_store", r"e-?commerce|online store|shop|cart|checkout|product catalog|فروشگاه|سبد خرید"),
        ("fintech_trading", r"trading|portfolio|fintech|banking|payment platform|ترید|مالی|بانکی"),
        ("saas_dashboard", r"saas|dashboard|analytics panel|admin panel|crm|داشبورد|پنل مدیریت"),
    ]
    for category, pattern in rules:
        if re.search(pattern, haystack):
            return category
    return "unfamiliar"


def _validation_method_catalog(category: str) -> list[str]:
    if category == "chat_messaging":
        return ["unit_tests", "integration_tests", "browser_e2e", "accessibility_audit", "performance_benchmark", "concurrency_testing", "end_to_end_workflow", "exploratory_testing"]
    if category == "api_developer_platform":
        return ["unit_tests", "api_contract", "integration_tests", "load_test", "security_checks", "end_to_end_workflow", "exploratory_testing"]
    if category == "game_interactive":
        return ["gameplay_loop", "performance_benchmark", "browser_e2e", "manual_playtest", "end_to_end_workflow", "exploratory_testing"]
    if category == "file_manager":
        return ["unit_tests", "browser_e2e", "accessibility_audit", "performance_benchmark", "end_to_end_workflow", "exploratory_testing"]
    if category == "unfamiliar":
        return ["exploratory_testing", "domain_specific_validation", "end_to_end_workflow", "performance_benchmark", "research_and_expert_review"]
    return ["unit_tests", "integration_tests", "end_to_end_workflow", "performance_benchmark", "security_checks", "exploratory_testing"]


def reconstruct_product(project_path: str | Path | None, request: str, *, scanned: dict[str, Any] | None = None, research_notes: list[str] | None = None) -> dict[str, Any]:
    text = str(request or "").strip()
    project = Path(project_path).expanduser().resolve() if project_path else None
    scan = scanned or (scan_project(project) if project and project.is_dir() else {"public": {"architecture": {"stack": []}}, "files": [], "symbols": {}, "test_files": []})
    rels = _project_files(project) if project and project.is_dir() else list(scan.get("files") or [])
    read_files = [rel for rel in rels if Path(rel).suffix.lower() in {*CODE_EXTS, ".tsx", ".jsx", ".html", ".css", ".md", ".yml", ".yaml", ".toml", ".json"}][:120]
    blob = "\n".join(_read(project / rel) for rel in read_files) if project and project.is_dir() else ""
    category = _detect_category(text, rels, blob)
    low = _norm(text)
    suffix_set = {Path(rel).suffix.lower() for rel in rels}
    names = {Path(rel).name.lower() for rel in rels}
    has_frontend = bool(suffix_set & {".tsx", ".jsx", ".html", ".vue", ".svelte", ".css"}) or "package.json" in names
    has_python_api = bool(re.search(r"@app\.(?:get|post|put|delete|route)|FastAPI\(|Flask\(", blob))
    if category in {"api_developer_platform"} or (has_python_api and not has_frontend):
        platform = "backend_api"
    elif any(rel.endswith((".dart", ".swift", ".kt")) for rel in rels) or "pubspec.yaml" in names:
        platform = "mobile"
    elif "electron" in blob.lower() or "tauri" in blob.lower():
        platform = "desktop"
    elif has_frontend and any(rel.endswith(".py") for rel in rels):
        platform = "fullstack"
    elif has_frontend:
        platform = "web"
    elif any(rel.endswith(".py") for rel in rels):
        platform = "backend_cli_or_service"
    else:
        platform = "unknown"
    production_signal = bool(
        re.search(r"\b(?:production|existing users|existing customers|live app|live product|current users)\b", low)
        or "کاربران فعلی" in text
        or "تولید" in text
        or bool(names & {"dockerfile", "docker-compose.yml", "docker-compose.yaml"})
        or any(rel.startswith("migrations/") for rel in rels)
        or any(rel.endswith(".db") for rel in rels)
    )
    existing_users = bool(production_signal or re.search(r"\busers?\b|مشتری|کاربر", low) and re.search(r"\bexisting\b|فعلی|production|live", low))
    lifecycle = "production" if production_signal else ("development" if rels else "concept")
    multi_actor = bool(
        re.search(r"\btwo\s+(?:team\s+)?members?\b|\bmultiple\s+(?:users|actors|members|people)\b|\bconcurrent\b|\bsame time\b|\bmulti[- ]?user\b|\bteam members?\b|دو نفر|چند نفر|همزمان|چند کاربر|تیم", low)
    )
    concurrency_sensitive = bool(multi_actor or re.search(r"\b(?:queue|ordering|race condition|parallel|idempoten\w*|concurrent)\b|صف|ترتیب|همزمان", low))
    if category == "unfamiliar":
        dimensions = [
            "purpose_and_domain_value", "product_completeness", "user_experience", "reliability_and_safety",
            "performance", "workflow_integrity", "domain_specific_constraints",
        ]
        adaptive = True
    else:
        extras = {
            "chat_messaging": ["conversation_history", "multi_message_concurrency", "workflow_task_linkage", "accessibility", "startup_render_performance"],
            "file_manager": ["hierarchical_tree_ux", "large_directory_performance", "sort_search_findability", "accessibility"],
            "api_developer_platform": ["api_contract_compatibility", "developer_experience", "documentation", "rate_limiting", "observability"],
            "game_interactive": ["gameplay_loop", "player_experience", "frame_time_performance", "input_responsiveness", "accessibility"],
            "ecommerce_store": ["checkout_workflow", "payment_idempotency", "inventory_concurrency", "trust_signals", "accessibility"],
            "fintech_trading": ["financial_correctness", "risk_and_audit", "data_integrity", "latency", "security"],
            "saas_dashboard": ["onboarding", "navigation_information_architecture", "data_visualization", "multi_tenant_safety", "performance"],
        }.get(category, ["ux_interaction", "performance", "workflow_integrity", "accessibility"])
        dimensions = list(dict.fromkeys([*BASE_DIMENSIONS, *extras]))
        adaptive = False
    research_plan = {
        "chat_messaging": [
            "Compare modern chat products for cursor history pagination, incremental scroll loading, multi-message ordering, task linkage and accessibility.",
            "Research platform conventions for keyboard navigation, loading/empty/error states and large-conversation rendering.",
        ],
        "file_manager": [
            "Compare IDE/file-manager tree UX for hierarchy, expand/collapse, sorting, search, large folders and breadcrumbs.",
            "Research accessibility and performance conventions for virtualized file trees.",
        ],
        "api_developer_platform": [
            "Review established API platform conventions for contracts, versioning, idempotency, pagination, errors and developer onboarding.",
            "Investigate rate limiting/observability practices appropriate to the product's criticality.",
        ],
        "game_interactive": [
            "Research comparable games for gameplay loop clarity, onboarding, input responsiveness, performance and accessibility.",
        ],
        "ecommerce_store": [
            "Compare e-commerce conventions for search, cart, checkout recovery, payment idempotency, order tracking and accessibility.",
        ],
        "unfamiliar": [
            "No established category pack matched; reconstruct the product's purpose, audience and environment from first principles.",
            "Research analogous domains and official platform/domain guidelines before fixing evaluation criteria.",
            "Build a product-specific evaluation framework instead of forcing another category's conventions onto this product.",
        ],
    }.get(category, [
        f"Research established {category.replace('_', ' ')} conventions and official platform guidance; distinguish verified standards from recommendations.",
        "Inspect comparable products for interaction, completeness, reliability and performance patterns without blindly copying them.",
    ])
    if research_notes:
        research_plan = [*research_plan, *[f"Recorded research note: {note}" for note in research_notes]]
    conventions = {
        "chat_messaging": [
            "Conversation history should load in bounded pages and older messages incrementally on scroll.",
            "Every incoming message keeps sender/order identity; concurrent messages queue or serialize per conversation.",
            "Conversation messages link to agent runs and created tasks with visible execution state.",
            "Composer/list provide loading, empty, error, pending/disabled and recovery states with keyboard/ARIA accessibility.",
        ],
        "file_manager": [
            "Folders are a hierarchical tree with expand/collapse and clear current path.",
            "Large directories require sorting, search/filter, lazy/paginated loading and virtualization.",
            "File operations expose loading, empty, error/permission-denied and recovery feedback.",
        ],
        "api_developer_platform": [
            "Contracts are documented and tested; errors are structured and versioning/compatibility are explicit.",
            "Write endpoints are idempotent where retries can occur; pagination/filtering and rate limits are explicit.",
        ],
        "game_interactive": [
            "Core gameplay loop, controls, failure/recovery, save/progress and performance budget are validated from the player's perspective.",
        ],
    }.get(category, [
        "Reconstruct product purpose, audience, environment and lifecycle; do not let the first request wording define the whole product.",
        "Preserve established user workflows and conventions while discovering implicit completeness, UX, performance and reliability opportunities.",
        "Separate broad discovery from authorized, evidence-based execution; preserve deferred opportunities.",
    ])
    technologies = list(((scan.get("public") or {}).get("architecture") or {}).get("stack") or [])
    audience_guess = "developers" if category == "api_developer_platform" else ("players" if category == "game_interactive" else ("operations staff / shoppers" if category in {"ecommerce_store", "file_manager"} else "end users / team members"))
    purpose = f"Deliver a complete {CATEGORY_LABELS.get(category, category)} experience that solves the requested goal reliably."
    if category == "unfamiliar" and text:
        purpose = f"Fulfill the product purpose described by the user: {text[:260]}"
    return {
        "project": str(project) if project else None,
        "request": text,
        "category": category,
        "category_label": CATEGORY_LABELS.get(category, category),
        "platform": platform,
        "lifecycle": lifecycle,
        "existing_users": existing_users,
        "multi_actor": multi_actor,
        "concurrency_sensitive": concurrency_sensitive,
        "purpose": purpose,
        "audience": audience_guess,
        "environment": {"platform": platform, "runtime_evidence": technologies, "production_signals": production_signal},
        "business_context": {"lifecycle": lifecycle, "preserve_existing": bool(production_signal or existing_users), "criticality": "high" if production_signal or category in {"fintech_trading", "ecommerce_store"} else "normal"},
        "technologies": technologies,
        "constraints": [
            "Respect explicit user instructions and authorization boundaries.",
            "Do not change unrelated production behavior or data without approval.",
            "Do not discard opportunities merely because they are not immediately requested.",
        ],
        "expected_behaviors": conventions,
        "conventions": conventions,
        "evaluation_dimensions": dimensions,
        "adaptive_framework": adaptive,
        "research_plan": research_plan,
        "research_performed": bool(research_notes),
        "research_status": "local_notes_recorded" if research_notes else "offline_no_external_research",
        "research_notes": list(research_notes or []),
        "evidence": [{"file": rel, "line": 1} for rel in read_files[:4]],
        "platform_signals": {"frontend": has_frontend, "python_api": has_python_api, "production_signal": production_signal, "file_count": len(rels)},
    }


def _scan_signals(project: Path, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    scan = scanned or scan_project(project)
    rels = _project_files(project)
    texts: dict[str, str] = {}
    for rel in rels:
        path = project / rel
        if path.suffix.lower() not in {*CODE_EXTS, ".tsx", ".jsx", ".html", ".css", ".sql", ".md", ".json", ".yml", ".yaml"}:
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size <= 500_000:
            texts[rel] = _read(path)
    code_blob = "\n".join(text for rel, text in texts.items() if Path(rel).suffix.lower() != ".md")
    ui_blob = "\n".join(text for rel, text in texts.items() if Path(rel).suffix.lower() in {".tsx", ".jsx", ".html", ".vue", ".svelte", ".css"})
    all_blob = f"{code_blob}\n{ui_blob}"
    has_ui = bool(ui_blob.strip()) or any(rel.endswith((".tsx", ".jsx", ".html", ".vue", ".svelte")) for rel in rels)
    ui_low = ui_blob.lower()
    code_low = code_blob.lower()
    has_loading = bool(re.search(r"loading|spinner|skeleton|isloading|بارگذاری|در حال", ui_low))
    has_empty = bool(re.search(r"empty|no messages|no files|هیچ پیام|خالی", ui_low + "\n" + code_low))
    has_error_ui = bool(re.search(r"error|retry|failed|خطا|تلاش مجدد", ui_low))
    has_aria = bool(re.search(r"aria-|role=|tabindex|onkeydown|onkeyup|alt=", ui_low))
    has_pagination = bool(re.search(r"cursor|before=|after=|load_?more|load\s+older|fetch_older|infinite|intersectionobserver|sentinel|page_?token|offset|pagination", code_low + "\n" + ui_low))
    has_history_limit = bool(re.search(r"list_messages\s*\(\s*limit|messages\[-limit:\]|limit\s*=\s*20|slice\(-limit", code_low))
    has_lazy = bool(re.search(r"lazy|import\(|defer|code.?split|dynamic import|async\s+def|background", code_low + "\n" + ui_low))
    has_virtualization = bool(re.search(r"virtual|windowing|react-window|react-virtualized|content-visibility", code_low + "\n" + ui_low))
    has_queue = bool(re.search(r"\bqueue\b|\bdeque\b|\block\b|\basyncio\.lock\b|\bthreading\.lock\b|\bqueue\.queue\b|\bpending\b|\bin_?flight\b|\bserialize\b", code_low))
    has_order = bool(re.search(r"order_by|sort\(.+created_at|sequence|monotonic|message_order|\bseq\b|created_at", code_low))
    has_concurrency_guard = bool(re.search(r"idempoten|dedup|dedupe|unique|etag|if[-_]match|version|optimistic", code_low))
    has_chat = bool(re.search(r"\bmessage\b|messages|chat|conversation", all_blob.lower())) or any(term in " ".join(rels).lower() for term in ("chat", "message"))
    has_tasks = bool(re.search(r"\btask\b|tasks|run_id|job", code_low)) or any("task" in rel.lower() for rel in rels)
    has_task_link = bool(re.search(r"message[^\n]{0,80}(?:task_id|run_id|task_ref)|(?:task_id|run_id|task_ref)[^\n]{0,80}message|conversation_id[^\n]{0,80}task", code_low))
    has_file_tree = bool(re.search(r"\btree\b|children|expand|collapse|parent_?id|directorynode|treenode|breadcrumb", code_low + "\n" + ui_low))
    has_file_sort = bool(re.search(r"sorted\(|\.sort\(|sortby|order_by|alphabetical", code_low + "\n" + ui_low))
    has_file_search = bool(re.search(r"\bsearch\b|\bfilter\b|query", code_low + "\n" + ui_low))
    has_large_list_handling = bool(re.search(r"pagination|virtual|window|limit\s*=|slice\(|page_?size|cursor", code_low + "\n" + ui_low))
    has_model_validation = bool(re.search(r"validate|validator|pydantic|schema|try:|except\b|isinstance\(", code_low))
    has_change_handle = bool(re.search(r"idempoten|dedup|unique|lock|version|transaction|atomic", code_low))
    has_deploy_signal = any(rel.lower().endswith(("dockerfile", "docker-compose.yml", "docker-compose.yaml", ".github/workflows")) or rel.lower().startswith("migrations/") for rel in rels)
    return {
        "files": rels,
        "texts": texts,
        "code_low": code_low,
        "ui_low": ui_low,
        "test_files": sorted(rel for rel in rels if re.search(r"(^|/)test_.*\.py$|_test\.py$|\.(?:test|spec)\.[jt]sx?$", rel)),
        "has_ui": has_ui,
        "has_loading": has_loading,
        "has_empty": has_empty,
        "has_error_ui": has_error_ui,
        "has_aria": has_aria,
        "has_pagination": has_pagination,
        "has_history_limit": has_history_limit,
        "has_lazy": has_lazy,
        "has_virtualization": has_virtualization,
        "has_queue": has_queue,
        "has_order": has_order,
        "has_concurrency_guard": has_concurrency_guard,
        "has_chat": has_chat,
        "has_tasks": has_tasks,
        "has_task_link": has_task_link,
        "has_file_tree": has_file_tree,
        "has_file_sort": has_file_sort,
        "has_file_search": has_file_search,
        "has_large_list_handling": has_large_list_handling,
        "has_model_validation": has_model_validation,
        "has_change_handle": has_change_handle,
        "has_deploy_signal": has_deploy_signal,
        "tests_present": bool(scan.get("public", {}).get("overview", {}).get("test_file_count") or any(re.search(r"(^|/)tests?/", rel) for rel in rels)),
    }


def _make_opportunity(
    title: str,
    description: str,
    *,
    dimension: str,
    category: str,
    essentiality: str,
    source: str,
    evidence: list[dict[str, Any]],
    rationale: str,
    recommended_action: str,
    priority: int | None = None,
    execution: str | None = None,
    requires_authorization: bool = False,
    status: str | None = None,
    future_potential: str = "medium",
    complexity: str = "medium",
    feasibility: str = "high",
    user_value: int = 4,
    product_impact: int = 4,
    risk: str = "low",
    implementation_cost: str = "medium",
    dependencies: list[str] | None = None,
    compatibility: str = "adaptable_to_existing_architecture",
    id_seed: str = "",
) -> dict[str, Any]:
    score = priority if priority is not None else 50
    score += {"essential": 22, "high_value": 12, "useful": 3, "uncertain": 0}.get(essentiality, 0)
    score += (user_value + product_impact) * 2
    if source == "implicit":
        score += 3
    if requires_authorization:
        score -= 8
    score = max(0, min(100, int(score)))
    if requires_authorization:
        execution_norm = "requires_authorization"
        status_norm = status or "requires_validation"
    elif essentiality == "essential":
        execution_norm = execution or "recommended_now"
        status_norm = status or "ready_for_implementation"
    elif essentiality == "uncertain":
        execution_norm = execution or "deferred"
        status_norm = status or "under_investigation"
    else:
        execution_norm = execution or ("recommended_now" if score >= 78 and essentiality == "high_value" else "deferred")
        status_norm = status or ("ready_for_implementation" if execution_norm == "recommended_now" else "deferred")
    if status_norm not in OPPORTUNITY_STATUSES:
        status_norm = "discovered"
    if execution_norm == "deferred" and essentiality == "essential":
        status_norm = status or "deferred"
    base_id = f"opp_{_slug(id_seed or title)}"
    return {
        "id": base_id,
        "title": title,
        "description": description,
        "dimension": dimension,
        "category": category,
        "status": status_norm,
        "essentiality": essentiality,
        "execution": execution_norm,
        "requires_authorization": bool(requires_authorization),
        "preserved": True,
        "source": source,
        "evidence": evidence,
        "user_value": user_value,
        "product_impact": product_impact,
        "feasibility": feasibility,
        "complexity": complexity,
        "dependencies": list(dependencies or []),
        "compatibility": compatibility,
        "risk": risk,
        "implementation_cost": implementation_cost,
        "future_potential": future_potential,
        "priority_score": score,
        "rationale": rationale,
        "recommended_action": recommended_action,
        "evaluated": True,
        "evidence_basis": "implicit_product_intelligence",
    }


def discover_opportunities(project_path: str | Path | None, request: str, *, frame: dict[str, Any] | None = None, scanned: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    text = str(request or "").strip()
    project = Path(project_path).expanduser().resolve() if project_path else None
    product = frame or reconstruct_product(project, text, scanned=scanned)
    category = product["category"]
    opps: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    def add(title: str, description: str, *, dimension: str, essentiality: str, source: str, evidence_patterns: list[str] | None = None, fallback: str = "", rationale: str = "", recommended_action: str = "", **kwargs: Any) -> None:
        key = title.lower()
        if key in seen_titles:
            return
        seen_titles.add(key)
        ev = _first_evidence(project, evidence_patterns or [], fallback or "") if project and project.is_dir() else [{"kind": "request", "excerpt": text[:180]}]
        opps.append(_make_opportunity(title, description, dimension=dimension, category=category, essentiality=essentiality, source=source, evidence=ev, rationale=rationale or description, recommended_action=recommended_action or f"Evaluate and implement if justified: {title}", **kwargs))

    if category == "chat_messaging":
        add(
            "Cursor-paginated conversation history with infinite older-message loading",
            "Show recent messages first, then load older messages incrementally via cursor/offset pagination and infinite scroll; avoid loading the full history or showing only a fixed recent slice.",
            dimension="product_completeness", essentiality="essential", source="implicit",
            evidence_patterns=[r"MESSAGES\[-limit:\]|list_messages|messages\.map"], fallback="messages.py",
            rationale="The product is a chat; history that only shows the latest slice and cannot scroll to older pages is an incomplete conversation experience.",
            recommended_action="Add cursor pagination to the history API, initial recent-page query, incremental older-page loader on scroll with loading/end states, and tests for ordering/dedup across pages.",
            user_value=5, product_impact=5, complexity="medium", implementation_cost="medium",
        )
        add(
            "Concurrent multi-message ordering, queueing, duplicate/idempotency protection and per-sender attribution",
            "When two people or one person send multiple messages while the agent is working, preserve order and sender identity, queue or serialize work correctly, prevent duplicate/idempotent races and avoid losing messages.",
            dimension="concurrency", essentiality="essential" if product.get("multi_actor") else "high_value", source="implicit",
            evidence_patterns=[r"send_message|sender_id"], fallback="messages.py",
            rationale="Chat products are multi-actor and concurrent; naive request handlers lose order, drop simultaneous messages or misattribute senders.",
            recommended_action="Define per-conversation ordering/idempotency, queue concurrent incoming messages, keep sender/message identity, and test interleaved arrivals.",
            user_value=5, product_impact=5, risk="high" if product.get("multi_actor") else "medium",
        )
        add(
            "Conversation-to-task lifecycle linkage",
            "Link each conversation/message to its agent run and any tasks created from it so the user can see which task belongs to which message and whether execution is still active.",
            dimension="workflow", essentiality="essential", source="implicit",
            evidence_patterns=[r"def create_task|def send_message"], fallback="messages.py",
            rationale="Workflow completeness requires connecting conversation, agent execution and task state, not just independent working components.",
            recommended_action="Persist conversation_id/message_id/run_id/task_id relationships and surface task status from the chat flow; validate the end-to-end journey.",
            user_value=5, product_impact=5,
        )
        add(
            "Loading, empty, error, pending and retry states for chat UI",
            "The chat page must show clear initial/loading, empty conversation, sending/pending, disabled, error/retry and interrupted/recovery states rather than only a bare message list.",
            dimension="ux", essentiality="essential", source="implicit",
            evidence_patterns=[r"export function ChatPage|messages\.map"], fallback="ui/chat.tsx",
            rationale="Users need feedback at every interaction state; missing states make the product feel broken under slow or failed responses.",
            recommended_action="Add explicit loading/empty/error/pending/retry states, preserve composer state, and cover them with real-browser tests.",
            user_value=5, product_impact=4,
        )
        add(
            "Keyboard and screen-reader accessibility for messages and composer",
            "Provide semantic roles/ARIA labels, keyboard send/navigation/focus management, live-region announcements for new replies and sufficient contrast.",
            dimension="accessibility", essentiality="essential", source="implicit",
            evidence_patterns=[r"<button>|messages\.map"], fallback="ui/chat.tsx",
            rationale="A chat product used by real people must be operable without a pointer and understandable to assistive technology.",
            recommended_action="Audit with keyboard/screen-reader semantics; add ARIA labels, focus management, keyboard shortcuts and automated accessibility checks.",
            user_value=4, product_impact=4, complexity="low",
        )
        add(
            "Startup and long-conversation rendering performance",
            "Measure startup and initial conversation render; use lazy loading, pagination/virtualization and efficient updates so large histories do not slow the app.",
            dimension="performance", essentiality="high_value", source="implicit",
            evidence_patterns=[r"messages\.map|list_messages"], fallback="ui/chat.tsx",
            rationale="Performance is an architectural requirement: large histories and slow startup make a chat product feel unusable even when a basic send works.",
            recommended_action="Establish startup/render baseline, defer noncritical work, paginate/virtualize history and verify improvements against the baseline.",
            user_value=4, product_impact=4, complexity="medium",
        )
        add(
            "Message metadata: per-sender attribution, timestamps and delivery state",
            "Show who sent each message, when, and whether it is pending/sent/failed so concurrent actors can follow the conversation.",
            dimension="ux", essentiality="high_value", source="implicit",
            evidence_patterns=[r"sender_id|created_at"], fallback="messages.py",
            rationale="Multi-actor conversations need unambiguous attribution and delivery state.",
            recommended_action="Add sender/timestamp/status metadata and consistent visual treatment in the message list.",
            execution="recommended_now" if product.get("multi_actor") else "deferred",
        )
        add(
            "Conversation search and filters",
            "Search messages and filter by sender, date or task linkage to retrieve older conversations.",
            dimension="ux", essentiality="high_value", source="category", evidence_patterns=[r"MESSAGES|messages"], fallback="messages.py",
            rationale="Useful chat products let users find past decisions without scrolling manually.", recommended_action="Add indexed search/filtering with pagination and empty/loading states.",
            execution="deferred", future_potential="high",
        )
        add(
            "Read receipts and typing indicators",
            "Indicate when the agent or another participant is typing and whether messages were read; value depends on the collaboration context.",
            dimension="ux", essentiality="uncertain", source="implicit", evidence_patterns=[r"messages|send_message"], fallback="messages.py",
            rationale="Uncertain essentiality: valuable for real-time team chat, unnecessary for single-user assistant chat; preserve for evaluation instead of discarding.",
            recommended_action="Investigate collaboration model and user expectations before deciding; keep as an open opportunity.",
            execution="deferred", complexity="low", future_potential="medium",
        )
        add(
            "Message attachments and in-app file preview",
            "Let users attach files/images and preview/download them safely inside the chat experience.",
            dimension="product_completeness", essentiality="high_value", source="category", evidence_patterns=[r"send_message|ChatPage"], fallback="messages.py",
            rationale="Modern chat workflows often include files; evaluate storage, limits, preview and security before implementation.",
            recommended_action="Design attachment storage, validation, preview/download and authorization; implement only within approved scope.",
            execution="deferred", risk="medium",
        )
        add(
            "Session recovery, retry and offline/failed-send queue",
            "Persist drafts/pending messages and recover cleanly after reload, network failure or interrupted agent run.",
            dimension="reliability", essentiality="high_value", source="category", evidence_patterns=[r"MESSAGES|send_message"], fallback="messages.py",
            rationale="Reliable chat products do not lose a user's message because a request failed or the page reloaded.",
            recommended_action="Persist pending/draft state, add retry/idempotency and recovery tests.",
            execution="deferred", future_potential="high",
        )
        add(
            "Responsive mobile chat layout",
            "Keep message list, composer and navigation usable at narrow/mobile viewport sizes with safe-area and touch ergonomics.",
            dimension="ux", essentiality="high_value", source="category", evidence_patterns=[r"ChatPage|messages"], fallback="ui/chat.tsx",
            rationale="Real users access chat from multiple devices; desktop-only layout is an incomplete experience.",
            recommended_action="Verify at mobile viewports in a real browser and preserve design conventions.",
            execution="deferred",
        )
        add(
            "Localization, RTL and Persian typography readiness",
            "Ensure date/message formatting, RTL layout and readable Persian/English typography work consistently.",
            dimension="accessibility", essentiality="uncertain", source="category", evidence_patterns=[r"ChatPage"], fallback="ui/chat.tsx",
            rationale="Uncertain priority without locale requirements, but relevant to product completeness; preserve for evaluation.",
            recommended_action="Clarify target locales and test RTL/LTR rendering; keep opportunity in registry.",
            execution="deferred", complexity="low",
        )
        add(
            "Export/archive conversation",
            "Allow exporting or archiving a conversation for audit or handover.",
            dimension="product_completeness", essentiality="useful", source="category", evidence_patterns=[r"messages"], fallback="messages.py",
            rationale="Helpful for teams and compliance but not essential to first usable chat release.",
            recommended_action="Keep deferred until retention/compliance needs are known.", execution="deferred",
        )
        add(
            "Error/latency observability for chat requests",
            "Track failures, retry rates and response latency so reliability problems are visible before users report them.",
            dimension="reliability", essentiality="high_value", source="category", evidence_patterns=[r"send_message"], fallback="messages.py",
            rationale="Observability turns production incidents into diagnosable signals.", recommended_action="Add structured logs/metrics without secrets; define alerts for failed/lost messages.",
            execution="deferred", future_potential="high",
        )
    elif category == "file_manager":
        add("Hierarchical folder tree with expand/collapse", "Render nested folders as a navigable tree with expand/collapse state and current path/breadcrumb rather than a flat unsorted list.", dimension="product_completeness", essentiality="essential", source="implicit", evidence_patterns=[r"os\.listdir|FileList"], fallback="files.py", rationale="A file manager without hierarchy or tree navigation is functionally incomplete.", recommended_action="Model directory nodes, render an accessible expandable tree, show current path and test nested folders.", user_value=5, product_impact=5)
        add("Deterministic sorting by name/date/size/type", "Let users sort directory entries consistently with folders/files grouped and stable order.", dimension="ux", essentiality="essential", source="implicit", evidence_patterns=[r"os\.listdir"], fallback="files.py", rationale="Unsorted file lists make finding items slow and unpredictable.", recommended_action="Sort with explicit folders-first policy and test ordering.", complexity="low")
        add("Search/filter within current folder and tree", "Filter files/folders by name/path and highlight matches.", dimension="ux", essentiality="high_value", source="implicit", evidence_patterns=[r"FileList|list_files"], fallback="files.py", rationale="Large trees need discoverability.", recommended_action="Add search/filter with empty states and keyboard support.", execution="deferred")
        add("Lazy/paginated loading for large directories", "Load directory entries incrementally or paginate/virtualize large folders instead of rendering everything at once.", dimension="performance", essentiality="high_value", source="implicit", evidence_patterns=[r"os\.listdir|files\.map"], fallback="files.py", rationale="Large directories become slow and cluttered without lazy handling.", recommended_action="Add cursor/page loading or virtualization and measure render time.", execution="deferred")
        add("Loading, empty, error and permission-denied states", "Show feedback for slow folders, empty folders, unreadable paths and action failures.", dimension="ux", essentiality="essential", source="implicit", evidence_patterns=[r"FileList|list_files"], fallback="ui/FileList.tsx", rationale="Filesystem errors are common and need recoverable UI states.", recommended_action="Add explicit states with retry and accessible messaging.")
        add("Keyboard navigation and ARIA tree semantics", "Support arrow keys, focus management, ARIA tree roles and screen-reader labels.", dimension="accessibility", essentiality="essential", source="implicit", evidence_patterns=[r"FileList"], fallback="ui/FileList.tsx", rationale="Tree UX must be accessible without a mouse.", recommended_action="Use roving tabindex/tree semantics and run accessibility checks.")
        add("Breadcrumb and safe path navigation", "Show current location, allow back/up navigation and prevent path traversal errors.", dimension="ux", essentiality="high_value", source="implicit", evidence_patterns=[r"list_files"], fallback="files.py", rationale="Users need orientation and safe navigation.", recommended_action="Add breadcrumb/up navigation with safe path validation.")
        add("Multi-select and bulk file actions", "Select multiple entries for move/copy/delete with confirmation and reversible feedback.", dimension="ux", essentiality="useful", source="category", evidence_patterns=[r"FileList"], fallback="ui/FileList.tsx", rationale="Useful for power users but requires careful destructive-action authorization.", recommended_action="Keep deferred; design authorization/undo before enabling destructive bulk actions.", execution="deferred", requires_authorization=False)
        add("File preview and details panel", "Preview metadata/content safely and show file details.", dimension="product_completeness", essentiality="useful", source="category", evidence_patterns=[r"FileList"], fallback="ui/FileList.tsx", rationale="Helpful but not essential for basic navigation.", recommended_action="Keep deferred until core tree UX is complete.", execution="deferred")
        add("Responsive file-manager layout", "Keep tree and file list usable on mobile/narrow viewports.", dimension="ux", essentiality="high_value", source="category", evidence_patterns=[r"FileList"], fallback="ui/FileList.tsx", rationale="Real users may access from smaller screens.", recommended_action="Verify responsive layout in a browser.", execution="deferred")
    elif category == "api_developer_platform":
        add("OpenAPI contract and automated contract tests", "Document request/response schemas and verify them with contract tests.", dimension="integration", essentiality="essential", source="category", evidence_patterns=[r"FastAPI|@app\.(?:post|get)"], fallback="api.py", rationale="API consumers depend on explicit, tested contracts.", recommended_action="Add schema documentation and contract tests covering success/error cases.")
        add("Idempotent write endpoints and retry safety", "Ensure create/update operations accept idempotency keys or equivalent duplicate protection.", dimension="reliability", essentiality="essential", source="implicit", evidence_patterns=[r"def create_invoice|@app\.post"], fallback="api.py", rationale="Network retries can duplicate invoices/payments.", recommended_action="Add idempotency keys, unique constraints and retry tests.")
        add("Structured error model and input validation", "Return consistent error shapes with actionable messages and validate untrusted inputs.", dimension="ux", essentiality="essential", source="category", evidence_patterns=[r"def create_invoice|payload"], fallback="api.py", rationale="Developer experience and reliability depend on clear validation/errors.", recommended_action="Use typed schemas, consistent error codes and tests for invalid inputs.", complexity="low")
        add("Pagination/filtering for collections", "Provide cursor/page pagination and filters for list endpoints.", dimension="performance", essentiality="high_value", source="category", evidence_patterns=[r"api\.py"], fallback="api.py", rationale="Unbounded lists degrade performance and consumer experience.", recommended_action="Add documented cursor/page token contract and tests.", execution="deferred")
        add("Developer quickstart, examples and versioning policy", "Document authentication, examples, versioning and deprecation/compatibility guarantees.", dimension="developer_experience", essentiality="high_value", source="category", evidence_patterns=[r"README|api\.py"], fallback="README.md", rationale="Developer platforms succeed on clear onboarding and compatibility.", recommended_action="Add docs and examples; test the documented flow.", execution="deferred")
        add("Rate limiting and abuse protection", "Protect endpoints with sensible limits and clear 429 behavior.", dimension="reliability", essentiality="high_value", source="category", evidence_patterns=[r"api\.py"], fallback="api.py", rationale="Public APIs need resource protection.", recommended_action="Define quotas and test limit responses.", execution="deferred", risk="medium")
        add("Observability and request tracing", "Correlate requests with logs/metrics/traces without leaking secrets.", dimension="reliability", essentiality="high_value", source="category", evidence_patterns=[r"api\.py"], fallback="api.py", rationale="Operators need to diagnose failures.", recommended_action="Add correlation IDs and metrics; keep secrets out of logs.", execution="deferred")
        add("Load/performance test baseline", "Measure latency/throughput and check bottlenecks before scaling.", dimension="performance", essentiality="high_value", source="category", evidence_patterns=[r"api\.py"], fallback="api.py", rationale="API performance needs measurement, not guesses.", recommended_action="Create a repeatable load test baseline and thresholds.", execution="deferred")
        add("Authentication/authorization contract", "Make auth boundaries explicit and test denied access.", dimension="security", essentiality="essential", source="category", evidence_patterns=[r"api\.py"], fallback="api.py", rationale="Sensitive operations need enforced access control.", recommended_action="Define auth scheme, test unauthorized/forbidden cases and document scopes.")
        add("Webhook retry/idempotency strategy", "If webhooks exist, define signatures, retries and duplicate handling.", dimension="integration", essentiality="useful", source="category", evidence_patterns=[r"webhook|api\.py"], fallback="api.py", rationale="Depends on whether webhooks are part of the product.", recommended_action="Investigate webhook need; preserve as an opportunity.", execution="deferred")
    elif category == "game_interactive":
        add("Clear core gameplay loop and onboarding", "Guide the player through objective, controls, feedback and win/fail states.", dimension="ux", essentiality="essential", source="implicit", evidence_patterns=[r"game_loop|player"], fallback="main.py", rationale="A game without a clear loop/tutorial feels broken even if code runs.", recommended_action="Define and test the core loop, tutorial cues and restart flow.")
        add("Input responsiveness and frame-time budget", "Measure input latency and frame time; keep animation/gameplay responsive.", dimension="performance", essentiality="essential", source="category", evidence_patterns=[r"game_loop|fps"], fallback="main.py", rationale="Player experience depends on responsive controls.", recommended_action="Establish frame-time baseline and profile rendering/update loops.")
        add("Save/pause/recovery states", "Allow pausing and safely saving progress; handle interruptions.", dimension="reliability", essentiality="high_value", source="category", evidence_patterns=[r"main\.py"], fallback="main.py", rationale="Players expect progress not to vanish.", recommended_action="Design save state and test interruption/reload.", execution="deferred")
        add("Difficulty, accessibility and remapping options", "Support accessible controls, readable UI and configurable difficulty.", dimension="accessibility", essentiality="high_value", source="category", evidence_patterns=[r"main\.py"], fallback="main.py", rationale="Broader audiences need configurable interaction.", recommended_action="Add options and verify with real playtests.", execution="deferred")
        add("Failure/retry and score feedback", "Give obvious feedback on failure and quick retry without reload penalties.", dimension="ux", essentiality="high_value", source="category", evidence_patterns=[r"main\.py"], fallback="main.py", rationale="Frustration rises when failure recovery is slow.", recommended_action="Add clear fail/retry flow and test.", execution="deferred")
        add("Audio/settings and persistence polish", "Persist volume/settings and handle missing audio devices.", dimension="ux", essentiality="useful", source="category", evidence_patterns=[r"main\.py"], fallback="main.py", rationale="Improves complete experience; evaluate platform constraints.", recommended_action="Keep deferred until core loop is validated.", execution="deferred")
    elif category == "ecommerce_store":
        add("Reliable checkout with idempotent payment/order creation", "Prevent duplicate orders/payments under retries and show clear confirmation.", dimension="workflow", essentiality="essential", source="implicit", evidence_patterns=[r"cart|checkout|payment"], fallback="", rationale="Money integrity and trust require idempotency and clear states.", recommended_action="Design idempotency, error recovery and order confirmation tests.")
        add("Inventory concurrency and stock consistency", "Handle concurrent purchases/stock updates without overselling.", dimension="concurrency", essentiality="essential", source="implicit", evidence_patterns=[r"stock|inventory|checkout"], fallback="", rationale="Concurrent shoppers race for limited stock.", recommended_action="Define transaction/atomic stock updates and test concurrent checkout.")
        add("Search, filters, sorting and categories", "Help shoppers find products efficiently.", dimension="ux", essentiality="high_value", source="category", evidence_patterns=[r"product|catalog"], fallback="", rationale="Findability drives store usability.", recommended_action="Add search/filter UX with empty states.", execution="deferred")
        add("Cart recovery, error and empty states", "Preserve cart across navigation/reload and handle failures clearly.", dimension="ux", essentiality="essential", source="implicit", evidence_patterns=[r"cart"], fallback="", rationale="Lost carts directly lose revenue.", recommended_action="Persist cart and test empty/error/recovery states.")
        add("Order history, tracking and notifications", "Let customers review orders and receive status updates.", dimension="product_completeness", essentiality="high_value", source="category", evidence_patterns=[r"order"], fallback="", rationale="Post-purchase trust needs visibility.", recommended_action="Add order history/status with clear notifications.", execution="deferred")
        add("Accessibility and mobile checkout", "Make product browsing/checkout usable via keyboard/screen reader/mobile.", dimension="accessibility", essentiality="high_value", source="category", evidence_patterns=[r"checkout|cart"], fallback="", rationale="Accessible checkout broadens reach and reduces abandonment.", recommended_action="Audit and test real browser flows.", execution="deferred")
    else:
        add("Core workflow end-to-end completeness", "Define and verify the complete primary user journey from input through result, persistence and recovery, not only isolated functions.", dimension="product_completeness", essentiality="essential", source="implicit", evidence_patterns=[r"def |class "], fallback="", rationale="A working component is not a complete product if users cannot finish their goal reliably.", recommended_action="Map the user journey, implement missing links, and test end-to-end.")
        add("Loading, empty, error and recovery states", "Provide clear feedback and recovery for every user-facing interaction state.", dimension="ux", essentiality="essential", source="implicit", evidence_patterns=[r"def |class "], fallback="", rationale="Products feel broken without explicit states and recovery.", recommended_action="Add and verify loading/empty/error/retry states where relevant.")
        add("Reliability, validation and safe failure modes", "Validate inputs, handle errors safely and preserve data integrity under failure.", dimension="reliability", essentiality="essential", source="implicit", evidence_patterns=[r"def |class "], fallback="", rationale="Trustworthy products fail safely and recover.", recommended_action="Add validation, error handling and failure-mode tests.")
        add("Performance baseline and lazy resource use", "Measure startup/interaction latency and defer noncritical work; avoid loading everything eagerly.", dimension="performance", essentiality="high_value", source="implicit", evidence_patterns=[r"def |class "], fallback="", rationale="Performance is an architectural requirement for a usable product.", recommended_action="Measure baseline, identify bottleneck and verify optimization.", execution="deferred")
        add("Accessibility and keyboard support", "Make the interaction operable via keyboard/screen reader and consistent at multiple viewport sizes.", dimension="accessibility", essentiality="high_value", source="implicit", evidence_patterns=[r"def |class "], fallback="", rationale="Usable products include people using assistive technology and different devices.", recommended_action="Audit semantics/keyboard/viewport and fix verified gaps.", execution="deferred")
        add("Product-specific onboarding/help", "Explain the product's purpose, first action and failure recovery in plain language.", dimension="ux", essentiality="useful", source="category", evidence_patterns=[r"def |class "], fallback="", rationale="Good onboarding improves adoption; needs product context.", recommended_action="Design help/empty-state guidance aligned with product tone.", execution="deferred")
        add("Privacy, authorization and data lifecycle", "Define who can access/change data and how retention/deletion works safely.", dimension="reliability", essentiality="high_value", source="implicit", evidence_patterns=[r"def |class "], fallback="", rationale="Data protection must be designed rather than bolted on.", recommended_action="Threat-model the product and verify authorization boundaries.", execution="deferred")
        add("Observability and feedback loop", "Capture errors/latency and a privacy-respecting path for user feedback.", dimension="reliability", essentiality="useful", source="category", evidence_patterns=[r"def |class "], fallback="", rationale="Products improve faster when failures and user friction are visible.", recommended_action="Add observability plan and feedback capture with privacy review.", execution="deferred")
        if category == "unfamiliar":
            add(
                "Domain-specific safety and failure-mode safeguards",
                f"Investigate domain constraints, safety risks and failure containment for: {text[:220]}",
                dimension="reliability", essentiality="high_value", source="implicit",
                evidence_patterns=[r"def |class "], fallback="", rationale="Unfamiliar domains require a reconstructed safety/domain evaluation framework before implementation.",
                recommended_action="Research the domain, define validation criteria with domain owners, and test failure containment in an isolated environment.",
                execution="deferred", future_potential="high",
            )
    # Cross-cutting opportunities preserved for every product.
    add("Responsive and accessible interface states", "Ensure interface states, responsive layout and accessibility conventions are verified where a UI exists.", dimension="accessibility", essentiality="high_value", source="generic", evidence_patterns=[r"\.tsx|\.jsx|\.html|<button|<ul"], fallback="", rationale="Product completeness includes real users on varied devices and abilities.", recommended_action="Use a real browser for keyboard/viewport/state checks.", execution="deferred")
    add("Localization/internationalization readiness", "Prepare text, dates, direction (RTL/LTR) and formatting for target locales.", dimension="ux", essentiality="useful", source="generic", evidence_patterns=[r"def |class |<div"], fallback="", rationale="A broader audience may need locale support; evaluate before global release.", recommended_action="Clarify target locales, then add formatting and RTL/LTR tests.", execution="deferred")
    add("Documentation, onboarding and product feedback", "Document the product workflow, decisions and ways to report problems.", dimension="developer_experience", essentiality="useful", source="generic", evidence_patterns=[r"def |class "], fallback="", rationale="Clear documentation and feedback loops help users and maintainers.", recommended_action="Keep as a deferred opportunity until core workflow is validated.", execution="deferred")

    if product.get("lifecycle") in {"production", "maintenance"} or product.get("existing_users") or product.get("business_context", {}).get("production_signals"):
        add(
            "Production database migration and legacy data cleanup",
            "Changing schemas or cleaning existing production records requires explicit authorization, backup, backward-compatible or staged migration, validation and a rollback plan.",
            dimension="data_integrity", essentiality="useful", source="governance",
            evidence_patterns=[r"migration|\.sql|\.db|data/"], fallback="",
            rationale="Production data and existing users make destructive or schema changes high-risk; discovery must preserve this opportunity without executing it.",
            recommended_action="Prepare migration/rollback plan and request explicit approval; do not modify production data during discovery.",
            requires_authorization=True, execution="requires_authorization", risk="high", complexity="high", implementation_cost="high", future_potential="high",
        )
        add(
            "External provider/payment/credential changes",
            "Changing payments, credentials, third-party integrations or external side effects requires explicit user authorization and secret-safe execution.",
            dimension="reliability", essentiality="useful", source="governance",
            evidence_patterns=[r"payment|credential|api[_-]?key|provider|webhook"], fallback="",
            rationale="External side effects and secrets are protected actions; preserve the opportunity but do not execute silently.",
            recommended_action="Document required external change and ask for authorization; never print or commit secrets.",
            requires_authorization=True, execution="requires_authorization", risk="high", future_potential="medium",
        )
    # Deduplicate ids deterministically if two titles collide after slugging.
    used: Counter[str] = Counter()
    for item in opps:
        used[item["id"]] += 1
        if used[item["id"]] > 1:
            item["id"] = f"{item['id']}_{used[item['id']]}"
    return opps


def evaluate_opportunities(opportunities: list[dict[str, Any]], frame: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    ordered = sorted(opportunities, key=lambda item: (-int(item.get("priority_score") or 0), item.get("id") or ""))
    for index, item in enumerate(ordered, start=1):
        item["rank"] = index
        item["evaluated"] = True
        item["preserved"] = True
        if item.get("status") not in OPPORTUNITY_STATUSES:
            item["status"] = "discovered"
    return ordered


def _finding(
    findings: list[dict[str, Any]],
    *,
    dimension: str,
    severity: str,
    title: str,
    observation: str,
    expected: str,
    actual: str,
    user_impact: str,
    root_cause: str,
    recommended_action: str,
    evidence: list[dict[str, Any]],
    status: str,
    verification_status: str,
    category: str = "",
) -> dict[str, Any]:
    evidence_items = evidence or []
    has_concrete_evidence = any(
        item.get("matched") is True
        or item.get("kind") in {"source_match", "security_rule_match", "measurement", "static_baseline"}
        for item in evidence_items
    )
    effective_status = status if status in FINDING_STATUSES else "suspected_defect"
    effective_verification = verification_status
    if effective_status == "verified_defect" and not has_concrete_evidence:
        effective_status = "suspected_defect"
        effective_verification = "needs_runtime_validation"
    confidence = "high" if effective_status == "verified_defect" else ("medium" if effective_status == "suspected_defect" and has_concrete_evidence else "low")
    item = {
        "id": f"pxi-fnd-{len(findings) + 1:03d}",
        "dimension": dimension,
        "category": category or dimension,
        "severity": severity,
        "status": effective_status,
        "title": title,
        "observation": observation,
        "expected": expected,
        "actual": actual,
        "user_impact": user_impact,
        "root_cause": root_cause,
        "recommended_action": recommended_action,
        "evidence": evidence_items,
        "evidence_available": bool(evidence_items),
        "evidence_quality": "direct" if has_concrete_evidence else ("context_only" if evidence_items else "none"),
        "verification_status": effective_verification,
        "confidence": confidence,
    }
    findings.append(item)
    return item


def quality_audit(
    project_path: str | Path,
    request: str = "",
    *,
    frame: dict[str, Any] | None = None,
    opportunities: list[dict[str, Any]] | None = None,
    measurements: dict[str, Any] | None = None,
    scanned: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    product = frame or reconstruct_product(project, request, scanned=scanned)
    scan = scanned or scan_project(project)
    signals = _scan_signals(project, scan)
    opps = opportunities if opportunities is not None else discover_opportunities(project, request, frame=product, scanned=scan)
    findings: list[dict[str, Any]] = []
    category = product["category"]
    request_low = _norm(request)

    # Product completeness / history / navigation gaps.
    if category == "chat_messaging" or signals["has_chat"]:
        if signals["has_history_limit"] and not signals["has_pagination"]:
            _finding(
                findings, dimension="functionality", severity="high",
                title="Conversation history only loads a fixed recent slice",
                observation="The message list function returns only MESSAGES[-limit:] and no cursor/older-page path was detected.",
                expected="Recent messages load first, then older pages load incrementally on scroll without duplicates or gaps.",
                actual="list_messages(limit=20) slices the latest messages; no cursor/offset/before or infinite-scroll loader found.",
                user_impact="Users cannot reach older conversations and must lose context once history grows.",
                root_cause="History API/UI was implemented as a fixed recent slice without pagination state.",
                recommended_action="Add cursor pagination to the history endpoint and incremental older-message loading on scroll, with dedupe/ordering tests.",
                evidence=_first_evidence(project, [r"MESSAGES\[-limit:\]|def list_messages"], "messages.py"),
                status="verified_defect", verification_status="verified_static", category="conversation_history",
            )
        if not (signals["has_loading"] and signals["has_empty"] and signals["has_error_ui"]):
            missing = [name for name, ok in (("loading", signals["has_loading"]), ("empty", signals["has_empty"]), ("error/retry", signals["has_error_ui"])) if not ok]
            _finding(
                findings, dimension="experience", severity="high",
                title="Chat UI lacks complete loading, empty and error interaction states",
                observation="The chat UI renders a bare message list; missing state markers: " + ", ".join(missing) + ".",
                expected="Initial/loading, empty conversation, sending/pending/disabled, error/retry and recovery states are visible and tested.",
                actual="No loading/empty/error state handling was found in the chat component.",
                user_impact="Users see a blank or frozen UI during loading/empty/error conditions and cannot recover confidently.",
                root_cause="UI implemented only the happy-path list rendering.",
                recommended_action="Design and implement explicit loading, empty, pending, error/retry and interrupted states with real-browser checks.",
                evidence=_first_evidence(project, [r"export function ChatPage|messages\.map|<ul"], "ui/chat.tsx"),
                status="verified_defect", verification_status="verified_static", category="ux_states",
            )
        if not signals["has_aria"]:
            _finding(
                findings, dimension="experience", severity="high",
                title="Chat interface lacks keyboard and screen-reader accessibility",
                observation="No ARIA roles/labels, keyboard handlers or live-region/focus management signals were found in the UI.",
                expected="Semantic labels/roles, keyboard send/navigation, visible focus and screen-reader announcements for new replies.",
                actual="Chat component uses plain div/ul/button markup without aria-*, keyboard or focus management.",
                user_impact="Keyboard-only and screen-reader users cannot operate or follow the conversation reliably.",
                root_cause="Accessibility semantics were not part of the component design.",
                recommended_action="Add semantic roles/ARIA labels, keyboard shortcuts/focus handling and run browser accessibility checks.",
                evidence=_first_evidence(project, [r"export function ChatPage|<button|messages\.map"], "ui/chat.tsx"),
                status="verified_defect", verification_status="verified_static", category="accessibility",
            )
        if not signals["has_queue"] or not signals["has_order"] or not signals["has_concurrency_guard"]:
            _finding(
                findings, dimension="concurrency", severity="high" if product.get("multi_actor") else "medium",
                title="Concurrent multi-message ordering, queueing and deduplication are not evident",
                observation="No queue/lock/serialization, ordering sequence or idempotency guard was found around message intake.",
                expected="Interleaved messages from one or multiple actors preserve order/attribution, queue while the agent is busy and avoid duplicates.",
                actual="send_message appends directly to an in-memory list with no queue/order/dedupe discipline.",
                user_impact="Simultaneous messages can be lost, reordered, duplicated or attributed to the wrong sender, and task linkage becomes ambiguous.",
                root_cause="Message intake was implemented as a stateless append without conversation-level orchestration.",
                recommended_action="Add per-conversation ordering/idempotency, queue concurrent messages, keep sender attribution and test interleaved/concurrent delivery.",
                evidence=_first_evidence(project, [r"def send_message|MESSAGES\.append"], "messages.py"),
                status="suspected_defect", verification_status="needs_runtime_validation", category="multi_message_orchestration",
            )
        if signals["has_tasks"] and not signals["has_task_link"]:
            _finding(
                findings, dimension="workflow", severity="high",
                title="Conversation-to-task lifecycle is not linked",
                observation="Message handling and task creation exist as separate modules with no message/conversation -> run/task identifier link.",
                expected="Each message/agent run that creates work persists a task/run reference and exposes task status in the conversation flow.",
                actual="messages.py and tasks.py operate independently; no task_id/run_id/conversation_id link was found.",
                user_impact="Users cannot tell which task belongs to which message or whether the agent is still working, and work can be duplicated or lost.",
                root_cause="Conversation, execution and task state were modeled as independent components rather than one workflow.",
                recommended_action="Persist explicit conversation/message -> run -> task references, surface status in chat and validate the complete workflow end-to-end.",
                evidence=_first_evidence(project, [r"def send_message"], "messages.py") + _first_evidence(project, [r"def create_task"], "tasks.py"),
                status="verified_defect", verification_status="verified_static", category="workflow_linkage",
            )
        if not signals["has_pagination"] and not signals["has_virtualization"]:
            _finding(
                findings, dimension="experience", severity="high",
                title="Long conversation rendering lacks pagination and virtualization",
                observation="The UI maps all provided messages directly; no pagination, lazy older-loading or list virtualization was detected.",
                expected="Long histories render incrementally with cursor pagination and/or virtualization to keep scrolling responsive.",
                actual="messages.map renders the full provided array without windowing or incremental loading.",
                user_impact="Large conversations become slow and cluttered; scrolling to older messages is not possible with a fixed slice.",
                root_cause="Chat list was built for a small demo array rather than real history sizes.",
                recommended_action="Combine cursor pagination with virtualization/windowing and scroll-position preservation; measure render performance before/after.",
                evidence=_first_evidence(project, [r"messages\.map|<ul>"], "ui/chat.tsx"),
                status="verified_defect", verification_status="verified_static", category="conversation_history_ui",
            )
    if category == "file_manager" or "file manager" in request_low or "فایل منیجر" in request_low:
        if not signals["has_file_tree"]:
            _finding(
                findings, dimension="experience", severity="high",
                title="Files are rendered as a flat list instead of a hierarchical tree",
                observation="The file backend returns os.listdir(path) and the UI maps a flat string array.",
                expected="Folders and files form a clear hierarchy with expand/collapse, current-path/breadcrumb and sorted children.",
                actual="No tree node model, expand/collapse state, parent/child rendering or sorting was found.",
                user_impact="Users cannot understand folder structure or navigate large projects; the file area looks messy and incomplete.",
                root_cause="File manager UI/model was implemented as a minimal flat list without hierarchical resource modeling.",
                recommended_action="Introduce a tree model with folders-first deterministic sorting, expand/collapse, breadcrumbs and accessible tree semantics.",
                evidence=_first_evidence(project, [r"os\.listdir|def list_files"], "files.py") + _first_evidence(project, [r"files\.map|FileList"], "ui/FileList.tsx"),
                status="verified_defect", verification_status="verified_static", category="hierarchical_tree",
            )
        if not signals["has_file_sort"]:
            _finding(
                findings, dimension="experience", severity="medium",
                title="File listing has no deterministic sorting",
                observation="Directory entries are returned in raw OS order with no folders-first or name/date/size sorting.",
                expected="Stable, explicit sorting with folders grouped before files and predictable order.",
                actual="list_files returns os.listdir(path) unsorted.",
                user_impact="Items jump around and are hard to scan.",
                root_cause="No ordering policy in backend/UI.",
                recommended_action="Add deterministic sorting and tests for case/locale ordering.", evidence=_first_evidence(project, [r"os\.listdir"], "files.py"),
                status="verified_defect", verification_status="verified_static", category="file_sorting",
            )
        if not signals["has_file_search"]:
            _finding(
                findings, dimension="product_completeness", severity="medium",
                title="No search/filter for large folders",
                observation="No search/filter/query handling was found in the file manager flow.",
                expected="Users can filter/search entries and get clear empty results.",
                actual="Only raw list rendering exists.",
                user_impact="Finding files in larger directories is slow.",
                root_cause="Minimal feature scope omitted discovery/search.",
                recommended_action="Add search/filter with result counts, keyboard support and empty states.",
                evidence=_first_evidence(project, [r"def list_files|FileList"], "files.py"),
                status="verified_defect", verification_status="verified_static", category="file_search",
            )
        if not signals["has_large_list_handling"]:
            _finding(
                findings, dimension="performance", severity="high",
                title="Large directories have no pagination, lazy loading or virtualization",
                observation="The directory listing loads and renders all entries without paging/windowing.",
                expected="Large folders load incrementally or virtualize rows while preserving scroll and selection.",
                actual="No cursor/page/virtualization handling found.",
                user_impact="Large folders block startup and scrolling.",
                root_cause="List UX designed without scale/lazy loading.",
                recommended_action="Add pagination/lazy loading or virtualization, measure directory render time and verify improvement.",
                evidence=_first_evidence(project, [r"os\.listdir|files\.map"], "files.py"),
                status="verified_defect", verification_status="verified_static", category="large_directory_performance",
            )

    if signals["has_ui"]:
        if not signals["has_loading"] or not signals["has_empty"] or not signals["has_error_ui"]:
            if not any(f["dimension"] == "experience" and "loading, empty" in f["title"] for f in findings):
                _finding(
                    findings, dimension="experience", severity="high",
                    title="Interface lacks complete loading, empty and error states",
                    observation="UI source shows no complete loading/empty/error feedback for the main data view.",
                    expected="Every user-facing collection/form shows loading, empty, error/retry and pending states.",
                    actual="Only a basic rendered markup path was detected.",
                    user_impact="Users cannot distinguish slow loading, no data and failure.",
                    root_cause="UI implemented happy path only.",
                    recommended_action="Add explicit states and real-browser validation.",
                    evidence=_first_evidence(project, [r"\.tsx|\.jsx|<div|<ul"], ""),
                    status="suspected_defect", verification_status="needs_runtime_validation", category="ux_states",
                )
        if not signals["has_aria"]:
            if not any(f["dimension"] == "experience" and "accessib" in f["title"].lower() for f in findings):
                _finding(
                    findings, dimension="experience", severity="high",
                    title="Interface lacks detectable accessibility and keyboard support",
                    observation="No ARIA roles/labels, keyboard handlers, focus management or alt attributes were found in UI source.",
                    expected="Semantic roles/labels, keyboard operability, focus visibility and accessible feedback.",
                    actual="Plain markup without accessibility signals.",
                    user_impact="Assistive-technology and keyboard users cannot reliably complete workflows.",
                    root_cause="Accessibility was not part of component conventions.",
                    recommended_action="Add semantics/keyboard/focus behavior and run a real-browser accessibility audit.",
                    evidence=_first_evidence(project, [r"<button|<div|<ul|\.tsx"], ""),
                    status="suspected_defect", verification_status="needs_runtime_validation", category="accessibility",
                )

    # Performance audit.
    baseline: dict[str, Any] = {}
    bottlenecks: list[dict[str, Any]] = []
    measured = bool(measurements)
    if measured:
        baseline = {"status": "measured", **measurements}
        startup = measurements.get("startup_ms")
        target_startup = measurements.get("target_startup_ms")
        if isinstance(startup, (int, float)) and (not isinstance(target_startup, (int, float)) or startup > target_startup):
            bottlenecks.append({"metric": "startup_ms", "value": startup, "target": target_startup})
            _finding(
                findings, dimension="performance", severity="high",
                title="Startup time exceeds the product performance budget",
                observation=f"Measured startup_ms={startup}ms" + (f" exceeds target {target_startup}ms." if isinstance(target_startup, (int, float)) else " was recorded without a target."),
                expected=f"Startup completes within {target_startup}ms (or an agreed budget)." if isinstance(target_startup, (int, float)) else "Startup has a measured, agreed budget.",
                actual=f"startup_ms={startup}ms" + (f" (target {target_startup}ms)" if isinstance(target_startup, (int, float)) else ""),
                user_impact="Slow startup makes the product feel heavy and delays first interaction.",
                root_cause="Likely eager loading/initialization on the critical startup path; profile to confirm.",
                recommended_action="Profile the startup critical path; lazy-load noncritical modules/assets; paginate/virtualize large lists and re-measure against this baseline.",
                evidence=[{"kind": "measurement", "metric": "startup_ms", "value": startup, "target": target_startup}],
                status="verified_defect", verification_status="verified_measurement", category="startup_performance",
            )
        render = measurements.get("render_ms", measurements.get("initial_render_ms"))
        target_render = measurements.get("target_render_ms")
        msg_count = measurements.get("message_count")
        dom_nodes = measurements.get("dom_nodes")
        if (isinstance(render, (int, float)) and (not isinstance(target_render, (int, float)) or render > target_render)) or (isinstance(msg_count, (int, float)) and msg_count >= 1000):
            bottlenecks.append({"metric": "render_ms", "value": render, "target": target_render, "message_count": msg_count, "dom_nodes": dom_nodes})
            actual_parts = []
            if render is not None:
                actual_parts.append(f"render_ms={render}ms" + (f" (target {target_render}ms)" if target_render is not None else ""))
            if msg_count is not None:
                actual_parts.append(f"message_count={msg_count}")
            if dom_nodes is not None:
                actual_parts.append(f"dom_nodes={dom_nodes}")
            _finding(
                findings, dimension="performance", severity="high",
                title="Long-list rendering exceeds the interaction budget",
                observation="Measured rendering/large conversation cost: " + "; ".join(actual_parts) + ".",
                expected=f"Render completes within {target_render}ms with bounded DOM for large histories." if target_render is not None else "Large lists render within a measured budget with bounded DOM.",
                actual="; ".join(actual_parts),
                user_impact="Typing, scrolling and opening conversations lag as history grows.",
                root_cause="Rendering too many messages/nodes eagerly instead of paging or virtualizing.",
                recommended_action="Use cursor pagination, list virtualization and incremental rendering; verify improvement against this baseline.",
                evidence=[{"kind": "measurement", "metric": "render_ms", "value": render, "message_count": msg_count, "dom_nodes": dom_nodes, "target": target_render}],
                status="verified_defect", verification_status="verified_measurement", category="render_performance",
            )
        if not bottlenecks:
            if isinstance(startup, (int, float)) and not isinstance(startup, bool):
                bottlenecks.append({"metric": "startup_ms", "value": startup, "target": target_startup, "note": "measured values within configured targets"})
            elif isinstance(render, (int, float)) and not isinstance(render, bool):
                bottlenecks.append({"metric": "render_ms", "value": render, "target": target_render, "note": "measured values within configured targets"})
            elif isinstance(msg_count, (int, float)) and not isinstance(msg_count, bool):
                bottlenecks.append({"metric": "message_count", "value": msg_count, "note": "measured values within configured targets"})
    else:
        sizes: dict[str, int] = {}
        for rel in signals["files"]:
            path = project / rel
            if not path.is_file():
                continue
            try:
                sizes[rel] = path.stat().st_size
            except OSError:
                continue
        largest = sorted(({"file": rel, "bytes": size} for rel, size in sizes.items()), key=lambda item: (-item["bytes"], item["file"]))[:5]
        baseline = {"status": "static_baseline_only", "file_count": len(signals["files"]), "source_bytes": sum(sizes.values()), "largest_files": largest, "note": "No measured startup/render baseline was supplied; static size only, no runtime numbers invented."}
        _finding(
            findings, dimension="performance", severity="medium",
            title="Performance baseline has not been measured",
            observation="No runtime measurements were provided; only static source size was inspected. Static baseline available: file_count=" + str(len(signals["files"])) + ".",
            expected="Startup, initial render and large-list interaction have measured baselines and budgets.",
            actual="No measured baseline supplied; runtime performance is unverified.",
            user_impact="Potential startup or large-list slowdowns are unproven and may regress unnoticed.",
            root_cause="No performance measurement step was executed during this audit.",
            recommended_action="Measure startup/render in a real browser/runtime; then optimize with lazy loading, pagination/virtualization and compare before/after.",
            evidence=[{"kind": "static_baseline", "file_count": len(signals["files"]), "source_bytes": sum(sizes.values()), "largest_files": largest[:3]}],
            status="unverified_assumption", verification_status="not_verified", category="performance_baseline",
        )
        if not signals["has_lazy"] or not signals["has_pagination"]:
            _finding(
                findings, dimension="performance", severity="medium",
                title="Static scan finds no lazy loading or pagination strategy",
                observation="No lazy/dynamic loading or cursor/pagination markers were found; large lists may load eagerly.",
                expected="Noncritical work is deferred and long lists paginate/virtualize before performance problems appear.",
                actual="No lazy loading or pagination/virtualization pattern detected in code.",
                user_impact="Startup and large-list interactions may degrade as data grows.",
                root_cause="Performance was not designed into data/list architecture.",
                recommended_action="Add lazy loading where safe, cursor pagination and virtualization for long lists; verify with measurements.",
                evidence=_first_evidence(project, [r"def |class |map\("], ""),
                status="unverified_assumption", verification_status="not_verified", category="performance_static",
            )

    # Reliability/security and validation.
    sec = security_scan(project)
    for item in sec.get("findings") or []:
        if item.get("severity") in {"critical", "high"}:
            _finding(
                findings, dimension="reliability_security", severity=str(item.get("severity")),
                title=f"Static security issue: {item.get('title')}",
                observation=f"Security pattern matched at {item.get('file')}:{item.get('line')}.",
                expected="No high/critical risky patterns; untrusted input is validated and secrets stay out of source.",
                actual=str(item.get("excerpt") or "risky pattern detected"),
                user_impact="Potential data exposure or code execution risk.",
                root_cause=str(item.get("rule") or "unsafe pattern"),
                recommended_action=str(item.get("rule") or "Review and fix the pattern; verify with tests/security scan."),
                evidence=[{"kind": "security_rule_match", "matched": True, "file": item.get("file"), "line": item.get("line"), "title": item.get("title")}],
                status="verified_defect", verification_status="verified_static", category="security",
            )
    if not signals["has_model_validation"] and category != "chat_messaging":
        _finding(
            findings, dimension="reliability_security", severity="medium",
            title="Input validation and error-handling paths are not evident",
            observation="No validation/schema/exception handling patterns were detected in source.",
            expected="Untrusted inputs are validated and failures are handled with recoverable errors.",
            actual="No validation/error-handling signals found in static scan.",
            user_impact="Malformed input or dependency failures can crash the workflow or corrupt data.",
            root_cause="Validation/error handling not represented in visible code.",
            recommended_action="Add explicit validation, safe failure states and tests for invalid inputs.",
            evidence=_first_evidence(project, [r"def |class "], ""),
            status="unverified_assumption", verification_status="not_verified", category="validation",
        )

    # Concurrency concerns.
    concerns: list[str] = []
    if product.get("multi_actor") or category == "chat_messaging":
        if not signals["has_queue"]:
            concerns.append("No queue/lock/serialization discipline around concurrent message intake.")
        if not signals["has_order"]:
            concerns.append("No explicit per-conversation ordering/sequence field for interleaved messages.")
        if not signals["has_concurrency_guard"]:
            concerns.append("No idempotency/deduplication/optimistic-version guard for repeated or concurrent operations.")
    concurrency = {"multi_actor": bool(product.get("multi_actor")), "concurrency_sensitive": bool(product.get("concurrency_sensitive")), "concerns": concerns, "runtime_verified": False}

    # Workflow gaps summary.
    workflow_gaps = [f["title"] for f in findings if f["dimension"] == "workflow"]
    if product.get("existing_users") or product.get("lifecycle") in {"production", "maintenance"}:
        workflow_gaps.append("Production changes must preserve existing users/data/workflows and require authorization for destructive or data-changing actions.")

    experience_summary = {
        "has_ui": bool(signals["has_ui"]),
        "has_loading": bool(signals["has_loading"]),
        "has_empty": bool(signals["has_empty"]),
        "has_error_state": bool(signals["has_error_ui"]),
        "has_accessibility_signals": bool(signals["has_aria"]),
    }
    verified_any = any(f["status"] == "verified_defect" for f in findings)
    high_verified = any(f["status"] == "verified_defect" and f["severity"] in {"high", "critical"} for f in findings)
    overall = "not_ready" if high_verified or verified_any else "needs_validation"
    categories = sorted({f["category"] for f in findings})
    return {
        "ok": True,
        "domain": "PXI",
        "principle": PXI_PRINCIPLE,
        "project": str(project),
        "request": request,
        "product_category": category,
        "overall_status": overall,
        "unit_tests_present": bool(signals["tests_present"]),
        "unit_tests_pass_claim": "not_run_by_pxi",
        "verified_runtime": False,
        "distinguishes_verified_vs_suspected": True,
        "engineering": {
            "tests_present": bool(signals["tests_present"]),
            "test_files": signals["test_files"],
            "test_execution": "not_run_by_pxi_audit",
            "static_security_findings": len(sec.get("findings") or []),
            "high_or_critical_security": int(sec.get("high_or_critical") or 0),
            "file_count": len(signals["files"]),
        },
        "dimensions": {
            "engineering": "tests_present" if signals["tests_present"] else "no_tests_detected",
            "functionality": "gaps_detected" if any(f["dimension"] in {"functionality", "product_completeness"} for f in findings) else "no_static_gap_detected",
            "experience": "defects_detected" if any(f["dimension"] == "experience" for f in findings) else "no_static_defect_detected",
            "performance": "measured" if measured else "unmeasured_static_baseline_only",
            "workflow": "gaps_detected" if workflow_gaps else "no_gap_detected",
            "reliability_security": "findings" if any(f["dimension"] == "reliability_security" for f in findings) else "no_high_static_finding",
        },
        "findings": findings,
        "finding_categories": categories,
        "severity_counts": dict(Counter(f["severity"] for f in findings)),
        "status_counts": dict(Counter(f["status"] for f in findings)),
        "performance": {"baseline": baseline, "bottlenecks": bottlenecks, "measured": measured, "verified_runtime": False},
        "concurrency": concurrency,
        "workflow": {"gaps": workflow_gaps, "task_link_present": bool(signals["has_task_link"]), "messages_present": bool(signals["has_chat"]), "tasks_present": bool(signals["has_tasks"])},
        "experience": experience_summary,
        "opportunities_count": len(opps),
        "limits": [
            "Source-code static audit only unless real browser/measurement evidence is supplied; runtime user experience is not claimed verified.",
            "Unit tests existing or even passing do not prove product completeness or UX quality.",
            "Performance findings without measurements are labeled unverified assumptions and contain no invented numbers.",
        ],
        "next": ["Run real-browser workflow/accessibility checks.", "Measure startup/render baselines.", "Implement selected PESM-scoped fixes and re-audit."],
    }


def performance_audit(project_path: str | Path, request: str = "", *, measurements: dict[str, Any] | None = None) -> dict[str, Any]:
    audit = quality_audit(project_path, request, measurements=measurements)
    return {"ok": True, "domain": "PXI", "performance": audit["performance"], "findings": [f for f in audit["findings"] if f["dimension"] == "performance"], "verified_runtime": False}


def compare_measurements(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before = {k: v for k, v in (before or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    after = {k: v for k, v in (after or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    if not before or not after:
        return {"ok": True, "verified_improvement": False, "regression": False, "verification_status": "not_measured", "metrics": {}, "note": "Both before and after measured values are required; no improvement is claimed without measurements."}
    metrics: dict[str, Any] = {}
    regressed = False
    improved_count = 0
    for name, old in before.items():
        if name.startswith("target_"):
            continue
        if name not in after:
            metrics[name] = {"before": old, "after": None, "delta": None, "verification_status": "missing_after"}
            continue
        new = after[name]
        delta = round(new - old, 4)
        target = before.get(f"target_{name}", after.get(f"target_{name}"))
        meets = (new <= target) if isinstance(target, (int, float)) else None
        if delta > 0:
            regressed = True
        elif delta < 0:
            improved_count += 1
        metrics[name] = {"before": old, "after": new, "delta": delta, "target": target, "meets_target": meets}
    complete = bool(metrics) and all(item.get("after") is not None for item in metrics.values())
    all_targets_met = all(item.get("meets_target") is not False for item in metrics.values())
    verified = bool(complete and not regressed and all_targets_met and improved_count > 0)
    return {
        "ok": True,
        "verified_improvement": verified,
        "regression": bool(regressed),
        "verification_status": "verified_measurement" if verified else ("regression_detected" if regressed else "not_improved_or_target_missed"),
        "metrics": metrics,
        "note": "Comparison uses supplied measurements only; runtime does not fabricate numbers.",
    }


def validation_plan(
    project_path: str | Path,
    request: str,
    frame: dict[str, Any] | None = None,
    opportunities: list[dict[str, Any]] | None = None,
    audit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    product = frame or reconstruct_product(project, request)
    signals = _scan_signals(project)
    methods = _validation_method_catalog(product["category"])
    if product.get("multi_actor") and "concurrency_testing" not in methods:
        methods.append("concurrency_testing")
    method_rows: list[dict[str, Any]] = []
    descriptions = {
        "unit_tests": "Verify deterministic business logic/edge cases with fast tests.",
        "integration_tests": "Verify modules/services/database work together.",
        "browser_e2e": "Drive the real UI at desktop/mobile viewports and inspect console/network/visual states.",
        "accessibility_audit": "Check keyboard operation, focus, ARIA roles and screen-reader announcements in a real browser.",
        "performance_benchmark": "Measure startup/render/interaction budgets and compare before/after.",
        "concurrency_testing": "Send interleaved simultaneous messages/actions and assert ordering, queueing, attribution and no duplication.",
        "end_to_end_workflow": "Walk the complete user journey from message/input through agent execution/task state to visible result/recovery.",
        "exploratory_testing": "Explore realistic and edge-case user journeys to uncover unscripted friction/failures.",
        "api_contract": "Validate documented request/response schemas, error shapes, auth and versioning against real calls.",
        "load_test": "Measure throughput/latency under realistic concurrent load and resource limits.",
        "security_checks": "Test authentication/authorization, input validation, secrets handling and abuse boundaries.",
        "gameplay_loop": "Play through objective/controls/feedback/win-fail/retry to validate the actual game loop.",
        "manual_playtest": "Observe real player experience, difficulty, clarity and fun beyond automated checks.",
        "domain_specific_validation": "Build/apply a product-specific validation rubric because no standard category pack applies.",
        "research_and_expert_review": "Validate unfamiliar-domain assumptions with domain owners and researched primary sources.",
    }
    for method in methods:
        available = bool(signals["tests_present"]) if method in {"unit_tests", "integration_tests"} else False
        method_rows.append({
            "method": method,
            "why": descriptions.get(method, f"Selected for {product['category']} validation."),
            "executed": False,
            "status": "not_run",
            "evidence_available": available,
            "acceptance_checks": [
                f"Define expected observable behavior for {method.replace('_', ' ')} before running",
                "Record pass/fail and evidence with environment/viewport/data",
                "Do not claim experience verified from source inspection alone",
            ],
        })
    unverified = [
        "Real browser/UI interaction and visual experience were not executed by the PXI runtime.",
        "Runtime performance measurements are only verified when supplied explicitly.",
        "Domain conventions and research for unfamiliar products were not externally validated in this offline run." if product["category"] == "unfamiliar" else "External competitor research was not performed live; conventions above are internal guidance.",
    ]
    if any((o or {}).get("requires_authorization") for o in opportunities or []):
        unverified.append("Authorization-gated or destructive changes were preserved as findings/opportunities but not executed.")
    return {
        "ok": True,
        "domain": "PXI",
        "project": str(project),
        "product_category": product["category"],
        "methods": method_rows,
        "executed_methods": [],
        "claims_experience_verified": False,
        "claims_performance_verified": False,
        "unverified": unverified,
        "recommended_next": [row["method"] for row in method_rows[:5]],
        "note": "This is a product-appropriate validation plan, not proof that validation was executed.",
    }


def build_execution_plan(project_path: str | Path, request: str, frame: dict[str, Any], opportunities: list[dict[str, Any]], audit: dict[str, Any], validation: dict[str, Any]) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    text = _norm(request)
    limited = bool(re.search(r"\b(?:only|just|one|single|change one|minimal|label)\b|فقط|یه دکمه|یک دکمه", text)) or bool(frame.get("preserve_existing"))
    tokens = {t for t in re.findall(r"[a-z0-9_]{3,}", text) if t not in {"the", "and", "for", "with", "this", "that", "from", "into", "page", "add", "change", "existing", "production", "app"}}
    recommended = [item for item in opportunities if item.get("execution") == "recommended_now" and not item.get("requires_authorization")]
    if limited:
        selected = []
        for item in recommended:
            item_tokens = set(re.findall(r"[a-z0-9_]{3,}", f"{item['title']} {item['description']}".lower()))
            if tokens and len(tokens & item_tokens) >= 2 and item.get("essentiality") == "essential":
                selected.append(item)
        recommended = selected[:3]
    else:
        recommended = sorted(recommended, key=lambda item: -int(item.get("priority_score") or 0))[:12]
    now_ids = [item["id"] for item in recommended]
    auth_items = [item for item in opportunities if item.get("requires_authorization")]
    deferred = [item for item in opportunities if item["id"] not in now_ids and not item.get("requires_authorization")]
    return {
        "ok": True,
        "domain": "PXI",
        "project": str(project),
        "principle": PXI_PRINCIPLE,
        "request": request,
        "limited_change_request": limited,
        "product_category": frame["category"],
        "lifecycle": frame["lifecycle"],
        "preserve_existing": bool(frame.get("existing_users") or frame.get("lifecycle") in {"production", "maintenance"}),
        "preservation_constraints": [
            "Preserve existing users, data, API contracts, UI conventions and workflows; treat production as live with real users.",
            "Discover broadly but implement only authorized, evidence-backed changes under PESM minimal scope.",
            "Do not perform destructive migrations, external side effects or unrelated rewrites without explicit authorization.",
        ],
        "phases": [
            {"phase": "understand", "goal": "Reconstruct product purpose, audience, environment, lifecycle and constraints.", "status": "ready"},
            {"phase": "discover", "goal": "Discover implicit requirements and broad product opportunities without premature filtering.", "status": "ready"},
            {"phase": "evaluate", "goal": "Evaluate each opportunity across user value, impact, feasibility, cost, risk and long-term potential.", "status": "ready"},
            {"phase": "implement_selected", "goal": "Implement the selected scope under PESM with tests and production safety.", "status": "planned"},
            {"phase": "defer_preserved", "goal": "Preserve deferred and authorization-gated opportunities in the registry and final report.", "status": "preserved"},
            {"phase": "validate", "goal": "Run real product validation selected for this category; never claim UX verified from source alone.", "status": "planned"},
            {"phase": "audit", "goal": "Re-run Product Quality Audit and compare evidence after implementation.", "status": "planned"},
        ],
        "implementation_now": now_ids,
        "deferred_opportunities": [item["id"] for item in deferred],
        "deferred_count": len(deferred),
        "requires_authorization": [item["id"] for item in auth_items],
        "authorization_requests": [{"id": item["id"], "title": item["title"], "reason": item["rationale"], "required_action": item["recommended_action"]} for item in auth_items],
        "validation_methods": [row["method"] for row in validation.get("methods") or []],
        "audit_overall_status": audit.get("overall_status"),
        "limits": [
            "Discovery and execution are separate: many opportunities may be deferred while only the justified scope is implemented.",
            "Authorization-gated items are never executed automatically.",
        ],
    }


def write_pxi_artifacts(output_dir: str | Path, bundle: dict[str, Any]) -> dict[str, Any]:
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    md_paths: dict[str, str] = {}
    json_paths: dict[str, str] = {}

    def pair(name: str, payload: dict[str, Any], markdown: str) -> None:
        jp = out / f"{name}.json"
        mp = out / f"{name}.md"
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        mp.write_text(markdown.rstrip() + "\n", encoding="utf-8")
        json_paths[name] = str(jp)
        md_paths[name] = str(mp)

    product = bundle["product"]
    pair(
        "PRODUCT_CONTEXT", product,
        f"# Product Context\n\n- Principle: {PXI_PRINCIPLE}\n- Category: {product['category']} ({product.get('category_label')})\n- Platform: {product['platform']}\n- Lifecycle: {product['lifecycle']}\n- Existing users: {product['existing_users']}\n- Multi-actor: {product['multi_actor']} · concurrency sensitive: {product['concurrency_sensitive']}\n- Purpose: {product['purpose']}\n- Audience: {product['audience']}\n\n## Evaluation dimensions\n" + "\n".join(f"- {d}" for d in product["evaluation_dimensions"]) + "\n\n## Research plan\n" + "\n".join(f"- {r}" for r in product["research_plan"]) + f"\n\nResearch performed: {product['research_performed']} ({product['research_status']})\n",
    )
    opps = bundle["opportunities"]
    pair(
        "OPPORTUNITY_REGISTRY", {"total": len(opps), "principle": PXI_PRINCIPLE, "opportunities": opps},
        "# Opportunity Registry\n\nBroad discovery first; evaluation does not discard uncertain or deferred opportunities.\n\n| ID | Opportunity | Dimension | Essentiality | Status | Execution | Priority |\n|---|---|---|---|---|---|---|\n" + "\n".join(f"| `{o['id']}` | {o['title']} | {o['dimension']} | {o['essentiality']} | {o['status']} | {o['execution']} | {o['priority_score']} |" for o in opps),
    )
    audit = bundle["audit"]
    pair(
        "PRODUCT_AUDIT", audit,
        f"# Product Quality Audit\n\n- Overall: **{audit['overall_status']}**\n- Unit tests present: {audit['unit_tests_present']} (pass claim: {audit['unit_tests_pass_claim']})\n- Runtime experience verified: {audit['verified_runtime']}\n- Distinguishes verified vs suspected: {audit['distinguishes_verified_vs_suspected']}\n\n" + "\n".join(f"- [{f['status']}/{f['severity']}] **{f['title']}** ({f['dimension']}) — {f['observation']} → {f['recommended_action']}" for f in audit["findings"]),
    )
    validation = bundle["validation_plan"]
    pair(
        "VALIDATION_PLAN", validation,
        "# Product Validation Plan\n\n- Experience verified: false (plan only)\n\n| Method | Why | Executed |\n|---|---|---|\n" + "\n".join(f"| {m['method']} | {m['why']} | {m['executed']} |" for m in validation["methods"]) + "\n\n## Unverified\n" + "\n".join(f"- {u}" for u in validation["unverified"]),
    )
    execution = bundle["execution_plan"]
    pair(
        "EXECUTION_PLAN", execution,
        f"# Product Execution Plan\n\n- Principle: {PXI_PRINCIPLE}\n- Preserve existing: {execution['preserve_existing']}\n- Implementation now: {', '.join(execution['implementation_now']) or 'none'}\n- Requires authorization: {', '.join(execution['requires_authorization']) or 'none'}\n- Deferred/preserved: {len(execution['deferred_opportunities'])}\n\n## Preservation constraints\n" + "\n".join(f"- {c}" for c in execution["preservation_constraints"]),
    )
    return {"directory": str(out), "markdown": md_paths, "json": json_paths}


def run_pxi(
    project_path: str | Path,
    request: str = "",
    *,
    mode: str = "full",
    measurements: dict[str, Any] | None = None,
    output_dir: str | Path | None = None,
    research_notes: list[str] | None = None,
    scanned: dict[str, Any] | None = None,
) -> dict[str, Any]:
    mode_norm = str(mode or "full").lower().strip()
    if mode_norm not in PXI_MODES:
        raise ValueError(f"Unsupported PXI mode: {mode}. Expected one of {', '.join(PXI_MODES)}.")
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    scan = scanned or scan_project(project)
    product = reconstruct_product(project, request, scanned=scan, research_notes=research_notes)
    opportunities = evaluate_opportunities(discover_opportunities(project, request, frame=product, scanned=scan), product)
    audit = quality_audit(project, request, frame=product, opportunities=opportunities, measurements=measurements, scanned=scan)
    validation = validation_plan(project, request, product, opportunities, audit)
    execution = build_execution_plan(project, request, product, opportunities, audit, validation)
    bundle: dict[str, Any] = {
        "ok": True,
        "engine": "neuroforge-v2-icm",
        "engine_version": __version__,
        "identity": IDENTITY,
        "domain": "PXI",
        "mode": mode_norm,
        "generated_at": _now(),
        "principle": PXI_PRINCIPLE,
        "project": str(project),
        "request": request,
        "product": product,
        "opportunities": opportunities,
        "total_opportunities": len(opportunities),
        "deferred_count": sum(1 for item in opportunities if item["execution"] == "deferred"),
        "authorization_required_count": sum(1 for item in opportunities if item["requires_authorization"]),
        "audit": audit,
        "validation_plan": validation,
        "execution_plan": execution,
        "source_modified": False,
        "target_modified": False,
        "evidence_policy": "Source-based static findings are labeled verified/suspected/unverified; experience claims require real browser/runtime validation; performance numbers appear only when supplied as measurements.",
        "limitations": [
            "PXI runtime does not execute source code, browsers or external research automatically.",
            "Opportunity discovery is heuristic/static plus request understanding; LLM reasoning should refine and preserve the full registry.",
            "Product Quality Audit findings are evidence-based static/measurement audit items, not a substitute for real user testing.",
            "Discovery does not authorize execution; deferred/authorization-gated opportunities are preserved for explicit decisions.",
        ],
    }
    if output_dir is not None:
        bundle["artifacts"] = write_pxi_artifacts(output_dir, bundle)
    return bundle


def planner_advice(project_path: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    try:
        product = reconstruct_product(project if project.is_dir() else None, request, scanned=scanned if project.is_dir() else None)
    except Exception:
        product = reconstruct_product(None, request)
    try:
        opportunities = discover_opportunities(project if project.is_dir() else None, request, frame=product, scanned=scanned)
    except Exception:
        opportunities = discover_opportunities(None, request, frame=product)
    opportunities = evaluate_opportunities(opportunities, product)
    compact = [
        {
            "id": item["id"], "title": item["title"], "dimension": item["dimension"], "category": item["category"],
            "essentiality": item["essentiality"], "status": item["status"], "execution": item["execution"],
            "requires_authorization": item["requires_authorization"], "preserved": item["preserved"], "priority_score": item["priority_score"],
        }
        for item in opportunities
    ]
    validation_methods = _validation_method_catalog(product["category"])
    if product.get("multi_actor") and "concurrency_testing" not in validation_methods:
        validation_methods.append("concurrency_testing")
    return {
        "available": True,
        "domain": "PXI",
        "principle": PXI_PRINCIPLE,
        "product": {
            "category": product["category"], "category_label": product["category_label"], "platform": product["platform"],
            "lifecycle": product["lifecycle"], "existing_users": product["existing_users"],
            "multi_actor": product["multi_actor"], "concurrency_sensitive": product["concurrency_sensitive"],
            "adaptive_framework": product["adaptive_framework"], "research_performed": product["research_performed"],
        },
        "evaluation_dimensions": product["evaluation_dimensions"],
        "opportunities": compact,
        "total_opportunities": len(compact),
        "deferred_opportunities": [item["id"] for item in opportunities if item["execution"] == "deferred" or item["essentiality"] == "uncertain"],
        "requires_authorization": [item["id"] for item in opportunities if item["requires_authorization"]],
        "validation_methods": validation_methods,
        "validation_plan": {
            "methods": [{"method": name, "executed": False, "status": "planned"} for name in validation_methods],
            "claims_experience_verified": False,
            "note": "Category-appropriate validation plan; real browser/runtime/domain validation must be executed separately.",
        },
        "execution_rule": "Discover broadly and preserve all opportunities; implement only authorized, evidence-backed scope under PESM; defer/preserve the rest.",
        "note": "PXI adds implicit product requirements and experience opportunities to planning; it does not auto-execute deferred or authorization-gated work.",
    }


def validation_summary_for_plan(project_path: str | Path, request: str) -> dict[str, Any]:
    advice = planner_advice(project_path, request)
    validation_methods = advice["validation_methods"]
    return {
        "methods": [{"method": name, "executed": False, "status": "planned"} for name in validation_methods],
        "claims_experience_verified": False,
        "unverified": ["Real browser experience, performance measurements and domain research are not executed by plan."],
    }
