from __future__ import annotations

import copy
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .nfutil import safe_neuroforge_path, safe_project_state_path

AEAF_MODES = ("NORMAL", "DIVERGENT", "RESET", "EXPERIMENTAL", "CONVERGENT", "ESCALATION")
STRATEGY_LEVELS = (
    "parameter",
    "tactical",
    "method",
    "architectural",
    "conceptual",
    "problem_reformulation",
    "independent_alternative",
)
STOPWORDS = {
    "the", "a", "an", "to", "from", "of", "and", "or", "for", "with", "in", "on", "by", "at", "as", "is", "are",
    "be", "use", "using", "change", "changes", "changed", "adjust", "increase", "decrease", "reduce", "raise", "set",
    "tune", "try", "add", "remove", "more", "less", "higher", "lower", "longer", "shorter", "new", "current",
    "period", "threshold", "value", "parameter", "parameters", "timeout", "window", "size", "count", "level",
    "percent", "percentage", "seconds", "second", "ms", "ratio", "rate", "limit", "iteration", "iterations",
    "تغییر", "افزایش", "کاهش", "تنظیم", "مقدار", "پارامتر", "بیشتر", "کمتر",
}
PARAMETER_ACTION_RE = re.compile(
    r"(?i)\b(?:increase|decrease|adjust|tune|change|set|raise|lower|reduce|bump|try|more|less|higher|lower|longer|shorter)\b.{0,40}\b(?:period|threshold|value|parameter|timeout|stop.?loss|percentage|percent|ratio|rate|limit|window|size|count|seconds|ms)\b|"
    r"\b(?:period|threshold|value|parameter|timeout|stop.?loss|percentage|percent|ratio|rate|limit|window|size|count|seconds|ms)\b.{0,35}\b(?:from\s+\d|to\s+\d|\d+\s*(?:%|ms|s|sec|seconds)?)\b|"
    r"(?:پارامتر|آستانه|مقدار|تایم.?اوت|درصد|نسبت|بازه|دوره).{0,25}(?:را|به|از)\s*[\d۰-۹]"
)
DOMAIN_PARAMETER_HINTS = {"rsi", "macd", "sma", "ema", "stop", "loss", "take", "profit", "timeout", "retry", "threshold", "batch", "window", "period", "learning_rate", "epochs"}
ARCHITECTURE_HINTS = re.compile(r"(?i)architect|redesign|re-architect|pipeline|event[- ]driven|replace\s+(?:the\s+)?(?:engine|component|database|layer|service)|new\s+(?:engine|architecture|pipeline)|microservice|event bus|schema|database engine")
CONCEPTUAL_HINTS = re.compile(r"(?i)conceptual|different model|new paradigm|reformulat|reinterpret|reframe|represent the problem|problem representation|first[- ]principles")
REFORMULATION_HINTS = re.compile(r"(?i)reformulat|reinterpret|reframe|actually the (?:real )?problem|misunderstood|wrong (?:problem|interpretation|assumption)|objective mismatch")
INDEPENDENT_HINTS = re.compile(r"(?i)independent (?:alternative|approach|solution)|from scratch|without (?:reusing|building on) previous|completely different (?:method|approach|design)")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def _slug(value: str, limit: int = 44) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF_-]+", "_", str(value or "item")).strip("_").lower()
    return (slug[:limit] or "item")


def _next_id(prefix: str, items: list[dict[str, Any]]) -> str:
    max_num = 0
    for item in items:
        match = re.fullmatch(rf"{re.escape(prefix)}(\d+)", str(item.get("id") or ""))
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"{prefix}{max_num + 1}"


def _translate_level(level: str) -> str:
    mapping = {
        "parameter": "parameter", "tactical": "tactical", "method": "method", "architectural": "architectural",
        "conceptual": "conceptual", "problem_reformulation": "problem_reformulation", "independent_alternative": "independent_alternative",
        "parameter variation": "parameter", "tactical variation": "tactical", "method variation": "method",
        "architectural variation": "architectural", "conceptual variation": "conceptual",
        "problem reformulation": "problem_reformulation",
    }
    return mapping.get(_norm(level), "")


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+|[\u0600-\u06FF]+", _norm(text)) if t]


def classify_strategy(description: str, *, family: str = "", level: str | None = None) -> dict[str, Any]:
    text = str(description or "").strip()
    norm = _norm(text)
    explicit_level = _translate_level(level or "")
    detected_level = explicit_level
    if not detected_level:
        if REFORMULATION_HINTS.search(norm) or re.search(r"(?i)\bproblem\b.{0,20}\b(?:misunderstood|wrong)\b", norm):
            detected_level = "problem_reformulation"
        elif INDEPENDENT_HINTS.search(norm):
            detected_level = "independent_alternative"
        elif ARCHITECTURE_HINTS.search(norm):
            detected_level = "architectural"
        elif CONCEPTUAL_HINTS.search(norm):
            detected_level = "conceptual"
        elif PARAMETER_ACTION_RE.search(norm) or (re.search(r"\d", norm) and any(w in norm for w in DOMAIN_PARAMETER_HINTS) and re.search(r"\b(?:from|to|increase|decrease|adjust|tune|change|set)\b", norm)):
            detected_level = "parameter"
        elif re.search(r"(?i)\b(?:retry|log|workaround|tweak|patch|small fix|guard clause)\b", norm):
            detected_level = "tactical"
        else:
            detected_level = "method"
    tokens = _tokenize(text)
    significant = [t for t in tokens if t not in STOPWORDS and not t.isdigit() and t not in {"14", "21", "28", "34", "50"} and not re.fullmatch(r"[\d۰-۹]+", t)]
    if family:
        family_slug = _slug(family, 48)
    else:
        # Keep the meaningful domain tokens; numerical/parameter words are removed to detect same-family tuning.
        core = [t for t in significant if t not in {"rsi", "macd", "moving", "average", "stop", "loss", "take", "profit"} or True]
        if "rsi" in core:
            core = ["rsi"]
        elif re.search(r"stop.?loss", norm):
            core = ["stop_loss"]
        elif "moving average" in norm:
            core = ["moving_average"]
        else:
            core = core[:4]
        family_slug = "_".join(core) or "general"
    signature = f"{family_slug}|{detected_level}"
    return {
        "family": family_slug,
        "level": detected_level,
        "signature": signature,
        "significant_tokens": significant,
        "description": text,
        "note": "Parameter tweaks within one family are not independent strategies.",
    }


def strategy_similarity(a: dict[str, Any] | str, b: dict[str, Any] | str) -> float:
    left = classify_strategy(a) if isinstance(a, str) else a
    right = classify_strategy(b) if isinstance(b, str) else b
    if left.get("family") and left.get("family") == right.get("family"):
        return 1.0
    tokens_left = set(left.get("significant_tokens") or _tokenize(str(left.get("description") or "")))
    tokens_right = set(right.get("significant_tokens") or _tokenize(str(right.get("description") or "")))
    union = tokens_left | tokens_right
    return round(len(tokens_left & tokens_right) / len(union), 3) if union else 0.0


def new_state(objective: str, constraints: list[str] | None = None, *, task_id: str = "default", domain: str = "general") -> dict[str, Any]:
    text = str(objective or "").strip()
    if not text:
        raise ValueError("AEAF requires the user's original objective.")
    state: dict[str, Any] = {
        "version": 1,
        "task_id": _slug(task_id),
        "domain": domain,
        "original_objective": text,
        "hard_constraints": [],
        "soft_assumptions": [],
        "current_interpretation": text,
        "hypotheses": [],
        "attempts": [],
        "failed_approaches": [],
        "unexplored_alternatives": [],
        "contradictory_evidence": [],
        "verified_limitations": [],
        "blockers": [],
        "uncertainties": [],
        "reopened_approaches": [],
        "search_boundary": "",
        "exploration_mode": "NORMAL",
        "transitions": [],
        "created_at": _now(),
        "updated_at": _now(),
    }
    for constraint in constraints or []:
        add_constraint(state, str(constraint), explicit=True, source="user")
    return state


def add_constraint(state: dict[str, Any], text: str, *, explicit: bool = False, source: str = "agent", proven: bool = False, confidence: float = 0.5) -> dict[str, Any]:
    hard = bool(explicit or proven or _norm(source) in {"user", "legal", "safety", "verified_environment", "verified", "law"})
    item = {
        "id": _next_id("c", state["hard_constraints"] if hard else state["soft_assumptions"]),
        "text": str(text or "").strip(),
        "hard": hard,
        "source": source,
        "confidence": 1.0 if hard else max(0.0, min(1.0, float(confidence))),
        "revisable": not hard,
        "rejected": False,
        "recorded_at": _now(),
    }
    if hard:
        state["hard_constraints"].append(item)
    else:
        state["soft_assumptions"].append(item)
    state["updated_at"] = _now()
    return item


def update_assumption(state: dict[str, Any], assumption_id: str, *, text: str | None = None, confidence: float | None = None, rejected: bool | None = None, reason: str = "") -> dict[str, Any]:
    for item in state.get("soft_assumptions") or []:
        if item.get("id") != assumption_id:
            continue
        if text is not None:
            item["text"] = str(text)
        if confidence is not None:
            item["confidence"] = max(0.0, min(1.0, float(confidence)))
        if rejected is not None:
            item["rejected"] = bool(rejected)
            if rejected:
                item["confidence"] = 0.0
                item["rejected_reason"] = reason
        item["updated_at"] = _now()
        state["updated_at"] = _now()
        return item
    raise KeyError(f"Soft assumption not found: {assumption_id}")


def add_hypothesis(state: dict[str, Any], proposal: str, why: str, *, strategy_family: str = "", evidence: list[str] | None = None, expected: str = "") -> dict[str, Any]:
    item = {
        "id": _next_id("h", state["hypotheses"]),
        "proposal": str(proposal or "").strip(),
        "why": str(why or "").strip(),
        "strategy_family": strategy_family,
        "supporting_evidence": list(evidence or []),
        "contradictory_evidence": [],
        "expected_observation": expected,
        "actual_observation": "",
        "experiments": [],
        "confidence": 0.5,
        "decision": "open",
        "status": "open",
        "ruled_out_scope": "",
        "permanently_blacklisted": False,
        "revisit_conditions": "",
        "created_at": _now(),
        "updated_at": _now(),
    }
    state["hypotheses"].append(item)
    state["updated_at"] = _now()
    return item


def record_experiment(
    state: dict[str, Any],
    hypothesis_id: str,
    *,
    description: str,
    expected: str,
    actual: str,
    result: str,
    decision: str | None = None,
    scope: str = "",
    confidence: float | None = None,
    evidence: list[str] | None = None,
) -> dict[str, Any]:
    hypothesis = next((item for item in state.get("hypotheses") or [] if item.get("id") == hypothesis_id), None)
    if not hypothesis:
        raise KeyError(f"Hypothesis not found: {hypothesis_id}")
    result_norm = _norm(result)
    decision_norm = _norm(decision or "")
    if not decision_norm:
        decision_norm = "continue" if result_norm in {"passed", "success", "supported", "confirmed"} else "revise"
    exp = {
        "id": _next_id("e", hypothesis.get("experiments") or []),
        "description": str(description or ""),
        "expected": str(expected or ""),
        "actual": str(actual or ""),
        "result": result_norm,
        "evidence": list(evidence or []),
        "recorded_at": _now(),
    }
    hypothesis.setdefault("experiments", []).append(exp)
    hypothesis["expected_observation"] = str(expected or "")
    hypothesis["actual_observation"] = str(actual or "")
    hypothesis["decision"] = decision_norm
    hypothesis["updated_at"] = _now()
    if confidence is not None:
        hypothesis["confidence"] = max(0.0, min(1.0, float(confidence)))
    elif decision_norm == "reject":
        hypothesis["confidence"] = max(0.05, round(float(hypothesis.get("confidence") or 0.5) - 0.2, 2))
    elif decision_norm in {"continue", "accept"} and result_norm in {"passed", "success", "supported", "confirmed"}:
        hypothesis["confidence"] = min(1.0, round(float(hypothesis.get("confidence") or 0.5) + 0.2, 2))
    if decision_norm == "reject":
        hypothesis["status"] = "rejected"
        hypothesis["permanently_blacklisted"] = False
        hypothesis["ruled_out_scope"] = scope or hypothesis.get("proposal") or "the tested scope only"
        hypothesis["revisit_conditions"] = "new_evidence, conditions_changed, previous_test_invalid, different_interpretation"
        failed = {
            "id": _next_id("f", state.get("failed_approaches") or []),
            "hypothesis_id": hypothesis_id,
            "strategy_family": hypothesis.get("strategy_family") or "",
            "description": hypothesis.get("proposal") or "",
            "scope": hypothesis["ruled_out_scope"],
            "evidence": list(evidence or []),
            "lesson": str(actual or ""),
            "permanently_blacklisted": False,
            "revisit_conditions": hypothesis["revisit_conditions"],
            "recorded_at": _now(),
        }
        state.setdefault("failed_approaches", []).append(failed)
    elif decision_norm in {"continue", "revise", "accept"}:
        hypothesis["status"] = "active"
    state["updated_at"] = _now()
    return copy.deepcopy(hypothesis)


def record_attempt(
    state: dict[str, Any],
    description: str,
    *,
    result: str = "failed",
    family: str = "",
    level: str | None = None,
    error_cause: str = "",
    progress: float | bool | None = None,
    evidence: list[str] | None = None,
    hypothesis_id: str = "",
    metrics: dict[str, Any] | None = None,
    changed_files: list[str] | None = None,
    interpretation: str = "",
    new_evidence: list[str] | None = None,
) -> dict[str, Any]:
    classification = classify_strategy(description, family=family, level=level)
    numeric_progress: float | None = None
    if isinstance(progress, bool):
        numeric_progress = 1.0 if progress else None
    elif isinstance(progress, (int, float)):
        numeric_progress = float(progress)
    attempt = {
        "id": _next_id("a", state["attempts"]),
        "description": str(description or "").strip(),
        "family": classification["family"],
        "level": classification["level"],
        "signature": classification["signature"],
        "result": _norm(result or "failed"),
        "error_cause": str(error_cause or ""),
        "progress": numeric_progress,
        "evidence": list(evidence or []),
        "hypothesis_id": hypothesis_id,
        "metrics": dict(metrics or {}),
        "changed_files": list(changed_files or []),
        "interpretation": interpretation,
        "new_evidence": list(new_evidence or []),
        "status": "observed",
        "recorded_at": _now(),
    }
    state["attempts"].append(attempt)
    state["updated_at"] = _now()
    assessment = assess_exploration(state)
    previous_mode = state.get("exploration_mode") or "NORMAL"
    state["exploration_mode"] = assessment["mode"]
    if previous_mode != assessment["mode"]:
        state.setdefault("transitions", []).append({"from": previous_mode, "to": assessment["mode"], "reason": assessment["reason"], "at": _now(), "trigger": "attempt"})
    return {"ok": True, "attempt": attempt, "classification": classification, "assessment": assessment}


def _forbidden_terms(constraint: str) -> list[str]:
    text = str(constraint or "")
    out: list[str] = []
    patterns = [
        r"(?i)\b(?:never|do not|don't|must not|mustn't|should not|shouldn't|avoid)\s+(?:use|using|using any|introduce|add|install)?\s*([A-Za-z0-9_.+-]+(?:\s+[A-Za-z0-9_.+-]+)?)",
        r"(?i)\bno\s+([A-Za-z0-9_.+-]+)\s+allowed\b",
        r"(?i)without\s+([A-Za-z0-9_.+-]+)",
        r"از\s+([^\s،,.;]+)\s+استفاده\s+نکن",
        r"هرگز\s+([^\s،,.;]+)\s+استفاده\s+نکن",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            term = match.group(1).strip().strip(".،,;")
            if term and _norm(term) not in {"change", "modify", "touch", "break", "add", "remove", "delete"}:
                out.append(term)
    return out


def check_strategy_against_constraints(state: dict[str, Any], strategy_description: str) -> dict[str, Any]:
    strategy = _norm(strategy_description)
    violations: list[str] = []
    checked = 0
    for constraint in state.get("hard_constraints") or []:
        checked += 1
        text = str(constraint.get("text") or "")
        for term in _forbidden_terms(text):
            if re.search(rf"(?<![\w]){re.escape(_norm(term))}(?![\w])", strategy):
                violations.append(f"{text} (detected forbidden term: {term})")
                break
    return {
        "ok": True,
        "allowed": not violations,
        "violations": violations,
        "hard_constraints_checked": checked,
        "note": "Hard constraints are non-negotiable; soft assumptions are revisable.",
    }


def record_contradiction(state: dict[str, Any], text: str, *, evidence: str = "", source: str = "") -> dict[str, Any]:
    item = {"id": _next_id("x", state.setdefault("contradictory_evidence", [])), "text": str(text or ""), "evidence": str(evidence or ""), "source": source, "addressed": False, "recorded_at": _now()}
    state["contradictory_evidence"].append(item)
    state["updated_at"] = _now()
    return item


def record_verified_limitation(state: dict[str, Any], text: str, *, evidence: list[str] | None = None, search_boundary: str = "") -> dict[str, Any]:
    errors: list[str] = []
    clean_text = str(text or "").strip()
    clean_evidence = [str(item).strip() for item in (evidence or []) if str(item).strip()]
    clean_boundary = str(search_boundary or "").strip()
    if not clean_text:
        errors.append("A concrete limitation description is required.")
    if not clean_evidence:
        errors.append("Explicit evidence is required for a verified limitation.")
    if not clean_boundary:
        errors.append("A clearly defined search boundary is required before claiming impossibility.")
    if errors:
        return {"ok": False, "recorded": False, "errors": errors}
    item = {"id": _next_id("lim", state.setdefault("verified_limitations", [])), "text": clean_text, "evidence": clean_evidence, "search_boundary": clean_boundary, "recorded_at": _now()}
    state["verified_limitations"].append(item)
    state["search_boundary"] = clean_boundary
    state["updated_at"] = _now()
    return {"ok": True, "recorded": True, "limitation": item}


def impossibility_assessment(state: dict[str, Any]) -> dict[str, Any]:
    limitations = state.get("verified_limitations") or []
    boundary = str(state.get("search_boundary") or "").strip()
    valid = [item for item in limitations if item.get("text") and item.get("evidence") and item.get("search_boundary")]
    if valid and boundary:
        text = "; ".join(str(item.get("text")) for item in valid)
        evidence = [str(ev) for item in valid for ev in (item.get("evidence") or [])]
        return {
            "ok": True,
            "can_conclude_impossible": True,
            "explanation": f"Verified limitation(s) support stopping: {text}. Search boundary: {boundary}",
            "constraints": [item.get("text") for item in valid],
            "evidence": evidence,
            "search_boundary": boundary,
            "missing_evidence": [],
            "valid_alternatives": [
                "Use a supported interface or capability within the verified environmental constraint, if one exists",
                "Ask the owner of the external constraint for the missing scope/permission/data",
                "Keep the original objective unchanged and document the exact blocked capability instead of fabricating success",
            ],
            "note": "A genuine verified limitation can stop unproductive experimentation; it is different from an unsupported impossibility guess.",
        }
    missing = ["an explicit verified limitation with evidence and a defined search boundary is missing"]
    if limitations and not boundary:
        missing.append("search boundary")
    for item in limitations:
        if not item.get("evidence"):
            missing.append(f"evidence for limitation: {item.get('text')}")
    for attempt in state.get("attempts") or []:
        if re.search(r"(?i)\bimpossible\b|cannot be done|no way exists|غیرممکن|نمی‌شود", f"{attempt.get('description')} {attempt.get('error_cause')}"):
            missing.append("the impossibility claim was not backed by a verified constraint; it is only a failed attempt")
            break
    return {
        "ok": True,
        "can_conclude_impossible": False,
        "explanation": "Repeated failures or a single failed strategy do not prove the objective is impossible.",
        "constraints": [],
        "evidence": [],
        "search_boundary": boundary,
        "missing_evidence": list(dict.fromkeys(missing)),
        "valid_alternatives": list(state.get("unexplored_alternatives") or [])[:8],
        "note": "Recover excluded possibilities and define a search boundary before any impossibility claim.",
    }


def _attempts_text(state: dict[str, Any]) -> str:
    return " ".join(f"{a.get('description')} {a.get('error_cause')} {a.get('status')}" for a in state.get("attempts") or []).lower()


def assess_exploration(state: dict[str, Any]) -> dict[str, Any]:
    attempts: list[dict[str, Any]] = list(state.get("attempts") or [])
    recent = attempts[-6:]
    signals: list[dict[str, Any]] = []
    weight = 0.0
    verified = [item for item in (state.get("verified_limitations") or []) if item.get("text") and item.get("evidence") and item.get("search_boundary")]
    boundary_ok = bool(state.get("search_boundary"))
    # Progress signal: only real numeric improvement counts; varied strategy levels keep exploration productive.
    progress_vals = [a.get("progress") for a in attempts if isinstance(a.get("progress"), (int, float)) and not isinstance(a.get("progress"), bool)]
    progress_improved = len(progress_vals) >= 2 and progress_vals[-1] > progress_vals[0] + 0.05
    failed_recent = [a for a in recent if _norm(a.get("result")) in {"failed", "error", "partial", "not_reached", "timeout"}]
    families: Counter[str] = Counter(a.get("family") for a in failed_recent if a.get("family"))
    top_family, top_count = families.most_common(1)[0] if families else ("", 0)
    same_error_count = 0
    if failed_recent:
        normalized_causes = [_norm(a.get("error_cause")) for a in failed_recent]
        same_error_count = max((normalized_causes.count(c) for c in normalized_causes if c), default=0)
    near_same = 0
    for idx, a in enumerate(failed_recent):
        for b in failed_recent[idx + 1 :]:
            if strategy_similarity(a, b) >= 0.6:
                near_same += 1
    param_recent = [a for a in failed_recent if a.get("level") == "parameter"]
    recent_levels = {a.get("level") for a in failed_recent}

    if top_count >= 3 or near_same >= 3:
        signals.append({"id": "strategy_repetition", "label": "Repeated attempts stay in the same strategy family", "evidence": f"family={top_family or 'similar'}, count={max(top_count, near_same)}"})
        weight += 2.0
    if len(param_recent) >= 3 and not progress_improved:
        signals.append({"id": "parameter_only_variation", "label": "Multiple attempts only tune parameters within one strategy", "evidence": f"{len(param_recent)} parameter-level attempts in recent history"})
        weight += 2.0
    if len(failed_recent) >= 3 and not progress_improved:
        signals.append({"id": "no_meaningful_progress", "label": "Repeated attempts show no measured progress", "evidence": f"{len(failed_recent)} failed/partial recent attempts without improving progress metric"})
        weight += 1.0
    if same_error_count >= 3 and not progress_improved:
        signals.append({"id": "same_failure_loop", "label": "Same failure cause repeats", "evidence": f"same error cause appeared {same_error_count} times"})
        weight += 1.0
    if len(failed_recent) >= 3 and recent_levels and recent_levels <= {"parameter", "tactical"} and not progress_improved:
        signals.append({"id": "local_variation_only", "label": "Only local/parameter variations were tried; architecture-level alternatives remain untested", "evidence": f"levels tried: {', '.join(sorted(level for level in recent_levels if level))}"})
        weight += 2.0
    narrowed = state.get("search_space_narrowed") or []
    if narrowed and not progress_improved:
        signals.append({"id": "shrinking_search_space", "label": "Search space was narrowed without sufficient justification", "evidence": "; ".join(str(x) for x in narrowed[:3])})
        weight += 1.5
    contradictions = [c for c in (state.get("contradictory_evidence") or []) if not c.get("addressed")]
    if contradictions:
        addressed = any("addressed_contradiction" in (a.get("evidence") or []) or "addressed contradiction" in " ".join(a.get("evidence") or []).lower() for a in attempts[-3:])
        if not addressed and not progress_improved:
            signals.append({"id": "ignored_contradiction", "label": "Contradictory evidence has not been addressed", "evidence": "; ".join(str(c.get("text")) for c in contradictions[:2])})
            weight += 1.5
    rejected_hyps = {h.get("id"): h for h in state.get("hypotheses") or [] if h.get("decision") == "reject"}
    for attempt in attempts[-4:]:
        hyp = rejected_hyps.get(attempt.get("hypothesis_id"))
        if hyp and not attempt.get("new_evidence"):
            signals.append({"id": "rejected_hypothesis_reuse_without_new_evidence", "label": "Previously rejected hypothesis reused without new evidence", "evidence": f"hypothesis={hyp.get('id')}, attempt={attempt.get('id')}"})
            weight += 1.5
            break
    impossible_mentions = [a for a in attempts if re.search(r"(?i)\bimpossible\b|cannot be done|no way exists|غیرممکن|نمی‌شود", f"{a.get('description')} {a.get('error_cause')}")]
    if impossible_mentions and not (verified and boundary_ok):
        signals.append({"id": "unsupported_impossibility", "label": "Impossibility was claimed without a verified limitation and search boundary", "evidence": impossible_mentions[-1].get("description", "")[:160]})
        weight += 2.0
    if state.get("blockers") and not progress_improved and len(failed_recent) >= 2:
        signals.append({"id": "persistent_blocker", "label": "Blocker persists across attempts", "evidence": "; ".join(str(b) for b in state.get("blockers")[:2])})
        weight += 1.0

    productive = bool(progress_improved and not any(s["id"] in {"unsupported_impossibility", "rejected_hypothesis_reuse_without_new_evidence"} for s in signals))
    # Genuinely different strategy levels with no repeated focus are productive exploration, not fixation.
    genuine_levels = {a.get("level") for a in recent if a.get("level") in {"method", "architectural", "conceptual", "problem_reformulation", "independent_alternative"}}
    if not signals and len(genuine_levels) >= 2:
        productive = True
    if productive and progress_improved:
        signals = [s for s in signals if s["id"] in {"unsupported_impossibility", "rejected_hypothesis_reuse_without_new_evidence"}]
        weight = sum(2.0 for s in signals)
    fixation = bool(signals) and weight >= 2.0 and not productive
    severity = round(min(1.0, weight / 6.0), 2)
    if verified and boundary_ok:
        mode = "ESCALATION"
        reason = "A verified external/technical limitation with a defined search boundary supports escalation instead of repeating experiments."
    elif fixation:
        mode = "RESET" if weight >= 4.0 else "DIVERGENT"
        reason = "Fixation signals exceed the contextual threshold; change the approach and run independent reasoning." if mode == "RESET" else "Unproductive similarity or unsupported conclusion detected; broaden strategy families before continuing."
    elif productive:
        mode = "NORMAL"
        reason = "Work is making measurable or genuinely diverse progress; continue efficiently without an unnecessary reset."
    elif state.get("selected_strategy"):
        mode = "CONVERGENT"
        reason = "Evidence supports converging on the selected strategy while still honoring hard constraints."
    elif any(h.get("decision") == "open" for h in state.get("hypotheses") or []) and len(state.get("hypotheses") or []) >= 2:
        mode = "EXPERIMENTAL"
        reason = "Several open hypotheses need a discriminating experiment."
    elif state.get("unexplored_alternatives") or contradictions:
        mode = "DIVERGENT"
        reason = "Unexplored alternatives or unresolved contradictory evidence justify broader exploration."
    else:
        mode = "NORMAL"
        reason = "No fixation signal detected; continue the current approach while tracking evidence."
    recommended: list[str] = []
    if mode == "ESCALATION":
        recommended = ["Stop repeating the blocked approach.", "Explain the verified limitation, evidence and search boundary.", "Offer valid alternatives within permitted boundaries."]
    elif mode == "RESET":
        recommended = ["Set aside the current preferred strategy.", "Reconstruct the problem from the original objective and hard constraints.", "Generate genuinely different strategy families and test the highest-information one."]
    elif mode == "DIVERGENT":
        recommended = ["Generate alternatives that differ in strategy family, not only parameters.", "Reassess unverified assumptions and contradictory evidence."]
    elif mode == "EXPERIMENTAL":
        recommended = ["Design a controlled experiment that distinguishes open hypotheses.", "Record expected vs actual observations and update confidence."]
    elif mode == "CONVERGENT":
        recommended = ["Compare the strongest alternatives and verify the selected approach against hard constraints."]
    else:
        recommended = ["Continue the productive strategy; capture evidence and avoid unnecessary resets."]
    return {
        "ok": True,
        "mode": mode,
        "fixation_detected": fixation,
        "severity": severity,
        "score": round(weight, 2),
        "signals": signals,
        "productive": productive,
        "progress_improved": progress_improved,
        "strategy_levels_recent": sorted(level for level in recent_levels if level),
        "recommended_actions": recommended,
        "reason": reason,
        "note": "Mode transitions are contextual (repetition, progress, evidence, constraints), not a fixed retry counter.",
    }


def multi_perspective(state: dict[str, Any], limit: int = 6) -> list[dict[str, Any]]:
    objective = str(state.get("original_objective") or "")
    domain = str(state.get("domain") or "general")
    catalog = [
        {
            "name": "First-principles reconstruction", "lens": "first_principles", "strategy_level": "conceptual",
            "hypothesis": "Re-derive what must be true from the original objective and verified facts only.",
            "first_experiment": "List verified facts vs assumptions, then test the assumption doing the most work.",
        },
        {
            "name": "Conventional engineering approach", "lens": "conventional_engineering", "strategy_level": "method",
            "hypothesis": "A simpler established method may solve the real problem without the current complexity.",
            "first_experiment": "Prototype the smallest conventional solution in an isolated branch/test.",
        },
        {
            "name": "Alternative architecture", "lens": "architecture", "strategy_level": "architectural",
            "hypothesis": "The current architecture or component boundary may be the blocker; changing it could remove the failure mode.",
            "first_experiment": "Map dependencies and prototype the smallest alternative boundary without touching production data.",
        },
        {
            "name": "Simplified solution", "lens": "simplified", "strategy_level": "method",
            "hypothesis": "Reducing the problem to a smaller core case can reveal a valid simpler path.",
            "first_experiment": "Solve one minimal representative case and compare its behavior with the full objective.",
        },
        {
            "name": "Experimental hypothesis", "lens": "experimental", "strategy_level": "architectural",
            "hypothesis": "A discriminating experiment can separate competing explanations instead of extending one approach.",
            "first_experiment": "Design a high-information, low-cost experiment with explicit expected observations.",
        },
        {
            "name": "Research-driven comparison", "lens": "research", "strategy_level": "method",
            "hypothesis": "Existing documented approaches or open-source implementations may show a proven alternative.",
            "first_experiment": "Compare two alternative methods from primary documentation and reproduce the smallest probe.",
        },
        {
            "name": "Constraint relaxation analysis", "lens": "constraints", "strategy_level": "conceptual",
            "hypothesis": "An assumption may be acting as a fake hard constraint; only true hard constraints must remain fixed.",
            "first_experiment": "Classify each constraint as user/legal/proven vs agent-generated assumption and test the softest one.",
            "requires_constraint_review": True,
        },
        {
            "name": "Failure-oriented adversarial review", "lens": "adversarial", "strategy_level": "architectural",
            "hypothesis": "Assume the current solution is wrong and look for the failure it cannot explain.",
            "first_experiment": "Try to falsify the preferred explanation with a targeted edge-case experiment.",
        },
        {
            "name": "Independent from-scratch alternative", "lens": "independent_scratch", "strategy_level": "independent_alternative",
            "hypothesis": "A solution designed without anchoring on prior attempts may take a different path.",
            "first_experiment": "Sketch an independent approach from the original objective before comparing with previous attempts.",
        },
        {
            "name": "Cross-domain analogy", "lens": "cross_domain", "strategy_level": "conceptual",
            "hypothesis": "A known pattern from another domain may map onto the actual bottleneck.",
            "first_experiment": "Pick one structural analogy and test whether its mechanism predicts an observable result here.",
        },
        {
            "name": "Independent expert review", "lens": "independent_expert", "strategy_level": "independent_alternative",
            "hypothesis": "An independent expert would question the shared assumption and choose a different starting point.",
            "first_experiment": "Write the problem brief without prior attempts and compare the independent recommendation.",
        },
    ]
    allowed: list[dict[str, Any]] = []
    for item in catalog:
        check = check_strategy_against_constraints(state, f"{item['hypothesis']} {item['first_experiment']}")
        if not check["allowed"]:
            item = {**item, "constraint_note": "Must be revised to respect hard constraints.", "violations": check["violations"]}
        item = {**item, "domain": domain, "objective_anchor": objective[:200]}
        allowed.append(item)
        if len(allowed) >= max(3, int(limit)):
            break
    return allowed


def generate_reset_brief(state: dict[str, Any]) -> dict[str, Any]:
    assessment = assess_exploration(state)
    previous_mode = str(state.get("exploration_mode") or "NORMAL")
    target_mode = assessment["mode"]
    stop = impossibility_assessment(state)
    verified_facts: list[str] = []
    for attempt in state.get("attempts") or []:
        for ev in attempt.get("evidence") or []:
            if ev not in verified_facts:
                verified_facts.append(str(ev))
    for hyp in state.get("hypotheses") or []:
        for ev in hyp.get("supporting_evidence") or []:
            if ev not in verified_facts:
                verified_facts.append(str(ev))
    assumptions = [item.get("text") for item in state.get("soft_assumptions") or [] if not item.get("rejected")]
    hard_constraints = [item.get("text") for item in state.get("hard_constraints") or []]
    recovered = list(state.get("unexplored_alternatives") or [])
    for item in state.get("failed_approaches") or []:
        text = f"{item.get('description')} (scope-limited failure: {item.get('scope')}; revisit when: {item.get('revisit_conditions')})"
        if text not in recovered:
            recovered.append(text)
    perspectives = multi_perspective(state)
    questions = [
        "What if my initial interpretation was wrong?",
        "What am I assuming without evidence?",
        "Which important possibility have I excluded?",
        "What would I do if I had never seen my previous attempts?",
        "Is the current architecture itself preventing success?",
        "Am I solving the actual problem or repeatedly solving a simplified version?",
        "What evidence would falsify my current preferred explanation?",
        "What approach would an independent expert consider?",
    ]
    brief: dict[str, Any] = {
        "ok": True,
        "independent_reasoning": True,
        "preferred_strategy_set_aside": True,
        "original_objective": state.get("original_objective"),
        "hard_constraints": [{"text": item.get("text"), "source": item.get("source"), "hard": True} for item in state.get("hard_constraints") or []],
        "constraint_texts": hard_constraints,
        "assumptions_reconsider": [item for item in state.get("soft_assumptions") or [] if not item.get("rejected")],
        "verified_facts": verified_facts[:30],
        "assumptions": assumptions,
        "current_interpretation": state.get("current_interpretation"),
        "recovered_possibilities": recovered[:20],
        "questions": questions,
        "perspectives": perspectives,
        "strategy_families": sorted({item["strategy_level"] for item in perspectives}),
        "stop_condition": {"can_stop": bool(stop.get("can_conclude_impossible")), "assessment": stop},
        "valid_alternatives": stop.get("valid_alternatives") or [],
        "signals": assessment["signals"],
        "mode_transition": {"from": previous_mode, "to": target_mode, "reason": assessment["reason"], "at": _now()},
        "next_experiments": [item["first_experiment"] for item in perspectives[:3]],
        "note": "This is an independent reasoning pass: reconstruct from the user's objective and verified evidence; agent assumptions are revisable, hard constraints stay fixed.",
    }
    state.setdefault("transitions", []).append({"from": previous_mode, "to": target_mode, "reason": assessment["reason"], "at": brief["mode_transition"]["at"], "trigger": "reset_brief"})
    state["exploration_mode"] = target_mode
    state["updated_at"] = _now()
    return brief


def revisit_strategy(
    state: dict[str, Any],
    target_id: str,
    *,
    reason: str = "",
    new_evidence: list[str] | None = None,
    conditions_changed: str = "",
    confidence: float | None = None,
) -> dict[str, Any]:
    attempt = next((item for item in state.get("attempts") or [] if item.get("id") == target_id), None)
    if not attempt:
        raise KeyError(f"Attempt not found: {target_id}")
    evidence = [str(item) for item in (new_evidence or []) if str(item).strip()]
    reason_norm = _norm(reason)
    supported_basis = (
        (reason_norm in {"new_evidence", "new evidence"} and bool(evidence))
        or (reason_norm in {"conditions_changed", "conditions changed"} and bool(str(conditions_changed or "").strip()))
        or reason_norm in {"previous_test_invalid", "previous test invalid", "different_interpretation", "different interpretation", "implementation_was_wrong", "implementation was wrong"}
    )
    if not supported_basis:
        return {
            "ok": False,
            "reopened": False,
            "permanently_blacklisted": False,
            "error": "Revisit requires new evidence, changed conditions, an invalid previous test, or a different interpretation; a failed attempt alone is not a permanent ban.",
        }
    hypothesis = next((item for item in state.get("hypotheses") or [] if item.get("id") == attempt.get("hypothesis_id")), None)
    old_confidence = float(hypothesis.get("confidence") or 0.5) if hypothesis else 0.5
    new_confidence = max(0.05, min(1.0, float(confidence))) if confidence is not None else min(1.0, round(old_confidence + 0.25, 2))
    attempt["status"] = "reopened"
    attempt["reopened_at"] = _now()
    attempt["reopen_reason"] = reason
    attempt["reopen_evidence"] = evidence
    if hypothesis:
        hypothesis["decision"] = "reopened"
        hypothesis["status"] = "open"
        hypothesis["confidence"] = new_confidence
        hypothesis["reopened_at"] = _now()
        hypothesis["revisit_reason"] = reason
        hypothesis["revisit_evidence"] = evidence
    state["failed_approaches"] = [item for item in state.get("failed_approaches") or [] if item.get("hypothesis_id") != (hypothesis or {}).get("id")]
    record = {
        "attempt_id": target_id,
        "hypothesis_id": (hypothesis or {}).get("id", ""),
        "reason": reason,
        "new_evidence": evidence,
        "conditions_changed": conditions_changed,
        "reopened_at": _now(),
        "confidence_before": old_confidence,
        "confidence_after": new_confidence,
        "permanently_blacklisted": False,
    }
    state.setdefault("reopened_approaches", []).append(record)
    state["updated_at"] = _now()
    return {
        "ok": True,
        "reopened": True,
        "permanently_blacklisted": False,
        "confidence": new_confidence,
        "previous_confidence": old_confidence,
        "scope_was": (hypothesis or {}).get("ruled_out_scope", ""),
        "revisit": record,
        "note": "The previous failure remains useful evidence scoped to its tested conditions; it does not blacklist the whole family.",
    }


def aeaf_dir(project_path: str | Path) -> Path:
    return safe_project_state_path(project_path, "aeaf")


def save_state(project_path: str | Path, state: dict[str, Any], task_id: str | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    tid = _slug(task_id or state.get("task_id") or "default")
    state["task_id"] = tid
    state["updated_at"] = _now()
    folder = aeaf_dir(project)
    folder.mkdir(parents=True, exist_ok=True)
    path = safe_neuroforge_path(folder / f"{tid}.json")
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    safe_neuroforge_path(folder / "latest.json").write_text(json.dumps({"task_id": tid, "path": str(path), "updated_at": state["updated_at"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "task_id": tid, "path": str(path), "project": str(project)}


def load_state(project_path: str | Path, task_id: str = "default") -> dict[str, Any]:
    folder = aeaf_dir(project_path)
    if task_id in {"latest", ""}:
        latest = load_latest_state(project_path)
        if latest is None:
            raise FileNotFoundError("No AEAF exploration state found.")
        return latest
    path = safe_neuroforge_path(folder / f"{_slug(task_id)}.json")
    if not path.is_file():
        raise FileNotFoundError(f"AEAF exploration state not found: {task_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_latest_state(project_path: str | Path) -> dict[str, Any] | None:
    folder = aeaf_dir(project_path)
    pointer = safe_neuroforge_path(folder / "latest.json")
    if pointer.is_file():
        try:
            data = json.loads(pointer.read_text(encoding="utf-8"))
            candidate = Path(str(data.get("path") or ""))
            try:
                candidate.resolve(strict=False).relative_to(folder.resolve())
                path = safe_neuroforge_path(candidate)
            except (OSError, RuntimeError, ValueError):
                path = safe_neuroforge_path(folder / f"{_slug(str(data.get('task_id') or 'default'))}.json")
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    files = sorted(folder.glob("*.json")) if folder.is_dir() else []
    files = [p for p in files if p.name != "latest.json"]
    if not files:
        return None
    try:
        return json.loads(safe_neuroforge_path(max(files, key=lambda p: p.stat().st_mtime)).read_text(encoding="utf-8"))
    except Exception:
        return None


def planner_advice(project_path: str | Path, request: str, mode: str | None = None) -> dict[str, Any]:
    state = load_latest_state(project_path)
    text = _norm(request)
    stagnation_words = ("stuck", "repeated", "again", "still failing", "same error", "impossible", "try alternative", "alternative approach", "anti-fixation", "continue", "reset", "explore")
    persian = ("گیر", "تکرار", "دوباره", "ادامه", "راه جایگزین", "بن‌بست", "نمی‌شود", "توقف")
    looks_stuck = any(word in text for word in (*stagnation_words, *persian))
    base: dict[str, Any] = {
        "available": True,
        "state_loaded": False,
        "mode": "NORMAL",
        "fixation_detected": False,
        "signals": [],
        "recommended_actions": ["Track attempts as strategies/hypotheses; escalate only with evidence."],
        "apply": False,
        "reason": "No active stagnation signal; NORMAL exploration continues.",
    }
    if state:
        objective_tokens = {t for t in _tokenize(str(state.get("original_objective") or "")) if len(t) >= 3 and t not in STOPWORDS}
        request_tokens = {t for t in _tokenize(text) if len(t) >= 3 and t not in STOPWORDS}
        overlap = len(objective_tokens & request_tokens) / max(1, len(objective_tokens)) if objective_tokens else 0.0
        relevant = looks_stuck or overlap >= 0.25
        if relevant:
            assessment = assess_exploration(state)
            base.update({
                "state_loaded": True,
                "state_id": state.get("task_id"),
                "mode": assessment["mode"],
                "fixation_detected": assessment["fixation_detected"],
                "severity": assessment["severity"],
                "signals": assessment["signals"],
                "recommended_actions": assessment["recommended_actions"],
                "reason": assessment["reason"],
                "apply": bool(assessment["fixation_detected"] or assessment["mode"] in {"RESET", "DIVERGENT", "ESCALATION", "EXPERIMENTAL"}),
                "original_objective": state.get("original_objective"),
                "hard_constraints": [item.get("text") for item in state.get("hard_constraints") or []],
            })
            if assessment["fixation_detected"] or assessment["mode"] in {"RESET", "DIVERGENT", "ESCALATION"}:
                base["reset_brief"] = generate_reset_brief(state)
            return base
    if looks_stuck:
        base.update({
            "mode": "DIVERGENT",
            "apply": True,
            "recommended_actions": ["Generate genuinely different strategy families before another attempt.", "Reassess assumptions and record hypotheses/experiments with AEAF."],
            "reason": "Request language signals stagnation or repeated attempts; broaden strategy families instead of repeating one approach.",
        })
    return base
