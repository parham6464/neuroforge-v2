from __future__ import annotations

import json
from pathlib import Path


def test_aeaf_strategy_classification_similarity_and_scenario_a_repeated_parameter_tuning() -> None:
    from neuroforge import aeaf

    first = aeaf.classify_strategy("Increase RSI period from 14 to 21")
    second = aeaf.classify_strategy("Adjust RSI period from 21 to 28")
    assert first["level"] == "parameter"
    assert first["family"] == second["family"] == "rsi"
    assert aeaf.strategy_similarity(first, second) >= 0.8

    distinct = aeaf.classify_strategy("Redesign the execution engine with an event-driven order matching architecture")
    assert distinct["level"] in {"architectural", "conceptual", "method"}
    assert aeaf.strategy_similarity(first, distinct) < 0.6

    state = aeaf.new_state("Improve trading strategy returns", domain="financial_trading")
    for index, (period, progress) in enumerate([(14, False), (18, False), (21, False), (28, False), (34, False)], start=1):
        outcome = aeaf.record_attempt(
            state,
            f"Tune RSI period to {period}",
            result="failed",
            family="trading_momentum",
            level="parameter",
            error_cause="drawdown remains high",
            progress=progress,
            evidence=[f"backtest-run-{index}: drawdown 31%"],
        )
    assessment = outcome["assessment"]
    assert assessment["fixation_detected"] is True
    assert assessment["productive"] is False
    assert assessment["mode"] in {"RESET", "DIVERGENT"}
    signal_ids = {item["id"] for item in assessment["signals"]}
    assert {"strategy_repetition", "parameter_only_variation"} <= signal_ids
    assert any(item["id"] in {"no_meaningful_progress", "same_failure_loop"} for item in assessment["signals"])

    brief = aeaf.generate_reset_brief(state)
    assert brief["original_objective"] == "Improve trading strategy returns"
    assert brief["preferred_strategy_set_aside"] is True
    assert len(brief["perspectives"]) >= 3
    assert len({item["strategy_level"] for item in brief["perspectives"]}) >= 2
    assert brief["mode_transition"]["to"] == "RESET"


def test_aeaf_scenario_b_incorrect_initial_assumption_and_reassessment() -> None:
    from neuroforge import aeaf

    state = aeaf.new_state("Make checkout faster for production users")
    aeaf.add_constraint(state, "Do not change the checkout flow", explicit=True, source="user")
    assumption = aeaf.add_constraint(state, "Database queries are the only bottleneck", explicit=False, source="agent")
    assert assumption["hard"] is False
    for _ in range(3):
        aeaf.record_attempt(state, "Add database composite index", result="failed", family="db_index", level="parameter", error_cause="latency unchanged")
    brief = aeaf.generate_reset_brief(state)
    assert brief["original_objective"] == "Make checkout faster for production users"
    assert any(item["text"] == "Do not change the checkout flow" for item in brief["hard_constraints"])
    assert any(item["text"] == "Database queries are the only bottleneck" for item in brief["assumptions_reconsider"])
    questions = " ".join(brief["questions"]).lower()
    assert "initial interpretation" in questions and "assuming" in questions
    updated = aeaf.update_assumption(state, assumption["id"], confidence=0.1, reason="latency unchanged after index")
    assert updated["confidence"] == 0.1
    rejected = aeaf.update_assumption(state, assumption["id"], rejected=True, reason="frontend render measured slow")
    assert rejected["rejected"] is True and state["soft_assumptions"][0]["revisable"] is True


def test_aeaf_scenario_c_architecture_blocker_scenario_d_false_impossibility() -> None:
    from neuroforge import aeaf

    state = aeaf.new_state("Keep API responsive under concurrent writes")
    for _ in range(4):
        aeaf.record_attempt(state, "Tune lock timeout value", result="failed", family="lock_tuning", level="parameter", error_cause="global lock contention")
    state["unexplored_alternatives"].append("Replace the global lock with per-key locking")
    c_assessment = aeaf.assess_exploration(state)
    assert c_assessment["fixation_detected"] is True
    assert any(item["id"] in {"local_variation_only", "shrinking_search_space"} for item in c_assessment["signals"])
    brief = aeaf.generate_reset_brief(state)
    assert any("architecture" in item["name"].lower() or "architect" in (item.get("lens") or "").lower() for item in brief["perspectives"])
    assert any("per-key" in item for item in brief["recovered_possibilities"])

    false_state = aeaf.new_state("Automate customer refunds")
    aeaf.record_attempt(
        false_state,
        "Concluded impossible because no library exists",
        result="failed",
        family="no_library",
        level="conceptual",
        error_cause="not attempted",
    )
    false_state["unexplored_alternatives"].append("Call the documented refund REST endpoint directly")
    assessment = aeaf.assess_exploration(false_state)
    assert any(item["id"] == "unsupported_impossibility" for item in assessment["signals"])
    impossibility = aeaf.impossibility_assessment(false_state)
    assert impossibility["can_conclude_impossible"] is False
    assert any("explicit verified limitation" in item for item in impossibility["missing_evidence"])
    reset = aeaf.generate_reset_brief(false_state)
    assert any("refund" in str(item).lower() for item in reset["recovered_possibilities"])
    assert reset["mode_transition"]["to"] in {"RESET", "DIVERGENT"}


def test_aeaf_scenario_e_genuine_impossibility_and_scenario_g_productive_iteration() -> None:
    from neuroforge import aeaf

    state = aeaf.new_state("Write data to a read-only partner API")
    bad = aeaf.record_verified_limitation(state, "Partner API is read-only", evidence=[], search_boundary="")
    assert bad["ok"] is False and bad["errors"]
    good = aeaf.record_verified_limitation(
        state,
        "Partner API only exposes read-only endpoints; no write scope exists",
        evidence=["openapi.json: only GET endpoints; OAuth scopes contain read only"],
        search_boundary="All documented endpoints and admin scopes were inspected",
    )
    assert good["ok"] is True
    aeaf.record_attempt(state, "Retry POST endpoint", result="failed", family="api_write", level="tactical", error_cause="405 method not allowed")
    outcome = aeaf.assess_exploration(state)
    assert outcome["mode"] == "ESCALATION"
    assert aeaf.impossibility_assessment(state)["can_conclude_impossible"] is True
    brief = aeaf.generate_reset_brief(state)
    assert brief["stop_condition"]["can_stop"] is True
    assert brief["valid_alternatives"]

    productive = aeaf.new_state("Reduce p99 API latency from 1800ms to below 400ms", domain="software")
    attempts = [
        ("Add database index on tenant_id", "method", 0.2),
        ("Cache repeated catalog reads", "method", 0.45),
        ("Move image processing to a background worker", "architectural", 0.65),
        ("Reformulate requirement: stream list pages instead of full payload", "problem_reformulation", 0.85),
    ]
    for description, level, progress in attempts:
        result = aeaf.record_attempt(
            productive,
            description,
            result="partial",
            family=f"latency_{level}_{progress}",
            level=level,
            error_cause="p99 still above target",
            progress=progress,
            evidence=[f"measured p99 progress={progress}"],
        )
    assessment = result["assessment"]
    assert assessment["productive"] is True
    assert assessment["fixation_detected"] is False
    assert assessment["mode"] != "RESET"


def test_aeaf_scenario_f_new_evidence_revisits_rejected_approach_without_blacklisting() -> None:
    from neuroforge import aeaf

    state = aeaf.new_state("Add background job processing")
    hypothesis = aeaf.add_hypothesis(state, "Use SQLite WAL with a worker queue", "No extra service is available", strategy_family="sqlite_queue", evidence=["docs mention WAL"])
    outcome = aeaf.record_attempt(state, "SQLite WAL queue worker", result="failed", family="sqlite_queue", level="architectural", error_cause="write locking under load", hypothesis_id=hypothesis["id"])
    rejected = aeaf.record_experiment(
        state,
        hypothesis["id"],
        description="Run concurrent write load",
        expected="p99 under 200ms",
        actual="write locked at 40 concurrent writers",
        result="failed",
        decision="reject",
        scope="single-host SQLite WAL queue, 3.11, 40 concurrent writers",
    )
    assert rejected["decision"] == "reject"
    assert rejected["ruled_out_scope"]
    no_basis = aeaf.revisit_strategy(state, outcome["attempt"]["id"])
    assert no_basis["ok"] is False
    revisited = aeaf.revisit_strategy(
        state,
        outcome["attempt"]["id"],
        reason="conditions_changed",
        conditions_changed="Upgraded to a build with concurrent-write support and write sharding",
        new_evidence=["benchmark: 40 writers p99=140ms on new build"],
    )
    assert revisited["ok"] is True
    assert revisited["reopened"] is True
    assert revisited["permanently_blacklisted"] is False
    assert revisited["confidence"] > rejected["confidence"]
    assert state["failed_approaches"] == [] or all(item.get("permanently_blacklisted") is False for item in state["failed_approaches"])


def test_aeaf_scenario_h_independent_reasoning_i_constraint_integrity_j_cross_domain() -> None:
    from neuroforge import aeaf

    state = aeaf.new_state("Build a reliable synchronization service", domain="distributed_systems")
    hard = aeaf.add_constraint(state, "Never use Redis", explicit=True, source="user")
    assert hard["hard"] is True
    soft = aeaf.add_constraint(state, "Use a single SQLite file", explicit=False, source="agent")
    assert soft["hard"] is False
    for _ in range(3):
        aeaf.record_attempt(state, "Retry SQLite busy_timeout with a larger value", result="failed", family="sqlite_retry", level="parameter", error_cause="database is locked")
    brief = aeaf.generate_reset_brief(state)
    assert brief["original_objective"] == "Build a reliable synchronization service"
    assert any(item["text"] == "Never use Redis" for item in brief["hard_constraints"])
    assert any(item["text"] == "Use a single SQLite file" for item in brief["assumptions_reconsider"])
    assert brief["independent_reasoning"] is True
    assert len(brief["questions"]) >= 6
    assert len({item["strategy_level"] for item in brief["perspectives"]}) >= 3

    assert aeaf.check_strategy_against_constraints(state, "Use Redis sorted sets for queues")["allowed"] is False
    assert "Never use Redis" in " ".join(aeaf.check_strategy_against_constraints(state, "Use Redis sorted sets for queues")["violations"])
    assert aeaf.check_strategy_against_constraints(state, "Use a filesystem outbox and SQLite WAL")["allowed"] is True

    finance = aeaf.new_state("Improve long-only portfolio Sharpe ratio", domain="financial_trading")
    for _ in range(3):
        aeaf.record_attempt(finance, "Change moving average window from 20 to 50", result="failed", family="trend_filter", level="parameter", error_cause="overfitting, walk-forward Sharpe negative", evidence=["walk-forward 2024-2026 negative"])
    finance_assessment = aeaf.assess_exploration(finance)
    assert finance_assessment["fixation_detected"] is True
    assert "financial_trading" == finance["domain"]
    finance_brief = aeaf.generate_reset_brief(finance)
    assert finance_brief["perspectives"] and finance_brief["original_objective"].startswith("Improve long-only")


def test_aeaf_state_persistence_planner_integration_and_cli(tmp_path: Path) -> None:
    from conftest import run_cli

    from neuroforge import aeaf
    from neuroforge.planner import build_plan

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    state = aeaf.new_state("Fix the flaky import pipeline", domain="software")
    for _ in range(3):
        aeaf.record_attempt(state, "Increase retry timeout from 10 to 20", result="failed", family="retry", level="parameter", error_cause="connection reset")
    saved = aeaf.save_state(project, state, task_id="pipeline-task")
    assert saved["ok"] is True
    loaded = aeaf.load_state(project, "pipeline-task")
    assert loaded["original_objective"] == "Fix the flaky import pipeline"
    assert aeaf.load_latest_state(project)["task_id"] == "pipeline-task"

    plan = build_plan(project, "Fix the flaky import pipeline", mode="full_engineering")
    route_ids = {item["id"] for item in plan["route"]["maps"]}
    assert {"NF-15", "NF-16"} <= route_ids
    assert plan["aeaf"]["fixation_detected"] is True
    assert plan["aeaf"]["mode"] in {"RESET", "DIVERGENT"}
    assert plan["aeaf"]["recommended_actions"]
    assert any(step["map"] == "NF-16" for step in plan["blueprint"]["steps"])
    assert plan["pesm"]["principle"].startswith("Understand Everything")
    assert plan["pesm"]["workflow"][0] == "UNDERSTAND"
    assert plan["dsi"]["available"] is True

    cli_init = run_cli(["aeaf", "init", "--project", str(project), "--task-id", "cli-task", "--objective", "Fix build", "--json"])
    assert cli_init.returncode == 0, cli_init.stderr.decode("utf-8", "replace")
    assert json.loads(cli_init.stdout.decode("utf-8"))["state"]["original_objective"] == "Fix build"
    cli_attempt = run_cli([
        "aeaf", "attempt", "--project", str(project), "--task-id", "cli-task",
        "--description", "Tune timeout value", "--family", "timeout", "--level", "parameter",
        "--result", "failed", "--error-cause", "still slow", "--json",
    ])
    assert cli_attempt.returncode == 0, cli_attempt.stderr.decode("utf-8", "replace")
    assert json.loads(cli_attempt.stdout.decode("utf-8"))["attempt"]["description"] == "Tune timeout value"
    cli_status = run_cli(["aeaf", "status", "--project", str(project), "--task-id", "cli-task", "--json"])
    assert cli_status.returncode == 0
    assert json.loads(cli_status.stdout.decode("utf-8"))["assessment"]["mode"]
