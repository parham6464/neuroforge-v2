"""Capability A · Engineering Observability & Evaluation.

Append-only execution ledger under .neuroforge/obs/ledger.jsonl. Records real check
results, decisions, assumptions, attempts and claims, evaluates outcomes only from
executed evidence, detects recurring failure patterns and reconstructs execution
timelines. Self-reported success is never accepted as proof; deterministic replay is
not promised for external/nondeterministic services.
"""
from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .nfutil import append_jsonl, now, read_jsonl, redact, write_json


def _ledger(project: Path) -> Path:
    return project / ".neuroforge" / "obs" / "ledger.jsonl"


def _event_id() -> str:
    # Full UUID entropy keeps event identifiers collision-resistant at ledger scale.
    return "evt-" + uuid.uuid4().hex


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value, 4000)
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value[:200]]
    return value


def load_events(project: str | Path) -> list[dict[str, Any]]:
    project = Path(project).expanduser().resolve()
    return read_jsonl(_ledger(project), limit=10000)


def _record_event(project: str | Path, kind: str, data: dict[str, Any]) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    ts = now()
    event = {"id": _event_id(), "ts": ts, "kind": str(kind), "data": _clean({k: v for k, v in data.items() if v is not None})}
    append_jsonl(_ledger(project), event)
    return {"ok": True, "event": event, "ledger": str(_ledger(project))}


def record_event(project: str | Path, kind: str, **data: Any) -> dict[str, Any]:
    if str(kind) in {"verify.result", "claim"}:
        return {"ok": False, "error": "reserved_event_kind", "kind": str(kind)}
    return _record_event(project, kind, data)


def _record_verify(project: str | Path, verify_payload: dict[str, Any], *, source: str) -> dict[str, Any]:
    gate_payload = verify_payload.get("gate")
    gate = gate_payload if isinstance(gate_payload, dict) else {}
    checks_payload = verify_payload.get("checks")
    checks = checks_payload if isinstance(checks_payload, list) else []
    findings_payload = verify_payload.get("findings")
    findings = findings_payload if isinstance(findings_payload, list) else []
    return _record_event(project, "verify.result", {
        "label": verify_payload.get("label"),
        "status": verify_payload.get("status"),
        "gate": gate.get("status"),
        "summary": gate.get("summary"),
        "checks": [{"name": item.get("name"), "required": item.get("required"), "status": item.get("status"), "reason": item.get("reason")} for item in checks if isinstance(item, dict)],
        "findings_count": len(findings),
        "evidence_file": verify_payload.get("evidence_file", ""),
        "duration_ms": verify_payload.get("duration_ms"),
        "source": source,
    })


def record_verify(project: str | Path, verify_payload: dict[str, Any]) -> dict[str, Any]:
    """Record an externally supplied verification assertion; never mark it as runner-trusted."""
    return _record_verify(project, verify_payload, source="external_assertion")


def _record_trusted_verify(project: str | Path, verify_payload: dict[str, Any]) -> dict[str, Any]:
    """Internal entry point used only by the NeuroForge verify runner."""
    return _record_verify(project, verify_payload, source="neuroforge.verify.run")


def record_decision(project: str | Path, decision: str, *, assumptions: list[str] | None = None, evidence: list[str] | None = None, task: str = "") -> dict[str, Any]:
    return record_event(project, "decision", decision=decision, assumptions=assumptions or [], evidence=evidence or [], task=task)


def record_attempt(project: str | Path, task: str, approach: str, outcome: str, *, family: str = "", evidence: str = "") -> dict[str, Any]:
    return record_event(project, "attempt", task=task, approach=approach, outcome=str(outcome).lower(), family=family or approach, evidence=evidence)


def record_claim(project: str | Path, task: str, claim: str, *, evidence_refs: list[str] | None = None, verified: bool = False) -> dict[str, Any]:
    return _record_event(project, "claim", {"task": task, "claim": claim, "evidence_refs": evidence_refs or [], "claimed_verified": bool(verified)})


def _verify_events(events: list[dict[str, Any]], run_id: str | None = None) -> list[dict[str, Any]]:
    out = [e for e in events if e.get("kind") == "verify.result"]
    if run_id:
        out = [e for e in out if run_id in {str(e.get("id")), str(e.get("data", {}).get("label")), str(e.get("data", {}).get("evidence_file"))}]
    return out


def evaluate(project: str | Path, run_id: str | None = None) -> dict[str, Any]:
    events = load_events(project)
    all_verifies = _verify_events(events, run_id)
    verifies = [event for event in all_verifies if (event.get("data") or {}).get("source") == "neuroforge.verify.run"]
    external_assertions = len(all_verifies) - len(verifies)
    if not verifies:
        return {
            "ok": True, "domain": "Observability", "evaluation": "UNVERIFIED", "verified": False,
            "reason": "No trusted NeuroForge verify.run execution exists in the ledger. External verification assertions are not proof.",
            "external_verification_assertions": external_assertions,
            "dimensions": {}, "evidence_refs": [], "limitations": ["Nothing has been executed/recorded yet."],
        }
    event = verifies[-1]
    data = event.get("data") or {}
    checks = {c.get("name"): c for c in data.get("checks") or []}
    dims: dict[str, Any] = {}

    def dim(name: str, dimension: str, check_name: str) -> None:
        check = checks.get(check_name)
        if not check:
            dims[name] = {"status": "UNVERIFIED", "dimension": dimension, "reason": "check not executed"}
            return
        st = check.get("status")
        dims[name] = {
            "status": {"passed": "VERIFIED", "failed": "FAILED"}.get(st, "PARTIALLY_VERIFIED" if st == "skipped" else "UNVERIFIED"),
            "dimension": dimension, "check": check_name, "check_status": st, "required": bool(check.get("required")), "reason": check.get("reason", ""),
        }

    dim("functional_correctness", "Correctness", "tests")
    dim("security_implications", "Security", "static_security_scan")
    dim("scope_integrity", "Scope discipline", "scope_audit")
    dim("lint_quality", "Static quality", "lint")
    dim("runtime_smoke", "Runtime behavior", "url_smoke")
    dim("product_readiness", "Product readiness", "product_readiness_audit")
    required = [c for c in data.get("checks") or [] if c.get("required")]
    failed_required = [c.get("name") for c in required if c.get("status") == "failed"]
    incomplete_required = [c.get("name") for c in required if c.get("status") not in {"passed", "failed"}]
    executed = [c for c in required if c.get("status") == "passed"]
    gate_status = data.get("gate") or data.get("status") or "UNKNOWN"
    if gate_status == "FAIL" or failed_required:
        evaluation = "FAILED"
    elif gate_status == "PASS" and required and not incomplete_required:
        evaluation = "VERIFIED"
    elif executed:
        evaluation = "PARTIALLY_VERIFIED"
    else:
        evaluation = "UNVERIFIED"
    return {
        "ok": True, "domain": "Observability", "run_id": event.get("id"), "source_event": event.get("id"),
        "evaluated_at": event.get("ts"), "gate_status": gate_status, "evaluation": evaluation,
        "verified": evaluation == "VERIFIED", "dimensions": dims, "external_verification_assertions": external_assertions,
        "satisfied_requirements": [c.get("name") for c in required if c.get("status") == "passed"],
        "failed_requirements": failed_required, "not_verified_requirements": incomplete_required,
        "evidence_refs": [data.get("evidence_file")] if data.get("evidence_file") else [],
        "limitations": ["Evaluation uses only recorded check outcomes; tests can be wrong or incomplete and browser checks are smoke unless a real browser audit was run.", "No claim of verification is made for checks that were skipped or not run."],
    }


def detect_patterns(project: str | Path) -> dict[str, Any]:
    events = load_events(project)
    all_verifies = _verify_events(events)
    verifies = [e for e in all_verifies if (e.get("data") or {}).get("source") == "neuroforge.verify.run"]
    external_verifies = [e for e in all_verifies if (e.get("data") or {}).get("source") != "neuroforge.verify.run"]
    attempts = [e for e in events if e.get("kind") == "attempt"]
    claims = [e for e in events if e.get("kind") == "claim"]
    patterns: list[dict[str, Any]] = []
    if external_verifies:
        patterns.append({"kind": "untrusted_verification_assertion", "subject": "verify", "count": len(external_verifies), "severity": "high", "evidence": "Verification results were submitted as assertions rather than produced by neuroforge.verify.run."})
    failed_checks = Counter()
    failed_labels = Counter()
    for e in verifies:
        d = e.get("data") or {}
        for c in d.get("checks") or []:
            if c.get("status") == "failed":
                failed_checks[str(c.get("name"))] += 1
        if (d.get("gate") or d.get("status")) == "FAIL":
            failed_labels[str(d.get("label") or "verify")] += 1
    for name, count in failed_checks.items():
        if count >= 2:
            patterns.append({"kind": "repeated_failed_check", "subject": name, "count": count, "severity": "high" if name in {"tests", "static_security_scan"} else "medium", "evidence": f"{name} failed in {count} verify runs"})
    for label, count in failed_labels.items():
        if count >= 2:
            patterns.append({"kind": "recurring_regression_area", "subject": label, "count": count, "severity": "medium", "evidence": f"gate FAIL recorded {count} times for label {label}"})
    by_family: dict[str, Counter] = defaultdict(Counter)
    by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in attempts:
        d = e.get("data") or {}
        by_family[str(d.get("family") or d.get("approach"))][str(d.get("outcome"))] += 1
        by_task[str(d.get("task") or "default")].append(d)
    for family, outcomes in by_family.items():
        if outcomes.get("failed", 0) >= 2:
            patterns.append({"kind": "repeated_unsuccessful_approach", "subject": family, "count": outcomes["failed"], "severity": "medium", "evidence": f"approach family '{family}' failed {outcomes['failed']} times"})
    for task, items in by_task.items():
        fails = sum(1 for i in items if i.get("outcome") == "failed")
        if fails >= 3 and not any(i.get("outcome") == "success" for i in items):
            patterns.append({"kind": "excessive_retries", "subject": task, "count": fails, "severity": "medium", "evidence": f"task '{task}' failed {fails} attempts without success"})
    event_positions = {str(event.get("id") or ""): index for index, event in enumerate(events)}
    passed_evidence: dict[str, dict[str, Any]] = {}
    for event in verifies:
        data = event.get("data") or {}
        if data.get("gate") != "PASS" or data.get("status") != "PASS":
            continue
        event_id = str(event.get("id") or "")
        if event_id:
            passed_evidence[event_id] = event
        evidence_file = str(data.get("evidence_file") or "")
        if evidence_file:
            passed_evidence[evidence_file] = event
    false_claims: list[dict[str, Any]] = []
    claims_without_evidence = 0
    claims_with_unmatched_evidence = 0
    for event in claims:
        data = event.get("data") or {}
        if not data.get("claimed_verified"):
            continue
        refs = [str(ref).strip() for ref in data.get("evidence_refs") or [] if str(ref).strip()]
        reason = ""
        if not refs:
            claims_without_evidence += 1
            reason = "claimed verified without evidence references"
        else:
            matched = [passed_evidence[ref] for ref in refs if ref in passed_evidence]
            claim_position = event_positions.get(str(event.get("id") or ""), -1)
            prior_matches = [
                item for item in matched
                if event_positions.get(str(item.get("id") or ""), len(events)) < claim_position
            ]
            if not prior_matches:
                claims_with_unmatched_evidence += 1
                reason = (
                    "evidence references do not match a prior recorded PASS verification event"
                    if not matched else "referenced PASS verification evidence was recorded after the claim"
                )
        if reason:
            false_claims.append({
                "event": event.get("id"), "task": data.get("task"),
                "claim": redact(str(data.get("claim") or ""), 160), "reason": reason,
            })
    for item in false_claims:
        patterns.append({"kind": "false_completion_claim", "subject": item["task"], "count": 1, "severity": "high", "evidence": item["reason"], "claim_event": item["event"]})
    scope_failures = 0
    for e in verifies:
        for c in (e.get("data") or {}).get("checks") or []:
            if c.get("name") == "scope_audit" and c.get("status") == "failed":
                scope_failures += 1
    if scope_failures:
        patterns.append({"kind": "unnecessary_or_out_of_scope_changes", "subject": "scope_audit", "count": scope_failures, "severity": "medium", "evidence": f"PESM scope audit failed {scope_failures} time(s)"})
    incomplete = sum(1 for e in verifies if (e.get("data") or {}).get("gate") == "INCOMPLETE")
    if incomplete >= 2:
        patterns.append({"kind": "incomplete_verification", "subject": "verify", "count": incomplete, "severity": "medium", "evidence": f"{incomplete} verify runs ended INCOMPLETE (required checks missing/skipped)"})
    return {"ok": True, "domain": "Observability", "events": len(events), "verify_runs": len(verifies), "external_verification_assertions": len(external_verifies), "attempts": len(attempts), "claims": len(claims), "claims_without_evidence": claims_without_evidence, "claims_with_unmatched_evidence": claims_with_unmatched_evidence, "pattern_count": len(patterns), "patterns": patterns, "note": "Claims marked verified are checked against an earlier recorded PASS verify event ID or exact evidence-file reference. This establishes provenance, not semantic coverage; absence of a pattern is not proof of good practice."}


def _window_through_event(events: list[dict[str, Any]], anchor: dict[str, Any], limit: int = 40) -> list[dict[str, Any]]:
    anchor_id = str(anchor.get("id") or "")
    anchor_index = next(
        (index for index in range(len(events) - 1, -1, -1) if str(events[index].get("id") or "") == anchor_id),
        None,
    )
    if anchor_index is None:
        return events[-limit:]
    return events[max(0, anchor_index - limit + 1):anchor_index + 1]


def replay(project: str | Path, run_id: str | None = None) -> dict[str, Any]:
    events = load_events(project)
    if run_id:
        verifies = _verify_events(events, run_id)
        if verifies:
            anchor = verifies[-1]
            anchor_ts = anchor["ts"]
            window = [e for e in events if e.get("ts", "") <= anchor_ts][-40:]
        else:
            window = [e for e in events if run_id in {str(e.get("id")), str((e.get("data") or {}).get("task") or "")}]
    else:
        verifies = _verify_events(events)
        if verifies:
            anchor_ts = verifies[-1]["ts"]
            window = [e for e in events if e.get("ts", "") <= anchor_ts][-40:]
        else:
            window = events[-40:]
    timeline = [{"ts": e.get("ts"), "id": e.get("id"), "kind": e.get("kind"), "summary": _summarize(e)} for e in window]
    return {
        "ok": True, "domain": "Observability", "events": timeline, "event_count": len(timeline),
        "decisions": [e.get("data") for e in window if e.get("kind") == "decision"],
        "attempts": [e.get("data") for e in window if e.get("kind") == "attempt"],
        "claims": [e.get("data") for e in window if e.get("kind") == "claim"],
        "evaluations": [e.get("data") for e in window if e.get("kind") == "verify.result"],
        "deterministic_replay": False,
        "replay_supported": "evidence_timeline_reconstruction",
        "limitations": ["Reconstructs recorded decisions and evidence only. Models, external services and wall-clock state are nondeterministic, so byte-for-byte deterministic replay is not claimed."],
    }


def _summarize(event: dict[str, Any]) -> str:
    d = event.get("data") or {}
    kind = event.get("kind")
    if kind == "verify.result":
        source = "runner" if d.get("source") == "neuroforge.verify.run" else "external assertion"
        return f"verify [{source}] {d.get('label')}: {d.get('gate') or d.get('status')} — {d.get('summary', '')}"
    if kind == "decision":
        return f"decision: {d.get('decision', '')}"
    if kind == "attempt":
        return f"attempt [{d.get('outcome')}] {d.get('approach', '')}"
    if kind == "claim":
        return f"claim (claimed_verified={d.get('claimed_verified')}): {d.get('claim', '')}"
    return redact(str(d)[:200])


def report(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    events = load_events(project)
    all_verifies = _verify_events(events)
    verifies = [e for e in all_verifies if (e.get("data") or {}).get("source") == "neuroforge.verify.run"]
    external_assertions = len(all_verifies) - len(verifies)
    statuses = Counter((e.get("data") or {}).get("gate") or (e.get("data") or {}).get("status") for e in verifies)
    evaluation = evaluate(project)
    patterns = detect_patterns(project)
    out = {
        "ok": True, "domain": "Observability", "project": str(project), "ledger": str(_ledger(project)),
        "events_total": len(events), "verify_runs": len(verifies), "external_verification_assertions": external_assertions, "gate_statuses": dict(statuses),
        "latest_evaluation": evaluation,
        "verified_rate": round(sum(1 for e in verifies if (e.get("data") or {}).get("gate") == "PASS") / len(verifies), 3) if verifies else None,
        "patterns": patterns.get("patterns") or [],
        "evaluation_integrity": ["Task completion != verified success.", "Only results emitted by neuroforge.verify.run count as trusted execution evidence.", "External verification assertions are visible but do not satisfy verification.", "Missing trusted ledger evidence => UNVERIFIED."],
    }
    write_json(project / ".neuroforge" / "obs" / "evaluation.json", {"generated_at": now(), "report": out})
    return out


__all__ = ["detect_patterns", "evaluate", "load_events", "record_attempt", "record_claim", "record_decision", "record_event", "record_verify", "replay", "report"]
