from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ENV, ROOT, run_cli

from neuroforge import (
    aeaf,
    analyzer,
    antislop,
    cei,
    deps,
    dsi,
    economics,
    ere,
    gitops,
    graph,
    impact,
    mcp,
    missions,
    nfutil,
    peig,
    pesm,
    pxi,
    qep,
    repro,
    trust,
    twin,
)


def _symlink(link: Path, target: Path, *, directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlinks unavailable: {exc}")


def _git_repo(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Owner"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "owner@example.com"], check=True)


# ---------------------------------------------------------------------------
# Security / trust boundary
# ---------------------------------------------------------------------------

def test_mission_status_rejects_traversal_symlink_and_invalid_ids(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"secret": "outside"}), encoding="utf-8")

    for bad in ("../outside", "..\\outside", str(outside), "a/b", "a\\b", "..", "mission-../x"):
        with pytest.raises(ValueError):
            missions.mission_status(project, bad)
    with pytest.raises(ValueError):
        nfutil.safe_neuroforge_path(project / ".neuroforge" / ".." / "outside.json")

    mission_dir = project / ".neuroforge" / "missions"
    mission_dir.mkdir(parents=True)
    _symlink(mission_dir / "evil.json", outside)
    with pytest.raises(ValueError):
        missions.mission_status(project, "evil")

    (mission_dir / "mission-ok.json").write_text(json.dumps({"id": "mission-ok", "tasks": []}), encoding="utf-8")
    assert missions.mission_status(project, "mission-ok")["mission"]["id"] == "mission-ok"
    cli_bad = run_cli(["mission-status", "--project", str(project), "--mission-id", "../outside", "--json"])
    assert cli_bad.returncode == 1
    with pytest.raises(ValueError):
        mcp.call_tool("mission_status", {"mission_id": "../outside"}, str(project))


def test_trust_cli_commands_and_shell_allowlist_boundaries(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()

    manifest = run_cli(["trust", "manifest", "--project", str(project), "--json"])
    assert manifest.returncode == 0
    assert json.loads(manifest.stdout.decode("utf-8"))["default_deny_for_unlisted_tools"] is True

    classify = run_cli(["trust", "classify", "--project", str(project), "--tool", "shell.run", "--command", "pytest -q", "--json"])
    assert classify.returncode == 0
    payload = json.loads(classify.stdout.decode("utf-8"))
    assert payload["risk"] == "MEDIUM" and payload["requires_approval"] is False

    evaluate = run_cli(["trust", "evaluate", "--project", str(project), "--tool", "shell.run", "--command", "git status", "--json"])
    assert evaluate.returncode == 0
    data = json.loads(evaluate.stdout.decode("utf-8"))
    assert data["decision"] == "allow" and data["risk"] == "MEDIUM"

    mcp_eval = mcp.call_tool(
        "trust",
        {"action": "evaluate", "tool": "shell.run", "action_text": "inspect repository", "command": "git status"},
        str(project),
    )
    assert mcp_eval["decision"] == "allow" and mcp_eval["risk"] == "MEDIUM"

    reject = run_cli(["trust", "approve", "--project", str(project), "--request-id", "", "--json"])
    assert reject.returncode == 1
    reject_data = json.loads(reject.stdout.decode("utf-8"))
    assert reject_data["ok"] is False and reject_data.get("error")

    # A valid pending request still cannot be self-approved from a non-interactive process.
    pending = trust.evaluate(project, actor="ai_agent", tool="external.api", action="create external resource", external=True)
    noninteractive = subprocess.run(
        [sys.executable, "-m", "neuroforge", "trust", "approve", "--project", str(project), "--request-id", pending["request_id"], "--json"],
        cwd=str(ROOT), env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
    )
    assert noninteractive.returncode == 1
    noninteractive_data = json.loads(noninteractive.stdout.decode("utf-8"))
    assert noninteractive_data["ok"] is False and "interactive" in noninteractive_data["error"].lower()

    for word in ("lsof", "lsblk", "dirname", "typescript"):
        assert trust.READ_COMMAND_RE.search(word) is None
        decision = trust.evaluate(project, actor="ai_agent", tool="shell.run", action="inspect", command=word)
        assert decision["decision"] == "require_approval", word
    assert trust.READ_COMMAND_RE.search("ls -la") is not None

    for command in (
        "cat /etc/passwd",
        "git diff --output=out.txt",
        "git log --output=log.txt",
        "git branch -vv -D feature-x",
        "git branch -D main",
        "cat ~/.git-credentials",
        "cat ~/.config/gh/hosts.yml",
    ):
        decision = trust.evaluate(project, actor="ai_agent", tool="shell.run", action="inspect repository", command=command)
        assert decision["decision"] == "require_approval", command
        assert decision["risk"] in {"HIGH", "CRITICAL"}, command

    for command in ("pytest -q", "cat .env.example", "ls -la", "git status --porcelain", "git branch --show-current", "git diff --stat"):
        decision = trust.evaluate(project, actor="ai_agent", tool="shell.run", action="inspect", command=command)
        assert decision["decision"] == "allow", (command, decision["risk_reasons"])


def test_git_restore_rejects_option_like_ref_and_subdir_fingerprint(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _git_repo(root)
    project = root / "sub"
    project.mkdir()
    (project / "a.txt").write_text("one", encoding="utf-8")

    for bad_ref in ("--help", "-n", "--output=x", "HEAD~1..HEAD"):
        result = gitops.restore(project, bad_ref, confirm=True)
        assert result["ok"] is False and "ref" in result["error"].lower()

    first, error = gitops._checkpoint_state_fingerprint(project)
    assert first and not error
    (project / "a.txt").write_text("two", encoding="utf-8")
    second, error = gitops._checkpoint_state_fingerprint(project)
    assert second and not error and second != first


def test_state_file_symlinks_are_rejected_in_mcp_qep_antislop_and_dsi(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    outside_md = tmp_path / "outside.md"
    outside_md.write_text("# secret research note\n", encoding="utf-8")

    research = project / ".neuroforge" / "research"
    research.mkdir(parents=True)
    _symlink(research / "leak.md", outside_md)
    result = mcp._research_latest(str(project), "")
    assert result["ok"] is True and result["items"] == []

    outside_lock = tmp_path / "outside.lock"
    outside_lock.write_bytes(b"")
    qep_dir = project / ".neuroforge" / "qep"
    qep_dir.mkdir(parents=True, exist_ok=True)
    _symlink(qep_dir / ".execution.lock", outside_lock)
    with pytest.raises(ValueError):
        qep.create_handoff(project)

    outside_html = tmp_path / "outside.html"
    outside_html.write_text("<html><body><p>lorem ipsum</p></body></html>", encoding="utf-8")
    _symlink(project / "linked.html", outside_html)
    assert project / "linked.html" not in antislop._iter_files(project)

    license_root = tmp_path / "license-root"
    license_root.mkdir()
    outside_license = tmp_path / "outside-LICENSE"
    outside_license.write_text("MIT License\nPermission is hereby granted, free of charge", encoding="utf-8")
    _symlink(license_root / "LICENSE", outside_license)
    detected = dsi._detect_license(license_root)
    assert detected["spdx"] == "UNKNOWN" and detected["detected_files"] == []


# ---------------------------------------------------------------------------
# Crash / exception handling
# ---------------------------------------------------------------------------

def test_aeaf_assess_exploration_handles_empty_error_causes() -> None:
    state = aeaf.new_state("Investigate crash", task_id="empty-cause")
    for index in range(3):
        aeaf.record_attempt(state, f"Attempt {index}", result="failed", error_cause="")
    assessment = aeaf.assess_exploration(state)
    assert isinstance(assessment, dict) and assessment["mode"]


def test_cei_theme_css_validate_event_and_timezone_handling() -> None:
    incomplete = {"id": "incomplete", "tokens": {"colors": cei.THEME_PRESETS["brand_default"]["tokens"]["colors"]}}
    css = cei.theme_css("incomplete", incomplete)
    assert css["ok"] is False and css["safe_to_apply"] is False
    missing_sections = json.loads(json.dumps(cei.THEME_PRESETS["brand_default"]))
    del missing_sections["tokens"]["shape"]
    assert cei.theme_css("missing-shape", missing_sections)["ok"] is False

    base_event = {
        "id": "e1", "name": "Event", "theme_id": "brand_default", "start": "2026-05-01T10:00:00",
        "end": "2026-05-01T12:00:00", "timezone": "UTC", "priority": 10, "pages": ["home"],
        "elements": ["theme_tokens"], "status": "scheduled", "enabled": True,
    }
    mixed = {**base_event, "end": "2026-05-01T12:00:00+00:00"}
    checked = cei.validate_event(mixed)
    assert checked["ok"] is False and any("timezone" in issue or "naive" in issue for issue in checked["issues"])

    aware = {**base_event, "start": "2026-05-01T10:00:00+02:00", "end": "2026-05-01T12:00:00+02:00", "timezone": "UTC"}
    resolved = cei.resolve_active_event([aware], "2026-05-01T08:30:00+00:00")
    assert resolved["active_event"] and resolved["active_event"]["id"] == "e1"


def test_antislop_invalid_css_numbers_and_corrupt_status_do_not_crash(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    assert antislop._parse_color("rgba(0, 0, 0, 1.2.3)") is None
    (project / "index.html").write_text("<html><body><button style='color: red'>Hi</button></body></html>", encoding="utf-8")
    (project / "styles.css").write_text(
        ".a { color: red; background: white; font-size: 1.2.3px; }\n",
        encoding="utf-8",
    )
    report = antislop.audit_project(project)
    assert report["ok"] is True and report["files_scanned"] >= 1

    audit_path = project / ".neuroforge" / "antislop" / "audit.json"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text("{broken json", encoding="utf-8")
    status = antislop.run_antislop(project, mode="status")
    assert status["ok"] is False and status["status"] == "invalid_report"


def test_repro_handles_corrupt_large_package_json_and_null_compose_services(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "package.json").write_text("{not-json", encoding="utf-8")
    corrupt = repro.detect_drift(project)
    assert corrupt["ok"] is True

    (project / "package.json").write_text(
        '{"dependencies": {"left-pad": "1.0.0"}, "padding": "' + "x" * 100_000 + '"}',
        encoding="utf-8",
    )
    large = repro.detect_drift(project)
    assert large["ok"] is True

    (project / "package.json").write_text('{"dependencies": ["not", "an", "object"]}', encoding="utf-8")
    assert repro.detect_drift(project)["ok"] is True

    other = {
        "os": {"system": "Linux"},
        "runtimes": {},
        "lockfiles": [],
        "env": None,
        "database_and_services": None,
        "docker": {"compose_services": None},
    }
    compared = repro.detect_drift(project, other)
    assert compared["ok"] is True and compared["compared_with_other_manifest"] is True


def test_economics_accepts_thousands_separators_in_prices_alternatives_and_priorities(tmp_path: Path) -> None:
    prices = economics._prices({
        "api_call_per_1k_usd": "1,000",
        "managed_db_small_month_usd": {"low": "1,000", "high": "2,000"},
    })
    assert prices["api_call_per_1k_usd"]["value"] == 1000.0
    assert prices["managed_db_small_month_usd"]["low"] == 1000.0

    alt = economics._normalize_alternative({
        "name": "A",
        "effort_days": {"low": "1,000", "high": "2,000"},
        "monthly_cost": {"low": "500", "high": "1,000"},
    })
    assert alt["effort_days"] == {"low": 1000.0, "high": 2000.0}
    assert alt["monthly_cost"] == {"low": 500.0, "high": 1000.0}

    compared = economics.compare(
        tmp_path,
        [{"name": "A", "monthly_cost": {"low": "10", "high": "20"}}, {"name": "B"}],
        priorities={"cost": "1,000", "speed": "bad"},
    )
    assert compared["ok"] is True and compared["scoring"]["weights"] == {"cost": 1000.0}


def test_analyzer_handles_non_dict_dependencies_and_resolves_dotted_js_imports(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "package.json").write_text(
        json.dumps({"dependencies": ["react"], "devDependencies": "vite"}),
        encoding="utf-8",
    )
    (project / "src" / "user.service.ts").write_text("export class UserService {}\n", encoding="utf-8")
    (project / "src" / "index.ts").write_text(
        "import { UserService } from './user.service';\nexport const service = new UserService();\n",
        encoding="utf-8",
    )
    scanned = analyzer.scan_project(project)
    assert "React" not in scanned["public"]["architecture"]["stack"]
    assert ("src/index.ts", "src/user.service.ts") in scanned["edges"]


def test_dsi_ast_fallback_and_git_errors_are_handled(tmp_path: Path, monkeypatch) -> None:
    parsed = dsi._parse_python_ast("broken.py", "value = (\n\nclass Broken:\n    pass\n\ndef ok():\n    return 1\n")
    assert parsed["parse_mode"] == "lexical"
    assert any(item["name"] == "ok" for item in parsed["functions"])
    assert not any(item["name"] == "Broken" for item in parsed["functions"])
    assert "Broken" in parsed["symbols"]

    monkeypatch.setattr(trust, "evaluate", lambda *args, **kwargs: {"allowed": True, "decision": "allow"})
    url = "https://github.com/example/project.git"

    def raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="git", timeout=180)

    monkeypatch.setattr(dsi.subprocess, "run", raise_timeout)
    failed_clone = dsi.acquire_source(url, clone_dir=tmp_path / "clones", allow_clone=True, trust_project=tmp_path)
    assert failed_clone["ok"] is False and failed_clone["status"] == "clone_failed"

    captured: dict = {}

    def cached_remote(command, **kwargs):
        captured["env"] = kwargs.get("env")
        return subprocess.CompletedProcess(command, 0, stdout=url, stderr="")

    monkeypatch.setattr(dsi.subprocess, "run", cached_remote)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "url.file:///tmp/.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "https://github.com/")
    target = dsi._clone_destination(url, tmp_path / "cached")
    target.mkdir(parents=True)
    reused = dsi.acquire_source(url, clone_dir=tmp_path / "cached", allow_clone=True, trust_project=tmp_path)
    assert reused["ok"] is True and reused["reused"] is True
    env = captured["env"]
    assert env["GIT_ALLOW_PROTOCOL"] == "https" and env["GIT_CONFIG_NOSYSTEM"] == "1"
    assert "GIT_CONFIG_COUNT" not in env and not any(key.startswith("GIT_CONFIG_KEY_") for key in env)


def test_pxi_evidence_bounds_and_render_only_measurement(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    assert pxi._evidence_line(project, "app.py", line=0)["excerpt"] == ""
    assert pxi._evidence_line(project, "app.py", line=99)["excerpt"] == ""
    assert pxi._evidence_line(project, "missing.txt", line=1)["excerpt"] == ""

    audit = pxi.quality_audit(project, "", measurements={"render_ms": 200, "target_render_ms": 300})
    bottlenecks = audit["performance"]["bottlenecks"]
    assert bottlenecks and not any(item.get("metric") == "startup_ms" and item.get("value") is None for item in bottlenecks)


def test_cli_json_flags_reject_wrong_json_types(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    cases = [
        ["pxi", "--measurements", "[]"],
        ["econ", "estimate", "--inputs", "[]"],
        ["econ", "estimate", "--prices", "[]"],
        ["econ", "compare", "--alternatives", "{}"],
        ["econ", "compare", "--priorities", "[]"],
        ["ere", "deprecation", "--payload", "[]"],
        ["observe", "record", "--kind", "note", "--data", "[]"],
    ]
    for args in cases:
        completed = run_cli([*args, "--project", str(project), "--json"])
        assert completed.returncode == 1, (args, completed.stdout, completed.stderr)
        assert b"JSON object" in completed.stderr or b"JSON array" in completed.stderr, (args, completed.stderr)


def test_links_tool_handles_missing_values_schemes_drive_and_query(tmp_path: Path) -> None:
    for args in (["--skip"], ["--graph"]):
        completed = subprocess.run([os.sys.executable, str(ROOT / "_tools" / "links.py"), *args], capture_output=True, text=True)
        assert completed.returncode == 2 and "requires" in completed.stderr

    spec = importlib.util.spec_from_file_location("nf_links", ROOT / "_tools" / "links.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    assert module.looks_like_path("HTTP://example.com") is False
    assert module.looks_like_path("C:\\repo\\file.md") is True
    assert module.is_external_target("HTTP://example.com") is True

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "target.md").write_text("# Target\n", encoding="utf-8")
    (docs / "index.md").write_text(
        "[ok](target.md?view=1) [external](HTTP://example.com) [anchor](#part)\n",
        encoding="utf-8",
    )
    completed = subprocess.run(
        [os.sys.executable, str(ROOT / "_tools" / "links.py"), str(tmp_path)],
        capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_validate_map_tool_reports_missing_agents_and_legacy_map_without_crashing(tmp_path: Path, monkeypatch, capsys) -> None:
    spec = importlib.util.spec_from_file_location("nf_validate_map", ROOT / "_tools" / "validate_map.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["validate_map.py", "--json"])
    code = module.main()
    output = json.loads(capsys.readouterr().out)
    assert code == 1
    assert any("AGENTS.md" in error for error in output["errors"])
    assert any("legacy-command-map.md" in error for error in output["errors"])


# ---------------------------------------------------------------------------
# Logic / MCP / cross-platform fixes
# ---------------------------------------------------------------------------

def test_mcp_aeaf_revisit_persists_and_schema_declares_handler_fields(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    init = mcp.call_tool("aeaf", {"action": "init", "task_id": "t1", "objective": "Debug failing build"}, str(project))
    assert init["ok"] is True
    attempt = mcp.call_tool(
        "aeaf",
        {"action": "attempt", "task_id": "t1", "description": "Try approach A", "result": "failed", "error_cause": "timeout"},
        str(project),
    )
    attempt_id = attempt["attempt"]["id"]
    revisited = mcp.call_tool(
        "aeaf",
        {"action": "revisit", "task_id": "t1", "target": attempt_id, "reason": "new_evidence", "new_evidence": ["new log"]},
        str(project),
    )
    assert revisited["ok"] is True and revisited.get("saved", {}).get("ok") is True
    reloaded = aeaf.load_state(project, "t1")
    assert any(item["id"] == attempt_id and item["status"] == "reopened" for item in reloaded["attempts"])

    constrained = mcp.call_tool(
        "aeaf",
        {"action": "constraint", "task_id": "t1", "constraint": "Do not modify production data", "explicit": True},
        str(project),
    )
    assert constrained["ok"] is True and constrained["constraints"]

    dsi_props = mcp.TOOL_SCHEMAS["dsi"]["inputSchema"]["properties"]
    assert "approval_id" in dsi_props
    aeaf_schema = mcp.TOOL_SCHEMAS["aeaf"]["inputSchema"]
    assert {"constraint", "assumption", "contradiction", "limitation"} <= set(aeaf_schema["properties"]["action"]["enum"])
    assert {"target", "expected", "actual", "decision", "scope"} <= set(aeaf_schema["properties"])
    other_schema = mcp.TOOL_SCHEMAS["repro"]["inputSchema"]["properties"]["other"]
    assert "string" in other_schema["type"] and "object" in other_schema["type"]


def test_ere_compatibility_matrix_backend_version_and_contract_rename_logic(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "1.2.3"\n', encoding="utf-8")
    inventory = ere.build_inventory(project)
    matrix = ere.compatibility_matrix(inventory)
    assert matrix["rows"] and all(row["backend"] == "1.2.3" for row in matrix["rows"])

    dissimilar = ere.analyze_contracts(
        {"type": "object", "properties": {"unrelated_field": {"type": "string"}}, "required": ["unrelated_field"]},
        {"type": "object", "properties": {"zzz_other": {"type": "string"}}, "required": ["zzz_other"]},
        direction="response",
    )
    kinds = {item["kind"] for item in dissimilar["changes"]}
    assert "field_renamed" not in kinds and {"field_removed", "field_added"} <= kinds

    optional_request_rename = ere.analyze_contracts(
        {"type": "object", "properties": {"old_name": {"type": "string"}}},
        {"type": "object", "properties": {"new_name": {"type": "string"}}},
        direction="request",
    )
    renamed = next(item for item in optional_request_rename["changes"] if item["kind"] == "field_renamed")
    assert renamed["classification"] == "non_breaking"


def test_dotfiles_survive_relative_path_normalization(tmp_path: Path) -> None:
    assert impact._norm_rel(".github/workflows/ci.yml", tmp_path) == ".github/workflows/ci.yml"
    assert graph.parse_diff_paths("+++ b/.github/workflows/ci.yml\n") == [".github/workflows/ci.yml"]
    assert twin._rel(tmp_path, "./.github/workflows/ci.yml") == ".github/workflows/ci.yml"


def test_pesm_scope_matching_and_test_change_suspicious_logic(tmp_path: Path) -> None:
    assert pesm._in_scope("src/a.py", ["src/*.py"]) is True
    assert pesm._in_scope("src/sub/a.py", ["src/*.py"]) is False
    assert pesm._in_scope("src/sub/a.py", ["src/**/*.py"]) is True
    assert pesm._in_scope("SRC/A.PY", ["src/*.py"]) is True
    assert pesm._in_scope("docs/x.py", ["src/**"]) is False

    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "tests").mkdir()
    (project / "app" / "service.py").write_text("def total(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    (project / "tests" / "test_service.py").write_text(
        "from app.service import total\n\n\ndef test_total() -> None:\n    assert total(2, 3) == 5\n",
        encoding="utf-8",
    )
    pesm.capture_baseline(project)
    (project / "app" / "service.py").write_text(
        "def total(a: int, b: int) -> int:\n    return a + b\n\n\ndef extra() -> int:\n    return 1\n",
        encoding="utf-8",
    )
    (project / "tests" / "test_service.py").write_text(
        "import pytest\nfrom app.service import total\n\n\n@pytest.mark.skip(reason='temp')\ndef test_total() -> None:\n    assert total(2, 3) == 5\n",
        encoding="utf-8",
    )
    audit = pesm.audit_changes(project)
    assert audit["suspicious_changes"]["new_skipped_tests"] == ["tests/test_service.py"]
    assert audit["suspicious_changes"]["code_changes_without_test_change"] == []


def test_peig_backend_rules_and_vue_svelte_form_handlers(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "app.py").write_text(
        "DEBUG = True\n\ndef run():\n    try:\n        return 1\n    except Exception:\n        pass\n",
        encoding="utf-8",
    )
    rules = {finding["rule"] for finding in peig._scan_backend_quality(project, ["app.py"])}
    assert {"debug_flag_enabled", "silent_exception"} <= rules

    files = {
        "src/GoodVue.vue": "<template><form @submit.prevent=\"save\"><input /></form></template>",
        "src/GoodVue2.vue": "<template><form v-on:submit=\"save\"><input /></form></template>",
        "src/GoodSvelte.svelte": "<form on:submit|preventDefault={save}><input /></form>",
        "src/Bad.vue": "<template><form><input /></form></template>",
    }
    for rel, content in files.items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    findings = peig._scan_ui_behavior(project, list(files))
    flagged = [item["file"] for item in findings if item["rule"] == "form_not_wired"]
    assert flagged == ["src/Bad.vue"]


def test_qep_scope_conflicts_and_handoff_resume_use_path_semantics(tmp_path: Path) -> None:
    plan = qep.plan_workload([
        {"id": "A", "title": "Edit directory", "files": ["src/"]},
        {"id": "B", "title": "Edit file in directory", "files": ["src/a.py"]},
    ], capacity=2)
    assert plan["ok"] is True and plan["tasks"][0]["batch"] != plan["tasks"][1]["batch"]

    glob_plan = qep.plan_workload([
        {"id": "A", "title": "Edit py glob", "files": ["src/*.py"]},
        {"id": "B", "title": "Edit one py file", "files": ["src/a.py"]},
    ], capacity=2)
    assert glob_plan["tasks"][0]["batch"] != glob_plan["tasks"][1]["batch"]

    case_plan = qep.plan_workload([
        {"id": "A", "title": "Edit uppercase path", "files": ["SRC/A.py"]},
        {"id": "B", "title": "Edit lowercase path", "files": ["src/a.py"]},
    ], capacity=2)
    assert case_plan["tasks"][0]["batch"] != case_plan["tasks"][1]["batch"]

    independent = qep.plan_workload([
        {"id": "A", "title": "Edit app", "files": ["src/a.py"]},
        {"id": "B", "title": "Edit docs", "files": ["docs/b.py"]},
    ], capacity=2)
    assert independent["tasks"][0]["batch"] == independent["tasks"][1]["batch"]

    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    qep.start_execution(project, [{"id": "A", "title": "Add scoped endpoint", "files": ["src/"]}], capacity=2)
    assert qep.update_task(project, "A", "IMPLEMENTED", evidence=["implemented"])["ok"] is True
    assert qep.update_task(project, "A", "VERIFIED", evidence=["tests passed"], checks={"tests": True})["ok"] is True
    qep.create_handoff(project, objective="Finish scoped work", files_touched=["src/a.py"])
    (project / "src" / "a.py").write_text("x = 2\n", encoding="utf-8")
    resumed = qep.resume_from_handoff(project)
    task = next(item for item in resumed["tasks"] if item["id"] == "A")
    assert task["state"] == "VERIFYING" and task["resume_note"] == "files_changed_after_handoff"


def test_deps_go_mod_indirect_dependencies_are_included(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "go.mod").write_text(
        "module example.com/demo\n\ngo 1.22\n\nrequire (\n"
        "\tgithub.com/direct/dep v1.2.3\n"
        "\tgithub.com/indirect/dep v1.4.5 // indirect\n"
        ")\n",
        encoding="utf-8",
    )
    inventory = deps.dependency_inventory(project)
    names = {item["name"]: item for item in inventory["dependencies"]}
    assert {"github.com/direct/dep", "github.com/indirect/dep"} <= set(names)
    assert names["github.com/indirect/dep"]["indirect"] is True


def test_twin_unchanged_does_not_rewrite_artifacts(tmp_path: Path, monkeypatch) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    first = twin.build_twin(project)
    assert first["update"]["mode"] == "full"

    called = {"count": 0}
    original = twin._write_twin

    def guarded(project_path: Path, data: dict) -> dict:
        called["count"] += 1
        return original(project_path, data)

    monkeypatch.setattr(twin, "_write_twin", guarded)
    second = twin.build_twin(project)
    assert second["update"]["mode"] == "unchanged"
    assert called["count"] == 0
