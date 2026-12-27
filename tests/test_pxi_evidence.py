from pathlib import Path

from neuroforge import pxi


def test_pxi_never_invents_source_evidence_for_unmatched_patterns(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "README.md").write_text("A small project with no matching implementation marker.\n", encoding="utf-8")
    absence = pxi._first_evidence(project, [r"def never_existing_marker"])
    assert absence[0]["kind"] == "static_scan_absence"
    assert absence[0]["matched"] is False and absence[0]["files_scanned"] == 1

    base = {
        "dimension": "functionality",
        "severity": "high",
        "title": "Missing implementation marker",
        "observation": "The static scan did not find the expected marker.",
        "expected": "The feature should be present.",
        "actual": "No matching source marker was found.",
        "user_impact": "The feature may be incomplete.",
        "root_cause": "No matching implementation marker was detected.",
        "recommended_action": "Inspect the relevant workflow and validate it at runtime.",
        "verification_status": "verified_static",
    }
    findings: list[dict] = []
    item = pxi._finding(findings, evidence=absence, status="verified_defect", **base)
    assert item["status"] == "suspected_defect"
    assert item["verification_status"] == "needs_runtime_validation"
    assert item["confidence"] == "low" and item["evidence_quality"] == "context_only"

    (project / "app.py").write_text("def send_message(payload):\n    return payload\n", encoding="utf-8")
    direct = pxi._first_evidence(project, [r"def send_message"])
    assert direct[0]["kind"] == "source_match" and direct[0]["matched"] is True
    confirmed = pxi._finding([], evidence=direct, status="verified_defect", **base)
    assert confirmed["status"] == "verified_defect" and confirmed["confidence"] == "high"

    fallback = pxi._first_evidence(project, [r"not_present"], fallback_file="app.py")
    assert fallback[0]["kind"] == "fallback_context" and fallback[0]["matched"] is False
    contextual = pxi._finding([], evidence=fallback, status="verified_defect", **base)
    assert contextual["status"] == "suspected_defect" and contextual["evidence_quality"] == "context_only"
\n    unmarked = [{"file": "app.py", "line": 1, "excerpt": "context only"}]\n    unmarked_item = pxi._finding([], evidence=unmarked, status="verified_defect", **base)\n    assert unmarked_item["status"] == "suspected_defect" and unmarked_item["evidence_quality"] == "context_only"\n\n    security_match = [{"kind": "security_rule_match", "matched": True, "file": "app.py", "line": 1}]\n    security_item = pxi._finding([], evidence=security_match, status="verified_defect", **base)\n    assert security_item["status"] == "verified_defect" and security_item["confidence"] == "high"\n