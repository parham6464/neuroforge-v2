from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from neuroforge import dsi, mcp, trust, verify


class _InteractiveStdin:
    def isatty(self) -> bool:
        return True


def _high_risk_decision(project: Path) -> dict:
    return trust.evaluate(
        project,
        actor="ai_agent",
        tool="external.api",
        action="create external resource",
        external=True,
    )


def _issue_approval(monkeypatch, project: Path, request_id: str) -> str:
    monkeypatch.setattr(trust.sys, "stdin", _InteractiveStdin())
    monkeypatch.setattr(trust, "_local_owner_identity", lambda: "test-owner")
    monkeypatch.setattr("builtins.input", lambda _prompt: f"APPROVE {request_id}")
    result = trust.approve(project, request_id, acknowledge_critical=True)
    assert result["ok"] is True, result
    record = result["approval"]
    assert record["approval_id"] and record["approval_id"] != request_id
    assert record["expires_at"]
    ledger = (project / ".neuroforge" / "trust" / "approvals.jsonl").read_text(encoding="utf-8")
    assert record["approval_id"] not in ledger
    assert hashlib.sha256(record["approval_id"].encode("utf-8")).hexdigest() in ledger
    return record["approval_id"]


def test_trust_approval_is_explicit_expiring_and_single_use(tmp_path: Path, monkeypatch) -> None:
    first = _high_risk_decision(tmp_path)
    assert first["decision"] == "require_approval"
    request_id = first["request_id"]

    # Merely having an approval in the ledger must not silently authorize calls.
    approval_id = _issue_approval(monkeypatch, tmp_path, request_id)
    implicit = _high_risk_decision(tmp_path)
    assert implicit["decision"] == "require_approval"

    approved = trust.evaluate(
        tmp_path, actor="ai_agent", tool="external.api",
        action="create external resource", external=True, approval_id=approval_id,
    )
    assert approved["allowed"] is True

    replay = trust.evaluate(
        tmp_path, actor="ai_agent", tool="external.api",
        action="create external resource", external=True, approval_id=approval_id,
    )
    assert replay["decision"] == "require_approval"
    assert any("already been consumed" in reason for reason in replay["risk_reasons"])


def test_trust_approval_cannot_be_replayed_concurrently(tmp_path: Path, monkeypatch) -> None:
    pending = _high_risk_decision(tmp_path)
    approval_id = _issue_approval(monkeypatch, tmp_path, pending["request_id"])

    def consume() -> dict:
        return trust.evaluate(
            tmp_path, actor="ai_agent", tool="external.api",
            action="create external resource", external=True, approval_id=approval_id,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _index: consume(), range(2)))
    assert sum(result["allowed"] is True for result in results) == 1
    assert sum(result["decision"] == "require_approval" for result in results) == 1


def test_trust_approval_is_bound_to_exact_operation_and_expiry(tmp_path: Path, monkeypatch) -> None:
    pending = _high_risk_decision(tmp_path)
    approval_id = _issue_approval(monkeypatch, tmp_path, pending["request_id"])

    changed = trust.evaluate(
        tmp_path, actor="ai_agent", tool="external.api",
        action="delete external resource", external=True, approval_id=approval_id,
    )
    assert changed["decision"] == "require_approval"

    # Expired approvals are ignored even if their operation fingerprint matches.
    second = _high_risk_decision(tmp_path)
    approvals = tmp_path / ".neuroforge" / "trust" / "approvals.jsonl"
    expired = {
        "approval_id_hash": hashlib.sha256(b"expired-token").hexdigest(),
        "request_id": second["request_id"],
        "approved_by": "test-owner",
        "approved_at": "2000-01-01T00:00:00Z",
        "expires_at": "2000-01-01T00:10:00Z",
        "acknowledge_critical": True,
    }
    approvals.parent.mkdir(parents=True, exist_ok=True)
    with approvals.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(expired) + "\n")
    result = trust.evaluate(
        tmp_path, actor="ai_agent", tool="external.api",
        action="create external resource", external=True, approval_id="expired-token",
    )
    assert result["decision"] == "require_approval"
    assert any("expired" in reason for reason in result["risk_reasons"])


def test_dsi_remote_url_policy_rejects_non_github_and_ambiguous_urls(tmp_path: Path) -> None:
    assert dsi._validate_remote_git_url("https://github.com/example/project.git") == "https://github.com/example/project.git"
    assert dsi._validate_remote_git_url("https://github.com/example/project") == "https://github.com/example/project"

    blocked = [
        "https://127.0.0.1/owner/repo.git",
        "https://169.254.169.254/latest/meta-data",
        "https://github.com.evil.example/owner/repo.git",
        "https://github.com@127.0.0.1/owner/repo.git",
        "https://user:pass@github.com/owner/repo.git",
        "https://github.com:8443/owner/repo.git",
        "https://github.com/owner/repo.git?redirect=http://127.0.0.1",
        "https://github.com/owner/repo.git#fragment",
        "https://github.com/owner%2Frepo.git",
        "ssh://git@github.com/owner/repo.git",
        "git@github.com:owner/repo.git",
    ]
    for value in blocked:
        try:
            dsi._validate_remote_git_url(value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe remote URL was accepted: {value}")

    for value in ("https://127.0.0.1/owner/repo.git", "https://github.com.evil.example/owner/repo.git"):
        try:
            dsi.acquire_source(value, clone_dir=tmp_path / "clones", allow_clone=True, trust_project=tmp_path)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe source should be rejected before clone: {value}")
    assert not (tmp_path / "clones").exists()


def test_trust_shell_allowlist_fails_closed_for_arbitrary_and_compound_commands(tmp_path: Path) -> None:
    safe = trust.evaluate(
        tmp_path, actor="ai_agent", tool="shell.run",
        action="run tests", command="pytest -q",
    )
    assert safe["allowed"] is True and safe["risk"] == "MEDIUM"
    quoted_interpreter = trust.evaluate(
        tmp_path, actor="ai_agent", tool="test.run",
        action="run tests", command='"C:\\Python\\python.exe" -m pytest -q',
    )
    assert quoted_interpreter["allowed"] is True

    arbitrary = trust.evaluate(
        tmp_path, actor="ai_agent", tool="shell.run",
        action="run command", command="python -c \"print('not allowlisted')\"",
    )
    assert arbitrary["decision"] == "require_approval"
    assert any("outside the autonomous allowlist" in reason for reason in arbitrary["risk_reasons"])

    chained = trust.evaluate(
        tmp_path, actor="ai_agent", tool="shell.run",
        action="run tests", command="pytest -q && python -c \"print('chained')\"",
    )
    assert chained["decision"] == "require_approval"
    assert chained["risk"] == "CRITICAL"

    for command in (
        "cat .env.production",
        "git show HEAD:.env.production",
        "find . -exec cat .env \\;",
        "git remote -v",
        "git branch -D main",
    ):
        blocked = trust.evaluate(
            tmp_path, actor="ai_agent", tool="shell.run",
            action="inspect repository", command=command,
        )
        assert blocked["decision"] == "require_approval", command


def test_verify_rejects_mixed_public_and_private_dns_answers(monkeypatch) -> None:
    monkeypatch.setattr(
        verify.socket,
        "getaddrinfo",
        lambda host, port, type: [
            (None, None, None, None, ("93.184.216.34", port)),
            (None, None, None, None, ("10.0.0.8", port)),
        ],
    )
    allowed, reason = verify._validate_public_url("https://rebind.example/")
    assert allowed is False
    assert "non-public" in reason


def test_verify_http_connection_uses_pinned_ip_not_hostname(monkeypatch) -> None:
    calls = []

    class _Socket:
        def close(self) -> None:
            pass

    def fake_connect(address, timeout, source_address):
        calls.append((address, timeout, source_address))
        return _Socket()

    monkeypatch.setattr(verify.socket, "create_connection", fake_connect)
    connection = verify._PinnedHTTPConnection(
        "rebinding.example", pinned_ip="93.184.216.34", timeout=3,
    )
    connection.connect()
    connection.close()
    assert calls and calls[0][0] == ("93.184.216.34", 80)


def test_dsi_clone_uses_sanitized_https_only_git_environment(tmp_path: Path, monkeypatch) -> None:
    captured = {}

    def allow_exact_clone(*args, **kwargs):
        return {"allowed": True, "decision": "allow"}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["env"] = kwargs["env"]
        return dsi.subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(trust, "evaluate", allow_exact_clone)
    monkeypatch.setattr(dsi.subprocess, "run", fake_run)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "url.file:///tmp/.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "https://github.com/")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:8080")

    result = dsi.acquire_source(
        "https://github.com/example/project.git",
        clone_dir=tmp_path / "clones",
        allow_clone=True,
        trust_project=tmp_path,
        approval_id="one-time-test-token",
    )
    assert result["ok"] is True and result["cloned"] is True
    assert captured["command"][:5] == ["git", "-c", "http.followRedirects=false", "clone", "--depth"]
    env = captured["env"]
    assert env["GIT_ALLOW_PROTOCOL"] == "https"
    assert env["GIT_CONFIG_NOSYSTEM"] == "1"
    assert env["GIT_CONFIG_GLOBAL"] == dsi.os.devnull
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert not any(key.startswith("GIT_CONFIG_KEY_") for key in env)
    assert "GIT_CONFIG_COUNT" not in env
    assert "HTTPS_PROXY" not in env


def test_trust_approval_is_bound_to_its_project(tmp_path: Path, monkeypatch) -> None:
    project_a = tmp_path / "project-a"
    project_b = tmp_path / "project-b"
    project_a.mkdir()
    project_b.mkdir()
    pending = _high_risk_decision(project_a)
    approval_id = _issue_approval(monkeypatch, project_a, pending["request_id"])

    source_ledger = project_a / ".neuroforge" / "trust" / "approvals.jsonl"
    target_ledger = project_b / ".neuroforge" / "trust" / "approvals.jsonl"
    target_ledger.parent.mkdir(parents=True, exist_ok=True)
    target_ledger.write_text(source_ledger.read_text(encoding="utf-8"), encoding="utf-8")

    replay = trust.evaluate(
        project_b, actor="ai_agent", tool="external.api",
        action="create external resource", external=True, approval_id=approval_id,
    )
    assert replay["decision"] == "require_approval"
    assert replay["request_id"] != pending["request_id"]


def test_trust_rejects_stale_approval_requests(tmp_path: Path, monkeypatch) -> None:
    pending = _high_risk_decision(tmp_path)
    audit_path = tmp_path / ".neuroforge" / "trust" / "audit.jsonl"
    records = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
    for record in records:
        if record.get("request_id") == pending["request_id"] and record.get("event") == "policy.evaluate":
            record["ts"] = "2000-01-01T00:00:00Z"
    audit_path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
    )
    monkeypatch.setattr(trust.sys, "stdin", _InteractiveStdin())
    monkeypatch.setattr(trust, "_local_owner_identity", lambda: "test-owner")
    monkeypatch.setattr("builtins.input", lambda _prompt: f"APPROVE {pending['request_id']}")
    result = trust.approve(tmp_path, pending["request_id"], acknowledge_critical=True)
    assert result["ok"] is False
    assert "within five minutes" in result["error"]
    assert not (tmp_path / ".neuroforge" / "trust" / "approvals.jsonl").exists()


def test_trust_manifest_describes_approval_and_shell_controls() -> None:
    manifest = trust.manifest()
    assert manifest["approval_policy"]["request_ttl_seconds"] == 300
    assert manifest["approval_policy"]["token_ttl_seconds"] == 600
    assert manifest["approval_policy"]["single_use"] is True
    assert manifest["approval_policy"]["token_storage"] == "sha256_hash_only"
    assert manifest["shell_execution_policy"]["unknown_commands_require_approval"] is True
    assert manifest["git_mutation_policy"]["checkpoint_requires_single_use_approval"] is True
    assert manifest["git_mutation_policy"]["restore_requires_single_use_approval_and_explicit_confirmation"] is True


def test_mcp_git_restore_requires_and_forwards_trust_token(tmp_path: Path, monkeypatch) -> None:
    captured = {}

    def fake_restore(project, ref, **kwargs):
        captured.update({"project": project, "ref": ref, **kwargs})
        return {"ok": False, "requires_approval": True}

    monkeypatch.setattr(mcp.gitops, "restore", fake_restore)
    properties = mcp.TOOL_SCHEMAS["git"]["inputSchema"]["properties"]
    assert "approval_id" in properties
    result = mcp.call_tool(
        "git",
        {
            "project": str(tmp_path), "action": "restore", "ref": "HEAD~1",
            "confirm": True, "approval_id": "single-use-owner-token",
        },
        str(tmp_path),
    )
    assert result["requires_approval"] is True
    assert captured["approval_id"] == "single-use-owner-token"
    assert captured["confirm"] is True

    checkpoint_capture = {}

    def fake_checkpoint(project, message, **kwargs):
        checkpoint_capture.update({"project": project, "message": message, **kwargs})
        return {"ok": False, "requires_approval": True}

    monkeypatch.setattr(mcp.gitops, "create_checkpoint", fake_checkpoint)
    checkpoint = mcp.call_tool(
        "git",
        {
            "project": str(tmp_path), "action": "checkpoint", "message": "test checkpoint",
            "approval_id": "checkpoint-owner-token",
        },
        str(tmp_path),
    )
    assert checkpoint["requires_approval"] is True
    assert checkpoint_capture["approval_id"] == "checkpoint-owner-token"
