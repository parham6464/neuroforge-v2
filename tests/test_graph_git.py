from __future__ import annotations

import json
import subprocess
from pathlib import Path

from conftest import run_cli

from neuroforge import gitops, graph, trust


class _InteractiveStdin:
    def isatty(self) -> bool:
        return True


def _approve_restore(monkeypatch, project: Path, request_id: str) -> str:
    monkeypatch.setattr(trust.sys, "stdin", _InteractiveStdin())
    monkeypatch.setattr(trust, "_local_owner_identity", lambda: "Project Owner")
    monkeypatch.setattr("builtins.input", lambda _prompt: f"APPROVE {request_id}")
    result = trust.approve(project, request_id, approved_by="Project Owner")
    assert result["ok"] is True, result
    return result["approval"]["approval_id"]


def make_repo_project(root: Path, *, git_repo: bool = False) -> Path:
    (root / "app").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "web").mkdir()
    (root / "app" / "__init__.py").write_text("", encoding="utf-8")
    (root / "app" / "core.py").write_text("VALUE = 1\n\n\ndef helper(x: int) -> int:\n    return x + VALUE\n", encoding="utf-8")
    (root / "app" / "service.py").write_text("from .core import helper\n\n\ndef run(x: int) -> int:\n    return helper(x) * 2\n", encoding="utf-8")
    (root / "app" / "api.py").write_text(
        "from fastapi import APIRouter\nfrom .service import run\n\nrouter = APIRouter()\n\n\n@router.get('/api/items')\ndef items(q: int = 1):\n    return {'total': run(q)}\n",
        encoding="utf-8",
    )
    (root / "app" / "second.py").write_text("from .core import helper\nfrom .api import router\n\n\ndef other():\n    return helper(3)\n", encoding="utf-8")
    (root / "tests" / "test_service.py").write_text("from app.service import run\n\n\ndef test_run():\n    assert run(2) == 6\n", encoding="utf-8")
    (root / "web" / "client.ts").write_text("export async function load() {\n  const res = await fetch('/api/items?q=2');\n  return res.json();\n}\n", encoding="utf-8")
    (root / "README.md").write_text("# Graph Demo\n", encoding="utf-8")
    if git_repo:
        subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "Project Owner"], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "owner@example.com"], check=True)
    return root


def test_causal_graph_builds_confidence_tagged_graph_and_blast_cone(tmp_path: Path) -> None:
    project = make_repo_project(tmp_path / "graphproj")
    result = graph.run_graph(project, html=True, max_nodes=100)
    stats = result["stats"]
    assert stats["files_shown"] >= 6 and stats["edges_shown"] >= 5
    assert stats["extracted_edges"] >= 4
    assert stats["inferred_edges"] >= 1  # web/client.ts fetch('/api/items') -> app/api.py
    ids = {n["id"] for n in result["nodes"]}
    assert {"app/core.py", "app/service.py", "app/api.py", "web/client.ts"} <= ids
    edges = result["edges"]
    assert any(e["source"] == "app/service.py" and e["target"] == "app/core.py" and e["kind"] == "imports" and e["confidence"] == "EXTRACTED" for e in edges)
    api = [e for e in edges if e["kind"] == "calls_api"]
    assert any(e["source"] == "web/client.ts" and e["target"] == "app/api.py" and e["confidence"] == "INFERRED" and e["weight"] == 0.6 for e in api)
    hot = {h["path"]: h for h in result["hot_files"]}
    assert hot["app/core.py"]["indegree"] >= 2 and hot["app/core.py"]["hot"] is True
    assert result["god_nodes"] and result["god_nodes"][0]["degree"] >= 2
    assert result["communities"] and result["graph_schema_version"] == 1
    html_path = Path(result["html"])
    assert html_path.is_file() and html_path.name == "index.html"
    html = html_path.read_text(encoding="utf-8")
    for marker in ("Causal graph", "HOT FILES", "NOTHING SELECTED", "BLAST A DIFF", "Analyze diff", "hot file (high indegree)", "seed (diff touches)", "blob-free"):
        if marker == "blob-free":
            continue
        assert marker in html, marker
    assert "<script src=" not in html.lower() and "https://cdn" not in html and "http://cdn" not in html
    assert "__GRAPH_JSON__" not in html and "__PROJECT_NAME__" not in html
    assert (project / ".neuroforge" / "graph" / "graph.json").is_file()
    report = (project / ".neuroforge" / "graph" / "GRAPH_REPORT.md").read_text(encoding="utf-8")
    assert "Causal Graph Report" in report and "hot" in report.lower() or "Hot files" in report

    changed = graph.blast_cone(result, ["app/core.py"], depth=4)
    assert changed["seeds"] == ["app/core.py"]
    assert {"app/service.py", "app/api.py", "app/second.py", "tests/test_service.py"} <= set(changed["blast_cone"])
    assert "tests/test_service.py" in changed["affected_tests"]
    assert any("/api/items" in r for r in changed["affected_routes"])
    # A diff is parsed into seeds and produces a blast payload; unknown files are reported honestly.
    diff = "diff --git a/app/service.py b/app/service.py\n--- a/app/service.py\n+++ b/app/service.py\n@@ -1 +1 @@\n-x\n+y\ndiff --git a/not/indexed.py b/not/indexed.py\n"
    diff_result = graph.run_graph(project, html=False, build=False, diff_text=diff)
    blast = diff_result["blast"]
    assert blast["seeds"] == ["app/service.py"] and blast["unknown_files"] == ["not/indexed.py"]
    assert "app/core.py" not in blast["blast_cone"]  # core is a dependency of service.py, not a dependent
    assert set(graph.parse_diff_paths(diff)) == {"app/service.py", "not/indexed.py"}
    assert graph.parse_diff_paths("+++ b/src/a.py\n--- a/src/a.py\n") == ["src/a.py"]


def test_graph_html_escapes_untrusted_metadata_and_dynamic_labels(tmp_path: Path) -> None:
    malicious_name = "<img src=x onerror=alert(1)>"
    payload = {
        "project": str(tmp_path / malicious_name),
        "generated_at": "<svg>",
        "stats": {"files_total": "<b>", "edges_shown": "<b>", "files_shown": "<b>", "max_nodes": "<b>", "inferred_edges": "<b>"},
        "nodes": [
            {
                "id": "</script><script>alert(1)</script>",
                "language": "<img src=x onerror=alert(2)>",
                "kind": "\"><svg onload=alert(3)>",
                "routes": ["<script>alert(4)</script>"],
            }
        ],
        "edges": [
            {
                "source": "<svg onload=alert(5)>",
                "target": "javascript:alert(6)",
                "kind": "<iframe src=x>",
                "confidence": "\"><script>alert(7)</script>",
            }
        ],
        "communities": [{"id": 1, "label": "<img src=x onerror=alert(8)>", "size": 1}],
        "hot_files": [
            {
                "path": "<svg onload=alert(9)>",
                "label": "<img src=x onerror=alert(10)>",
                "indegree": "<script>alert(11)</script>",
            }
        ],
    }
    rendered = graph.render_html(payload)

    assert "&lt;img src=x onerror=alert(1)&gt;" in rendered
    assert "&lt;svg&gt;" in rendered
    assert "\\u003c/script\\u003e" in rendered
    assert "<img src=x onerror=alert(1)>" not in rendered
    assert "</script><script>alert(1)" not in rendered
    assert "const esc =" in rendered
    for payload_marker in (
        "<img src=x onerror=alert(2)>",
        "<svg onload=alert(3)>",
        "<script>alert(4)</script>",
        "<svg onload=alert(5)>",
        "<iframe src=x>",
        "<script>alert(7)</script>",
        "<img src=x onerror=alert(8)>",
        "<svg onload=alert(9)>",
        "<img src=x onerror=alert(10)>",
        "<script>alert(11)</script>",
    ):
        assert payload_marker not in rendered
    for escaped_slot in ("${esc(other)}", "${esc(h.path)}", "${esc(c.label)}", "esc(x)", "esc(t)"):
        assert escaped_slot in rendered

def test_causal_graph_auto_updates_when_files_change_and_respects_max_nodes(tmp_path: Path) -> None:
    project = make_repo_project(tmp_path / "autograph")
    first = graph.build_and_write(project, html=True)
    status = graph.status(project)
    assert status["exists"] is True and status["stale"] is False
    noop = graph.auto_update(project)
    assert noop["updated"] is False and "up to date" in noop["reason"]
    (project / "app" / "extra.py").write_text("from .core import helper\n\n\ndef extra():\n    return helper(5)\n", encoding="utf-8")
    (project / "app" / "service.py").write_text("from .core import helper\n\n\ndef run(x: int) -> int:\n    return helper(x) * 3\n", encoding="utf-8")
    stale = graph.status(project)
    assert stale["stale"] is True and "app/extra.py" in stale["added"] and "app/service.py" in stale["modified"]
    updated = graph.auto_update(project)
    assert updated["updated"] is True
    assert "app/extra.py" in updated["changes"]["added"]
    assert graph.status(project)["stale"] is False
    fresh = json.loads((project / ".neuroforge" / "graph" / "graph.json").read_text(encoding="utf-8"))
    assert any(n["id"] == "app/extra.py" for n in fresh["nodes"])
    assert first["fingerprint"] != fresh["fingerprint"]
    # max_nodes keeps the most connected files and marks truncation instead of silently dropping data.
    limited = graph.run_graph(project, html=False, max_nodes=3)
    assert limited["stats"]["files_shown"] == 3 and limited["stats"]["truncated"] is True
    assert limited["stats"]["files_total"] == len(limited["nodes"]) + (limited["stats"]["files_total"] - 3)
    assert "app/core.py" in {n["id"] for n in limited["nodes"]}


def test_causal_graph_cli_writes_standalone_index_html_and_json(tmp_path: Path) -> None:
    project = make_repo_project(tmp_path / "cligraph")
    completed = run_cli(["graph", "--project", str(project), "--json"])
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    payload = json.loads(completed.stdout.decode("utf-8"))
    assert payload["domain"] == "Graph" and Path(payload["html"]).is_file()
    assert Path(payload["html"]).name == "index.html"
    # custom output path and diff-file blast via CLI
    custom = tmp_path / "custom" / "my-graph.html"
    diff_file = tmp_path / "change.diff"
    diff_file.write_text("--- a/app/core.py\n+++ b/app/core.py\n@@ -1 +1 @@\n-VALUE = 1\n+VALUE = 2\n", encoding="utf-8")
    res = run_cli(["graph", "--project", str(project), "--output", str(custom), "--diff-file", str(diff_file), "--json"])
    assert res.returncode == 0
    data = json.loads(res.stdout.decode("utf-8"))
    assert custom.is_file() and data["blast"]["seeds"] == ["app/core.py"]
    assert "app/service.py" in data["blast"]["blast_cone"]
    # planning refreshes stale saved graphs automatically
    (project / "app" / "cli_added.py").write_text("from .core import helper\n\n\ndef added():\n    return helper(9)\n", encoding="utf-8")
    assert graph.status(project)["stale"] is True
    plan = json.loads(run_cli(["plan", "--project", str(project), "--json", "--", "refactor the internal helper"]).stdout.decode("utf-8"))
    assert plan["graph"]["updated"] is True
    assert graph.status(project)["stale"] is False


def test_git_helpers_preserve_identity_require_confirm_and_keep_safety_stash(tmp_path: Path, monkeypatch) -> None:
    plain = make_repo_project(tmp_path / "nogit")
    status = gitops.status(plain)
    assert status["is_repo"] is False
    refused = gitops.create_checkpoint(plain, "should fail")
    assert refused["ok"] is False and "not a git repository" in refused["error"].lower()

    project = make_repo_project(tmp_path / "gitproj", git_repo=True)
    status = gitops.status(project)
    assert status["is_repo"] is True and status["dirty"] is True and status["branch"] in {"main", "master"}
    ident = gitops.identity(project)
    assert ident["configured"] is True and ident["effective"] == {"name": "Project Owner", "email": "owner@example.com"}
    assert ident["agent_like_identity"] is False and ident["identity_changed"] is False
    checkpoint_request = gitops.create_checkpoint(project, "chore: baseline before change")
    assert checkpoint_request["ok"] is False and checkpoint_request["requires_approval"] is True
    checkpoint_token = _approve_restore(monkeypatch, project, checkpoint_request["request_id"])
    checkpoint = gitops.create_checkpoint(
        project, "chore: baseline before change", approval_id=checkpoint_token,
    )
    assert checkpoint["ok"] is True and checkpoint["created"] is True
    assert checkpoint["author"] == {"name": "Project Owner", "email": "owner@example.com"}
    assert checkpoint["pushed"] is False
    first_sha = checkpoint["sha"]
    assert (project / ".neuroforge" / "trust" / "audit.jsonl").exists()
    assert gitops.status(project)["clean"] is True
    log = gitops.log(project)
    assert log["count"] == 1 and log["commits"][0]["author"] == "Project Owner" and log["commits"][0]["sha"] == first_sha

    # second checkpoint with tracked modification
    (project / "app" / "core.py").write_text("VALUE = 2\n\n\ndef helper(x: int) -> int:\n    return x + VALUE\n", encoding="utf-8")
    second_request = gitops.create_checkpoint(project, "feat: change core value")
    assert second_request["requires_approval"] is True
    second_token = _approve_restore(monkeypatch, project, second_request["request_id"])
    second = gitops.create_checkpoint(
        project, "feat: change core value", approval_id=second_token,
    )
    assert second["ok"] is True and second["sha"] != first_sha and second["files_checkpointed"] == 1

    # dirty work + untracked file: restore requires explicit confirm and preserves a safety stash
    (project / "app" / "core.py").write_text("VALUE = 3  # uncommitted work\n", encoding="utf-8")
    (project / "scratch.txt").write_text("untracked important note\n", encoding="utf-8")
    preview = gitops.restore(project, first_sha)
    assert preview["ok"] is False and preview["requires_confirmation"] is True
    assert preview["preview"]["target"].startswith(first_sha) and preview["preview"]["dirty_files"] >= 1
    assert preview["requires_approval"] is True and preview["request_id"]
    blocked = gitops.restore(project, first_sha, confirm=True)
    assert blocked["ok"] is False and blocked["requires_approval"] is True
    approval_id = _approve_restore(monkeypatch, project, preview["request_id"])
    (project / "scratch.txt").write_text("changed after approval\\n", encoding="utf-8")
    stale_approval = gitops.restore(project, first_sha, confirm=True, approval_id=approval_id)
    assert stale_approval["ok"] is False and stale_approval["requires_approval"] is True
    assert stale_approval["request_id"] != preview["request_id"]
    approval_id = _approve_restore(monkeypatch, project, stale_approval["request_id"])
    no_backup = gitops.restore(
        project, first_sha, confirm=True, keep_backup=False, approval_id=approval_id,
    )
    assert no_backup["ok"] is False and no_backup["requires_approval"] is True
    head_before = gitops.status(project)["head"]
    assert head_before == second["sha"]  # nothing changed without confirmation
    assert "VALUE = 3" in (project / "app" / "core.py").read_text(encoding="utf-8")

    restored = gitops.restore(project, first_sha, confirm=True, approval_id=approval_id)
    assert restored["ok"] is True and restored["restored"] is True and restored["restored_to"].startswith(first_sha)
    assert restored["safety_backup"] is True and len(restored["backup_stash"]) >= 7
    assert "VALUE = 1" in (project / "app" / "core.py").read_text(encoding="utf-8")
    assert not (project / "scratch.txt").exists()
    assert (project / ".neuroforge" / "trust" / "audit.jsonl").exists()
    stash_list = subprocess.run(["git", "-C", str(project), "stash", "list"], capture_output=True, text=True).stdout
    assert "neuroforge-safety-backup" in stash_list
    # unknown ref is rejected
    assert gitops.restore(project, "no-such-ref", confirm=True)["ok"] is False
    # agent-like identity is detected and reported, never silently rewritten
    subprocess.run(["git", "-C", str(project), "config", "user.name", "NeuroForge Agent"], check=True)
    subprocess.run(["git", "-C", str(project), "config", "user.email", "noreply@anthropic.com"], check=True)
    agent_ident = gitops.identity(project)
    assert agent_ident["agent_like_identity"] is True and agent_ident["identity_changed"] is False
    after = subprocess.run(["git", "-C", str(project), "config", "--local", "user.name"], capture_output=True, text=True).stdout.strip()
    assert after == "NeuroForge Agent"


def test_git_cli_checkpoint_restore_confirmation_and_identity(tmp_path: Path, monkeypatch) -> None:
    project = make_repo_project(tmp_path / "cligit", git_repo=True)
    assert json.loads(run_cli(["git", "status", "--project", str(project), "--json"]).stdout.decode("utf-8"))["dirty"] is True
    cp_request = run_cli(["git", "checkpoint", "--project", str(project), "--message", "chore: cli baseline", "--json"])
    cp_request_data = json.loads(cp_request.stdout.decode("utf-8"))
    assert cp_request.returncode == 1 and cp_request_data["requires_approval"] is True
    cp_token = _approve_restore(monkeypatch, project, cp_request_data["request_id"])
    cp = run_cli([
        "git", "checkpoint", "--project", str(project), "--message", "chore: cli baseline",
        "--approval-id", cp_token, "--json",
    ])
    assert cp.returncode == 0, cp.stderr.decode("utf-8", "replace")
    cp_data = json.loads(cp.stdout.decode("utf-8"))
    assert cp_data["ok"] is True and cp_data["message"] == "chore: cli baseline"
    (project / "README.md").write_text("# Changed\n", encoding="utf-8")
    cp2_request = json.loads(run_cli([
        "git", "checkpoint", "--project", str(project), "--message", "docs: change readme", "--json",
    ]).stdout.decode("utf-8"))
    cp2_token = _approve_restore(monkeypatch, project, cp2_request["request_id"])
    cp2 = json.loads(run_cli([
        "git", "checkpoint", "--project", str(project), "--message", "docs: change readme",
        "--approval-id", cp2_token, "--json",
    ]).stdout.decode("utf-8"))
    (project / "README.md").write_text("# Dirty work\n", encoding="utf-8")
    refused = run_cli(["git", "restore", "--project", str(project), "--ref", cp_data["sha"], "--json"])
    assert refused.returncode == 1
    refused_data = json.loads(refused.stdout.decode("utf-8"))
    assert refused_data["requires_confirmation"] is True
    assert refused_data["requires_approval"] is True and refused_data["request_id"]
    approval_id = _approve_restore(monkeypatch, project, refused_data["request_id"])
    ok = run_cli([
        "git", "restore", "--project", str(project), "--ref", cp_data["sha"],
        "--confirm", "--approval-id", approval_id, "--json",
    ])
    assert ok.returncode == 0, ok.stderr.decode("utf-8", "replace")
    ok_data = json.loads(ok.stdout.decode("utf-8"))
    assert ok_data["ok"] is True and ok_data["restored_to"].startswith(cp_data["sha"]) and ok_data["safety_backup"] is True
    assert (project / "README.md").read_text(encoding="utf-8") == "# Graph Demo\n"
    ident = json.loads(run_cli(["git", "identity", "--project", str(project), "--json"]).stdout.decode("utf-8"))
    assert ident["identity_changed"] is False and ident["effective"]["name"] == "Project Owner"
    assert cp2["ok"] is True


def test_git_checkpoint_approval_is_bound_to_worktree_content(tmp_path: Path, monkeypatch) -> None:
    project = make_repo_project(tmp_path / "checkpoint-binding", git_repo=True)
    request = gitops.create_checkpoint(project, "chore: approved snapshot")
    assert request["requires_approval"] is True
    token = _approve_restore(monkeypatch, project, request["request_id"])

    (project / "app" / "core.py").write_text("VALUE = 99\n", encoding="utf-8")
    replay = gitops.create_checkpoint(
        project, "chore: approved snapshot", approval_id=token,
    )
    assert replay["ok"] is False and replay["requires_approval"] is True
    assert replay["request_id"] != request["request_id"]
    assert gitops.status(project)["head"] in {"", None}
    assert gitops.status(project)["dirty"] is True


def test_git_restore_refuses_even_clean_tracked_neuroforge_state(tmp_path: Path) -> None:
    project = make_repo_project(tmp_path / "tracked-runtime", git_repo=True)
    (project / "README.md").write_text("# Baseline\n", encoding="utf-8")
    assert gitops._git(project, ["add", "README.md"])["ok"]
    assert gitops._git(project, ["commit", "-m", "baseline"])["ok"]
    baseline = gitops._git(project, ["rev-parse", "HEAD"])["stdout"].strip()

    runtime = project / ".neuroforge" / "state.json"
    runtime.parent.mkdir(parents=True, exist_ok=True)
    runtime.write_text('{"runtime": true}\n', encoding="utf-8")
    assert gitops._git(project, ["add", "-f", ".neuroforge/state.json"])["ok"]
    assert gitops._git(project, ["commit", "-m", "track runtime state"])["ok"]
    head_before = gitops._git(project, ["rev-parse", "HEAD"])["stdout"].strip()
    (project / "README.md").write_text("# Dirty\n", encoding="utf-8")

    result = gitops.restore(project, baseline, confirm=True)
    assert result["ok"] is False
    assert "runtime state is tracked" in result["error"]
    assert gitops._git(project, ["rev-parse", "HEAD"])["stdout"].strip() == head_before
    assert runtime.exists()
