"""QEP · Quality Equivalence Principle — workload-invariant engineering quality.

QEP is a cross-cutting policy and enforcement layer (NOT a new domain): the number
of tasks must never become a reason to lower the quality of any individual task.
Workload may change scheduling, batching, order and completion time — never the
task's required quality contract, acceptance criteria, verification depth or
reporting honesty.

Core pieces (stdlib only, deterministic):
- quality_contract(task): risk/complexity-based contract computed ONLY from the task
  itself (text, type, risk, complexity, acceptance, files) — never from workload size,
  position in a list, remaining context or deadline. Same task => same fingerprint.
- plan_workload(tasks, capacity): per-task contracts, dependency levels, conflict-free
  batching, exclusive batches for high-risk tasks, capacity-aware pausing (never
  quality reduction), no lost tasks, no prematurely completed downstream tasks.
- Execution ledger (.neuroforge/qep/execution.json): completion states with enforced
  rules — IMPLEMENTED != VERIFIED, VERIFIED requires real evidence + passing checks,
  downstream cannot be completed before its dependencies are VERIFIED.
- detect_drift(signals): measurable quality-drift indicators (no invented score).
- handoff / resume: preserve objective, acceptance criteria, decisions, evidence,
  blockers and pending work across context transitions; previous claims are not proof
  and verified tasks whose files changed after handoff need re-verification.
- Multi-agent delegation contract + integration review (claims without evidence,
  conflicting files, duplicated task ids, failed checks are rejected).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from .nfutil import clip, now, read_json, safe_neuroforge_path, safe_project_state_path, write_json

QEP_PRINCIPLE = "هر تسک را طوری انجام بده که انگار تنها تسک موجود در پروژه است. تعداد تسک‌ها، حجم پروژه، فشار برای اتمام یا طولانی شدن فرایند، هرگز بهانه‌ای برای کاهش کیفیت استدلال، پیاده‌سازی یا اعتبارسنجی نیست. اگر نمی‌توانی همه کارها را با استاندارد لازم انجام دهی، دامنه اجرا را مدیریت کن؛ کیفیت را قربانی نکن."
QEP_PRINCIPLE_EN = "Treat every task as if it were the only task in the project. Workload size, project volume, pressure to finish or long-running processes are never an excuse to reduce reasoning, implementation or verification quality. If capacity is insufficient, manage execution scope — never silently sacrifice quality."
QEP_MODES = ["principle", "contract", "delegate", "plan", "start", "update", "status", "drift", "handoff", "resume", "review", "report"]

COMPLETION_STATES = ["NOT_STARTED", "INVESTIGATING", "PLANNED", "IMPLEMENTING", "IMPLEMENTED", "VERIFYING", "VERIFIED", "BLOCKED", "PARTIALLY_COMPLETED", "FAILED"]

# Windows byte-range locks are process-scoped; this guard also serializes threads
# within one interpreter before acquiring the cross-process OS lock.
_EXECUTION_THREAD_LOCK = threading.RLock()
STATE_MEANING = {
    "NOT_STARTED": "No work begun; acceptance criteria and contract remain attached.",
    "INVESTIGATING": "Reading source/tests/patterns before deciding; investigations are recorded.",
    "PLANNED": "Approach + acceptance criteria are explicit; dependencies known.",
    "IMPLEMENTING": "Applying the scoped change; no hidden scope reduction.",
    "IMPLEMENTED": "Behavior/code was implemented — NOT verified yet. Evidence of implementation is recorded.",
    "VERIFYING": "Real checks/tests are running or pending re-verification after a context/ file change.",
    "VERIFIED": "Acceptance criteria met with recorded fresh evidence and passing checks (only state that counts as complete).",
    "BLOCKED": "Cannot proceed; reason + recovery path are recorded.",
    "PARTIALLY_COMPLETED": "Only part of the task is done or verification failed; the remainder stays visible.",
    "FAILED": "Attempt failed; failure evidence and cause stay recorded; not counted as complete.",
}
QUALITY_DIMENSIONS: list[tuple[str, str]] = [
    ("understanding", "Understanding"),
    ("investigation", "Investigation"),
    ("engineering_design", "Engineering design"),
    ("implementation", "Implementation"),
    ("verification", "Verification"),
    ("regression", "Regression protection"),
    ("reporting", "Reporting"),
]
DIM_LABEL = dict(QUALITY_DIMENSIONS)
TASK_TYPES = ["feature", "fix", "test", "docs", "research", "refactor", "config"]
RISK_LEVELS = ["low", "medium", "high"]
TASK_TYPE_ACCEPTANCE: dict[str, list[str]] = {
    "feature": ["Requested behavior works end-to-end against the stated acceptance criteria.", "Automated tests cover the new behavior and important edge cases.", "Relevant existing checks/tests still pass (no regression).", "Final diff stays within the task scope."],
    "fix": ["Root cause was reproduced before the fix and is explained.", "The targeted fix resolves the root cause (not a superficial workaround) and a regression test covers it.", "Relevant existing checks/tests still pass.", "Final diff stays within the task scope."],
    "test": ["Tests assert real behavior (not tautologies/mocks of the unit under test) and fail when the behavior breaks.", "The suite passes deterministically with no skipped relevant checks.", "Final diff stays within the task scope."],
    "docs": ["Every documented statement matches actual code/behavior (verified against source).", "Commands, links and examples are valid.", "Documentation is updated where the change is user/developer facing."],
    "research": ["Findings cite actual files/sources inspected, not assumptions.", "Open questions and unverified assumptions are listed explicitly.", "Recommendation is actionable and scoped."],
    "refactor": ["Behavior is unchanged (characterization/regression tests pass before and after).", "The refactor removes the stated complexity without scope creep.", "Final diff stays within the task scope."],
    "config": ["Configuration change is validated by a real build/run/check.", "Rollback path is known and safe.", "Final diff stays within the task scope."],
}
TYPE_KEYWORDS: list[tuple[str, str]] = [
    ("docs", r"\b(docs?|documentation|readme|changelog|typo|comment)\b|مستند|مستندات|متن|توضیح|راهنما"),
    ("test", r"\b(tests?|pytest|unit test|coverage|spec)\b|تست|آزمون|تست\s*نویس"),
    ("research", r"\b(research|investigate|analy[sz]e|audit|review|explore|spike)\b|بررسی|تحلیل|ارزیابی|مطالعه"),
    ("fix", r"\b(fix|bug|bugfix|hotfix|debug|crash|error|broken)\b|باگ|اصلاح|رفع|درست\s*کن|خطا|کرش"),
    ("refactor", r"\b(refactor|cleanup|clean up|simplify|restructure)\b|بازسازی|ساده\s*سازی|پاکسازی"),
    ("config", r"\b(config|configuration|ci|ci/cd|pipeline|workflow|deploy|docker|env)\b|تنظیمات\s*استقرار|پیکربندی"),
]
HIGH_RISK = r"\b(security|auth|authentication|authorization|password|secret|token|payment|billing|encryption|decrypt|migration|database|drop\s+table|destructive|delete|release|deploy|production|permission|permissions|privacy|pii|oauth|jwt|sanitize|injection|xss|csrf|firewall|credentials)\b|احراز\s*هویت|امنیت|رمز|پرداخت|مالی|مهاجرت|دیتابیس|انتشار|حذف|مجوز|حریم\s*خصوصی|محرمانه"
MEDIUM_RISK = r"\b(api|endpoint|refactor|integration|schema|config|webhook|external|plugin|parser|concurrency|async|cache|frontend|ui|css|state|storage|migrate|workflow|compatibility)\b|یکپارچه|بازطراحی|رابط\s*کاربری|پایگاه|همگام|سازگاری"


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def classify_task(task: str, *, risk: str | None = None, complexity: str | None = None, task_type: str | None = None, files: list[str] | str | Path | None = None) -> dict[str, Any]:
    """Classify from the task itself only — never from workload size/position/deadline."""
    text = str(task or "").strip()
    low = text.lower()
    if files is None:
        files = []
    elif isinstance(files, (str, Path)):
        files = [str(files)]
    elif isinstance(files, (list, tuple, set)):
        files = [str(f) for f in files]
    else:
        raise ValueError("files must be a string or a list of paths")
    reasons: list[str] = []

    if task_type in TASK_TYPES:
        typ, why = task_type, "owner-specified type"
        reasons.append(f"type={typ} ({why})")
    else:
        typ = "feature"
        docs_match = bool(re.search(TYPE_KEYWORDS[0][1], low, re.I)) and not (re.search(r"\b(code|function|class|api|endpoint|bug|fix|implement)\b|کد|تابع|پیاده\s*سازی|باگ", low) and not re.search(r"\b(readme|changelog|docs?/|documentation|docs)\b|مستندات", low))
        add_verb = bool(re.search(r"(?i)^\s*(add|implement|create|build|develop|introduce|support|enable|اضافه|پیاده\s*سازی|ایجاد|بساز)\b", low))
        if docs_match:
            typ = "docs"
            reasons.append("type keyword → docs")
        elif add_verb and re.search(r"(?i)\b(add|implement|create|build|develop|introduce|support|enable|اضافه|پیاده\s*سازی|ایجاد|بساز)\b", low):
            typ = "feature"
            reasons.append("leading add/implement verb → feature (subordinate words like 'with tests' do not change the task type)")
        else:
            for candidate, pat in TYPE_KEYWORDS:
                if candidate == "docs":
                    continue
                if re.search(pat, low, re.I):
                    typ = candidate
                    reasons.append(f"type keyword → {candidate}")
                    break

    if complexity in {"low", "medium", "high"}:
        comp = complexity
    else:
        comp = "low"
        if typ in {"feature", "fix", "test", "refactor"} or len(text) > 60:
            comp = "medium"
        if len(text) > 220 or len(files) > 4 or re.search(r"\b(architecture|multi[- ]module|across the (whole|entire)|rewrite|migrate)\b|کل\s*معماری|چند\s*ماژول", low):
            comp = "high"
    if risk in {"low", "medium", "high"}:
        rk, risk_why = risk, "risk override"
    elif re.search(HIGH_RISK, low, re.I):
        rk, risk_why = "high", "high-impact keywords (security/data money/release/destructive)"
    elif re.search(MEDIUM_RISK, low, re.I):
        rk, risk_why = "medium", "medium-impact keywords (API/integration/UI/config/refactor)"
    else:
        rk, risk_why = "low", "no high/medium-impact signals"
    if rk == "high":
        comp = "high"
    reasons.append(f"risk={rk} ({risk_why})")
    reasons.append(f"complexity={comp}")
    return {"task_type": typ, "risk": rk, "complexity": comp, "reasons": reasons}


def _default_checks(typ: str) -> dict[str, list[str]]:
    return {
        "understanding": ["Restate the actual requirement and acceptance criteria in your own words; list ambiguities/assumptions explicitly (never silently guess).", "Confirm what is explicitly OUT of scope so scope cannot creep or shrink silently."],
        "investigation": ["Inspect the relevant source, existing patterns, callers and tests before editing.", "Search for an existing capability/implementation to reuse instead of duplicating it.", "Check dependencies and integration points touched by this task."],
        "engineering_design": ["Choose the smallest solution consistent with the existing architecture and project conventions.", "Identify failure modes, edge cases, compatibility constraints and a rollback path.", "Avoid unrelated refactors; explain any trade-off."],
        "implementation": ["Implement the complete requested behavior — no placeholders, TODO stubs or mock-only paths.", "Handle error/edge cases appropriate to the task; touch only the task scope.", "Keep changes consistent with the task's risk profile (input validation/security for exposed surfaces)."],
        "verification": ["Run real tests/checks/builds that exercise the new/changed behavior and important edge cases.", "Investigate failures instead of ignoring or weakening checks; record the actual command/output as evidence.", "A passing unrelated test or a build success is not proof of this task's acceptance criteria."],
        "regression": ["Run the relevant existing test suite / type check / build after the change.", "Inspect the final diff for unintended edits, debug leftovers and scope creep.", "Confirm backward compatibility or document the migration."],
        "reporting": ["Report implemented vs tested vs verified vs remaining/incomplete distinctly.", "Never claim PASS/VERIFIED without fresh evidence; state known limitations and untested parts."],
    }


def quality_contract(task: str, *, acceptance: list[str] | None = None, files: list[str] | str | Path | None = None, risk: str | None = None, complexity: str | None = None, task_type: str | None = None) -> dict[str, Any]:
    """Build the workload-invariant quality contract for ONE task."""
    text = str(task or "").strip()
    if files is None:
        raw_files = []
    elif isinstance(files, (str, Path)):
        raw_files = [files]
    elif isinstance(files, (list, tuple, set)):
        raw_files = list(files)
    else:
        raise ValueError("files must be a string or a list of paths")
    normalized_files: list[str] = []
    for raw_file in raw_files:
        normalized_file, file_error = _normalize_relative_file_path(raw_file, allow_directory=True)
        if file_error:
            raise ValueError(f"invalid QEP file scope {raw_file!r}: {file_error}")
        if normalized_file:
            normalized_files.append(normalized_file)
    files = sorted(set(normalized_files))
    cls = classify_task(text, risk=risk, complexity=complexity, task_type=task_type, files=files)
    typ, rk, comp = cls["task_type"], cls["risk"], cls["complexity"]
    acceptance_list = [str(a).strip() for a in (acceptance or []) if str(a).strip()] or list(TASK_TYPE_ACCEPTANCE.get(typ, TASK_TYPE_ACCEPTANCE["feature"]))
    default_checks = _default_checks(typ)
    dims: list[dict[str, Any]] = []
    not_applicable: list[dict[str, str]] = []

    def add(dim: str, depth: str, extra: list[str] | None = None) -> None:
        checks = list(default_checks.get(dim, []))
        if depth == "deep":
            checks = checks + {
                "investigation": ["Map all callers/dependents of the changed symbols and read their tests."],
                "engineering_design": ["Threat-model/consider data integrity, security boundaries, failure recovery and migration safety; document rejected alternatives."],
                "verification": ["Verify with the deepest practical level available: real runtime/browser/engine/integration evidence in addition to unit tests; include negative/security cases and failure recovery."],
                "regression": ["Run the full relevant regression set and check compatibility/rollback implications; verify migrations on a copy."],
                "implementation": ["Double-check security validation, least privilege and safe error handling on every new surface."],
            }.get(dim, [])
        checks = checks + (extra or [])
        dims.append({"id": dim, "label": DIM_LABEL[dim], "depth": depth, "required": True, "checks": checks})

    # --- risk/complexity-based depth (never workload-based) ---
    if typ == "docs" and rk == "low":
        add("understanding", "targeted")
        not_applicable.append({"id": "investigation", "why": "Low-risk documentation edit: only fact-checking against the relevant source is needed, not architectural investigation."})
        not_applicable.append({"id": "regression", "why": "Documentation-only change does not alter runtime behavior; verify links/commands instead."})
        add("implementation", "targeted", ["Change only the documentation files in scope; no unrelated rewrites."])
        add("verification", "targeted", ["Verify each changed statement, link and command against actual sources; run the docs/link check if available."])
        add("reporting", "targeted")
    elif rk == "low" and comp == "low":
        # lightweight contract for simple, low-risk tasks (no unnecessary ceremony)
        add("understanding", "targeted")
        add("investigation", "targeted", ["Read the directly relevant file/function and its tests; deeper architecture review is unnecessary for this low-risk task."])
        not_applicable.append({"id": "engineering_design", "why": "Simple low-risk change with an obvious local fix; no design alternatives are materially relevant."})
        add("implementation", "targeted")
        add("verification", "targeted", ["Run the most direct test/check for the changed behavior (the full deep validation matrix is unnecessary for this low-risk task)."])
        add("regression", "targeted", ["Run the directly affected test file/suite (not the entire regression matrix for a trivial local change)."])
        add("reporting", "targeted")
    else:
        add("understanding", "standard" if rk != "high" else "deep")
        add("investigation", "standard" if comp != "high" and rk != "high" else "deep")
        add("engineering_design", "standard" if rk != "high" and comp != "high" else "deep")
        add("implementation", "standard" if rk != "high" else "deep")
        add("verification", "standard" if rk != "high" and comp != "high" else "deep")
        add("regression", "standard" if rk != "high" and comp != "high" else "deep")
        add("reporting", "standard" if rk != "high" else "deep")
    if rk == "high":
        for d in dims:
            if d["id"] in {"verification", "regression", "engineering_design"}:
                d["depth"] = "deep"

    security = ["Never log or expose secrets/tokens/credentials; validate and escape untrusted input; enforce least privilege."] if rk in {"high", "medium"} else ([] if typ == "docs" else ["Avoid introducing secrets exposure; keep input validation at touched boundaries."])
    if rk == "high":
        security.append("High-impact change: requires explicit approval before any destructive/irreversible step, a rollback/backup plan, and data-integrity checks.")
    verification_evidence = [f"Record the actual command/observation and its result for: {a}" for a in acceptance_list]
    fp_payload = {"task": _norm_text(text), "task_type": typ, "risk": rk, "complexity": comp, "files": sorted(str(f).replace("\\", "/") for f in (files or [])), "acceptance": acceptance_list, "dimensions": [(d["id"], d["depth"]) for d in dims], "not_applicable": [n["id"] for n in not_applicable]}
    fp = hashlib.sha256(json.dumps(fp_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    return {
        "contract_id": f"qc-{fp[:12]}", "contract_fingerprint": fp, "task": text, "task_type": typ, "risk": rk, "complexity": comp, "classification_reasons": cls["reasons"],
        "acceptance_criteria": acceptance_list, "required_dimensions": dims, "not_applicable": not_applicable,
        "security_considerations": security, "high_impact_approval_required": rk == "high",
        "verification": {
            "evidence_required_for_verified": True, "checks_required": True, "acceptance_checks": verification_evidence,
            "cannot_claim_verified_without": ["fresh test/check/build/real-output evidence covering the acceptance criteria", "explicit reporting of anything untested or partial"],
        },
        "completion_rules": {
            "implemented_is_not_verified": True, "partial_work_must_stay_partial": True, "blocked_requires_reason_and_recovery_path": True,
            "evidence_based_only": True, "downstream_requires_dependencies_verified": True,
        },
        "quality_dimensions": [d["id"] for d in dims], "not_applicable_dimensions": [n["id"] for n in not_applicable],
        "workload_invariant": True, "workload_inputs_used": False,
        "decided_by": "task type + risk + complexity + acceptance + files only (never task count, position, batch size, remaining context, deadline or capacity)",
    }


# ---------------------------------------------------------------------------------------------
# Workload planning — batching / dependencies / conflicts / capacity
# ---------------------------------------------------------------------------------------------


def _normalize_relative_file_path(value: Any, *, allow_directory: bool = False) -> tuple[str | None, str | None]:
    if isinstance(value, Path):
        raw = value.as_posix().strip()
    elif isinstance(value, str):
        raw = value.strip()
    else:
        return None, "path_must_be_string"
    raw = raw.replace("\\", "/")
    if not raw:
        return None, "empty_path"
    if raw.startswith("/") or PureWindowsPath(raw).is_absolute() or re.match(r"^[A-Za-z]:", raw):
        return None, "absolute_path_not_allowed"
    parts = PurePosixPath(raw).parts
    if ".." in parts:
        return None, "parent_traversal_not_allowed"
    normalized = PurePosixPath(raw).as_posix()
    if normalized in {"", "."}:
        return (".", None) if allow_directory and normalized == "." else (None, "path_must_name_a_file")
    if raw.endswith("/"):
        if not allow_directory:
            return None, "changed_file_must_be_a_file"
        normalized = normalized.rstrip("/") + "/"
    return normalized, None


def _normalize_scope_text(value: str) -> str:
    text = str(value or "").replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    return text


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    normalized = _normalize_scope_text(pattern).casefold()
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


def _file_matches_scope(path: str, scope: str) -> bool:
    """Case-insensitive POSIX-style scope matching; ``*`` does not cross ``/``."""
    rel = _normalize_scope_text(path).casefold()
    pattern = _normalize_scope_text(scope).casefold()
    if not pattern:
        return False
    if pattern == ".":
        return True
    if any(char in pattern for char in "*?["):
        return bool(_glob_to_regex(pattern).match(rel))
    base = pattern.rstrip("/")
    if pattern.endswith("/"):
        return rel.startswith(base + "/")
    return rel == base


def _glob_literal_prefix(pattern: str) -> str:
    normalized = _normalize_scope_text(pattern).casefold()
    wildcard_positions = [normalized.find(ch) for ch in "*?[" if ch in normalized]
    if not wildcard_positions:
        return normalized if normalized.endswith("/") else normalized.rsplit("/", 1)[0] + "/" if "/" in normalized else ""
    prefix = normalized[: min(wildcard_positions)]
    if prefix.endswith("/"):
        return prefix
    return prefix.rsplit("/", 1)[0] + "/" if "/" in prefix else ""


def _scope_patterns_overlap(first: str, second: str) -> bool:
    a = _normalize_scope_text(first).casefold()
    b = _normalize_scope_text(second).casefold()
    if not a or not b:
        return False
    if a == b:
        return True
    a_glob = any(char in a for char in "*?[")
    b_glob = any(char in b for char in "*?[")
    if not a_glob and not b_glob:
        return _file_matches_scope(a, b) or _file_matches_scope(b, a)
    if a_glob and not b_glob:
        if b.endswith("/"):
            prefix = _glob_literal_prefix(a)
            if not prefix:
                return True
            if "**" in a:
                return prefix.startswith(b) or b.startswith(prefix)
            return prefix.startswith(b)
        return _file_matches_scope(b, a)
    if b_glob and not a_glob:
        return _scope_patterns_overlap(b, a)
    prefix_a, prefix_b = _glob_literal_prefix(a), _glob_literal_prefix(b)
    if not prefix_a or not prefix_b:
        return True
    return prefix_a.startswith(prefix_b) or prefix_b.startswith(prefix_a)


def _scope_patterns_conflict(first: set[str], second: set[str]) -> bool:
    for a in first:
        for b in second:
            if _scope_patterns_overlap(str(a), str(b)):
                return True
    return False


def _normalize_tasks(tasks: list[Any]) -> tuple[list[dict[str, Any]], list[str]]:
    out: list[dict[str, Any]] = []
    errors: list[str] = []
    seen: set[str] = set()
    for idx, raw in enumerate(tasks or []):
        if isinstance(raw, str):
            item: dict[str, Any] = {"title": raw}
        elif isinstance(raw, dict):
            item = dict(raw)
        else:
            errors.append(f"task #{idx + 1}: unsupported task entry (must be a string or object)")
            continue
        tid = str(item.get("id") or f"T-{idx + 1:03d}")
        if tid in seen:
            errors.append(f"duplicate task id: {tid}")
            continue
        seen.add(tid)
        title = str(item.get("title") or item.get("request") or item.get("task") or item.get("text") or "").strip()
        if not title:
            errors.append(f"task {tid}: empty title/text")
            continue
        raw_files = item.get("files")
        if raw_files is not None:
            file_values = [raw_files] if isinstance(raw_files, (str, Path)) else raw_files
            if not isinstance(file_values, (list, tuple, set)):
                errors.append(f"task {tid}: files must be a string or a list of relative paths")
                continue
            normalized_files: list[str] = []
            invalid_file_scope = False
            for file_value in file_values:
                normalized_file, file_error = _normalize_relative_file_path(file_value, allow_directory=True)
                if file_error:
                    errors.append(f"task {tid}: invalid file scope {file_value!r}: {file_error}")
                    invalid_file_scope = True
                elif normalized_file:
                    normalized_files.append(normalized_file)
            if invalid_file_scope:
                continue
            item["files"] = sorted(set(normalized_files))
        item["id"] = tid
        item["title"] = title
        item["_index"] = idx
        out.append(item)
    return out, errors


def plan_workload(tasks: list[Any], *, capacity: int | None = 2) -> dict[str, Any]:
    """Plan any number of tasks without changing per-task quality; workload only affects scheduling."""
    normalized, errors = _normalize_tasks(tasks)
    if errors:
        return {"ok": False, "domain": "QEP", "error": "invalid_tasks", "errors": errors, "quality_unchanged_by_workload": True}
    ids = [t["id"] for t in normalized]
    id_set = set(ids)
    cap = 2 if capacity is None else int(capacity)

    planned: list[dict[str, Any]] = []
    dep_errors: list[str] = []
    invalid_dependency_tasks: set[str] = set()
    for t in normalized:
        raw_deps = t.get("depends_on") or t.get("dependencies") or []
        if isinstance(raw_deps, (str, int)):
            raw_deps = [raw_deps]
        deps: list[str] = []
        for d in raw_deps:
            if isinstance(d, int) and not isinstance(d, bool):
                if 1 <= d <= len(normalized):
                    deps.append(normalized[d - 1]["id"])
                elif 1 <= d <= len(tasks):
                    dep_errors.append(f"{t['id']}: dependency index {d} points to a skipped/invalid task")
                    invalid_dependency_tasks.add(t["id"])
                else:
                    dep_errors.append(f"{t['id']}: dependency index {d} out of range")
                    invalid_dependency_tasks.add(t["id"])
            else:
                ds = str(d)
                if ds in id_set:
                    deps.append(ds)
                else:
                    dep_errors.append(f"{t['id']}: unknown dependency '{ds}'")
                    invalid_dependency_tasks.add(t["id"])
        if t["id"] in deps:
            dep_errors.append(f"{t['id']}: task cannot depend on itself")
            invalid_dependency_tasks.add(t["id"])
        files = sorted({str(f).replace("\\", "/") for f in (t.get("files") or []) if str(f).strip()})
        resources = sorted({str(r) for r in (t.get("resources") or []) if str(r).strip()})
        acceptance = [str(a).strip() for a in (t.get("acceptance") or t.get("acceptance_criteria") or []) if str(a).strip()]
        contract = quality_contract(t["title"], acceptance=acceptance or None, files=files, risk=t.get("risk"), complexity=t.get("complexity"), task_type=t.get("type"))
        planned.append({
            "id": t["id"], "title": t["title"], "contract_id": contract["contract_id"], "contract_fingerprint": contract["contract_fingerprint"],
            "task_type": contract["task_type"], "risk": contract["risk"], "complexity": contract["complexity"],
            "state": "NOT_STARTED", "depends_on": list(dict.fromkeys(deps)), "files": files, "resources": resources,
            "acceptance_criteria": contract["acceptance_criteria"], "quality_contract": contract, "source_index": t["_index"],
            "batch": None, "blocked_reason": None,
        })

    by_id = {t["id"]: t for t in planned}
    # Invalid or unresolved dependencies are hard blockers, never silently treated as absent.
    for tid in invalid_dependency_tasks:
        by_id[tid]["state"] = "BLOCKED"
        by_id[tid]["blocked_reason"] = "invalid_dependency"
    # --- cycle detection (Kahn) ---
    indeg = {t["id"]: len([d for d in t["depends_on"] if d in by_id]) for t in planned}
    children: dict[str, list[str]] = {t["id"]: [] for t in planned}
    for t in planned:
        for d in t["depends_on"]:
            if d in by_id:
                children[d].append(t["id"])
    queue = [tid for tid in ids if indeg[tid] == 0]
    order: list[str] = []
    k = 0
    while k < len(queue):
        cur = queue[k]
        k += 1
        order.append(cur)
        for ch in children[cur]:
            indeg[ch] -= 1
            if indeg[ch] == 0:
                queue.append(ch)
    leftover = {tid for tid in ids if tid not in order}
    # a leftover node is in a cycle only if it can reach itself through dependent edges inside the leftover set
    cycles: list[str] = []
    for tid in ids:
        if tid not in leftover:
            continue
        stack = list(children[tid])
        seen_local: set[str] = set()
        in_cycle = False
        while stack:
            cur = stack.pop()
            if cur == tid:
                in_cycle = True
                break
            if cur in seen_local or cur not in leftover:
                continue
            seen_local.add(cur)
            stack.extend(children[cur])
        if in_cycle:
            cycles.append(tid)
    cycle_set = set(cycles)
    for tid in ids:
        if tid not in leftover:
            continue
        by_id[tid]["state"] = "BLOCKED"
        by_id[tid]["blocked_reason"] = "dependency_cycle" if tid in cycle_set else "blocked_by_dependency_cycle"
    # tasks depending (transitively) on blocked tasks are blocked too (but are not themselves cycle members)
    changed = True
    while changed:
        changed = False
        for t in planned:
            if t["state"] != "BLOCKED" and any(by_id.get(d, {}).get("state") == "BLOCKED" for d in t["depends_on"]):
                t["state"] = "BLOCKED"
                t["blocked_reason"] = "blocked_by_dependency_cycle"
                changed = True

    # --- dependency levels ---
    levels: dict[str, int] = {}

    def level_of(tid: str) -> int:
        if tid in levels:
            return levels[tid]
        if by_id[tid]["state"] == "BLOCKED":
            levels[tid] = -1
            return -1
        deps = [d for d in by_id[tid]["depends_on"] if d in by_id]
        # during Kahn order deps come first; guard with recursion for safety only when acyclic
        lv = 0 if not deps else 1 + max(level_of(d) for d in deps)
        levels[tid] = lv
        return lv

    for tid in order:
        level_of(tid)

    active_ids = [tid for tid in ids if by_id[tid]["state"] != "BLOCKED"]
    paused = cap < 1
    batches: list[dict[str, Any]] = []
    if not paused:
        by_level: dict[int, list[str]] = {}
        for tid in active_ids:
            by_level.setdefault(levels[tid], []).append(tid)
        batch_no = 0
        for lv in sorted(by_level):
            open_batches: list[dict[str, Any]] = []
            for tid in by_level[lv]:
                t = by_id[tid]
                t_files = set(t["files"]) | set(t["resources"])
                placed = False
                if t["risk"] != "high":
                    for b in open_batches:
                        if len(b["task_ids"]) >= cap or b["exclusive"]:
                            continue
                        if _scope_patterns_conflict(t_files, b["resource_set"]):
                            continue
                        b["task_ids"].append(tid)
                        b["resource_set"] |= t_files
                        placed = True
                        break
                if not placed:
                    batch_no += 1
                    b = {"batch": batch_no, "level": lv, "task_ids": [tid], "exclusive": t["risk"] == "high", "resource_set": set(t_files), "resources": sorted(t_files), "verification_checkpoint": True}
                    open_batches.append(b)
                    batches.append(b)
                by_id[tid]["batch"] = next(b["batch"] for b in batches if tid in b["task_ids"])
        for b in batches:
            b["resources"] = sorted(b["resource_set"])
            b["parallel_safe"] = not b["exclusive"]
            b["tasks"] = list(b["task_ids"])
            b["checkpoint"] = "Verify each task's own acceptance criteria before dependent batches; integration check required after a batch with shared resources."
            del b["resource_set"]
            for tid in b["task_ids"]:
                by_id[tid]["batch"] = b["batch"]

    tasks_public = []
    for t in planned:
        t2 = dict(t)
        tasks_public.append(t2)
    return {
        "ok": True, "domain": "QEP", "principle": QEP_PRINCIPLE, "principle_en": QEP_PRINCIPLE_EN,
        "workload_invariant": True, "quality_unchanged_by_workload": True,
        "task_count": len(planned), "capacity": cap, "effective_parallelism": 0 if paused else cap,
        "paused": paused, "pause_reason": ("capacity_unavailable: capacity < 1 — execution pauses safely; pending tasks and quality contracts are preserved, no verification depth is reduced." if paused else None),
        "batches": batches, "tasks": tasks_public, "cycles": cycles, "dependency_errors": dep_errors,
        "scheduling_rules": [
            "Contracts/acceptance/verification depth are computed per task from its own risk/complexity only — never from task count, batch size, position or capacity.",
            "Tasks with unmet/invalid dependencies or dependency cycles are BLOCKED, never silently dropped or completed early.",
            "Tasks touching the same files/resources are never scheduled in the same batch; high-risk tasks run in exclusive batches.",
            "Capacity limits concurrency and may pause execution; when capacity is exceeded tasks wait in later batches — quality is never lowered to finish faster.",
            "Every batch keeps each task's own identity, acceptance criteria, state and verification checkpoint.",
        ],
    }


# ---------------------------------------------------------------------------------------------
# Execution ledger & evidence-based completion
# ---------------------------------------------------------------------------------------------


def _qep_dir(project: Path) -> Path:
    return safe_project_state_path(project, "qep")


def _read_execution(project: Path) -> dict[str, Any] | None:
    data = read_json(_qep_dir(project) / "execution.json", None)
    return data if isinstance(data, dict) and data.get("schema") == "qep-execution/v1" else None


@contextmanager
def _execution_lock(project: Path):
    """Serialize QEP read-modify-write transactions across processes and platforms."""
    directory = _qep_dir(project)
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = safe_neuroforge_path(directory / ".execution.lock")
    with lock_path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _write_execution(project: Path, execution: dict[str, Any]) -> None:
    # Replace the ledger atomically so a process crash cannot leave truncated JSON.
    ledger = _qep_dir(project) / "execution.json"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    temporary = ledger.with_name(f".{ledger.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(execution, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(ledger)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _start_execution_unlocked(project: str | Path, tasks: list[Any], *, capacity: int | None = 2, request: str = "") -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    plan = plan_workload(tasks, capacity=capacity)
    if not plan.get("ok"):
        return plan
    existing = _read_execution(project)
    if existing and any(t.get("state") != "VERIFIED" for t in existing.get("tasks", {}).values()):
        if existing.get("paused"):
            previous_tasks = existing.get("tasks", {})
            planned_tasks = {t["id"]: t for t in plan["tasks"]}
            same_plan = set(previous_tasks) == set(planned_tasks) and all(
                previous_tasks[tid].get("contract_fingerprint") == planned_tasks[tid].get("contract_fingerprint")
                and previous_tasks[tid].get("depends_on", []) == planned_tasks[tid].get("depends_on", [])
                and previous_tasks[tid].get("files", []) == planned_tasks[tid].get("files", [])
                for tid in previous_tasks
            )
            if same_plan:
                existing["capacity"] = plan["capacity"]
                existing["paused"] = plan["paused"]
                existing["plan"] = {k: plan[k] for k in ("task_count", "capacity", "effective_parallelism", "paused", "pause_reason", "batches", "cycles", "dependency_errors", "scheduling_rules", "workload_invariant")}
                for tid, planned_task in planned_tasks.items():
                    existing["tasks"][tid]["batch"] = planned_task["batch"]
                _write_execution(project, existing)
                return {"ok": True, "domain": "QEP", "action": "resume", "execution_id": existing["execution_id"], "paused": existing["paused"], "summary": _summary(existing), "path": str(_qep_dir(project) / "execution.json"), "batches": plan["batches"], "task_ids": list(planned_tasks)}
        return {"ok": False, "domain": "QEP", "error": "active_execution_exists: resume or explicitly resolve the current execution before starting another.", "execution_id": existing.get("execution_id"), "summary": _summary(existing)}
    execution = {
        "schema": "qep-execution/v1", "execution_id": "qep-" + uuid.uuid4().hex,
        "created_at": now(), "project": str(project), "request": clip(request, 600), "capacity": plan["capacity"], "paused": plan["paused"],
        "plan": {k: plan[k] for k in ("task_count", "capacity", "effective_parallelism", "paused", "pause_reason", "batches", "cycles", "dependency_errors", "scheduling_rules", "workload_invariant")},
        "tasks": {
            t["id"]: {
                "id": t["id"], "title": t["title"], "contract_id": t["contract_id"], "contract_fingerprint": t["contract_fingerprint"], "risk": t["risk"], "complexity": t["complexity"], "task_type": t["task_type"],
                "depends_on": t["depends_on"], "files": t["files"], "acceptance_criteria": t["acceptance_criteria"], "quality_contract": t["quality_contract"],
                "batch": t["batch"], "state": t["state"], "blocked_reason": t["blocked_reason"], "evidence": [], "checks": {}, "blockers": [], "notes": [],
                "history": [{"at": now(), "from": None, "to": t["state"], "note": "planned", "agent": "qep"}],
            } for t in plan["tasks"]
        },
    }
    _write_execution(project, execution)
    return {"ok": True, "domain": "QEP", "action": "start", "execution_id": execution["execution_id"], "paused": execution["paused"], "summary": _summary(execution), "path": str(_qep_dir(project) / "execution.json"), "batches": plan["batches"], "task_ids": [t["id"] for t in plan["tasks"]]}


def start_execution(project: str | Path, tasks: list[Any], *, capacity: int | None = 2, request: str = "") -> dict[str, Any]:
    project_path = Path(project).expanduser().resolve()
    with _EXECUTION_THREAD_LOCK, _execution_lock(project_path):
        return _start_execution_unlocked(project_path, tasks, capacity=capacity, request=request)


def _summary(execution: dict[str, Any]) -> dict[str, Any]:
    tasks = execution["tasks"]
    states = {s: 0 for s in COMPLETION_STATES}
    for t in tasks.values():
        states[t["state"]] = states.get(t["state"], 0) + 1
    verified = [tid for tid, t in tasks.items() if t["state"] == "VERIFIED"]
    claimed_without_evidence = [tid for tid in verified if not tasks[tid].get("evidence")]
    unverified_impl = [tid for tid, t in tasks.items() if t["state"] in {"IMPLEMENTED", "PARTIALLY_COMPLETED", "VERIFYING"}]
    return {
        "total": len(tasks), "states": states, "verified": len(verified), "verified_task_ids": verified,
        "unverified_or_partial": unverified_impl, "blocked": [tid for tid, t in tasks.items() if t["state"] == "BLOCKED"],
        "not_started": [tid for tid, t in tasks.items() if t["state"] == "NOT_STARTED"],
        "all_tasks_verified": len(verified) == len(tasks) and len(tasks) > 0,
        "claims_complete_without_evidence": claimed_without_evidence,
        "completion_is_evidence_based": True, "no_percentage_claim": "Counts only; attempted/implemented tasks are never reported as verified.",
    }


def _deps_verified(execution: dict[str, Any], tid: str) -> tuple[bool, list[str]]:
    t = execution["tasks"][tid]
    missing = [d for d in t.get("depends_on", []) if d in execution["tasks"] and execution["tasks"][d]["state"] != "VERIFIED"]
    return (not missing), missing


def _update_task_unlocked(project: str | Path, task_id: str, state: str, *, evidence: list[Any] | str | None = None, checks: dict[str, bool] | None = None, note: str = "", agent: str = "", blockers: list[str] | None = None, expected_execution_id: str | None = None) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    execution = _read_execution(project)
    if execution is None:
        return {"ok": False, "domain": "QEP", "error": "no_execution: run `qep start` first."}
    if expected_execution_id and execution.get("execution_id") != expected_execution_id:
        return {"ok": False, "domain": "QEP", "error": "execution_changed_since_review: refusing to apply a stale agent report to a different execution."}
    tid = str(task_id)
    if tid not in execution["tasks"]:
        return {"ok": False, "domain": "QEP", "error": f"unknown_task: {tid}"}
    if state not in COMPLETION_STATES:
        return {"ok": False, "domain": "QEP", "error": f"invalid_state: {state}", "allowed_states": COMPLETION_STATES}
    t = execution["tasks"][tid]
    prev = t["state"]
    if prev == "VERIFIED" and state != "VERIFIED":
        return {
            "ok": False,
            "domain": "QEP",
            "error": "invalid_transition: VERIFIED is terminal in this execution; start a new execution for changed work so dependent verification cannot become stale.",
            "task_id": tid,
            "state": prev,
        }
    if isinstance(evidence, str):
        evidence_list: list[Any] = [evidence] if evidence.strip() else []
    else:
        evidence_list = [e for e in (evidence or []) if (str(e).strip() if not isinstance(e, dict) else bool(e))]
    checks = dict(checks or {})
    note = str(note or "").strip()
    blockers = [str(b).strip() for b in (blockers or []) if str(b).strip()]

    # --- completion integrity rules ---
    if state == "VERIFIED":
        if prev not in {"IMPLEMENTED", "VERIFYING", "PARTIALLY_COMPLETED"}:
            return {"ok": False, "domain": "QEP", "error": "invalid_transition: VERIFIED requires an implemented or verifying task.", "task_id": tid, "state": prev}
        if not evidence_list:
            return {"ok": False, "domain": "QEP", "error": "evidence_required: VERIFIED requires recorded evidence (actual test/check/runtime observation).", "task_id": tid, "state": prev, "rule": "implemented_is_not_verified"}
        effective_checks = {**t.get("checks", {}), **checks}
        failed_checks = [k for k, v in effective_checks.items() if v is not True]
        if failed_checks:
            # A fresh verification must resolve every previously failed check,
            # not merely submit a different passing check.
            t["evidence"] = t.get("evidence", []) + [{"type": "verification_failure", "detail": e if isinstance(e, str) else json.dumps(e, ensure_ascii=False), "at": now()} for e in evidence_list]
            t["checks"] = effective_checks
            t["state"] = "PARTIALLY_COMPLETED" if prev in {"IMPLEMENTED", "VERIFYING", "PARTIALLY_COMPLETED"} else prev
            if t["state"] != prev:
                t["history"].append({"at": now(), "from": prev, "to": t["state"], "note": "verification checks failed: " + ", ".join(failed_checks), "agent": agent})
            t["notes"].append({"at": now(), "note": note or "verification checks failed", "agent": agent})
            _write_execution(project, execution)
            return {"ok": False, "domain": "QEP", "error": "verification_checks_failed: task is NOT verified.", "failed_checks": failed_checks, "task_id": tid, "state": t["state"], "recorded_failure": True}
        if not checks:
            return {"ok": False, "domain": "QEP", "error": "checks_required: VERIFIED requires at least one explicit passing check.", "task_id": tid, "state": prev}
        ok_deps, missing = _deps_verified(execution, tid)
        if not ok_deps:
            return {"ok": False, "domain": "QEP", "error": "dependencies_not_verified: downstream work cannot be marked VERIFIED before its dependencies.", "pending_dependencies": missing, "task_id": tid, "state": prev}
    if state == "IMPLEMENTED":
        ok_deps, missing = _deps_verified(execution, tid)
        if not ok_deps:
            return {"ok": False, "domain": "QEP", "error": "dependencies_not_verified: upstream dependency must be VERIFIED before implementing dependent work.", "pending_dependencies": missing, "task_id": tid, "state": prev}
    if state in {"BLOCKED", "PARTIALLY_COMPLETED"} and not (note or blockers):
        return {"ok": False, "domain": "QEP", "error": f"reason_required: {state} must record a reason/recovery path (note or blockers).", "task_id": tid, "state": prev}

    t["state"] = state
    if evidence_list:
        t["evidence"] = t.get("evidence", []) + [{"type": ("evidence" if state != "VERIFIED" else "verification_evidence"), "detail": e if isinstance(e, str) else json.dumps(e, ensure_ascii=False), "at": now(), "agent": agent or None} for e in evidence_list]
    if checks:
        t["checks"] = effective_checks if state == "VERIFIED" else {**t.get("checks", {}), **checks}
    if blockers:
        t["blockers"] = blockers
    if state == "BLOCKED":
        t["blocked_reason"] = note or "; ".join(blockers)
    elif state != "BLOCKED" and prev == "BLOCKED" and t.get("blocked_reason") and t.get("blocked_reason") != "dependency_cycle":
        t["blocked_reason"] = None
    if note:
        t["notes"].append({"at": now(), "note": note, "agent": agent})
    t["history"].append({"at": now(), "from": prev, "to": state, "note": note, "agent": agent})
    _write_execution(project, execution)
    return {"ok": True, "domain": "QEP", "task_id": tid, "from": prev, "state": state, "summary": _summary(execution)}


def update_task(project: str | Path, task_id: str, state: str, *, evidence: list[Any] | str | None = None, checks: dict[str, bool] | None = None, note: str = "", agent: str = "", blockers: list[str] | None = None, expected_execution_id: str | None = None) -> dict[str, Any]:
    project_path = Path(project).expanduser().resolve()
    with _EXECUTION_THREAD_LOCK, _execution_lock(project_path):
        return _update_task_unlocked(
            project_path, task_id, state, evidence=evidence, checks=checks,
            note=note, agent=agent, blockers=blockers,
            expected_execution_id=expected_execution_id,
        )


def execution_status(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    execution = _read_execution(project)
    if execution is None:
        return {"ok": False, "domain": "QEP", "error": "no_execution: run `qep start` first."}
    summary = _summary(execution)
    return {"ok": True, "domain": "QEP", "execution_id": execution["execution_id"], "request": execution.get("request", ""), "paused": execution.get("paused", False), "summary": summary, "batches": execution.get("plan", {}).get("batches", []), "tasks": {tid: {"id": tid, "title": t["title"], "state": t["state"], "risk": t["risk"], "complexity": t["complexity"], "batch": t["batch"], "depends_on": t["depends_on"], "files": t.get("files", []), "blocked_reason": t.get("blocked_reason"), "evidence_count": len(t.get("evidence", [])), "checks": t.get("checks", {}), "contract_id": t["contract_id"], "acceptance_criteria": t["acceptance_criteria"]} for tid, t in execution["tasks"].items()}, "states_legend": STATE_MEANING}


# ---------------------------------------------------------------------------------------------
# Quality drift detection
# ---------------------------------------------------------------------------------------------


def detect_drift(signals: dict[str, Any] | None = None, *, baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    s = dict(signals or {})
    b = dict(baseline or {})
    ind: list[dict[str, Any]] = []

    def add(iid: str, value: float, severity: str, threshold: str, meaning: str, extra: dict[str, Any] | None = None) -> None:
        entry = {"id": iid, "value": value, "severity": severity, "threshold": threshold, "meaning": meaning}
        if extra:
            entry.update(extra)
        ind.append(entry)

    def num(key: str) -> float:
        try:
            v = s.get(key, 0)
            return float(v) if v is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    claimed_no_ev = num("claimed_verified_without_evidence")
    if claimed_no_ev > 0:
        add("false_completion_claim", claimed_no_ev, "critical", "> 0", "Tasks claimed VERIFIED without evidence undermine completion integrity; treat them as unverified.")
    failed = max(num("failed_tests"), num("unresolved_failures"), num("ignored_failures"))
    if failed > 0:
        add("unresolved_failures", failed, "high", "> 0", "Failing tests/checks are being left unresolved instead of investigated.")
    skipped = num("skipped_tests")
    total_tests = num("tests_total")
    base_skipped = num("skipped_tests_before") if "skipped_tests_before" in s else float(b.get("skipped_tests", 0) or 0)
    if skipped > 0:
        ratio = skipped / max(1.0, total_tests) if total_tests > 0 else 0.0
        has_skip_base = "skipped_tests_before" in s or "skipped_tests" in b
        delta = (skipped - base_skipped) if has_skip_base else 0
        sev = "high" if (ratio > 0.2 or skipped >= 3 or delta > 0) else "medium"
        add("skipped_tests", skipped, sev, "> 0 (high if >20% of suite, ≥3, or growing)", "Tests being skipped to finish faster is hidden quality compression.", {"ratio_of_suite": round(ratio, 3), "delta_vs_baseline": delta})
    placeholders = num("placeholders")
    base_ph = num("placeholders_before") if "placeholders_before" in s else float(b.get("placeholders", 0) or 0)
    delta_ph = placeholders - base_ph
    has_ph_base = "placeholders_before" in s or "placeholders" in b
    flag_ph = (delta_ph > 0) if has_ph_base else (placeholders > 0)
    if flag_ph:
        sev = "high" if delta_ph >= 3 or (not has_ph_base and placeholders >= 5) else ("medium" if delta_ph > 0 or placeholders > 2 else "low")
        add("placeholders_todo_growth", placeholders, sev, "growth > 0 (or ≥5 total without baseline)", "Growing TODO/FIXME/placeholder stubs signal unfinished implementation being rushed.", {"delta_vs_baseline": delta_ph})
    assumptions = num("unresolved_assumptions")
    base_as = num("assumptions_before") if "assumptions_before" in s else float(b.get("unresolved_assumptions", 0) or 0)
    delta_as = assumptions - base_as
    if assumptions > 0 and (delta_as > 0 or assumptions >= 3):
        add("unresolved_assumptions_growth", assumptions, "medium" if delta_as <= 1 else "high", "growing assumptions or ≥3 unresolved", "Assumptions are replacing investigation; record and resolve them before proceeding.", {"delta_vs_baseline": delta_as})
    missing_acc = num("missing_acceptance_criteria")
    if missing_acc > 0:
        add("missing_acceptance_criteria", missing_acc, "high" if missing_acc > 2 else "medium", "> 0", "Tasks/items without acceptance criteria cannot be verified; treat as quality drift.")
    unverified_int = num("unverified_integrations")
    if unverified_int > 0:
        add("unverified_integrations", unverified_int, "medium" if unverified_int == 1 else "high", "> 0", "Changes integrated without verifying integration points.")
    shortcuts = num("repeated_shortcuts")
    if shortcuts > 0:
        add("repeated_shortcuts", shortcuts, "medium" if shortcuts <= 1 else "high", "> 0", "Repeated shortcuts/workarounds instead of root-cause fixes.")
    edits_no_verify = num("component_edits_without_verification")
    if edits_no_verify > 0:
        add("component_edits_without_verification", edits_no_verify, "medium", "> 0", "Same components edited repeatedly without integration validation.")
    incomplete_reports = num("incomplete_reports")
    if incomplete_reports > 0:
        add("incomplete_reports", incomplete_reports, "low" if incomplete_reports <= 2 else "medium", "> 0", "Task reports missing implemented/tested/remaining distinctions.")

    sevs = {i["severity"] for i in ind}
    if "critical" in sevs:
        level = "critical"
    elif "high" in sevs or sum(1 for i in ind if i["severity"] == "medium") >= 2:
        level = "degraded"
    elif "medium" in sevs or "low" in sevs:
        level = "watch"
    else:
        level = "none"
    drift_detected = level in {"degraded", "critical"}
    affected = s.get("affected_tasks") if isinstance(s.get("affected_tasks"), list) else []
    causes = [f"{i['id']}: {i['meaning']}" for i in ind if i["severity"] in {"critical", "high", "medium"}]
    actions = []
    if drift_detected:
        actions = [
            "Stop or adjust the affected execution flow; do not continue batching new work on top of degraded quality.",
            "Reassess the quality contract for the affected tasks (risk/complexity unchanged → required depth unchanged).",
            "Restore the missing investigation or verification: re-run tests, read affected source, remove placeholders or convert tasks to PARTIALLY_COMPLETED/BLOCKED honestly.",
            "Report the drift, affected tasks and the recovery plan; never hide it under a completion claim.",
        ]
    elif level == "watch":
        actions = ["Keep monitoring: indicators are below the drift threshold but should be resolved before claiming completion."]
    return {
        "ok": True, "domain": "QEP", "level": level, "drift_detected": drift_detected, "indicators": ind,
        "affected_tasks": affected, "cause_hints": causes, "actions": actions,
        "not_a_score": True, "limitations": ["Indicators are deterministic, evidence-based thresholds/ratios, not an arbitrary quality score; they detect measurable drift signals only and cannot judge reasoning quality directly."],
    }


def record_drift_baseline(project: str | Path, signals: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    sig = dict(signals or {})
    base = {k: sig.get(k, 0) for k in ("placeholders", "unresolved_assumptions", "skipped_tests")}
    write_json(_qep_dir(project) / "drift-baseline.json", {"schema": "qep-drift-baseline/v1", "at": now(), **base})
    return {"ok": True, "domain": "QEP", "baseline": base}


def assess_drift(project: str | Path, signals: dict[str, Any] | None = None, *, update_baseline: bool = False) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    sig = dict(signals or {})
    execution = _read_execution(project)
    if execution is not None:
        summary = _summary(execution)
        sig.setdefault("claimed_verified_without_evidence", len(summary["claims_complete_without_evidence"]))
        sig.setdefault("missing_acceptance_criteria", sum(1 for t in execution["tasks"].values() if not t.get("acceptance_criteria") and t["state"] != "BLOCKED"))
        sig.setdefault("affected_tasks", [tid for tid in summary["claims_complete_without_evidence"]] + [tid for tid in summary["blocked"]])
    baseline = read_json(_qep_dir(project) / "drift-baseline.json", {}) or {}
    result = detect_drift(sig, baseline=baseline)
    if update_baseline:
        record_drift_baseline(project, sig)
        result["baseline_updated"] = True
    else:
        result["baseline"] = baseline or None
    result["execution_id"] = execution.get("execution_id") if execution else None
    return result


# ---------------------------------------------------------------------------------------------
# Context handoff / resume
# ---------------------------------------------------------------------------------------------


def _safe_handoff_file(project: Path, raw_path: str) -> Path | None:
    """Resolve a handoff file only when it remains inside the canonical project root."""
    raw = str(raw_path).replace("\\", "/").strip()
    if not raw or "\0" in raw:
        return None
    windows_path = PureWindowsPath(raw)
    candidate = Path(raw)
    if candidate.is_absolute() or windows_path.is_absolute() or windows_path.drive:
        return None
    if ".." in candidate.parts or ".." in windows_path.parts:
        return None
    try:
        root = project.expanduser().resolve()
        resolved = (root / candidate).resolve(strict=False)
        resolved.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return None
    return resolved


def _create_handoff_unlocked(project: str | Path, *, objective: str = "", decisions: list[Any] | None = None, discoveries: list[Any] | None = None, open_questions: list[Any] | None = None, blockers: list[Any] | None = None, evidence: list[Any] | None = None, files_touched: list[str] | None = None) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    execution = _read_execution(project)
    tasks_snapshot: list[dict[str, Any]] = []
    if execution is not None:
        for tid, t in execution["tasks"].items():
            tasks_snapshot.append({"id": tid, "title": t["title"], "state": t["state"], "acceptance_criteria": t["acceptance_criteria"], "depends_on": t["depends_on"], "batch": t["batch"], "contract_id": t["contract_id"], "contract_fingerprint": t["contract_fingerprint"], "quality_contract": t["quality_contract"], "evidence": t.get("evidence", []), "checks": t.get("checks", {}), "notes": t.get("notes", []), "blocked_reason": t.get("blocked_reason"), "files": t.get("files", [])})
    tracked = sorted({str(f).replace("\\", "/") for f in (files_touched or []) if str(f).strip()} | {f for t in tasks_snapshot for f in t.get("files", [])})
    file_fps: dict[str, Any] = {}
    for rel in tracked:
        p = _safe_handoff_file(project, rel)
        if p is None:
            file_fps[rel] = {"exists": False, "blocked": "outside_project"}
        elif p.is_file():
            try:
                file_fps[rel] = {"exists": True, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()[:16], "size": p.stat().st_size}
            except OSError:
                file_fps[rel] = {"exists": False}
        else:
            file_fps[rel] = {"exists": False}
    handoff = {
        "schema": "qep-handoff/v1", "created_at": now(), "project": str(project),
        "objective": clip(objective or (execution or {}).get("request", "") or "", 1200),
        "execution_id": execution.get("execution_id") if execution else None,
        "paused": execution.get("paused") if execution else None,
        "principles": {"workload_invariant": True, "implemented_is_not_verified": True, "previous_claims_are_not_proof": True},
        "decisions": [str(d) for d in (decisions or [])], "discoveries": [str(d) for d in (discoveries or [])],
        "open_questions": [str(q) for q in (open_questions or [])], "blockers": [str(b) for b in (blockers or [])], "evidence": [e if isinstance(e, dict) else str(e) for e in (evidence or [])],
        "files_tracked": file_fps, "tasks": tasks_snapshot,
        "incomplete_tasks": [t["id"] for t in tasks_snapshot if t["state"] != "VERIFIED"],
        "pending_integration": [t["id"] for t in tasks_snapshot if t["state"] in {"IMPLEMENTED", "PARTIALLY_COMPLETED", "VERIFYING", "FAILED"}],
        "resume_instructions": [
            "Reconstruct working context from this snapshot + actual repository evidence; treat previous completion claims as claims to verify, not proof.",
            "Re-inspect files changed since handoff and re-run verification for any previously VERIFIED task whose files changed or whose evidence is missing.",
            "Continue from incomplete tasks with the same acceptance criteria/quality contract; workload or elapsed time is never a reason to lower quality.",
        ],
    }
    out_dir = _qep_dir(project)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "handoff.json", handoff)
    md = [f"# QEP Handoff · {project.name}", "", f"_Saved: {handoff['created_at']} · execution: {handoff['execution_id'] or 'none'}_", "", "## Objective", "", handoff["objective"] or "_Not stated._", "", "## Decisions", ""] + ([f"- {d}" for d in handoff["decisions"]] or ["- None"]) + ["", "## Discoveries", ""] + ([f"- {d}" for d in handoff["discoveries"]] or ["- None"]) + ["", "## Open questions", ""] + ([f"- {q}" for q in handoff["open_questions"]] or ["- None"]) + ["", "## Blockers", ""] + ([f"- {b}" for b in handoff["blockers"]] or ["- None"]) + ["", "## Tasks", "", "| Task | State | Batch | Acceptance criteria | Evidence # |", "|---|---|---|---|---|"] + [f"| {t['id']} {t['title']} | {t['state']} | {t['batch']} | {'; '.join(t['acceptance_criteria'])[:180]} | {len(t['evidence'])} |" for t in tasks_snapshot] + ["", "## Resume instructions", ""] + [f"- {r}" for r in handoff["resume_instructions"]] + [""]
    safe_neuroforge_path(out_dir / "handoff.md").write_text("\n".join(md), encoding="utf-8")
    return {"ok": True, "domain": "QEP", "action": "handoff", "handoff": handoff, "artifacts": {"json": str(out_dir / "handoff.json"), "markdown": str(out_dir / "handoff.md")}}


def create_handoff(project: str | Path, *, objective: str = "", decisions: list[Any] | None = None, discoveries: list[Any] | None = None, open_questions: list[Any] | None = None, blockers: list[Any] | None = None, evidence: list[Any] | None = None, files_touched: list[str] | None = None) -> dict[str, Any]:
    project_path = Path(project).expanduser().resolve()
    with _EXECUTION_THREAD_LOCK, _execution_lock(project_path):
        return _create_handoff_unlocked(
            project_path, objective=objective, decisions=decisions, discoveries=discoveries,
            open_questions=open_questions, blockers=blockers, evidence=evidence, files_touched=files_touched,
        )


def _resume_from_handoff_unlocked(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    handoff = read_json(_qep_dir(project) / "handoff.json", None)
    if not isinstance(handoff, dict) or handoff.get("schema") != "qep-handoff/v1":
        return {"ok": False, "domain": "QEP", "error": "no_handoff: create one with `qep handoff` first."}
    changed_files: list[str] = []
    missing_files: list[str] = []
    tracked_files = handoff.get("files_tracked") or {}
    if not isinstance(tracked_files, dict):
        tracked_files = {}
    for rel, info in tracked_files.items():
        info = info if isinstance(info, dict) else {}
        p = _safe_handoff_file(project, str(rel))
        if p is None or info.get("blocked"):
            missing_files.append(str(rel))
            changed_files.append(str(rel))
            continue
        if not p.is_file():
            if info.get("exists"):
                missing_files.append(str(rel))
                changed_files.append(str(rel))
            continue
        if not info.get("exists"):
            changed_files.append(rel)
            continue
        try:
            cur = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        except OSError:
            cur = None
        if cur != info.get("sha256"):
            changed_files.append(rel)
    changed_set = set(changed_files)
    execution = _read_execution(project)
    reverify: list[str] = []
    downgraded: list[dict[str, str]] = []
    tasks_view: list[dict[str, Any]] = []
    for t in handoff.get("tasks", []):
        tid = t["id"]
        state = t["state"]
        reason = None
        t_files = set(t.get("files", []))
        file_changed = bool(t_files) and any(
            _file_matches_scope(str(changed), str(scope))
            for changed in changed_set
            for scope in t_files
        )
        if state == "VERIFIED":
            if not t.get("evidence"):
                state, reason = "PARTIALLY_COMPLETED", "evidence_missing_on_resume"
            elif file_changed:
                state, reason = "VERIFYING", "files_changed_after_handoff"
            reverify.append(tid)
        elif state in {"IMPLEMENTED", "VERIFYING"} and file_changed:
            reverify.append(tid)
        if reason:
            downgraded.append({"task_id": tid, "from": t["state"], "to": state, "reason": reason})
        tv = dict(t)
        tv["state"] = state
        tv["resume_note"] = reason
        tasks_view.append(tv)
        if execution is not None and tid in execution["tasks"] and execution["tasks"][tid]["state"] != state:
            execution["tasks"][tid]["history"].append({"at": now(), "from": execution["tasks"][tid]["state"], "to": state, "note": f"resume: {reason}", "agent": "qep-resume"})
            execution["tasks"][tid]["state"] = state
    if execution is not None and downgraded:
        _write_execution(project, execution)
    incomplete = [t["id"] for t in tasks_view if t["state"] != "VERIFIED"]
    return {
        "ok": True, "domain": "QEP", "action": "resume", "handoff_created_at": handoff.get("created_at"), "execution_id": handoff.get("execution_id"),
        "objective": handoff.get("objective", ""), "decisions": handoff.get("decisions", []), "discoveries": handoff.get("discoveries", []),
        "open_questions": handoff.get("open_questions", []), "blockers": handoff.get("blockers", []), "evidence": handoff.get("evidence", []),
        "tasks": tasks_view, "incomplete_tasks": incomplete, "pending_integration": [t["id"] for t in tasks_view if t["state"] in {"IMPLEMENTED", "PARTIALLY_COMPLETED", "VERIFYING", "FAILED"}],
        "changed_files_since_handoff": sorted(changed_set), "missing_files_since_handoff": sorted(missing_files),
        "reverify_required": sorted(set(reverify)), "downgraded": downgraded,
        "verified_claims_are_not_proof": True, "execution_updated": bool(execution is not None and downgraded),
        "resume_instructions": handoff.get("resume_instructions", []),
    }


def resume_from_handoff(project: str | Path) -> dict[str, Any]:
    project_path = Path(project).expanduser().resolve()
    with _EXECUTION_THREAD_LOCK, _execution_lock(project_path):
        return _resume_from_handoff_unlocked(project_path)


# ---------------------------------------------------------------------------------------------
# Multi-agent consistency
# ---------------------------------------------------------------------------------------------


def delegation_contract(task: str, *, agent: str = "", role: str = "", scope_files: list[str] | str | Path | None = None, acceptance: list[str] | None = None, risk: str | None = None, complexity: str | None = None) -> dict[str, Any]:
    if scope_files is None:
        raw_scope_files = []
    elif isinstance(scope_files, (str, Path)):
        raw_scope_files = [scope_files]
    elif isinstance(scope_files, (list, tuple, set)):
        raw_scope_files = list(scope_files)
    else:
        raise ValueError("scope_files must be a string or a list of relative paths")
    normalized_scope_files: list[str] = []
    for raw_scope in raw_scope_files:
        normalized, error = _normalize_relative_file_path(raw_scope, allow_directory=True)
        if error:
            raise ValueError(f"invalid delegation scope {raw_scope!r}: {error}")
        if normalized:
            normalized_scope_files.append(normalized)
    normalized_scope_files = sorted(set(normalized_scope_files))
    contract = quality_contract(task, acceptance=acceptance, files=normalized_scope_files, risk=risk, complexity=complexity)
    return {
        "ok": True, "domain": "QEP", "delegate_to": agent or "unspecified-agent", "role": role or "engineer", "scope_files": normalized_scope_files,
        "quality_contract": contract, "obligations": [
            "Follow the same applicable quality standards as a single agent (contract fingerprint is workload-invariant).",
            "Stay within the delegated scope and acceptance criteria; do not silently reduce scope.",
            "Report actual changed files, commands run, real results, evidence and what remains unverified.",
            "Identify shared-resource/file conflicts with other agents before writing.",
            "Delegation does not transfer quality responsibility: the integrating agent must inspect actual changes and verify integration.",
        ],
        "report_format": {"task_id": "string", "agent": agent or "agent", "claimed_state": "one of COMPLETION_STATES", "changed_files": ["path"], "evidence": ["what was actually run/observed"], "checks": {"acceptance check": True}, "notes": "what remains unverified/blocked"},
    }


def review_agent_outputs(project: str | Path, outputs: list[dict[str, Any]], *, apply: bool = True) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    execution = _read_execution(project)
    reviewed_execution_id = execution.get("execution_id") if execution else None
    outputs = [dict(o) for o in (outputs or []) if isinstance(o, dict)]
    for output in outputs:
        raw_files = output.get("changed_files")
        if raw_files is None:
            raw_files = []
        elif isinstance(raw_files, (str, Path)):
            raw_files = [raw_files]
        elif not isinstance(raw_files, (list, tuple, set)):
            output["_qep_changed_file_errors"] = ["changed_files_must_be_a_list_of_relative_paths"]
            raw_files = []
        normalized_files: list[str] = []
        file_errors: list[str] = []
        for raw_file in raw_files:
            normalized_file, file_error = _normalize_relative_file_path(raw_file)
            if file_error:
                file_errors.append(f"{raw_file!r}:{file_error}")
            elif normalized_file:
                normalized_files.append(normalized_file)
        output["_qep_changed_files"] = sorted(set(normalized_files))
        output["_qep_changed_file_errors"] = file_errors
    rejected: list[dict[str, Any]] = []
    integrated: list[str] = []
    accepted_task_ids: list[str] = []
    verification_pending: list[str] = []
    conflicts: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    accepted_outputs: list[dict[str, Any]] = []
    valid_claims = {"IMPLEMENTED", "VERIFIED", "PARTIALLY_COMPLETED", "BLOCKED", "FAILED"}

    seen_task_agent: dict[str, list[str]] = {}
    for o in outputs:
        tid = str(o.get("task_id") or "").strip()
        seen_task_agent.setdefault(tid, []).append(str(o.get("agent") or "unknown"))
    for tid, agents in seen_task_agent.items():
        if len(agents) > 1:
            duplicates.append({"task_id": tid, "agents": agents, "reason": "multiple agents claim the same task — duplicated work must be reconciled before integration"})

    # file conflict detection across different tasks/agents in this batch
    file_owners: dict[str, list[dict[str, str]]] = {}
    for o in outputs:
        for fn in o["_qep_changed_files"]:
            file_owners.setdefault(fn.casefold(), []).append({
                "file": fn,
                "task_id": str(o.get("task_id") or ""),
                "agent": str(o.get("agent") or "unknown"),
            })
    for owners in file_owners.values():
        if len(owners) > 1 and len({x["task_id"] for x in owners}) > 1:
            conflicts.append({
                "file": owners[0]["file"],
                "owners": owners,
                "reason": "concurrent edits to the same file by different tasks/agents — integration must resolve; tasks cannot both be auto-verified",
            })

    for o in outputs:
        tid = str(o.get("task_id") or "").strip()
        agent = str(o.get("agent") or "unknown")
        claimed = str(o.get("claimed_state") or "").upper()
        reasons: list[str] = []
        if execution is None:
            reasons.append("no_active_execution")
        if not tid:
            reasons.append("missing_task_id")
        elif execution is not None and tid not in execution["tasks"]:
            reasons.append("unknown_task_id")
        if claimed not in valid_claims:
            reasons.append(f"invalid_claimed_state:{claimed or 'empty'}")
        ev = o.get("evidence") or []
        if isinstance(ev, str):
            ev = [ev] if ev.strip() else []
        raw_checks = o.get("checks")
        checks = raw_checks if isinstance(raw_checks, dict) else {}
        if raw_checks is not None and not isinstance(raw_checks, dict):
            reasons.append("acceptance_checks_must_be_boolean_map")
        failed = [k for k, v in checks.items() if v is not True]
        files = list(o["_qep_changed_files"])
        for file_error in o["_qep_changed_file_errors"]:
            reasons.append("invalid_changed_file:" + file_error)
        if execution is not None and tid in execution["tasks"]:
            raw_scope = execution["tasks"][tid].get("files") or []
            if isinstance(raw_scope, (str, Path)):
                raw_scope = [raw_scope]
            elif not isinstance(raw_scope, (list, tuple, set)):
                reasons.append("task_file_scope_must_be_a_list_of_relative_paths")
                raw_scope = []
            normalized_scope: list[str] = []
            for raw_scope_path in raw_scope:
                normalized_scope_path, scope_error = _normalize_relative_file_path(raw_scope_path, allow_directory=True)
                if scope_error:
                    reasons.append(f"invalid_task_file_scope:{raw_scope_path!r}:{scope_error}")
                elif normalized_scope_path:
                    normalized_scope.append(normalized_scope_path)
            if normalized_scope:
                outside_scope = [fn for fn in files if not any(_file_matches_scope(fn, scope) for scope in normalized_scope)]
                if outside_scope:
                    reasons.append("changed_files_outside_declared_scope:" + ",".join(outside_scope))
                if claimed in {"IMPLEMENTED", "VERIFIED"} and not files:
                    reasons.append("changed_files_required_for_declared_scope")
        if claimed in {"VERIFIED", "IMPLEMENTED"} and execution is not None and tid in execution["tasks"]:
            ok_deps, missing = _deps_verified(execution, tid)
            if not ok_deps:
                reasons.append("dependencies_not_verified:" + ",".join(missing))
        if claimed == "VERIFIED":
            if not ev:
                reasons.append("verified_without_evidence")
            if failed:
                reasons.append("verification_checks_failed:" + ",".join(failed))
            if not checks:
                reasons.append("verified_without_acceptance_checks")
            if execution is not None and tid in execution["tasks"] and any(owner["task_id"] == tid for c in conflicts for owner in c["owners"]):
                reasons.append("file_conflict_unresolved")
            if not files:
                warnings.append({"task_id": tid, "agent": agent, "warning": "verified with no changed files reported — confirm scope/diff during integration"})
        if any(d["task_id"] == tid for d in duplicates):
            reasons.append("duplicate_task_claims")
        if reasons:
            rejected.append({"task_id": tid, "agent": agent, "claimed_state": claimed, "reasons": reasons})
        else:
            accepted_outputs.append({"task_id": tid, "agent": agent, "claimed_state": claimed, "evidence": ev, "checks": checks, "notes": str(o.get("notes") or ""), "changed_files": files})
            if claimed == "VERIFIED":
                verification_pending.append(tid)
                warnings.append({"task_id": tid, "agent": agent, "warning": "agent_reported_verified_requires_independent_verification", "reported_checks": checks})
            if tid and tid not in accepted_task_ids:
                accepted_task_ids.append(tid)

    applied: list[dict[str, Any]] = []
    apply_errors: list[dict[str, Any]] = []
    if apply and execution is not None:
        # when there are unresolved conflicts/duplicates touching a task, do not auto-apply it
        conflict_tids = {owner["task_id"] for c in conflicts for owner in c["owners"]}
        dup_tids = {d["task_id"] for d in duplicates}
        for a in accepted_outputs:
            tid = a["task_id"]
            if tid in conflict_tids or tid in dup_tids:
                apply_errors.append({"task_id": tid, "error": "not_applied_due_to_conflict_or_duplicate"})
                continue
            if not apply or tid not in execution["tasks"]:
                continue
            reported_state = a["claimed_state"]
            target_state = "IMPLEMENTED" if reported_state == "VERIFIED" else reported_state
            note_text = a["notes"] or f"agent output from {a['agent']}"
            if reported_state == "VERIFIED":
                note_text = (note_text + "; " if note_text else "") + "Agent reported VERIFIED, but this review does not execute checks; independent verification is required."
            # Agent-supplied check booleans are assertions, not executed results.
            # Preserve the evidence as implementation context, but never persist
            # those booleans as passing verification checks.
            res = update_task(project, tid, target_state, evidence=a["evidence"], checks=None, note=note_text, agent=a["agent"], expected_execution_id=reviewed_execution_id)
            if res.get("ok"):
                applied.append({
                    "task_id": tid,
                    "state": target_state,
                    "reported_state": reported_state,
                    "verification_pending": reported_state == "VERIFIED",
                    "changed_files": a["changed_files"],
                })
                execution = _read_execution(project) or execution
            else:
                apply_errors.append({"task_id": tid, "error": res.get("error")})
        # accepted tasks blocked by conflict are removed from integrated list (not integrated until resolved)
        unresolved = {owner["task_id"] for c in conflicts for owner in c["owners"]} | dup_tids
        apply_error_tids = {str(item.get("task_id") or "") for item in apply_errors}
        integrated = [str(item["task_id"]) for item in applied if str(item.get("task_id") or "") not in unresolved and str(item.get("task_id") or "") not in apply_error_tids]

    ok = not rejected and not conflicts and not duplicates and not apply_errors
    integration_status = (
        "PREVIEW_ONLY" if not apply
        else "PARTIAL" if apply_errors or len(applied) < len(accepted_task_ids)
        else "APPLIED_PENDING_VERIFICATION" if verification_pending and applied
        else "APPLIED" if applied
        else "NOT_APPLIED"
    )
    return {
        "ok": True, "domain": "QEP", "action": "review",
        "accepted": accepted_task_ids, "integrated": integrated,
        "rejected": rejected, "conflicts": conflicts, "duplicates": duplicates, "warnings": warnings,
        "applied": applied, "apply_errors": apply_errors, "review_passed": ok,
        "integration_status": integration_status,
        "verification_pending": verification_pending,
        "independent_verification_required": bool(verification_pending),
        "review_scope": "structural_agent_report_review_only",
        "checks_executed": False,
        "evidence_provenance": "agent_reported_not_independently_executed",
        "integration_checklist": ["Inspect actual diffs, not only agent summaries.", "Re-run tests for combined integration (not only per-agent tests).", "Resolve conflicting edits and duplicated work before marking VERIFIED.", "Check task acceptance criteria, declared file scope and evidence.", "Delegation never transfers quality responsibility: rejected claims stay unverified."],
    }


def planner_advice(project: str | Path, request: str) -> dict[str, Any]:
    contract = quality_contract(request or "")
    return {
        "domain": "QEP", "applies_to": "every_task_and_plan", "policy_only_not_a_domain": True,
        "principle": QEP_PRINCIPLE, "principle_en": QEP_PRINCIPLE_EN,
        "workload_invariant": True, "task_contract_preview": {"contract_id": contract["contract_id"], "task_type": contract["task_type"], "risk": contract["risk"], "complexity": contract["complexity"], "quality_dimensions": contract["quality_dimensions"], "not_applicable_dimensions": contract["not_applicable_dimensions"], "high_impact_approval_required": contract["high_impact_approval_required"]},
        "rules": [
            "Quality contract depends only on the task's type/risk/complexity/acceptance — never on workload size (number of tasks), position, remaining context, deadline or capacity.",
            "Workload changes scheduling/batching/order only; batch with explicit per-task identity, acceptance criteria and verification checkpoints.",
            "No hidden quality compression: never skip investigation/tests/security/regression or combine unrelated tasks to finish faster; no placeholders claimed as done.",
            "Capacity limits: reduce concurrency or pause safely and report the blocker; never lower verification depth or reasoning quality.",
            "IMPLEMENTED ≠ VERIFIED; partial/blocked/unverified work stays visibly so; context handoffs preserve objective/decisions/evidence and previous claims are not proof.",
            "Multi-agent: same quality contracts for every agent; integration agent inspects diffs and re-verifies; agent claims without evidence or with conflicts are rejected.",
        ],
        "completion_states": COMPLETION_STATES,
    }


def qep_report(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    status = execution_status(project) if _read_execution(project) is not None else {"ok": False, "error": "no_execution"}
    drift = assess_drift(project)
    handoff_exists = (_qep_dir(project) / "handoff.json").is_file()
    return {"ok": True, "domain": "QEP", "principle": QEP_PRINCIPLE, "principle_en": QEP_PRINCIPLE_EN, "workload_invariant": True, "execution": status, "drift": {"level": drift["level"], "drift_detected": drift["drift_detected"], "indicators": drift["indicators"], "actions": drift["actions"]}, "handoff_exists": handoff_exists, "paths": {"execution": str(_qep_dir(project) / "execution.json"), "handoff": str(_qep_dir(project) / "handoff.json"), "drift_baseline": str(_qep_dir(project) / "drift-baseline.json")}}


__all__ = ["COMPLETION_STATES", "QEP_MODES", "QEP_PRINCIPLE", "QEP_PRINCIPLE_EN", "QUALITY_DIMENSIONS", "STATE_MEANING", "TASK_TYPES", "assess_drift", "classify_task", "create_handoff", "delegation_contract", "detect_drift", "execution_status", "plan_workload", "planner_advice", "qep_report", "quality_contract", "record_drift_baseline", "resume_from_handoff", "review_agent_outputs", "start_execution", "update_task"]
