"""Tests for NF-24 — anti-slop UI & copy review (MIT anti-slop integration)."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli

from neuroforge import antislop
from neuroforge.planner import build_plan


def _project(tmp_path: Path, name: str, files: dict[str, str]) -> Path:
    root = tmp_path / name
    root.mkdir()
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _clean_project(tmp_path: Path) -> Path:
    return _project(tmp_path, "clean_ui", {
        "index.html": '<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head>'
        '<body><main><h1>Invoice tracker</h1><p>Track unpaid invoices for your workshop.</p><button type="button">Add invoice</button></main></body></html>',
        "styles.css": "body { color: #1b2430; background: #ffffff; font-size: 16px; }\nbutton { color: #ffffff; background: #1f4fd1; font-size: 14px; }\nbutton:focus-visible { outline: 2px solid #1f4fd1; }\n",
    })


def test_rules_credit_upstream_and_license() -> None:
    payload = antislop.rules_payload()
    assert payload["ok"] is True and payload["domain"] == "NF-24"
    assert payload["upstream"]["repo"] == "https://github.com/miqdadbadjuber/anti-slop"
    assert payload["upstream"]["license"] == "MIT" and "Miqdad Badjuber" in payload["upstream"]["author"]
    ids = {item["id"] for item in payload["rules"]}
    assert {"AS-01", "AS-02", "AS-03", "AS-06", "AS-09"} <= ids
    assert all(item["upstream"].startswith("R-") for item in payload["rules"])
    root = Path(__file__).resolve().parents[1]
    vendor = root / "23_anti_slop" / "vendor" / "anti-slop"
    assert (vendor / "LICENSE").is_file() and "Miqdad Badjuber" in (vendor / "LICENSE").read_text(encoding="utf-8")
    assert (vendor / "antislop.md").is_file() and (vendor / "skills" / "antislop" / "SKILL.md").is_file()
    assert "miqdadbadjuber/anti-slop" in (root / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")


def test_static_audit_fails_high_issues_writes_artifacts(tmp_path: Path) -> None:
    proj = _project(tmp_path, "bad_ui", {
        "index.html": '<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no"></head>'
        '<body><h1>Lorem ipsum dolor sit amet</h1><p>Unlock the full power of our revolutionary platform</p><div class="ghost">Readable enough?</div></body></html>',
        "styles.css": ".card { color: #26344e; background: #14243c; font-size: 9px; }\n.ghost { color: #223452; background: #111e32; }\n"
        ".btn { outline: none; }\n@keyframes pulse { from { opacity: 0.4; } to { opacity: 1; } }\n.badge { animation: pulse 1s infinite; background-clip: text; background-image: linear-gradient(90deg, #f00, #00f); }\n",
    })
    report = antislop.audit_project(proj)
    assert report["ok"] is False and report["gate"]["status"] == "FAIL"
    assert report["counts"]["high"] >= 3
    by_rule = {item["rule_id"] for item in report["findings"]}
    assert {"AS-01", "AS-02", "AS-03", "AS-04", "AS-05", "AS-06", "AS-07", "AS-08"} <= by_rule, by_rule
    assert report["browser_evidence"]["applied"] is False
    json_path = Path(report["artifacts"]["json"])
    md_path = Path(report["artifacts"]["markdown"])
    assert json_path.is_file() and md_path.is_file()
    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["gate"]["status"] == "FAIL" and saved["upstream"]["license"] == "MIT"
    markdown = md_path.read_text(encoding="utf-8")
    assert "Anti-Slop UI Review" in markdown and "AS-01" in markdown and "R-25" in markdown and "static only" in markdown.lower()
    assert antislop.run_antislop(proj, mode="status")["gate"]["status"] == "FAIL"


def test_clean_static_project_passes_with_honest_limit_and_browser_evidence_can_fail(tmp_path: Path) -> None:
    proj = _clean_project(tmp_path)
    report = antislop.audit_project(proj)
    assert report["ok"] is True and report["gate"]["status"] == "PASS"
    assert report["counts"]["high"] == 0 and report["browser_evidence"]["applied"] is False
    assert "does not claim visual perfection" in report["gate"]["summary"].lower() or "filter passed" in report["gate"]["summary"].lower()

    browser = tmp_path / "browser.json"
    browser.write_text(json.dumps({"findings": [
        {"rule": "contrast", "severity": "high", "file": "index.html", "selector": "button.add", "ratio": 2.1, "message": "Rendered computed contrast below 4.5:1", "text": "Add invoice"},
    ]}), encoding="utf-8")
    with_browser = antislop.audit_project(proj, browser_report=str(browser))
    assert with_browser["ok"] is False and with_browser["gate"]["status"] == "FAIL"
    assert with_browser["browser_evidence"]["applied"] is True and with_browser["browser_evidence"]["findings"] == 1
    assert any(item["rule_id"] == "AS-09" and item["severity"] == "high" for item in with_browser["findings"])

    missing = antislop.audit_project(proj, browser_report=str(tmp_path / "missing.json"))
    assert missing["browser_evidence"]["applied"] is False and "could not be read" in missing["browser_evidence"]["source"].lower()


def test_planner_routes_nf24_only_for_ui_and_copy_work(tmp_path: Path) -> None:
    proj = _clean_project(tmp_path)
    ui_plan = build_plan(proj, "Fix the unreadable dark mode contrast in the sidebar UI", mode="task")
    ids = [item["id"] for item in ui_plan["route"]["maps"]]
    assert "NF-24" in ids, ids
    assert ui_plan["antislop"]["apply"] is True and ui_plan["antislop"]["command"].startswith("neuroforge antislop audit")
    assert any("Anti-slop" in risk for risk in ui_plan["risks"])
    assert any("Anti-slop" in item for item in ui_plan["blueprint"]["acceptance_criteria"])
    assert "anti_slop_review" in ui_plan["advanced_capabilities"]
    backend_plan = build_plan(proj, "Fix the payment ledger database transaction rollback", mode="debug")
    assert backend_plan["antislop"]["apply"] is False
    assert "NF-24" not in [item["id"] for item in backend_plan["route"]["maps"]]


def test_cli_and_mcp_contract_for_antislop(tmp_path: Path) -> None:
    bad = _project(tmp_path, "cli_bad", {"index.html": '<meta name="viewport" content="width=device-width, user-scalable=no"><p>Lorem ipsum</p>'})
    r = run_cli(["antislop", "rules", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    rules = json.loads(r.stdout.decode("utf-8"))
    assert rules["domain"] == "NF-24" and len(rules["rules"]) == 9

    r = run_cli(["antislop", "audit", "--project", str(bad), "--json"])
    assert r.returncode == 1, "a HIGH finding must fail the CLI gate"
    audit = json.loads(r.stdout.decode("utf-8"))
    assert audit["gate"]["status"] == "FAIL" and audit["counts"]["high"] >= 2

    clean = _clean_project(tmp_path)
    r = run_cli(["antislop", "audit", "--project", str(clean), "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert json.loads(r.stdout.decode("utf-8"))["gate"]["status"] == "PASS"

    from neuroforge.mcp import TOOL_SCHEMAS, call_tool
    assert "antislop" in TOOL_SCHEMAS and TOOL_SCHEMAS["antislop"]["inputSchema"]["properties"]["action"]["enum"] == ["audit", "rules", "status"]
    result = call_tool("antislop", {"action": "audit"}, str(bad))
    assert result["ok"] is False and result["gate"]["status"] == "FAIL"
    assert call_tool("antislop", {"action": "rules"}, str(clean))["domain"] == "NF-24"
