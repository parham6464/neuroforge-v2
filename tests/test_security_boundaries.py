"""Regression tests for the security boundaries reported by the owner and reviewers.

Covers:
- mission_status / mission_id path traversal (library, CLI and MCP entry points)
- .neuroforge lexical escape in safe_neuroforge_path (including Windows casing)
- Trust read-command allowlist word boundaries, path containment and secret files
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import run_cli

from neuroforge import mcp, trust
from neuroforge.missions import mission_status, resume_mission
from neuroforge.nfutil import safe_neuroforge_path, write_json

MISSION_ID = "mission-20260101T000000Z-abc123"


def _mission_project(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "project"
    missions = project / ".neuroforge" / "missions"
    missions.mkdir(parents=True)
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"id": "outside", "secret": "OUTSIDE-SECRET-VALUE"}), encoding="utf-8")
    return project, outside


def _write_mission(project: Path, mission_id: str, record: dict) -> Path:
    path = project / ".neuroforge" / "missions" / f"{mission_id}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_mission_status_rejects_mission_id_traversal(tmp_path: Path) -> None:
    project, outside = _mission_project(tmp_path)
    bad_ids = [
        "../../../outside",
        r"..\..\..\outside",
        "mission-ok/../../outside",
        "mission-ok\\..\\..\\outside",
        str(outside),
        str(outside.with_suffix("")),
        "..",
        ".",
        "../outside",
        "mission.json",
        "mission..name",
        "mission with space",
        "mission\x00name",
        "a" * 200,
    ]
    for mission_id in bad_ids:
        try:
            result = mission_status(project, mission_id)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe mission_id was accepted: {mission_id!r} -> {result.get('mission')}")
        assert "OUTSIDE-SECRET-VALUE" not in json.dumps(mission_status(project), default=str)


def test_mission_status_accepts_generated_identifier_only(tmp_path: Path) -> None:
    project, _outside = _mission_project(tmp_path)
    record = {"id": MISSION_ID, "status": "planned", "tasks": [], "gate": {"status": "INCOMPLETE"}}
    _write_mission(project, MISSION_ID, record)

    payload = mission_status(project, MISSION_ID)
    assert payload["ok"] is True and payload["mission"]["id"] == MISSION_ID
    assert mission_status(project)["mission"]["id"] == MISSION_ID


def test_mission_status_traversal_is_blocked_through_cli_and_mcp(tmp_path: Path) -> None:
    project, _outside = _mission_project(tmp_path)

    completed = run_cli(["mission-status", "--project", str(project), "--mission-id", "../../../outside", "--json"])
    assert completed.returncode == 1
    combined = completed.stdout.decode("utf-8", "replace") + completed.stderr.decode("utf-8", "replace")
    assert "OUTSIDE-SECRET-VALUE" not in combined
    assert "mission_id" in combined

    response = mcp.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "mission_status",
                "arguments": {"project": str(project), "mission_id": "../../../outside"},
            },
        },
        str(project),
    )
    assert response is not None
    result = response["result"]
    assert result["isError"] is True
    assert "OUTSIDE-SECRET-VALUE" not in json.dumps(result)


def test_resume_mission_refuses_tampered_id(tmp_path: Path) -> None:
    project, _outside = _mission_project(tmp_path)
    _write_mission(project, MISSION_ID, {"id": "../../../escaped", "status": "planned"})

    with pytest.raises(ValueError):
        resume_mission(project)
    assert not (tmp_path / "escaped.json").exists()


def test_neuroforge_state_path_cannot_escape_root_through_dotdot(tmp_path: Path) -> None:
    project = tmp_path / "project"
    state = project / ".neuroforge" / "missions"
    state.mkdir(parents=True)
    escaped = state / ".." / ".." / ".." / "escaped.json"

    with pytest.raises(ValueError):
        safe_neuroforge_path(escaped)
    with pytest.raises(ValueError):
        write_json(escaped, {"unsafe": True})
    assert not (tmp_path / "escaped.json").exists()

    # Windows is case-insensitive: a different casing of the state directory must not bypass the guard.
    cased = project / ".NeuroForge" / "missions" / ".." / ".." / ".." / "escaped.json"
    with pytest.raises(ValueError):
        safe_neuroforge_path(cased)
    assert not (tmp_path / "escaped.json").exists()


def test_safe_neuroforge_path_still_allows_regular_state_and_report_paths(tmp_path: Path) -> None:
    project = tmp_path / "project"
    state = project / ".neuroforge" / "missions"
    state.mkdir(parents=True)
    mission = state / f"{MISSION_ID}.json"
    assert safe_neuroforge_path(mission) == Path(str(mission.resolve()))
    assert safe_neuroforge_path(state) == Path(str(state.resolve()))
    report = tmp_path / "reports" / "out.md"
    assert safe_neuroforge_path(report) == Path(str(report.resolve()))


def _shell(project: Path, command: str) -> dict:
    return trust.evaluate(project, actor="ai_agent", tool="shell.run", action="inspect project", command=command)


@pytest.mark.parametrize(
    "command",
    [
        "ls",
        "ls -la",
        "pwd",
        "dir",
        "dir /s",
        "dir /b /a:d",
        "cat README.md",
        "type README.md",
        "head -n 5 README.md",
        "tail -n 2 README.md",
        "grep -r foo .",
        "grep foo src/app.py",
        "rg foo",
        "echo hello",
        "whoami",
        "true",
        "false",
        "exit 0",
        "cat .env.example",
        "type .env.example",
        "git status",
        "git diff",
        "git log -n 5",
        "git rev-parse HEAD",
        "git branch --show-current",
        "git branch -vv",
        "git branch --list",
    ],
)
def test_trust_read_commands_stay_autonomously_allowed(tmp_path: Path, command: str) -> None:
    result = _shell(tmp_path, command)
    assert result["decision"] == "allow", (command, result["risk"], result["risk_reasons"])
    assert result["risk"] == "MEDIUM"


@pytest.mark.parametrize(
    "command",
    [
        "lsof -i",
        "lsblk",
        "dirname /x",
        "typescript",
        "catt README.md",
        "headless README.md",
        "tailscale status",
        "pwdx 1",
        "rgx foo",
        "dirfoo",
        "git branch -vv -D feature-x",
        "git branch -vv --delete feature-x",
        "git branch new-branch",
        "git diff --output=out.txt",
        "git diff --output out.txt",
        "git log --output=out.txt",
        "git log --output out.txt",
        "git diff --ext-diff",
        "git diff --textconv",
        "git diff --no-index /etc/passwd README.md",
    ],
)
def test_trust_word_boundaries_and_git_read_only_allowlist(tmp_path: Path, command: str) -> None:
    result = _shell(tmp_path, command)
    assert result["decision"] == "require_approval", (command, result["risk"], result["risk_reasons"])
    assert result["risk"] == "HIGH"


@pytest.mark.parametrize(
    "command",
    [
        "cat /etc/passwd",
        "cat ../outside.txt",
        "cat ../../../outside.json",
        "ls ..",
        "ls /",
        "head -n 1 /etc/hosts",
        "tail -n 2 /etc/hosts",
        "grep root /etc/passwd",
        "rg foo /etc",
        "grep --file=/etc/passwd README.md",
        "grep -f/etc/passwd README.md",
        "grep -f /etc/passwd README.md",
        "rg --file=/etc/passwd README.md",
        "rg -f/etc/passwd README.md",
        "rg --ignore-file=/etc/passwd foo .",
        "rg --pre=whoami foo",
        "rg --pre whoami foo",
        "cat ~/.bashrc",
        "cat $HOME/.bashrc",
        "cat ${HOME}/.bashrc",
        r"cat %USERPROFILE%\.bashrc",
        r"cat C:\Windows\win.ini",
        "echo $AWS_SECRET_ACCESS_KEY",
        "echo %AWS_SECRET_ACCESS_KEY%",
        "git diff -O/etc/passwd",
        "git diff --no-index ../../../outside.json README.md",
    ],
)
def test_trust_read_commands_cannot_escape_project_or_run_preprocessors(tmp_path: Path, command: str) -> None:
    result = _shell(tmp_path, command)
    assert result["decision"] == "require_approval", (command, result["risk"], result["risk_reasons"])
    assert result["risk"] in {"HIGH", "CRITICAL"}


@pytest.mark.parametrize(
    "command",
    [
        "cat .env",
        "type .env",
        "cat .env.production",
        "cat ~/.git-credentials",
        "cat ~/.config/gh/hosts.yml",
        r"cat C:\Users\owner\.git-credentials",
        "git show HEAD:.env.production",
    ],
)
def test_trust_secret_files_stay_critical_and_never_auto_allowed(tmp_path: Path, command: str) -> None:
    result = _shell(tmp_path, command)
    assert result["decision"] == "require_approval", (command, result["risk"], result["risk_reasons"])
    assert result["risk"] == "CRITICAL"
    assert result["owner_only"] is True
