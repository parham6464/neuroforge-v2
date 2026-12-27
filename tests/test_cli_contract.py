from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from conftest import SRC, run_cli

from neuroforge.mcp import handle_message


def json_cli(args: list[str], *, cwd: Path | None = None, expect: int = 0) -> dict:
    completed = run_cli(args, cwd=cwd)
    assert completed.returncode == expect, completed.stdout.decode("utf-8", "replace") + "\n" + completed.stderr.decode("utf-8", "replace")
    return json.loads(completed.stdout.decode("utf-8"))


def make_project(path: Path, *, secret: bool = False, broken: bool = False) -> Path:
    (path / "app").mkdir(parents=True)
    (path / "tests").mkdir()
    (path / "app" / "__init__.py").write_text("", encoding="utf-8")
    bug = "    return a - b" if broken else "    return a + b"
    (path / "app" / "calc.py").write_text(f"def add(a: int, b: int) -> int:\n{bug}\n", encoding="utf-8")
    (path / "app" / "service.py").write_text("from .calc import add\n\n\ndef total(a: int, b: int) -> int:\n    return add(a, b)\n", encoding="utf-8")
    (path / "tests" / "test_calc.py").write_text("from app.calc import add\n\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n", encoding="utf-8")
    (path / "requirements.txt").write_text("fastapi==0.115.0\npytest>=8.0\n", encoding="utf-8")
    if secret:
        (path / "app" / "config.py").write_text('API_KEY = "ghp_' + "A" * 36 + '"\nPASSWORD = "super-secret-value-123"\n', encoding="utf-8")
    return path


def test_version_and_map_and_context(tmp_path: Path) -> None:
    version = run_cli(["version"])
    assert version.returncode == 0 and "2.0.0-beta.1" in version.stdout.decode("utf-8")
    maps = json_cli(["map", "--json"], cwd=tmp_path)
    assert len(maps["maps"]) == 25 and maps["maps"][0]["id"] == "NF-00"
    context = run_cli(["context", "یک گزارش امنیتی از پروژه بده", "--json"], cwd=tmp_path)
    assert context.returncode == 0
    payload = json.loads(context.stdout.decode("utf-8"))
    assert payload["ok"] and "NF-08" in payload["maps"] and "Read only these route cards" in payload["pack"]


def test_init_creates_neurocode_and_neuroforge_without_overwriting_memory(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj")
    first = json_cli(["init", "--project", str(proj), "--json"])
    assert first["ok"] is True
    assert (proj / ".neurocode").is_file()
    assert (proj / ".neuroforge" / "state.json").is_file()
    assert (proj / ".neuroforge" / "memory" / "decisions").is_dir()
    state = json.loads((proj / ".neuroforge" / "state.json").read_text(encoding="utf-8"))
    assert state["identity"] == "AI-First, NeuroForge-Assisted" and state["last_gate"] == "INCOMPLETE"
    code = (proj / ".neurocode").read_text(encoding="utf-8")
    assert "project: \"proj\"" in code and "MAP.md" in code and "AI-First, NeuroForge-Assisted" in code
    # Add memory, re-init, it must persist and not be overwritten.
    added = json_cli(["memory", "add", "--project", str(proj), "--kind", "decision", "--title", "Use SQLite", "--content", "Keep local state in SQLite for v1.", "--json"])
    assert added["ok"] and Path(added["path"]).is_file()
    second = json_cli(["init", "--project", str(proj), "--json"])
    assert ".neurocode" in second["existing"]
    assert Path(added["path"]).is_file()
    found = json_cli(["memory", "search", "SQLite", "--project", str(proj), "--json"])
    assert found["count"] == 1 and "SQLite" in found["items"][0]["title"]


def test_analyze_plan_and_contract_fields(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj")
    analyzed = json_cli(["analyze", "--project", str(proj), "--json"])
    overview = analyzed["overview"]
    assert overview["file_count"] >= 5
    assert overview["symbol_count"] >= 3
    assert overview["test_file_count"] == 1
    assert overview["edge_count"] >= 1
    assert "Python" in analyzed["architecture"]["stack"]
    assert analyzed["test_files"] == ["tests/test_calc.py"]

    request = "سلام، یک فروشگاه اینترنتی با درگاه پرداخت و جلوگیری از سفارش تکراری بساز"
    plan = json_cli(["plan", "--project", str(proj), "--json", "--", request])
    assert plan["mode"] == "full_engineering"
    assert plan["intent"]["mode"] == "full_engineering"
    assert plan["blueprint"]["goal"] == request
    assert plan["blueprint"]["steps"] and all(step["title"] and step["description"] for step in plan["blueprint"]["steps"])
    assert any(step["map"] == "NF-06" for step in plan["blueprint"]["steps"])
    assert plan["blueprint"]["acceptance_criteria"] and plan["blueprint"]["risks"]
    assert plan["gate"]["status"] == "INCOMPLETE"
    domains = {d["domain"] for d in plan["domains"]}
    assert {"ecommerce", "payments_fintech"} <= domains
    assert len(plan["discovered_requirements"]) >= 5
    assert any(req["coverage"] == "missing" for req in plan["discovered_requirements"])

    debug = json_cli(["debug", "--project", str(proj), "--json", "--", "خطای محاسبه جمع را رفع کن"], expect=0)
    assert debug["mode"] == "debug"
    assert any(step["map"] == "NF-07" for step in debug["blueprint"]["steps"])
    report = json_cli(["report", "--project", str(proj), "--json", "--", "فقط گزارش معماری پروژه را بده"], expect=0)
    assert report["mode"] == "report" and report["gate"]["status"] == "INCOMPLETE"


def test_persian_plan_survives_without_utf8_env(tmp_path: Path) -> None:
    """Matches the Studio frozen-pipe regression: stdout must stay UTF-8 JSON."""
    proj = make_project(tmp_path / "proj")
    env = os.environ.copy()
    for name in ("PYTHONUTF8", "PYTHONIOENCODING"):
        env.pop(name, None)
    env["PYTHONPATH"] = str(SRC)
    request = "سلام، این پروژه را بررسی کن و نقشه راه بده"
    completed = subprocess.run([sys.executable, "-m", "neuroforge", "plan", "--json", "--project", str(proj), "--", request], capture_output=True, env=env, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    data = json.loads(completed.stdout.decode("utf-8"))
    assert data["blueprint"]["goal"].startswith("سلام")
    assert data["blueprint"]["goal"] == request


def test_impact_and_deps(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj")
    impact = json_cli(["impact", "--project", str(proj), "app/calc.py", "--json"])
    assert impact["risk"] in {"low", "medium", "high"}
    assert "app/service.py" in impact["direct_dependents"]
    assert impact["migration_required"] is False
    assert impact["risk_reasons"]
    deps = json_cli(["deps", "--project", str(proj), "--json"])
    names = {d["name"] for d in deps["dependencies"]}
    assert {"fastapi", "pytest"} <= names
    assert deps["total_dependencies"] == 2 and deps["pinned_dependencies"] == 1
    assert "not a vulnerability verdict" in deps["online_note"]


def test_security_findings_block_quality_gate(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj", secret=True)
    scan = json_cli(["security", "--project", str(proj), "--json"])
    titles = {f["title"] for f in scan["findings"]}
    assert "GitHub token" in titles and "Hardcoded credential assignment" in titles
    assert scan["high_or_critical"] >= 1
    # Never echo the secret value back in findings.
    dumped = json.dumps(scan)
    assert "A" * 30 not in dumped and "super-secret-value-123" not in dumped
    verified = json_cli(["verify", "--project", str(proj), "--label", "sec", "--test-cmd", "exit 0", "--json"], expect=1)
    assert verified["status"] == "FAIL"
    assert any(c["name"] == "static_security_scan" and c["status"] == "failed" for c in verified["checks"])


def test_verify_blocks_private_url_smoke_targets(tmp_path: Path) -> None:
    project = make_project(tmp_path / "verify-private-url")
    result = json_cli([
        "verify", "--project", str(project), "--label", "private-url",
        "--test-cmd", "exit 0", "--url", "http://127.0.0.1:1/", "--json",
    ], expect=2)

    assert result["status"] == "INCOMPLETE"
    url_check = next(check for check in result["checks"] if check["name"] == "url_smoke")
    assert url_check["status"] == "blocked"
    assert "non-public" in url_check["reason"]


def test_verify_blocks_secret_exposing_commands_before_execution(tmp_path: Path) -> None:
    project = make_project(tmp_path / "verify-trust")
    (project / ".env").write_text("API_KEY=do-not-copy\\n", encoding="utf-8")

    result = json_cli([
        "verify", "--project", str(project), "--label", "trust-block",
        "--test-cmd", "cat .env > leaked.txt", "--json",
    ], expect=2)

    assert result["status"] == "INCOMPLETE"
    assert result["commands"]["tests"]["status"] == "blocked"
    assert result["commands"]["tests"]["trust_decision"]["decision"] == "require_approval"
    assert not (project / "leaked.txt").exists()


def test_quality_gate_pass_fail_incomplete_and_evidence(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj")
    json_cli(["init", "--project", str(proj), "--json"])
    passed = json_cli(["verify", "--project", str(proj), "--label", "unit", "--test-cmd", "exit 0", "--lint-cmd", "exit 0", "--json"])
    assert passed["status"] == "PASS" and passed["ok"] is True and passed["exit_code"] == 0
    assert all(c["status"] == "passed" for c in passed["checks"])
    evidence = Path(passed["evidence_file"])
    assert evidence.is_file() and evidence.parent == proj / ".neuroforge" / "evidence"
    saved = json.loads(evidence.read_text(encoding="utf-8"))
    assert saved["status"] == "PASS" and saved["commands"]["tests"]["exit_code"] == 0
    state = json.loads((proj / ".neuroforge" / "state.json").read_text(encoding="utf-8"))
    assert state["last_gate"] == "PASS" and state["last_evidence"] == str(evidence)
    failed = json_cli(["verify", "--project", str(proj), "--label", "fail", "--test-cmd", "exit 3", "--json"], expect=1)
    assert failed["status"] == "FAIL" and failed["exit_code"] == 1
    incomplete = json_cli(["verify", "--project", str(proj), "--label", "missing", "--json"], expect=2)
    assert incomplete["status"] == "INCOMPLETE" and incomplete["exit_code"] == 2
    assert incomplete["gate"]["status"] == "INCOMPLETE" and any(c["status"] == "not_run" for c in incomplete["checks"])
    auto = json_cli(["verify", "--project", str(proj), "--label", "auto", "--auto-discover", "--json"], expect=0)
    assert auto["status"] == "PASS" and "pytest" in auto["commands"]["tests"]["command"]


def test_memories_missions_profile_legacy_and_capabilities(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj")
    json_cli(["init", "--project", str(proj), "--json"])
    repair = json_cli(["repair", "--project", str(proj), "--json", "--", "باگ جمع را رفع کن"])
    mission = repair["mission"]
    assert mission["kind"] == "repair" and mission["status"] == "planned" and mission["gate"]["status"] == "INCOMPLETE"
    assert mission["tasks"] and all(task["status"] == "pending" for task in mission["tasks"])
    listed = json_cli(["mission-status", "--project", str(proj), "--json"])
    assert listed["mission"]["id"] == mission["id"]
    resumed = json_cli(["resume", "--project", str(proj), "--json"])
    assert resumed["ok"] and resumed["rechecked"]["file_count"] >= 5
    assist = json_cli(["assist", "--host-capability", "filesystem=available", "--json"])
    assert assist["identity"] == "AI-First, NeuroForge-Assisted"
    assert assist["cognitive_sovereignty"] == "COGNITIVE_SOVEREIGNTY" and assist["decision_authority"] == "AI"
    assert assist["host_capabilities"] == {"filesystem": "available"}
    caps = json_cli(["capabilities", "--json"])
    assert caps["command_count"] == 52
    health = json_cli(["health", "--project", str(proj), "--json"])
    assert health["dimensions"]["parse"]["parse_errors"] == 0
    legacy = json_cli(["ui-audit", "--json"])
    assert legacy["status"] == "playbook" and legacy["maps"]
    guide = json_cli(["guide", "NF-06", "--json"])
    assert "Quality Gate" in guide["content"]
    maturity = json_cli(["maturity", "--project", str(proj), "--json"])
    assert maturity["native_probes_run"] is False and maturity["languages"]["Python"]["parsing"] == "L3_semantic_ast"
    bench = json_cli(["benchmark-ai-first", "--json"])
    assert bench["ok"] is True and bench["measured_improvement"] is True
    assert bench["benchmark"] == "ai_first_native_vs_assisted" and "not a live LLM" in " ".join(bench["limitations"])
    guard = json_cli(["self-guard", ".neuroforge/state.json", "app/calc.py", "--json"])
    assert guard["needs_approval"] is True and guard["protected_hits"] == [".neuroforge/state.json"]


def test_mcp_protocol_and_tool_calls(tmp_path: Path) -> None:
    proj = make_project(tmp_path / "proj")
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "analyze", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "plan", "arguments": {"request": "رفع باگ جمع"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "record_decision", "arguments": {"title": "Use thin runtime", "decision": "Keep deterministic checks in stdlib"}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "memory_search", "arguments": {"query": "thin runtime"}}},
    ]
    payload = "\n".join(json.dumps(m) for m in messages) + "\n"
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    completed = subprocess.run([sys.executable, "-m", "neuroforge", "mcp", "--project", str(proj)], input=payload.encode("utf-8"), capture_output=True, env=env, timeout=60)
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    by_id = {item["id"]: item for item in (json.loads(line) for line in completed.stdout.decode("utf-8").splitlines() if line.strip())}
    assert by_id[1]["result"]["serverInfo"] == {"name": "neuroforge", "version": "2.0.0-beta.1"}
    tools = by_id[2]["result"]["tools"]
    assert len(tools) == 35
    assert {"plan", "analyze", "impact", "verify", "inspect", "repair", "improve", "resume", "mission_status", "maturity", "memory_search", "record_decision", "tech_recommend", "research_latest", "dsi", "pesm", "aeaf", "pxi", "ere", "peig", "graph", "git", "observe", "trust", "twin", "knowledge", "repro", "arch", "econ", "csae", "cei", "gvei", "gpci", "qep", "antislop"} == {t["name"] for t in tools}
    assert json.loads(by_id[3]["result"]["content"][0]["text"])["overview"]["file_count"] >= 5
    assert json.loads(by_id[4]["result"]["content"][0]["text"])["mode"] == "debug"
    assert json.loads(by_id[5]["result"]["content"][0]["text"])["ok"] is True
    search = json.loads(by_id[6]["result"]["content"][0]["text"])
    assert search["count"] == 1 and "Use thin runtime" in search["items"][0]["title"]



def test_mcp_invalid_jsonrpc_inputs_return_protocol_errors_without_crashing(tmp_path: Path) -> None:
    project = make_project(tmp_path / "mcp-invalid")

    for invalid in (None, [], "not-an-object", 42):
        response = handle_message(invalid, str(project))
        assert response is not None and response["error"]["code"] == -32600

    assert handle_message({"jsonrpc": "2.0", "method": "ping"}, str(project)) is None
    assert handle_message({"jsonrpc": "2.0", "method": "initialize"}, str(project)) is None
    assert handle_message({"jsonrpc": "2.0", "method": "tools/list"}, str(project)) is None
    assert handle_message({"jsonrpc": "2.0", "method": "ping", "params": []}, str(project)) is None
    assert handle_message({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "missing"}}, str(project)) is None
    explicit_null_id = handle_message({"jsonrpc": "2.0", "id": None, "method": "ping"}, str(project))
    assert explicit_null_id == {"jsonrpc": "2.0", "id": None, "result": {}}

    bad_version = handle_message({"jsonrpc": "1.0", "id": 1, "method": "ping"}, str(project))
    assert bad_version is not None and bad_version["error"]["code"] == -32600

    bad_method = handle_message({"jsonrpc": "2.0", "id": 2, "method": 7}, str(project))
    assert bad_method is not None and bad_method["error"]["code"] == -32600

    bad_params = handle_message({"jsonrpc": "2.0", "id": 3, "method": "initialize", "params": []}, str(project))
    assert bad_params is not None and bad_params["error"]["code"] == -32602

    bad_arguments = handle_message(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "analyze", "arguments": []}},
        str(project),
    )
    assert bad_arguments is not None and bad_arguments["error"]["code"] == -32602

    payload = json.dumps([]) + "\n" + json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}) + "\n"
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    completed = subprocess.run(
        [sys.executable, "-m", "neuroforge", "mcp", "--project", str(project)],
        input=payload.encode("utf-8"),
        capture_output=True,
        env=env,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    responses = [json.loads(line) for line in completed.stdout.decode("utf-8").splitlines() if line.strip()]
    assert responses[0]["error"]["code"] == -32600
    assert responses[1]["id"] == 9 and responses[1]["result"] == {}



def test_observability_cli_cannot_forge_reserved_events(tmp_path: Path) -> None:
    project = make_project(tmp_path / "obs-reserved-cli")
    result = run_cli([
        "observe", "record", "--project", str(project), "--kind", "verify.result",
        "--data", '{"status":"PASS","gate":"PASS"}', "--json",
    ])
    assert result.returncode == 1
    payload = json.loads(result.stdout.decode("utf-8"))
    assert payload["ok"] is False and payload["error"] == "reserved_event_kind"
