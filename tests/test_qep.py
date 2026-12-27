"""Tests for QEP — Quality Equivalence Principle (cross-cutting policy, not a domain)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from neuroforge import qep

ROOT = Path(__file__).resolve().parents[1]


def run_cli(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "neuroforge", *args], cwd=str(ROOT), env=env, capture_output=True)


TASK = "Add rate limiting to the login API endpoint with tests and config rollback"


def test_qep_test_a_contract_is_identical_single_task_vs_large_workload(tmp_path: Path) -> None:
    acceptance = ["429 returned after the configured limit", "Existing login tests pass", "Limit settings persist"]
    single = qep.quality_contract(TASK, acceptance=acceptance, files=["src/api/login.py", "tests/test_login.py"])
    assert single["workload_invariant"] is True and single["workload_inputs_used"] is False
    assert single["task_type"] == "feature" and single["risk"] == "medium" and single["complexity"] == "medium"
    assert single["contract_fingerprint"] and len(single["contract_fingerprint"]) == 16
    assert single["acceptance_criteria"] == acceptance
    assert single["verification"]["evidence_required_for_verified"] is True and single["verification"]["checks_required"] is True
    assert single["completion_rules"]["implemented_is_not_verified"] is True

    # same task alone, at position 1 of 1000, and in the middle of a 1000-task workload
    filler = [f"Task number {i}: independent documentation update for module {i}" for i in range(1, 1000)]
    for capacity in (1, 2, 7, 50):
        plan = qep.plan_workload([{"title": TASK, "acceptance": acceptance, "files": ["src/api/login.py", "tests/test_login.py"]}] + filler, capacity=capacity)
        assert plan["ok"] is True and plan["task_count"] == 1000
        first = next(t for t in plan["tasks"] if t["title"] == TASK)
        assert first["contract_fingerprint"] == single["contract_fingerprint"]
        assert first["quality_contract"] == single
        assert first["acceptance_criteria"] == acceptance
        assert [d["depth"] for d in first["quality_contract"]["required_dimensions"]] == [d["depth"] for d in single["required_dimensions"]]
        assert first["state"] == "NOT_STARTED"
    middle = qep.plan_workload(filler[:499] + [{"title": TASK, "acceptance": acceptance, "files": ["src/api/login.py", "tests/test_login.py"]}] + filler[499:], capacity=3)
    mid_task = next(t for t in middle["tasks"] if t["title"] == TASK)
    assert mid_task["contract_fingerprint"] == single["contract_fingerprint"]
    assert mid_task["source_index"] == 499 and mid_task["id"] == "T-500"
    assert mid_task["acceptance_criteria"] == acceptance
    # contract doesn't depend on id/index/capacity/other tasks
    assert qep.quality_contract(TASK, acceptance=acceptance, files=["src/api/login.py", "tests/test_login.py"])["contract_fingerprint"] == single["contract_fingerprint"]
    # different task → different contract
    assert qep.quality_contract(TASK + " (v2)", acceptance=acceptance)["contract_fingerprint"] != single["contract_fingerprint"]
    # high risk gets deep dimensions, not the same lightweight contract
    assert single["risk"] == "medium" and all(d["depth"] in {"standard", "deep"} for d in single["required_dimensions"])


def test_qep_appropriate_depth_no_overhead_for_simple_tasks(tmp_path: Path) -> None:
    low = qep.quality_contract("Update footer label text", task_type="feature", risk="low", complexity="low")
    high = qep.quality_contract("Migrate user authentication to new token encryption and change database schema")
    assert low["risk"] == "low" and low["complexity"] == "low" and high["risk"] == "high" and high["complexity"] == "high"
    low_dims = {d["id"]: d["depth"] for d in low["required_dimensions"]}
    high_dims = {d["id"]: d["depth"] for d in high["required_dimensions"]}
    # simple low-risk task: lightweight contract (design review not required, targeted verification)
    assert "engineering_design" in low["not_applicable_dimensions"]
    assert any(n["id"] == "engineering_design" and n["why"] for n in low["not_applicable"])
    assert low_dims["verification"] == "targeted" and low_dims["regression"] == "targeted"
    assert len(low["required_dimensions"]) < len(high["required_dimensions"])
    # high-risk task: all dimensions deep where it matters, approval + security required
    assert set(high_dims) == {d for d, _ in qep.QUALITY_DIMENSIONS}
    assert high_dims["verification"] == "deep" and high_dims["regression"] == "deep" and high_dims["engineering_design"] == "deep" and high_dims["investigation"] == "deep"
    assert high["high_impact_approval_required"] is True
    assert any("approval" in s.lower() or "تأیید" in s for s in high["security_considerations"])
    assert low["high_impact_approval_required"] is False
    # docs edit: no architecture investigation / regression ceremony
    docs = qep.quality_contract("Fix typo in README documentation")
    assert docs["task_type"] == "docs" and docs["risk"] == "low"
    assert {"investigation", "regression"} <= set(docs["not_applicable_dimensions"])
    assert any(d["id"] == "verification" and d["depth"] == "targeted" for d in docs["required_dimensions"])
    # classification reasons are explicit
    assert any("high-impact" in r for r in high["classification_reasons"])
    # task type inference
    assert qep.classify_task("Fix bug: crash when saving empty form")["task_type"] == "fix"
    assert qep.classify_task("Write unit tests for the parser")["task_type"] == "test"
    assert qep.classify_task("Investigate slow dashboard queries")["task_type"] == "research"
    assert qep.classify_task("Refactor the settings loader for clarity")["task_type"] == "refactor"


def test_qep_test_b_large_task_queue_tracks_every_task_with_safe_batches() -> None:
    tasks = [{"id": f"T{i:04d}", "title": f"Independent small fix {i}", "files": [f"src/f{i % 17}.py"]} for i in range(1, 1001)]
    plan = qep.plan_workload(tasks, capacity=4)
    assert plan["ok"] and plan["task_count"] == 1000 and plan["paused"] is False
    ids = [t["id"] for t in plan["tasks"]]
    assert len(ids) == 1000 and len(set(ids)) == 1000 and ids[0] == "T0001" and ids[-1] == "T1000"
    assert [t["source_index"] for t in plan["tasks"]] == list(range(1000))
    batched: list[str] = []
    seen: dict[str, int] = {}
    for b in plan["batches"]:
        assert 1 <= len(b["task_ids"]) <= 4
        files = [f for tid in b["task_ids"] for f in next(t for t in plan["tasks"] if t["id"] == tid)["files"]]
        assert len(files) == len(set(files)), "same file must not be scheduled in the same batch"
        for tid in b["task_ids"]:
            assert tid not in seen
            seen[tid] = b["batch"]
            batched.append(tid)
        assert b["verification_checkpoint"] is True
    assert sorted(batched) == sorted(ids), "no task lost or duplicated in batches"
    assert all(t["state"] == "NOT_STARTED" for t in plan["tasks"])
    assert all(t["batch"] == seen[t["id"]] for t in plan["tasks"])
    # every task keeps its own contract, acceptance, identity
    t42 = next(t for t in plan["tasks"] if t["id"] == "T0042")
    assert t42["acceptance_criteria"] == t42["quality_contract"]["acceptance_criteria"] and t42["contract_fingerprint"] == t42["quality_contract"]["contract_fingerprint"]
    # 1000 tasks with capacity 1 → 1000 single-task batches, still no lost task and same contracts
    plan1 = qep.plan_workload(tasks[:60], capacity=1)
    assert len(plan1["batches"]) == 60 and all(len(b["task_ids"]) == 1 for b in plan1["batches"])
    single = qep.quality_contract("Independent small fix 42", files=["src/f8.py"])
    assert t42["contract_fingerprint"] == single["contract_fingerprint"]
    # invalid inputs fail clearly
    bad = qep.plan_workload([{"id": "A", "title": "one"}, {"id": "A", "title": "two"}])
    assert bad["ok"] is False and any("duplicate" in e for e in bad["errors"])
    empty = qep.plan_workload([])
    assert empty["ok"] is True and empty["task_count"] == 0 and empty["batches"] == []


def test_qep_test_c_dependencies_cycles_and_premature_completion(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    tasks = [
        {"id": "A", "title": "Create base schema module", "files": ["schema.py"]},
        {"id": "B", "title": "Add API endpoint on top of schema", "files": ["api.py"], "depends_on": ["A"]},
        {"id": "C", "title": "Add integration tests for API", "files": ["test_api.py"], "depends_on": ["B"]},
    ]
    plan = qep.plan_workload(tasks, capacity=4)
    assert plan["ok"] and not plan["dependency_errors"]
    by = {t["id"]: t for t in plan["tasks"]}
    assert by["A"]["batch"] < by["B"]["batch"] < by["C"]["batch"]
    assert by["A"]["depends_on"] == [] and by["B"]["depends_on"] == ["A"] and by["C"]["depends_on"] == ["B"]

    # integer dependencies (1-based) are supported too
    ints = qep.plan_workload(["First task", {"title": "Second depends on first", "depends_on": [1]}, {"title": "Third depends on second", "depends_on": [2]}], capacity=3)
    assert ints["ok"] and ints["tasks"][2]["depends_on"] == ["T-002"] and ints["tasks"][0]["batch"] < ints["tasks"][1]["batch"] < ints["tasks"][2]["batch"]

    # unknown dependency reported; cycles blocked with reasons and never completed early
    bad = qep.plan_workload([
        {"id": "X", "title": "Step X", "depends_on": ["Y"]},
        {"id": "Y", "title": "Step Y", "depends_on": ["X"]},
        {"id": "Z", "title": "Step Z depends on cycle", "depends_on": ["X"]},
        {"id": "W", "title": "Independent W", "depends_on": ["NOPE"]},
    ], capacity=2)
    assert bad["ok"] is True
    assert set(bad["cycles"]) == {"X", "Y"}
    b = {t["id"]: t for t in bad["tasks"]}
    for tid in ("X", "Y"):
        assert b[tid]["state"] == "BLOCKED" and b[tid]["blocked_reason"] == "dependency_cycle" and b[tid]["batch"] is None
    assert b["Z"]["state"] == "BLOCKED" and b["Z"]["blocked_reason"] == "blocked_by_dependency_cycle" and b["Z"]["batch"] is None
    assert any("NOPE" in e for e in bad["dependency_errors"])
    assert b["W"]["state"] == "BLOCKED" and b["W"]["batch"] is None, "a task with an unresolved dependency must never be scheduled"

    # execution: downstream cannot be implemented/verified before dependency is verified
    started = qep.start_execution(proj, tasks, capacity=2, request="build schema→api→tests")
    assert started["ok"] is True and started["summary"]["total"] == 3 and started["summary"]["verified"] == 0
    r = qep.update_task(proj, "B", "IMPLEMENTED", note="wrote endpoint", evidence=["api.py edited"])
    assert r["ok"] is False and "dependencies_not_verified" in r["error"] and r["pending_dependencies"] == ["A"]
    assert qep.update_task(proj, "A", "IMPLEMENTED", evidence=["schema.py implemented"])["ok"]
    r = qep.update_task(proj, "A", "VERIFIED", evidence=["pytest tests/test_schema.py -q: 4 passed"], checks={"tests_pass": True})
    assert r["ok"] is True and r["state"] == "VERIFIED"
    r = qep.update_task(proj, "B", "IMPLEMENTED", note="wrote endpoint", evidence=["api.py edited"])
    assert r["ok"] is True and r["state"] == "IMPLEMENTED"
    r = qep.update_task(proj, "C", "VERIFIED", evidence=["tests ran"], checks={"tests_pass": True})
    assert r["ok"] is False and "invalid_transition" in r["error"]
    r = qep.update_task(proj, "B", "VERIFIED", evidence=["pytest tests/test_api.py -q: 7 passed"], checks={"tests_pass": True})
    assert r["ok"] is True
    assert qep.update_task(proj, "C", "IMPLEMENTED", evidence=["integration tests prepared"])["ok"]
    r = qep.update_task(proj, "C", "VERIFIED", evidence=["pytest tests/test_integration.py -q: 3 passed"], checks={"tests_pass": True})
    assert r["ok"] is True and r["summary"]["all_tasks_verified"] is True and r["summary"]["verified"] == 3
    # A verified upstream task cannot be silently reopened while verified dependents remain.
    reopened = qep.update_task(proj, "A", "IMPLEMENTED", evidence=["new implementation"])
    assert reopened["ok"] is False and "VERIFIED is terminal" in reopened["error"]
    assert qep.execution_status(proj)["summary"]["all_tasks_verified"] is True
    st = qep.execution_status(proj)
    assert st["summary"]["all_tasks_verified"] is True and st["summary"]["claims_complete_without_evidence"] == []
    # zero task execution never reports all_tasks_verified
    started0 = qep.start_execution(proj, [], capacity=2)
    assert started0["ok"] is True and started0["summary"]["all_tasks_verified"] is False


def test_qep_test_d_capacity_constraints_pause_safely_and_never_lower_quality(tmp_path: Path) -> None:
    proj = tmp_path / "cap"
    proj.mkdir()
    tasks = [
        {"id": "R1", "title": "Migrate payment authentication database migration", "files": ["db.sql"]},  # high risk
        {"id": "S1", "title": "Update settings page button style", "files": ["shared.css"]},
        {"id": "S2", "title": "Update settings page layout markup", "files": ["shared.css"]},
        {"id": "S3", "title": "Update settings page copy", "files": ["copy.json"]},
    ]
    p4 = qep.plan_workload(tasks, capacity=4)
    assert p4["ok"] and p4["paused"] is False
    # R1 high-risk => exclusive batch alone
    r1_batch = next(b for b in p4["batches"] if "R1" in b["task_ids"])
    assert r1_batch["task_ids"] == ["R1"] and r1_batch["exclusive"] is True and r1_batch["parallel_safe"] is False
    # S1 and S2 share shared.css => different batches even with capacity 4
    s1_b, s2_b = next(t["batch"] for t in p4["tasks"] if t["id"] == "S1"), next(t["batch"] for t in p4["tasks"] if t["id"] == "S2")
    assert s1_b != s2_b
    # capacity respected
    assert all(len(b["task_ids"]) <= 4 for b in p4["batches"])
    # every task preserved once
    assert sorted(tid for b in p4["batches"] for tid in b["task_ids"]) == sorted(t["id"] for t in p4["tasks"])
    # contract identical to unlimited/other capacities
    single_r1 = qep.quality_contract(tasks[0]["title"], files=["db.sql"])
    for cap in (1, 3, 10):
        pl = qep.plan_workload(tasks, capacity=cap)
        r1 = next(t for t in pl["tasks"] if t["id"] == "R1")
        assert r1["contract_fingerprint"] == single_r1["contract_fingerprint"] and r1["quality_contract"] == single_r1
        assert all(len(b["task_ids"]) <= cap for b in pl["batches"])
    assert single_r1["risk"] == "high" and single_r1["completion_rules"]["evidence_based_only"] is True

    # capacity < 1: safe pause, no quality lowering, all tasks pending with contracts intact
    paused = qep.plan_workload(tasks, capacity=0)
    assert paused["ok"] is True and paused["paused"] is True and paused["batches"] == [] and paused["effective_parallelism"] == 0
    assert "capacity_unavailable" in paused["pause_reason"]
    assert paused["task_count"] == 4 and all(t["state"] == "NOT_STARTED" and t["batch"] is None for t in paused["tasks"])
    assert all(t["contract_fingerprint"] == qep.quality_contract(t["title"], files=t["files"])["contract_fingerprint"] for t in paused["tasks"])
    started = qep.start_execution(proj, tasks, capacity=0)
    assert started["ok"] is True and started["paused"] is True and started["summary"]["total"] == 4 and started["summary"]["verified"] == 0
    assert qep.execution_status(proj)["paused"] is True


def test_qep_test_e_partial_and_failed_verification_never_verified(tmp_path: Path) -> None:
    proj = tmp_path / "ev"
    proj.mkdir()
    qep.start_execution(proj, [{"id": "E1", "title": "Add invoice export CSV feature", "files": ["export.py"]}, {"id": "E2", "title": "Write docs for export"}], capacity=2)
    r = qep.update_task(proj, "E1", "IMPLEMENTED", evidence=["export.py implemented"], note="code complete, tests pending")
    assert r["ok"] is True and r["state"] == "IMPLEMENTED"
    # VERIFIED without evidence → rejected
    r = qep.update_task(proj, "E1", "VERIFIED", checks={"tests_pass": True})
    assert r["ok"] is False and "evidence_required" in r["error"] and r["state"] == "IMPLEMENTED"
    # VERIFIED with evidence but no checks → rejected
    r = qep.update_task(proj, "E1", "VERIFIED", evidence=["ran tests"])
    assert r["ok"] is False and "checks_required" in r["error"] and r["state"] == "IMPLEMENTED"
    # verification failure: evidence of failure + failing check → NOT verified, becomes PARTIALLY_COMPLETED, failure recorded
    r = qep.update_task(proj, "E1", "VERIFIED", evidence=["pytest tests/test_export.py: 2 failed, 5 passed"], checks={"pytest": False, "csv_headers": True})
    assert r["ok"] is False and "verification_checks_failed" in r["error"] and r["state"] == "PARTIALLY_COMPLETED" and r["recorded_failure"] is True and r["failed_checks"] == ["pytest"]
    st = qep.execution_status(proj)
    assert st["summary"]["verified"] == 0 and st["summary"]["unverified_or_partial"] == ["E1"] and st["summary"]["all_tasks_verified"] is False
    assert st["tasks"]["E1"]["state"] == "PARTIALLY_COMPLETED" and st["tasks"]["E1"]["evidence_count"] == 2 and st["tasks"]["E1"]["checks"]["pytest"] is False
    # cannot sneak VERIFIED later with stale failing check still present? fresh passing checks are required and override; test honest path:
    r = qep.update_task(proj, "E1", "VERIFIED", evidence=["fixed header quoting; pytest tests/test_export.py: 7 passed"], checks={"pytest": True, "csv_headers": True})
    assert r["ok"] is True and r["state"] == "VERIFIED"
    # BLOCKED requires a reason
    r = qep.update_task(proj, "E2", "BLOCKED")
    assert r["ok"] is False and "reason_required" in r["error"]
    r = qep.update_task(proj, "E2", "BLOCKED", note="waiting for legal review of export fields", blockers=["legal review"])
    assert r["ok"] is True and r["state"] == "BLOCKED"
    st = qep.execution_status(proj)
    assert st["tasks"]["E2"]["blocked_reason"] == "waiting for legal review of export fields" and st["summary"]["all_tasks_verified"] is False
    # invalid state rejected
    assert qep.update_task(proj, "E2", "DONE")["ok"] is False
    assert qep.update_task(proj, "NOPE", "VERIFIED", evidence="x", checks={"a": True})["ok"] is False


def test_qep_verification_must_resolve_all_previous_failed_checks(tmp_path: Path) -> None:
    project = tmp_path / "stale-checks"
    project.mkdir()
    qep.start_execution(project, [{"id": "A", "title": "Implement and verify the export flow"}])
    assert qep.update_task(project, "A", "IMPLEMENTED", evidence=["implementation complete"])["ok"]

    failed = qep.update_task(
        project, "A", "VERIFIED",
        evidence=["initial verification failed"],
        checks={"pytest": False, "schema": False},
    )
    assert failed["ok"] is False and set(failed["failed_checks"]) == {"pytest", "schema"}

    partial_retry = qep.update_task(
        project, "A", "VERIFIED",
        evidence=["pytest rerun passed"],
        checks={"pytest": True},
    )
    assert partial_retry["ok"] is False
    assert partial_retry["failed_checks"] == ["schema"]
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "PARTIALLY_COMPLETED"

    complete_retry = qep.update_task(
        project, "A", "VERIFIED",
        evidence=["pytest and schema checks rerun and passed"],
        checks={"pytest": True, "schema": True},
    )
    assert complete_retry["ok"] is True and complete_retry["state"] == "VERIFIED"


def test_qep_test_f_handoff_and_resume_preserve_context_and_reverify(tmp_path: Path) -> None:
    proj = tmp_path / "ctx"
    proj.mkdir()
    for rel in ("a.py", "b.py", "c.py", "d.py", "e.py"):
        (proj / rel).write_text(f"# {rel} v1\n", encoding="utf-8")
    tasks = [
        {"id": "A", "title": "Fix login bug", "files": ["a.py"]},
        {"id": "B", "title": "Add audit log feature", "files": ["b.py"]},
        {"id": "C", "title": "Write release docs", "files": ["c.py"]},
        {"id": "D", "title": "Add session timeout config", "files": ["d.py"]},
        {"id": "E", "title": "Add API health endpoint", "files": ["e.py"]},
    ]
    qep.start_execution(proj, tasks, capacity=2, request="Ship the account security release")
    assert qep.update_task(proj, "A", "IMPLEMENTED", evidence=["login.py changed"])["ok"]
    assert qep.update_task(proj, "A", "VERIFIED", evidence=["pytest tests/test_login.py: 5 passed"], checks={"tests_pass": True})["ok"]
    assert qep.update_task(proj, "B", "IMPLEMENTED", evidence=["audit.py written"], note="tests still pending")["ok"]
    assert qep.update_task(proj, "D", "IMPLEMENTED", evidence=["session config implemented"])["ok"]
    assert qep.update_task(proj, "D", "VERIFIED", evidence=["pytest tests/test_session.py: 6 passed"], checks={"tests_pass": True})["ok"]
    assert qep.update_task(proj, "E", "IMPLEMENTED", evidence=["health endpoint implemented"])["ok"]
    assert qep.update_task(proj, "E", "VERIFIED", evidence=["curl /health → 200"], checks={"http_200": True})["ok"]
    assert qep.update_task(proj, "C", "NOT_STARTED")["ok"]
    # no handoff yet
    assert qep.resume_from_handoff(proj)["ok"] is False
    h = qep.create_handoff(proj, objective="Ship account security release with verified tests", decisions=["Use token bucket for rate limits", "Keep legacy saves backward compatible"], discoveries=["Session timeout is configured in settings.json"], open_questions=["Should audit logs be exported?"], blockers=["Legal review pending for export"], evidence=["CI run #42 passed unit suite"], files_touched=["a.py"])
    assert h["ok"] and Path(h["artifacts"]["markdown"]).is_file() and Path(h["artifacts"]["json"]).is_file()
    snap = h["handoff"]
    assert snap["objective"].startswith("Ship account security") and snap["principles"]["previous_claims_are_not_proof"] is True
    assert len(snap["tasks"]) == 5 and set(snap["incomplete_tasks"]) == {"B", "C"} and snap["pending_integration"] == ["B"]
    assert snap["files_tracked"]["a.py"]["exists"] is True and snap["files_tracked"]["a.py"]["sha256"]

    # file changes after handoff: d.py changed, b.py changed; a.py untouched; c.py untouched
    (proj / "d.py").write_text("# d.py v2 changed after handoff\n", encoding="utf-8")
    (proj / "b.py").write_text("# b.py v2 changed after handoff\n", encoding="utf-8")
    # simulate a previous verified claim whose evidence disappeared (tamper both handoff + ledger for E)
    hp = proj / ".neuroforge" / "qep" / "handoff.json"
    hs = json.loads(hp.read_text(encoding="utf-8"))
    for t in hs["tasks"]:
        if t["id"] == "E":
            t["evidence"] = []
    hp.write_text(json.dumps(hs, ensure_ascii=False), encoding="utf-8")
    ep = proj / ".neuroforge" / "qep" / "execution.json"
    es = json.loads(ep.read_text(encoding="utf-8"))
    es["tasks"]["E"]["evidence"] = []
    ep.write_text(json.dumps(es, ensure_ascii=False), encoding="utf-8")

    res = qep.resume_from_handoff(proj)
    assert res["ok"] is True and res["verified_claims_are_not_proof"] is True
    assert res["objective"] == "Ship account security release with verified tests"
    assert res["decisions"] == ["Use token bucket for rate limits", "Keep legacy saves backward compatible"]
    assert "Session timeout is configured in settings.json" in res["discoveries"] and res["open_questions"] and res["blockers"] and res["evidence"]
    assert set(res["changed_files_since_handoff"]) == {"b.py", "d.py"}
    view = {t["id"]: t for t in res["tasks"]}
    # A: verified claim kept but must be re-inspected (claims are not proof)
    assert view["A"]["state"] == "VERIFIED" and "A" in res["reverify_required"]
    # D: file changed → downgraded to VERIFYING; B implemented + file changed → reverify required
    assert view["D"]["state"] == "VERIFYING" and view["D"]["resume_note"] == "files_changed_after_handoff"
    assert "D" in res["reverify_required"] and "B" in res["reverify_required"] and view["B"]["state"] == "IMPLEMENTED"
    # E: evidence missing on resume → PARTIALLY_COMPLETED
    assert view["E"]["state"] == "PARTIALLY_COMPLETED" and view["E"]["resume_note"] == "evidence_missing_on_resume"
    assert res["incomplete_tasks"] == ["B", "C", "D", "E"]
    assert {"task_id": "D", "from": "VERIFIED", "to": "VERIFYING", "reason": "files_changed_after_handoff"} in res["downgraded"]
    assert {"task_id": "E", "from": "VERIFIED", "to": "PARTIALLY_COMPLETED", "reason": "evidence_missing_on_resume"} in res["downgraded"]
    assert res["execution_updated"] is True
    st = qep.execution_status(proj)
    assert st["tasks"]["D"]["state"] == "VERIFYING" and st["tasks"]["E"]["state"] == "PARTIALLY_COMPLETED" and st["tasks"]["B"]["state"] == "IMPLEMENTED" and st["tasks"]["C"]["state"] == "NOT_STARTED"
    assert st["summary"]["verified"] == 1 and st["summary"]["all_tasks_verified"] is False
    # evidence survived in ledger for A and resume instructions exist
    assert any("claims" in r.lower() for r in res["resume_instructions"])


def test_qep_review_enforces_declared_file_scope_and_normalizes_changed_paths(tmp_path: Path) -> None:
    project = tmp_path / "scope-review"
    project.mkdir()
    started = qep.start_execution(
        project,
        [
            {"id": "A", "title": "Update authentication handler", "files": "src/auth.py"},
            {"id": "B", "title": "Add authentication helper", "files": ["src/"]},
            {"id": "C", "title": "Add Python helper", "files": ["src/*.py"]},
        ],
    )
    assert started["ok"] is True
    status = qep.execution_status(project)
    assert status["tasks"]["A"]["files"] == ["src/auth.py"]
    assert status["tasks"]["B"]["files"] == ["src/"]
    single_file_contract = qep.quality_contract("Update authentication handler", files="src/auth.py")
    list_file_contract = qep.quality_contract("Update authentication handler", files=["src/auth.py"])
    assert single_file_contract["contract_fingerprint"] == list_file_contract["contract_fingerprint"]
    assert qep.classify_task("Write docs", files="docs/guide.md")["complexity"] == "low"
    delegated = qep.delegation_contract("Update authentication handler", scope_files="src/auth.py")
    assert delegated["scope_files"] == ["src/auth.py"]
    assert delegated["quality_contract"]["contract_fingerprint"] == single_file_contract["contract_fingerprint"]

    missing_files = qep.review_agent_outputs(
        project,
        [{
            "task_id": "A",
            "agent": "agent-1",
            "claimed_state": "IMPLEMENTED",
            "evidence": ["implementation report"],
        }],
        apply=True,
    )
    assert any("changed_files_required_for_declared_scope" in reason for reason in missing_files["rejected"][0]["reasons"])
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "NOT_STARTED"

    out_of_scope = qep.review_agent_outputs(
        project,
        [{
            "task_id": "A",
            "agent": "agent-1",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["src/payments.py"],
            "evidence": ["implementation report"],
        }],
        apply=True,
    )
    assert any("changed_files_outside_declared_scope" in reason for reason in out_of_scope["rejected"][0]["reasons"])
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "NOT_STARTED"

    traversal = qep.review_agent_outputs(
        project,
        [{
            "task_id": "A",
            "agent": "agent-1",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["../outside.py"],
            "_qep_changed_files": ["src/auth.py"],
            "_qep_changed_file_errors": [],
            "evidence": ["implementation report"],
        }],
        apply=True,
    )
    assert any("invalid_changed_file" in reason for reason in traversal["rejected"][0]["reasons"])
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "NOT_STARTED"

    in_scope = qep.review_agent_outputs(
        project,
        [{
            "task_id": "A",
            "agent": "agent-1",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["src\\auth.py"],
            "evidence": ["implementation report"],
        }],
        apply=True,
    )
    assert in_scope["review_passed"] is True
    assert in_scope["applied"][0]["changed_files"] == ["src/auth.py"]
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "IMPLEMENTED"

    directory_scope = qep.review_agent_outputs(
        project,
        [{
            "task_id": "B",
            "agent": "agent-2",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["src/new_helper.py"],
            "evidence": ["implementation report"],
        }],
        apply=True,
    )
    assert directory_scope["review_passed"] is True
    assert qep.execution_status(project)["tasks"]["B"]["state"] == "IMPLEMENTED"

    glob_scope = qep.review_agent_outputs(
        project,
        [{
            "task_id": "C",
            "agent": "agent-3",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["src/glob_helper.py"],
            "evidence": ["implementation report"],
        }],
        apply=True,
    )
    assert glob_scope["review_passed"] is True
    assert qep.execution_status(project)["tasks"]["C"]["state"] == "IMPLEMENTED"

    invalid_scope = qep.plan_workload([{"id": "BAD", "title": "Unsafe scope", "files": "../outside.py"}])
    assert invalid_scope["ok"] is False and "parent_traversal_not_allowed" in " ".join(invalid_scope["errors"])


def test_qep_review_detects_case_and_separator_aliases_as_file_conflicts(tmp_path: Path) -> None:
    project = tmp_path / "scope-conflicts"
    project.mkdir()
    qep.start_execution(
        project,
        [
            {"id": "A", "title": "Change auth", "files": ["src/Auth.py"]},
            {"id": "B", "title": "Change auth again", "files": ["src/auth.py"]},
        ],
    )
    reviewed = qep.review_agent_outputs(
        project,
        [
            {"task_id": "A", "agent": "agent-1", "claimed_state": "IMPLEMENTED", "changed_files": ["src\\Auth.py"], "evidence": ["done"]},
            {"task_id": "B", "agent": "agent-2", "claimed_state": "IMPLEMENTED", "changed_files": ["./src/auth.py"], "evidence": ["done"]},
        ],
        apply=True,
    )
    assert len(reviewed["conflicts"]) == 1
    assert reviewed["conflicts"][0]["file"].casefold() == "src/auth.py"
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "NOT_STARTED"
    assert qep.execution_status(project)["tasks"]["B"]["state"] == "NOT_STARTED"


def test_qep_test_g_multi_agent_review_catches_bad_outputs_and_conflicts(tmp_path: Path) -> None:
    proj = tmp_path / "agents"
    proj.mkdir()
    tasks = [{"id": x, "title": f"Task {x}", "files": [f"{x.lower()}.py"]} for x in ("A", "B", "C", "D", "E", "F", "G", "H", "I")]
    qep.start_execution(proj, [{"id": "A", "title": "Task A", "files": ["a.py"]}, {"id": "B", "title": "Task B", "files": ["b.py"], "depends_on": ["A"]}] + tasks[2:], capacity=4)
    d = qep.delegation_contract("Task B implementation", agent="agent-2", role="backend engineer", scope_files=["b.py"])
    assert d["ok"] and d["delegate_to"] == "agent-2" and d["quality_contract"]["contract_fingerprint"] == qep.quality_contract("Task B implementation", files=["b.py"])["contract_fingerprint"]
    assert any("do not silently reduce scope" in ob.lower() for ob in d["obligations"]) and d["report_format"]["claimed_state"]
    outputs = [
        {"task_id": "B", "agent": "agent-2", "claimed_state": "VERIFIED", "changed_files": ["b.py"], "evidence": ["pytest b: 3 passed"], "checks": {"tests": True}, "notes": ""},  # dep A not verified yet
        {"task_id": "A", "agent": "agent-1", "claimed_state": "VERIFIED", "changed_files": ["a.py"], "evidence": ["pytest a: 4 passed"], "checks": {"tests": True}},
        {"task_id": "C", "agent": "agent-1", "claimed_state": "VERIFIED", "changed_files": ["c.py"], "evidence": ["pytest c passed"], "checks": {"tests": True}},
        {"task_id": "C", "agent": "agent-2", "claimed_state": "VERIFIED", "changed_files": ["c.py"], "evidence": ["pytest c passed"], "checks": {"tests": True}},
        {"task_id": "D", "agent": "agent-1", "claimed_state": "VERIFIED", "changed_files": ["shared.py"], "evidence": ["test d passed"], "checks": {"tests": True}},
        {"task_id": "E", "agent": "agent-3", "claimed_state": "VERIFIED", "changed_files": ["shared.py"], "evidence": ["test e passed"], "checks": {"tests": True}},
        {"task_id": "F", "agent": "agent-4", "claimed_state": "VERIFIED", "changed_files": ["f.py"], "evidence": [], "checks": {"tests": True}},
        {"task_id": "G", "agent": "agent-4", "claimed_state": "VERIFIED", "changed_files": ["g.py"], "evidence": ["pytest g: 2 failed"], "checks": {"tests": False}},
        {"task_id": "H", "agent": "agent-5", "claimed_state": "VERIFIED", "changed_files": ["h.py"], "evidence": ["browser E2E: 6 checks passed"], "checks": {"e2e": True, "regression": True}},
        {"task_id": "I", "agent": "agent-5", "claimed_state": "IMPLEMENTED", "changed_files": ["i.py"], "evidence": ["i.py written; tests pending"], "checks": {}},
    ]
    r = qep.review_agent_outputs(proj, outputs, apply=True)
    assert r["ok"] is True and r["review_passed"] is False
    rej = {(x["task_id"], x["agent"]): x["reasons"] for x in r["rejected"]}
    assert any("dependencies_not_verified" in reason for reason in rej[("B", "agent-2")])
    assert any("duplicate_task_claims" in reason for reason in rej[("C", "agent-1")])
    assert "duplicate_task_claims" in rej[("C", "agent-2")]
    assert any("verified_without_evidence" in reason for reason in rej[("F", "agent-4")])
    assert any("verification_checks_failed" in reason for reason in rej[("G", "agent-4")])
    assert any("file_conflict_unresolved" in reason for reason in rej[("D", "agent-1")]) and any("file_conflict_unresolved" in reason for reason in rej[("E", "agent-3")])
    assert len(r["conflicts"]) == 1 and r["conflicts"][0]["file"] == "shared.py" and len(r["conflicts"][0]["owners"]) == 2
    assert len(r["duplicates"]) == 1 and r["duplicates"][0]["task_id"] == "C" and set(r["duplicates"][0]["agents"]) == {"agent-1", "agent-2"}
    # integrated only clean, non-conflicting, applied claims: A and H (I is accepted but not yet verified)
    assert set(r["integrated"]) == {"A", "H", "I"} and "C" not in r["integrated"] and "D" not in r["integrated"] and "E" not in r["integrated"]
    assert {a["task_id"] for a in r["applied"]} == {"A", "H", "I"}
    st = qep.execution_status(proj)
    assert st["tasks"]["A"]["state"] == "IMPLEMENTED" and st["tasks"]["H"]["state"] == "IMPLEMENTED" and st["tasks"]["I"]["state"] == "IMPLEMENTED"
    assert st["summary"]["verified"] == 0 and st["summary"]["all_tasks_verified"] is False
    assert set(r["verification_pending"]) == {"A", "H"}
    assert r["integration_status"] == "APPLIED_PENDING_VERIFICATION"
    for tid in ("B", "C", "D", "E", "F", "G"):
        assert st["tasks"][tid]["state"] == "NOT_STARTED", f"{tid} must not be applied from bad/conflicting output"
    # Only an independent verification step can promote A and unlock dependent work.
    verified_a = qep.update_task(proj, "A", "VERIFIED", evidence=["integration test actually executed: 4 passed"], checks={"integration_tests": True})
    assert verified_a["ok"] is True
    # after A is independently verified, a clean follow-up for B passes; conflicting D/E stay blocked
    r2 = qep.review_agent_outputs(proj, [
        {"task_id": "B", "agent": "agent-2", "claimed_state": "VERIFIED", "changed_files": ["b.py"], "evidence": ["pytest b: 3 passed"], "checks": {"tests": True}},
        {"task_id": "D", "agent": "agent-1", "claimed_state": "VERIFIED", "changed_files": ["shared.py"], "evidence": ["test d passed"], "checks": {"tests": True}},
        {"task_id": "E", "agent": "agent-3", "claimed_state": "VERIFIED", "changed_files": ["shared.py"], "evidence": ["test e passed"], "checks": {"tests": True}},
    ], apply=True)
    assert r2["review_passed"] is False
    applied_ids = {a["task_id"] for a in r2["applied"]}
    assert "B" in applied_ids and "D" not in applied_ids and "E" not in applied_ids
    assert any("file_conflict" in " ".join(x["reasons"]) for x in r2["rejected"] if x["task_id"] in {"D", "E"})
    # clean review passes
    r3 = qep.review_agent_outputs(proj, [
        {"task_id": "F", "agent": "agent-4", "claimed_state": "VERIFIED", "changed_files": ["f.py"], "evidence": ["pytest f: 5 passed"], "checks": {"tests": True}},
    ], apply=True)
    assert r3["review_passed"] is True and r3["integrated"] == ["F"] and r3["rejected"] == []
    assert r3["verification_pending"] == ["F"]
    assert r3["integration_status"] == "APPLIED_PENDING_VERIFICATION"
    assert qep.execution_status(proj)["tasks"]["F"]["state"] == "IMPLEMENTED"


def test_qep_test_h_quality_drift_detection(tmp_path: Path) -> None:
    proj = tmp_path / "drift"
    proj.mkdir()
    clean = qep.detect_drift({})
    assert clean["ok"] and clean["level"] == "none" and clean["drift_detected"] is False and clean["indicators"] == [] and clean["not_a_score"] is True
    assert qep.detect_drift({"failed_tests": 0, "skipped_tests": 0, "placeholders": 0, "unresolved_assumptions": 0})["level"] == "none"
    # skipped tests growth / high count
    sk = qep.detect_drift({"skipped_tests": 4, "tests_total": 20})
    assert sk["drift_detected"] is True and sk["level"] == "degraded"
    ind = {i["id"]: i for i in sk["indicators"]}
    assert ind["skipped_tests"]["severity"] == "high" and ind["skipped_tests"]["ratio_of_suite"] == 0.2
    assert len(sk["actions"]) == 4 and any("re-run" in a.lower() or "verification" in a.lower() for a in sk["actions"])
    assert qep.detect_drift({"skipped_tests": 1, "tests_total": 50})["level"] == "watch"
    # unresolved failures
    ft = qep.detect_drift({"failed_tests": 2})
    assert ft["drift_detected"] is True and ft["level"] == "degraded" and ft["indicators"][0]["id"] == "unresolved_failures" and ft["indicators"][0]["severity"] == "high"
    # placeholder growth vs baseline
    pg = qep.detect_drift({"placeholders": 6, "placeholders_before": 2})
    assert pg["drift_detected"] is True and {i["id"]: i for i in pg["indicators"]}["placeholders_todo_growth"]["severity"] == "high"
    assert {i["id"]: i for i in pg["indicators"]}["placeholders_todo_growth"]["delta_vs_baseline"] == 4
    # assumptions growth + placeholders growth together
    combo = qep.detect_drift({"placeholders": 3, "placeholders_before": 1, "unresolved_assumptions": 2, "assumptions_before": 0})
    assert combo["level"] == "degraded" and {i["id"] for i in combo["indicators"]} == {"placeholders_todo_growth", "unresolved_assumptions_growth"}
    # baseline passed explicitly
    assert qep.detect_drift({"placeholders": 8}, baseline={"placeholders": 5})["drift_detected"] is True
    assert qep.detect_drift({"placeholders": 5}, baseline={"placeholders": 5})["drift_detected"] is False
    # false completion claim is critical
    cc = qep.detect_drift({"claimed_verified_without_evidence": 1, "affected_tasks": ["T-1"]})
    assert cc["drift_detected"] is True and cc["level"] == "critical" and cc["affected_tasks"] == ["T-1"]
    # plural medium indicators → degraded
    multi = qep.detect_drift({"missing_acceptance_criteria": 1, "unverified_integrations": 1})
    assert multi["level"] == "degraded"
    # assess_drift uses execution ledger: tampered verified-without-evidence claim is caught
    qep.start_execution(proj, [{"id": "X", "title": "Add export feature"}], capacity=1)
    assert qep.assess_drift(proj, {"skipped_tests": 0})["drift_detected"] is False
    ep = proj / ".neuroforge" / "qep" / "execution.json"
    es = json.loads(ep.read_text(encoding="utf-8"))
    es["tasks"]["X"]["state"] = "VERIFIED"
    es["tasks"]["X"]["evidence"] = []
    es["tasks"]["X"]["checks"] = {}
    ep.write_text(json.dumps(es, ensure_ascii=False), encoding="utf-8")
    ad = qep.assess_drift(proj, {"placeholders": 2}, update_baseline=True)
    assert ad["drift_detected"] is True and ad["level"] in {"critical", "degraded"}
    assert any(i["id"] == "false_completion_claim" for i in ad["indicators"]) and "X" in ad["affected_tasks"]
    assert ad.get("baseline_updated") is True and (proj / ".neuroforge" / "qep" / "drift-baseline.json").is_file()
    # growth against saved baseline: placeholders 2 → 5 grows by 3 → high
    ad2 = qep.assess_drift(proj, {"placeholders": 5})
    growth = {i["id"]: i for i in ad2["indicators"]}.get("placeholders_todo_growth")
    assert growth and growth["severity"] == "high" and growth["delta_vs_baseline"] == 3


def test_qep_cli_mcp_planner_integration(tmp_path: Path) -> None:
    proj = tmp_path / "cli_proj"
    proj.mkdir()
    tasks_file = tmp_path / "tasks.json"
    tasks_file.write_text(json.dumps([
        {"id": "T1", "title": "Add login endpoint with tests", "files": ["login.py"]},
        {"id": "T2", "title": "Add login UI on top of endpoint", "files": ["ui.py"], "depends_on": ["T1"]},
    ]), encoding="utf-8")
    outputs_file = tmp_path / "outputs.json"
    outputs_file.write_text(json.dumps([
        {"task_id": "T1", "agent": "a1", "claimed_state": "VERIFIED", "changed_files": ["login.py"], "evidence": ["pytest tests/test_login.py: 4 passed"], "checks": {"tests": True}},
    ]), encoding="utf-8")
    # CLI contract
    r = run_cli(["qep", "contract", "--task", TASK, "--acceptance", '["limit works","tests pass"]', "--files", '["src/api/login.py"]', "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    c = json.loads(r.stdout.decode("utf-8"))
    assert c["domain"] == "QEP" and c["contract_fingerprint"] == qep.quality_contract(TASK, acceptance=["limit works", "tests pass"], files=["src/api/login.py"])["contract_fingerprint"]
    # CLI principle
    r = run_cli(["qep", "principle", "--json"])
    assert r.returncode == 0 and json.loads(r.stdout.decode("utf-8"))["workload_invariant"] is True
    # CLI plan using file
    r = run_cli(["qep", "plan", "--tasks", str(tasks_file), "--capacity", "2", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    pl = json.loads(r.stdout.decode("utf-8"))
    assert pl["task_count"] == 2 and len(pl["batches"]) == 2 and pl["tasks"][0]["batch"] < pl["tasks"][1]["batch"]
    # CLI start with capacity 0 → paused but exit 0 and ok
    r = run_cli(["qep", "start", "--project", str(proj), "--tasks", str(tasks_file), "--capacity", "0", "--json"])
    assert r.returncode == 0 and json.loads(r.stdout.decode("utf-8"))["paused"] is True
    # start for real
    r = run_cli(["qep", "start", "--project", str(proj), "--tasks", str(tasks_file), "--capacity", "2", "--request", "build login", "--json"])
    assert r.returncode == 0 and json.loads(r.stdout.decode("utf-8"))["summary"]["total"] == 2
    # update without evidence → exit 1
    r = run_cli(["qep", "update", "--project", str(proj), "--task-id", "T1", "--state", "VERIFIED", "--checks", '{"tests": true}', "--json"])
    assert r.returncode == 1
    # update dependency before T1 → exit 1
    r = run_cli(["qep", "update", "--project", str(proj), "--task-id", "T2", "--state", "IMPLEMENTED", "--note", "started", "--json"])
    assert r.returncode == 1
    # implementation must be recorded before verification
    r = run_cli(["qep", "update", "--project", str(proj), "--task-id", "T1", "--state", "IMPLEMENTED", "--evidence", "login endpoint implemented", "--json"])
    assert r.returncode == 0, r.stdout.decode("utf-8", "replace")
    # update T1 verified with evidence+checks → exit 0
    r = run_cli(["qep", "update", "--project", str(proj), "--task-id", "T1", "--state", "VERIFIED", "--evidence", "pytest tests/test_login.py: 4 passed", "--checks", '{"tests": true}', "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert json.loads(r.stdout.decode("utf-8"))["state"] == "VERIFIED"
    # status
    r = run_cli(["qep", "status", "--project", str(proj), "--json"])
    st = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode == 0 and st["summary"]["verified"] == 1 and st["summary"]["all_tasks_verified"] is False
    # drift CLI
    r = run_cli(["qep", "drift", "--project", str(proj), "--signals", '{"skipped_tests": 3, "tests_total": 10}', "--json"])
    dr = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode == 0 and dr["drift_detected"] is True and dr["level"] == "degraded"
    # handoff + resume CLI
    r = run_cli(["qep", "handoff", "--project", str(proj), "--objective", "finish login", "--decisions", '["use JWT"]', "--json"])
    assert r.returncode == 0 and json.loads(r.stdout.decode("utf-8"))["handoff"]["objective"] == "finish login"
    r = run_cli(["qep", "resume", "--project", str(proj), "--json"])
    rs = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode == 0 and rs["ok"] is True and "T1" in rs["reverify_required"] and rs["incomplete_tasks"] == ["T2"] and rs["decisions"] == ["use JWT"]
    # invalid JSON input → exit 1 with ok False
    r = run_cli(["qep", "signals-bad", "--json"])
    assert r.returncode != 0
    r = run_cli(["qep", "drift", "--project", str(proj), "--signals", "{bad", "--json"])
    assert r.returncode == 1 and json.loads(r.stdout.decode("utf-8"))["ok"] is False
    # review CLI (T2 not verified yet; T1 already verified → re-claiming VERIFIED by agent passes rules but check review)
    r = run_cli(["qep", "review", "--project", str(proj), "--outputs", str(outputs_file), "--no-apply", "--json"])
    rv = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode == 0 and rv["review_passed"] is True
    assert rv["accepted"] == ["T1"] and rv["integrated"] == [] and rv["applied"] == []
    assert rv["integration_status"] == "PREVIEW_ONLY"
    # report CLI
    r = run_cli(["qep", "report", "--project", str(proj), "--json"])
    rp = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode == 0 and rp["workload_invariant"] is True and rp["handoff_exists"] is True

    # MCP
    from neuroforge.mcp import TOOL_SCHEMAS, call_tool
    assert "qep" in TOOL_SCHEMAS and "plan" in TOOL_SCHEMAS["qep"]["inputSchema"]["properties"]["action"]["enum"]
    m = call_tool("qep", {"action": "contract", "task": TASK}, str(proj))
    assert m["ok"] and m["contract_fingerprint"] == qep.quality_contract(TASK)["contract_fingerprint"]
    m2 = call_tool("qep", {"action": "plan", "tasks": ["Task one", "Task two"], "capacity": 1}, str(proj))
    assert m2["ok"] and m2["task_count"] == 2 and len(m2["batches"]) == 2
    m3 = call_tool("qep", {"action": "status"}, str(proj))
    assert m3["ok"] and m3["summary"]["total"] == 2

    # Planner: every plan carries QEP contract + advice; contract fingerprint matches direct contract for same request text
    from neuroforge.planner import build_plan
    request = "Add rate limiting to the login API endpoint with tests and config rollback"
    plan = build_plan(proj, request, mode="task")
    assert plan["qep"]["domain"] == "QEP" and plan["qep"]["workload_invariant"] is True and plan["qep"]["policy_only_not_a_domain"] is True
    assert plan["blueprint"]["quality_contract"] == qep.quality_contract(request)
    assert plan["blueprint"]["quality_contract"]["contract_fingerprint"] == plan["qep"]["task_contract_preview"]["contract_id"].replace("qc-", "")[:12] or plan["qep"]["task_contract_preview"]["contract_id"] == plan["blueprint"]["quality_contract"]["contract_id"]
    assert any("QEP" in r for r in plan["blueprint"]["risks"]) and any("QEP" in a for a in plan["blueprint"]["acceptance_criteria"])
    assert plan["qep"]["completion_states"] == qep.COMPLETION_STATES
    assert plan["advanced_capabilities"]["quality_equivalence_principle"]["command"].startswith("neuroforge qep")
    assert "workload" in plan["qep"]["rules"][0].lower()
    # different project task text gets its own contract (no cross-task leakage)
    plan2 = build_plan(proj, "Fix typo in README documentation", mode="task")
    assert plan2["blueprint"]["quality_contract"]["task_type"] == "docs" and plan2["blueprint"]["quality_contract"]["contract_fingerprint"] != plan["blueprint"]["quality_contract"]["contract_fingerprint"]


def test_qep_refuses_to_overwrite_active_execution(tmp_path: Path) -> None:
    project = tmp_path / "active-ledger"
    project.mkdir()
    first = qep.start_execution(project, [{"id": "A", "title": "Implement account endpoint"}], request="first")
    assert first["ok"] is True
    execution_id = first["execution_id"]
    rejected = qep.start_execution(project, [{"id": "B", "title": "Implement billing endpoint"}], request="second")
    assert rejected["ok"] is False and "active_execution_exists" in rejected["error"]
    assert qep.execution_status(project)["execution_id"] == execution_id
    assert qep.update_task(project, "A", "IMPLEMENTED", evidence=["endpoint implementation committed"])["ok"]
    rejected_again = qep.start_execution(project, [{"id": "B", "title": "Implement billing endpoint"}], request="second")
    assert rejected_again["ok"] is False and "active_execution_exists" in rejected_again["error"]
    assert qep.update_task(project, "A", "IMPLEMENTED", evidence=["endpoint implemented"])["ok"]
    assert qep.update_task(project, "A", "VERIFIED", evidence=["pytest: 1 passed"], checks={"tests_pass": True})["ok"]
    next_execution = qep.start_execution(project, [{"id": "B", "title": "Implement billing endpoint"}], request="second")
    assert next_execution["ok"] is True and next_execution["execution_id"] != execution_id

def test_qep_review_refuses_to_apply_agent_output_to_replaced_execution(tmp_path: Path, monkeypatch) -> None:
    project = tmp_path / "stale-review"
    project.mkdir()
    assert qep.start_execution(project, [{"id": "A", "title": "Original task", "files": ["src/original.py"]}])["ok"] is True
    assert qep.update_task(project, "A", "IMPLEMENTED", evidence=["original implementation"])["ok"] is True
    assert qep.update_task(project, "A", "VERIFIED", evidence=["original tests passed"], checks={"tests": True})["ok"] is True
    original_execution_id = qep.execution_status(project)["execution_id"]

    original_update_task = qep.update_task

    def replace_execution_before_apply(*args, **kwargs):
        replacement = qep.start_execution(
            project,
            [{"id": "A", "title": "Different replacement task", "files": ["src/replacement.py"]}],
        )
        assert replacement["ok"] is True
        return original_update_task(*args, **kwargs)

    monkeypatch.setattr(qep, "update_task", replace_execution_before_apply)
    reviewed = qep.review_agent_outputs(
        project,
        [{
            "task_id": "A",
            "agent": "stale-agent",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["src/original.py"],
            "evidence": ["stale implementation report"],
        }],
        apply=True,
    )

    assert reviewed["applied"] == []
    assert "execution_changed_since_review" in reviewed["apply_errors"][0]["error"]
    status = qep.execution_status(project)
    assert status["execution_id"] != original_execution_id
    assert status["tasks"]["A"]["state"] == "NOT_STARTED"


def test_qep_update_task_uses_process_local_thread_guard(tmp_path: Path, monkeypatch) -> None:
    project = tmp_path / "thread-guard"
    project.mkdir()
    assert qep.start_execution(project, [{"id": "A", "title": "Implement module A"}])["ok"] is True

    class TrackingGuard:
        entered = 0

        def __enter__(self):
            self.entered += 1
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

    guard = TrackingGuard()
    monkeypatch.setattr(qep, "_EXECUTION_THREAD_LOCK", guard)
    result = qep.update_task(project, "A", "IMPLEMENTED", evidence=["module A written"])
    assert result["ok"] is True
    assert guard.entered == 1


def test_qep_concurrent_task_updates_preserve_both_ledger_changes(tmp_path: Path) -> None:
    project = tmp_path / "concurrent"
    project.mkdir()
    tasks = [
        {"id": "A", "title": "Implement independent module A", "files": ["a.py"]},
        {"id": "B", "title": "Implement independent module B", "files": ["b.py"]},
    ]
    assert qep.start_execution(project, tasks)["ok"] is True

    def implement(task_id: str) -> dict:
        return qep.update_task(
            project, task_id, "IMPLEMENTED",
            evidence=[f"{task_id}.py written"],
            note=f"implemented {task_id}",
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(implement, ["A", "B"]))

    assert all(result["ok"] for result in results)
    status = qep.execution_status(project)
    assert status["summary"]["states"]["IMPLEMENTED"] == 2
    assert status["summary"]["not_started"] == []
    ledger = json.loads((project / ".neuroforge" / "qep" / "execution.json").read_text(encoding="utf-8"))
    assert all(ledger["tasks"][tid]["evidence"] for tid in ("A", "B"))


def test_qep_handoff_blocks_paths_outside_project_and_symlink_escapes(tmp_path: Path) -> None:
    project = tmp_path / "handoff-boundary"
    project.mkdir()
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("do not fingerprint outside project", encoding="utf-8")
    inside = project / "safe.txt"
    inside.write_text("safe project file", encoding="utf-8")

    outside_rel = str(outside).replace("\\", "/")
    created = qep.create_handoff(project, files_touched=["safe.txt", "../outside-secret.txt", str(outside)])
    tracked = created["handoff"]["files_tracked"]
    assert tracked["safe.txt"]["exists"] is True
    assert tracked["../outside-secret.txt"] == {"exists": False, "blocked": "outside_project"}
    assert tracked[outside_rel] == {"exists": False, "blocked": "outside_project"}

    link = project / "outside-link.txt"
    symlink_available = True
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        symlink_available = False  # Symlink creation may be unavailable on restricted Windows runners.
    if symlink_available:
        linked = qep.create_handoff(project, files_touched=["outside-link.txt"])
        assert linked["handoff"]["files_tracked"]["outside-link.txt"] == {"exists": False, "blocked": "outside_project"}

    handoff_path = project / ".neuroforge" / "qep" / "handoff.json"
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    unsafe = {"../outside-secret.txt", outside_rel}
    handoff["files_tracked"] = {
        "../outside-secret.txt": {"exists": True, "sha256": "forged"},
        outside_rel: {"exists": True, "sha256": "forged"},
    }
    if symlink_available:
        handoff["files_tracked"]["outside-link.txt"] = {"exists": True, "sha256": "forged"}
        unsafe.add("outside-link.txt")
    handoff_path.write_text(json.dumps(handoff), encoding="utf-8")
    resumed = qep.resume_from_handoff(project)
    assert set(resumed["changed_files_since_handoff"]) == unsafe
    assert set(resumed["missing_files_since_handoff"]) == unsafe


def test_qep_agent_review_rejects_non_true_checks_and_unapplied_tasks(tmp_path: Path) -> None:
    proj = tmp_path / "review-check-integrity"
    proj.mkdir()
    qep.start_execution(
        proj,
        [
            {"id": "A", "title": "Upstream task", "files": ["a.py"]},
            {"id": "B", "title": "Dependent task", "files": ["b.py"], "depends_on": ["A"]},
        ],
        capacity=2,
    )

    preview = qep.review_agent_outputs(
        proj,
        [{
            "task_id": "A",
            "agent": "agent-preview",
            "claimed_state": "VERIFIED",
            "changed_files": ["a.py"],
            "evidence": ["pytest reported failures"],
            "checks": {"tests": "failed"},
        }],
        apply=False,
    )
    assert preview["review_passed"] is False
    assert preview["integrated"] == []
    assert any("verification_checks_failed" in reason for item in preview["rejected"] for reason in item["reasons"])
    assert qep.execution_status(proj)["tasks"]["A"]["state"] == "NOT_STARTED"

    dependent = qep.review_agent_outputs(
        proj,
        [{
            "task_id": "B",
            "agent": "agent-implementation",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["b.py"],
            "evidence": ["implementation written"],
            "checks": {},
        }],
        apply=True,
    )
    assert dependent["review_passed"] is False
    assert dependent["integrated"] == []
    assert dependent["applied"] == []
    assert any("dependencies_not_verified" in reason for item in dependent["rejected"] for reason in item["reasons"])
    assert qep.execution_status(proj)["tasks"]["B"]["state"] == "NOT_STARTED"

def test_qep_agent_review_without_execution_cannot_claim_integration(tmp_path: Path) -> None:
    proj = tmp_path / "review-without-execution"
    proj.mkdir()
    result = qep.review_agent_outputs(
        proj,
        [{
            "task_id": "A",
            "agent": "agent-without-plan",
            "claimed_state": "VERIFIED",
            "changed_files": ["a.py"],
            "evidence": ["pytest: 1 passed"],
            "checks": {"tests": True},
        }],
        apply=False,
    )
    assert result["review_passed"] is False
    assert result["integrated"] == []
    assert result["rejected"][0]["reasons"] == ["no_active_execution"]


def test_qep_review_preview_is_not_integration_and_check_lists_are_rejected(tmp_path: Path) -> None:
    project = tmp_path / "review-preview"
    project.mkdir()
    qep.start_execution(project, [{"id": "A", "title": "Task A", "files": ["a.py"]}], capacity=1)

    malformed = qep.review_agent_outputs(project, [{
        "task_id": "A", "agent": "agent-1", "claimed_state": "VERIFIED",
        "changed_files": ["a.py"], "evidence": ["pytest reported success"], "checks": ["tests"],
    }], apply=False)
    assert malformed["review_passed"] is False
    assert malformed["accepted"] == [] and malformed["integrated"] == []
    assert any("acceptance_checks_must_be_boolean_map" in item["reasons"] for item in malformed["rejected"])

    output = {
        "task_id": "A", "agent": "agent-1", "claimed_state": "VERIFIED",
        "changed_files": ["a.py"], "evidence": ["agent-reported pytest success"], "checks": {"tests": True},
    }
    preview = qep.review_agent_outputs(project, [output], apply=False)
    assert preview["review_passed"] is True
    assert preview["accepted"] == ["A"] and preview["integrated"] == [] and preview["applied"] == []
    assert preview["integration_status"] == "PREVIEW_ONLY"
    assert preview["verification_pending"] == ["A"] and preview["independent_verification_required"] is True
    assert preview["checks_executed"] is False
    assert preview["evidence_provenance"] == "agent_reported_not_independently_executed"
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "NOT_STARTED"

    applied = qep.review_agent_outputs(project, [output], apply=True)
    assert applied["review_passed"] is True
    assert applied["accepted"] == ["A"] and applied["integrated"] == ["A"]
    assert applied["integration_status"] == "APPLIED_PENDING_VERIFICATION"
    assert applied["verification_pending"] == ["A"]
    assert applied["independent_verification_required"] is True
    assert applied["applied"] == [{"task_id": "A", "state": "IMPLEMENTED", "reported_state": "VERIFIED", "verification_pending": True, "changed_files": ["a.py"]}]
    task = qep.execution_status(project)["tasks"]["A"]
    assert task["state"] == "IMPLEMENTED"
    assert task["checks"] == {}
    verified = qep.update_task(project, "A", "VERIFIED", evidence=["independent pytest execution: 3 passed"], checks={"tests": True})
    assert verified["ok"] is True and qep.execution_status(project)["tasks"]["A"]["state"] == "VERIFIED"
    project = tmp_path / "thread-guard"
    project.mkdir()
    assert qep.start_execution(project, [{"id": "A", "title": "Implement module A"}])["ok"] is True

    class TrackingGuard:
        entered = 0

        def __enter__(self):
            self.entered += 1
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

    guard = TrackingGuard()
    monkeypatch.setattr(qep, "_EXECUTION_THREAD_LOCK", guard)
    result = qep.update_task(project, "A", "IMPLEMENTED", evidence=["module A written"])
    assert result["ok"] is True
    assert guard.entered == 1


def test_qep_concurrent_task_updates_preserve_both_ledger_changes(tmp_path: Path) -> None:
    project = tmp_path / "concurrent"
    project.mkdir()
    tasks = [
        {"id": "A", "title": "Implement independent module A", "files": ["a.py"]},
        {"id": "B", "title": "Implement independent module B", "files": ["b.py"]},
    ]
    assert qep.start_execution(project, tasks)["ok"] is True

    def implement(task_id: str) -> dict:
        return qep.update_task(
            project, task_id, "IMPLEMENTED",
            evidence=[f"{task_id}.py written"],
            note=f"implemented {task_id}",
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(implement, ["A", "B"]))

    assert all(result["ok"] for result in results)
    status = qep.execution_status(project)
    assert status["summary"]["states"]["IMPLEMENTED"] == 2
    assert status["summary"]["not_started"] == []
    ledger = json.loads((project / ".neuroforge" / "qep" / "execution.json").read_text(encoding="utf-8"))
    assert all(ledger["tasks"][tid]["evidence"] for tid in ("A", "B"))


def test_qep_handoff_blocks_paths_outside_project_and_symlink_escapes(tmp_path: Path) -> None:
    project = tmp_path / "handoff-boundary"
    project.mkdir()
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("do not fingerprint outside project", encoding="utf-8")
    inside = project / "safe.txt"
    inside.write_text("safe project file", encoding="utf-8")

    outside_rel = str(outside).replace("\\", "/")
    created = qep.create_handoff(project, files_touched=["safe.txt", "../outside-secret.txt", str(outside)])
    tracked = created["handoff"]["files_tracked"]
    assert tracked["safe.txt"]["exists"] is True
    assert tracked["../outside-secret.txt"] == {"exists": False, "blocked": "outside_project"}
    assert tracked[outside_rel] == {"exists": False, "blocked": "outside_project"}

    link = project / "outside-link.txt"
    symlink_available = True
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        symlink_available = False  # Symlink creation may be unavailable on restricted Windows runners.
    if symlink_available:
        linked = qep.create_handoff(project, files_touched=["outside-link.txt"])
        assert linked["handoff"]["files_tracked"]["outside-link.txt"] == {"exists": False, "blocked": "outside_project"}

    handoff_path = project / ".neuroforge" / "qep" / "handoff.json"
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    unsafe = {"../outside-secret.txt", outside_rel}
    handoff["files_tracked"] = {
        "../outside-secret.txt": {"exists": True, "sha256": "forged"},
        outside_rel: {"exists": True, "sha256": "forged"},
    }
    if symlink_available:
        handoff["files_tracked"]["outside-link.txt"] = {"exists": True, "sha256": "forged"}
        unsafe.add("outside-link.txt")
    handoff_path.write_text(json.dumps(handoff), encoding="utf-8")
    resumed = qep.resume_from_handoff(project)
    assert set(resumed["changed_files_since_handoff"]) == unsafe
    assert set(resumed["missing_files_since_handoff"]) == unsafe


def test_qep_agent_review_rejects_non_true_checks_and_unapplied_tasks(tmp_path: Path) -> None:
    proj = tmp_path / "review-check-integrity"
    proj.mkdir()
    qep.start_execution(
        proj,
        [
            {"id": "A", "title": "Upstream task", "files": ["a.py"]},
            {"id": "B", "title": "Dependent task", "files": ["b.py"], "depends_on": ["A"]},
        ],
        capacity=2,
    )

    preview = qep.review_agent_outputs(
        proj,
        [{
            "task_id": "A",
            "agent": "agent-preview",
            "claimed_state": "VERIFIED",
            "changed_files": ["a.py"],
            "evidence": ["pytest reported failures"],
            "checks": {"tests": "failed"},
        }],
        apply=False,
    )
    assert preview["review_passed"] is False
    assert preview["integrated"] == []
    assert any("verification_checks_failed" in reason for item in preview["rejected"] for reason in item["reasons"])
    assert qep.execution_status(proj)["tasks"]["A"]["state"] == "NOT_STARTED"

    dependent = qep.review_agent_outputs(
        proj,
        [{
            "task_id": "B",
            "agent": "agent-implementation",
            "claimed_state": "IMPLEMENTED",
            "changed_files": ["b.py"],
            "evidence": ["implementation written"],
            "checks": {},
        }],
        apply=True,
    )
    assert dependent["review_passed"] is False
    assert dependent["integrated"] == []
    assert dependent["applied"] == []
    assert any("dependencies_not_verified" in reason for item in dependent["rejected"] for reason in item["reasons"])
    assert qep.execution_status(proj)["tasks"]["B"]["state"] == "NOT_STARTED"

def test_qep_agent_review_without_execution_cannot_claim_integration(tmp_path: Path) -> None:
    proj = tmp_path / "review-without-execution"
    proj.mkdir()
    result = qep.review_agent_outputs(
        proj,
        [{
            "task_id": "A",
            "agent": "agent-without-plan",
            "claimed_state": "VERIFIED",
            "changed_files": ["a.py"],
            "evidence": ["pytest: 1 passed"],
            "checks": {"tests": True},
        }],
        apply=False,
    )
    assert result["review_passed"] is False
    assert result["integrated"] == []
    assert result["rejected"][0]["reasons"] == ["no_active_execution"]


def test_qep_review_preview_is_not_integration_and_check_lists_are_rejected(tmp_path: Path) -> None:
    project = tmp_path / "review-preview"
    project.mkdir()
    qep.start_execution(project, [{"id": "A", "title": "Task A", "files": ["a.py"]}], capacity=1)

    malformed = qep.review_agent_outputs(project, [{
        "task_id": "A", "agent": "agent-1", "claimed_state": "VERIFIED",
        "changed_files": ["a.py"], "evidence": ["pytest reported success"], "checks": ["tests"],
    }], apply=False)
    assert malformed["review_passed"] is False
    assert malformed["accepted"] == [] and malformed["integrated"] == []
    assert any("acceptance_checks_must_be_boolean_map" in item["reasons"] for item in malformed["rejected"])

    output = {
        "task_id": "A", "agent": "agent-1", "claimed_state": "VERIFIED",
        "changed_files": ["a.py"], "evidence": ["agent-reported pytest success"], "checks": {"tests": True},
    }
    preview = qep.review_agent_outputs(project, [output], apply=False)
    assert preview["review_passed"] is True
    assert preview["accepted"] == ["A"] and preview["integrated"] == [] and preview["applied"] == []
    assert preview["integration_status"] == "PREVIEW_ONLY"
    assert preview["verification_pending"] == ["A"] and preview["independent_verification_required"] is True
    assert preview["checks_executed"] is False
    assert preview["evidence_provenance"] == "agent_reported_not_independently_executed"
    assert qep.execution_status(project)["tasks"]["A"]["state"] == "NOT_STARTED"

    applied = qep.review_agent_outputs(project, [output], apply=True)
    assert applied["review_passed"] is True
    assert applied["accepted"] == ["A"] and applied["integrated"] == ["A"]
    assert applied["integration_status"] == "APPLIED_PENDING_VERIFICATION"
    assert applied["verification_pending"] == ["A"]
    assert applied["independent_verification_required"] is True
    assert applied["applied"] == [{"task_id": "A", "state": "IMPLEMENTED", "reported_state": "VERIFIED", "verification_pending": True, "changed_files": ["a.py"]}]
    task = qep.execution_status(project)["tasks"]["A"]
    assert task["state"] == "IMPLEMENTED"
    assert task["checks"] == {}
    verified = qep.update_task(project, "A", "VERIFIED", evidence=["independent pytest execution: 3 passed"], checks={"tests": True})
    assert verified["ok"] is True and qep.execution_status(project)["tasks"]["A"]["state"] == "VERIFIED"
