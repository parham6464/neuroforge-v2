from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_chat_project(root: Path) -> Path:
    _write(root / "LICENSE", "MIT License\n")
    _write(root / "README.md", "# Team Chat\n\nA chat app where people send messages to an AI agent.\n")
    _write(root / "messages.py", "MESSAGES = []\n\n\ndef list_messages(limit=20):\n    return MESSAGES[-limit:]\n\n\ndef send_message(sender_id, text):\n    item = {'sender_id': sender_id, 'text': text, 'created_at': 'now'}\n    MESSAGES.append(item)\n    return item\n")
    _write(root / "tasks.py", "TASKS = []\n\n\ndef create_task(title):\n    task = {'id': len(TASKS) + 1, 'title': title, 'status': 'pending'}\n    TASKS.append(task)\n    return task\n")
    _write(
        root / "ui" / "chat.tsx",
        "export function ChatPage({ messages }: { messages: any[] }) {\n  return <div><ul>{messages.map((m) => <li key={m.text}>{m.text}</li>)}</ul><button>Send</button></div>;\n}\n",
    )
    _write(root / "tests" / "test_messages.py", "from messages import list_messages, send_message\n\n\ndef test_send():\n    send_message('u1', 'hello')\n    assert list_messages(1)[0]['text'] == 'hello'\n")
    return root


def make_file_manager(root: Path) -> Path:
    _write(root / "LICENSE", "MIT License\n")
    _write(root / "files.py", "import os\n\n\ndef list_files(path='.'):\n    return os.listdir(path)\n")
    _write(root / "ui" / "FileList.tsx", "export function FileList({ files }: { files: string[] }) {\n  return <ul>{files.map((f) => <li key={f}>{f}</li>)}</ul>;\n}\n")
    return root


def make_api_project(root: Path) -> Path:
    _write(root / "LICENSE", "MIT License\n")
    _write(root / "requirements.txt", "fastapi==0.115.0\npytest>=8.0\n")
    _write(root / "api.py", "from fastapi import FastAPI\n\napp = FastAPI()\n\n\n@app.post('/invoices')\ndef create_invoice(payload: dict):\n    return {'id': 1, 'status': 'draft'}\n")
    return root


def make_production_project(root: Path) -> Path:
    _write(root / "LICENSE", "MIT License\n")
    _write(root / "Dockerfile", "FROM python:3.13\nCMD [\"python\", \"app.py\"]\n")
    _write(root / "docker-compose.yml", "services:\n  web:\n    build: .\n")
    _write(root / "app.py", "def health():\n    return {'ok': True}\n\n\ndef button_label():\n    return 'Save'\n")
    _write(root / "migrations" / "0001_init.sql", "CREATE TABLE users (id INTEGER PRIMARY KEY);\n")
    _write(root / "data" / "live.db", "do not touch existing production records")
    return root


REQUIRED_OPPORTUNITY_KEYS = {
    "id", "title", "description", "dimension", "category", "status", "essentiality", "execution",
    "requires_authorization", "preserved", "evidence", "user_value", "product_impact", "feasibility",
    "complexity", "dependencies", "compatibility", "risk", "implementation_cost", "future_potential",
    "priority_score", "rationale", "recommended_action",
}


def test_pxi_scenario_a_incomplete_request_discovers_product_requirements_broadly(tmp_path: Path) -> None:
    from neuroforge import pxi

    project = make_chat_project(tmp_path / "chat")
    frame = pxi.reconstruct_product(project, "Add a chat page where users send messages")
    assert frame["category"] == "chat_messaging"
    assert frame["platform"] in {"web", "fullstack"}
    opportunities = pxi.discover_opportunities(project, "Add a chat page where users send messages", frame=frame)
    assert len(opportunities) >= 10
    blob = " ".join(f"{o['title']} {o['description']} {o['dimension']}" for o in opportunities).lower()
    assert "pagination" in blob or "infinite" in blob or "older" in blob
    assert "concurrent" in blob or "queue" in blob or "order" in blob
    assert "task" in blob and "link" in blob
    assert "loading" in blob and "empty" in blob and "error" in blob
    assert "accessib" in blob
    assert "startup" in blob or "performance" in blob
    assert all(REQUIRED_OPPORTUNITY_KEYS <= set(o) for o in opportunities)
    assert any(o["execution"] == "deferred" for o in opportunities)
    assert not any(o["status"] == "rejected" for o in opportunities)
    unsolicited = [o for o in opportunities if o["dimension"] in {"concurrency", "workflow", "performance"}]
    assert unsolicited and any(o["source"] == "implicit" for o in unsolicited)


def test_pxi_scenario_b_different_product_categories_adapt_framework_and_validation(tmp_path: Path) -> None:
    from neuroforge import pxi

    chat = make_chat_project(tmp_path / "chat")
    api = make_api_project(tmp_path / "api")
    game = tmp_path / "game"
    _write(game / "main.py", "def game_loop():\n    return {'fps': 60, 'player': 'hero'}\n")
    chat_frame = pxi.reconstruct_product(chat, "Build a team chat product")
    api_frame = pxi.reconstruct_product(api, "Build an invoice REST API for developers")
    game_frame = pxi.reconstruct_product(game, "Build a 2D platformer game")
    assert chat_frame["category"] == "chat_messaging"
    assert api_frame["category"] == "api_developer_platform"
    assert game_frame["category"] == "game_interactive"
    assert chat_frame["evaluation_dimensions"] != api_frame["evaluation_dimensions"]
    chat_validation = {m["method"] for m in pxi.validation_plan(chat, "Build a team chat product", chat_frame, [])["methods"]}
    api_validation = {m["method"] for m in pxi.validation_plan(api, "Build an invoice REST API for developers", api_frame, [])["methods"]}
    game_validation = {m["method"] for m in pxi.validation_plan(game, "Build a 2D platformer game", game_frame, [])["methods"]}
    assert "browser_e2e" in chat_validation and "api_contract" in api_validation and "gameplay_loop" in game_validation
    assert chat_validation != api_validation


def test_pxi_scenario_c_existing_production_product_preserves_users_and_boundaries(tmp_path: Path) -> None:
    from neuroforge import pxi

    project = make_production_project(tmp_path / "prod")
    request = "Change one button label in the existing production app used by existing customers"
    bundle = pxi.run_pxi(project, request, mode="full", output_dir=str(tmp_path / "pxi-out"))
    assert bundle["ok"] is True
    assert bundle["product"]["lifecycle"] in {"production", "maintenance"}
    assert bundle["product"]["existing_users"] is True
    assert bundle["execution_plan"]["preserve_existing"] is True
    assert any("existing" in item.lower() or "production" in item.lower() for item in bundle["execution_plan"]["preservation_constraints"])
    assert bundle["execution_plan"]["deferred_opportunities"]
    assert bundle["execution_plan"]["implementation_now"] != bundle["execution_plan"]["deferred_opportunities"]
    assert bundle["source_modified"] is False
    assert (project / "data" / "live.db").read_text(encoding="utf-8") == "do not touch existing production records"


def test_pxi_scenario_d_ux_defects_and_scenario_f_incomplete_workflow(tmp_path: Path) -> None:
    from neuroforge import pxi

    project = make_chat_project(tmp_path / "chat")
    request = "Add a chat page where users send messages"
    frame = pxi.reconstruct_product(project, request)
    audit = pxi.quality_audit(project, request, frame=frame)
    findings = audit["findings"]
    experience = [f for f in findings if f["dimension"] == "experience"]
    assert len(experience) >= 2
    exp_blob = " ".join(f"{f['title']} {f['observation']} {f['expected']} {f['actual']}" for f in experience).lower()
    assert ("empty" in exp_blob or "loading" in exp_blob or "error" in exp_blob)
    assert "accessib" in exp_blob or "keyboard" in exp_blob or "aria" in exp_blob
    assert all(f["evidence"] and f["observation"] and f["expected"] and f["actual"] and f["user_impact"] for f in experience)
    assert all(f["status"] in {"verified_defect", "suspected_defect", "unverified_assumption"} for f in findings)

    workflow = [f for f in findings if f["dimension"] == "workflow"]
    assert workflow
    wf_blob = " ".join(f"{f['title']} {f['observation']} {f['recommended_action']}" for f in workflow).lower()
    assert "task" in wf_blob and ("link" in wf_blob or "connect" in wf_blob)
    assert workflow[0]["verification_status"] in {"verified_static", "needs_runtime_validation", "not_verified"}
    validation = pxi.validation_plan(project, request, frame, pxi.discover_opportunities(project, request, frame=frame), audit)
    methods = {m["method"]: m for m in validation["methods"]}
    assert "end_to_end_workflow" in methods and methods["end_to_end_workflow"]["executed"] is False
    assert validation["claims_experience_verified"] is False


def test_pxi_scenario_e_performance_baseline_bottleneck_and_verified_optimization(tmp_path: Path) -> None:
    from neuroforge import pxi

    project = make_chat_project(tmp_path / "chat")
    request = "Improve chat startup speed and large conversation rendering"
    before = {"startup_ms": 4200, "target_startup_ms": 1500, "render_ms": 900, "target_render_ms": 300, "message_count": 5000, "dom_nodes": 5200}
    frame = pxi.reconstruct_product(project, request)
    audit = pxi.quality_audit(project, request, frame=frame, measurements=before)
    perf = [f for f in audit["findings"] if f["dimension"] == "performance"]
    perf_blob = " ".join(f"{f['title']} {f['observation']} {f['actual']} {f['recommended_action']}" for f in perf).lower()
    assert "startup" in perf_blob and "4200" in perf_blob
    assert "render" in perf_blob or "dom" in perf_blob
    assert "lazy" in perf_blob or "pagination" in perf_blob or "virtual" in perf_blob
    assert any(f["status"] == "verified_defect" for f in perf)
    assert audit["performance"]["baseline"]["startup_ms"] == 4200
    assert audit["performance"]["bottlenecks"]
    unmeasured = pxi.quality_audit(project, request, frame=frame, measurements=None)
    unmeasured_perf = [f for f in unmeasured["findings"] if f["dimension"] == "performance"]
    assert all("4200" not in json.dumps(f) for f in unmeasured_perf)
    assert unmeasured["performance"]["baseline"]["status"] in {"not_measured", "static_baseline_only"}

    improved = pxi.compare_measurements(
        {"startup_ms": 4200, "render_ms": 900, "target_startup_ms": 1500, "target_render_ms": 300},
        {"startup_ms": 1100, "render_ms": 220, "target_startup_ms": 1500, "target_render_ms": 300},
    )
    assert improved["verified_improvement"] is True
    assert improved["regression"] is False
    assert improved["metrics"]["startup_ms"]["delta"] == -3100
    worse = pxi.compare_measurements({"startup_ms": 1000}, {"startup_ms": 1800})
    assert worse["verified_improvement"] is False and worse["regression"] is True
    missing = pxi.compare_measurements({"startup_ms": 1000}, {})
    assert missing["verified_improvement"] is False
    assert missing["verification_status"] == "not_measured"


def test_pxi_scenario_g_multi_actor_concurrency_and_scenario_h_i_broad_discovery(tmp_path: Path) -> None:
    from neuroforge import pxi

    project = make_chat_project(tmp_path / "chat")
    request = "Two team members send messages at the same time to the agent; keep order, queue both, and link tasks"
    frame = pxi.reconstruct_product(project, request)
    assert frame["multi_actor"] is True
    assert frame["concurrency_sensitive"] is True
    opps = pxi.discover_opportunities(project, request, frame=frame)
    blob = " ".join(f"{o['title']} {o['description']} {o['dimension']}" for o in opps).lower()
    assert "concurrent" in blob or "queue" in blob
    assert "order" in blob or "ordering" in blob
    assert "duplicate" in blob or "idempoten" in blob or "race" in blob
    assert "sender" in blob or "attribution" in blob
    audit = pxi.quality_audit(project, request, frame=frame, opportunities=opps)
    assert audit["concurrency"]["multi_actor"] is True
    assert audit["concurrency"]["concerns"]
    val = pxi.validation_plan(project, request, frame, opps, audit)
    assert any(m["method"] in {"concurrency_testing", "load_test", "end_to_end_workflow"} for m in val["methods"])

    rich = pxi.discover_opportunities(project, "Build a polished team chat product with files, search, notifications, accessibility and fast startup", frame=frame)
    assert len(rich) >= 15
    dimensions = {o["dimension"] for o in rich}
    assert len(dimensions) >= 5
    for item in rich:
        assert REQUIRED_OPPORTUNITY_KEYS <= set(item)
        assert 0 <= item["priority_score"] <= 100
        assert item["status"] in {"discovered", "under_investigation", "supported_by_evidence", "requires_validation", "ready_for_implementation", "deferred", "rejected"}
    uncertain = [o for o in rich if o["essentiality"] == "uncertain"]
    assert uncertain
    assert all(o["preserved"] is True and o["status"] != "rejected" for o in uncertain)
    assert any(o["status"] in {"under_investigation", "requires_validation", "discovered"} for o in uncertain)


def test_pxi_scenario_j_unfamiliar_category_k_quality_audit_l_authorization(tmp_path: Path) -> None:
    from neuroforge import pxi

    unfamiliar = tmp_path / "orbital"
    _write(unfamiliar / "planner.py", "def assign_pet(pet, pod):\n    return {'pet': pet, 'pod': pod, 'gravity': 0}\n")
    frame = pxi.reconstruct_product(unfamiliar, "Build a zero-gravity pet teleportation scheduler for orbital farms")
    assert frame["category"] in {"unfamiliar", "custom", "unfamiliar_product"}
    assert frame["adaptive_framework"] is True
    assert frame["research_plan"]
    assert frame["research_performed"] is False
    assert len(frame["evaluation_dimensions"]) >= 4
    opps = pxi.discover_opportunities(unfamiliar, "Build a zero-gravity pet teleportation scheduler for orbital farms", frame=frame)
    assert len(opps) >= 5
    assert any("safety" in (o["title"] + o["description"]).lower() or o["dimension"] == "reliability" for o in opps)
    val = pxi.validation_plan(unfamiliar, "Build a zero-gravity pet teleportation scheduler for orbital farms", frame, opps)
    assert any(m["method"] in {"exploratory_testing", "domain_specific_validation", "end_to_end_workflow"} for m in val["methods"])
    assert any("research" in item.lower() or "domain" in item.lower() for item in val["unverified"])

    chat = make_chat_project(tmp_path / "chat")
    request = "Add a chat page where users send messages"
    audit = pxi.quality_audit(chat, request)
    assert audit["unit_tests_present"] is True
    assert audit["unit_tests_pass_claim"] == "not_run_by_pxi"
    assert audit["overall_status"] in {"not_ready", "needs_validation", "defects_found"}
    assert any(f["dimension"] in {"experience", "workflow"} for f in audit["findings"])
    assert audit["verified_runtime"] is False
    assert audit["distinguishes_verified_vs_suspected"] is True
    statuses = {f["status"] for f in audit["findings"]}
    assert {"verified_defect", "suspected_defect"} <= statuses or {"verified_defect", "unverified_assumption"} <= statuses
    assert audit["engineering"]["tests_present"] is True

    prod = make_production_project(tmp_path / "prod")
    db_before = (prod / "data" / "live.db").read_bytes()
    prod_bundle = pxi.run_pxi(prod, "Change button label on the existing production app", mode="full", output_dir=str(tmp_path / "prod-pxi"))
    auth_opps = [o for o in prod_bundle["opportunities"] if o["requires_authorization"]]
    assert auth_opps
    assert all(o["preserved"] is True for o in auth_opps)
    assert any(o["execution"] == "requires_authorization" for o in auth_opps)
    assert prod_bundle["execution_plan"]["requires_authorization"]
    assert all(o["id"] not in prod_bundle["execution_plan"]["implementation_now"] for o in auth_opps)
    assert (prod / "data" / "live.db").read_bytes() == db_before
    assert prod_bundle["source_modified"] is False


def test_pxi_planner_cli_mcp_and_artifacts(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    from conftest import SRC

    from neuroforge.planner import build_plan

    project = make_chat_project(tmp_path / "chat")
    request = "Add a chat page where users send messages"
    plan = build_plan(project, request, mode="full_engineering")
    route_ids = {item["id"] for item in plan["route"]["maps"]}
    assert {"NF-14", "NF-15", "NF-16", "NF-17"} <= route_ids or "NF-17" in route_ids
    assert any(step["map"] == "NF-17" for step in plan["blueprint"]["steps"])
    assert plan["pxi"]["available"] is True
    assert plan["pxi"]["principle"] == "Requested Features != Complete Product"
    assert plan["pxi"]["opportunities"]
    assert plan["pxi"]["deferred_opportunities"]
    assert plan["pxi"]["validation_plan"]["methods"]
    assert any("PXI" in risk or "product" in risk.lower() for risk in plan["risks"])

    out = tmp_path / "pxi-out"
    completed = run_cli(["pxi", "run", "--project", str(project), "--request", request, "--out", str(out), "--json"])
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    payload = json.loads(completed.stdout.decode("utf-8"))
    assert payload["ok"] is True
    assert payload["source_modified"] is False
    for name in ("PRODUCT_CONTEXT", "OPPORTUNITY_REGISTRY", "PRODUCT_AUDIT", "VALIDATION_PLAN", "EXECUTION_PLAN"):
        assert (out / f"{name}.md").is_file()
        assert (out / f"{name}.json").is_file()
    saved = json.loads((out / "OPPORTUNITY_REGISTRY.json").read_text(encoding="utf-8"))
    saved_opps = saved.get("opportunities") or saved.get("items") or []
    assert len(saved_opps) == len(payload["opportunities"])

    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "pxi", "arguments": {"action": "audit", "request": request}}},
    ]
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    mcp = subprocess.run([sys.executable, "-m", "neuroforge", "mcp", "--project", str(project)], input=("\n".join(json.dumps(m) for m in messages) + "\n").encode("utf-8"), capture_output=True, env=env, timeout=60)
    assert mcp.returncode == 0, mcp.stderr.decode("utf-8", "replace")
    replies = {item["id"]: item for item in (json.loads(line) for line in mcp.stdout.decode("utf-8").splitlines() if line.strip())}
    assert "pxi" in {t["name"] for t in replies[2]["result"]["tools"]}
    pxi_result = json.loads(replies[3]["result"]["content"][0]["text"])
    assert pxi_result["ok"] is True and pxi_result["findings"]
