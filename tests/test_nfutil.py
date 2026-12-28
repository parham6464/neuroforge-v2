from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neuroforge.nfutil import append_jsonl, read_jsonl, safe_neuroforge_path, safe_project_state_path, write_json  # noqa: E402
from neuroforge.project import init_project  # noqa: E402


def test_read_jsonl_keeps_only_the_latest_bounded_tail(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    lines = [json.dumps({"index": index}) for index in range(5000)]
    lines.insert(100, "not valid json")
    lines.insert(200, json.dumps(["not", "an", "object"]))
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert read_jsonl(ledger, limit=3) == [{"index": 4997}, {"index": 4998}, {"index": 4999}]
    assert read_jsonl(ledger, limit=0) == []
    assert read_jsonl(ledger, limit=-5) == []


def _make_directory_symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"directory symlinks are unavailable: {exc}")


def test_project_state_paths_reject_root_and_nested_symlinks(tmp_path: Path) -> None:
    project = tmp_path / "project"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    _make_directory_symlink(project / ".neuroforge", outside)

    with pytest.raises(ValueError, match="state directory"):
        safe_project_state_path(project, "state.json")
    with pytest.raises(ValueError, match="state directory"):
        write_json(project / ".neuroforge" / "state.json", {"unsafe": True})
    assert list(outside.iterdir()) == []

    (project / ".neuroforge").unlink()
    (project / ".neuroforge").mkdir()
    _make_directory_symlink(project / ".neuroforge" / "memory", outside)
    with pytest.raises(ValueError, match="symlink or junction"):
        safe_project_state_path(project, "memory", "notes.json")
    with pytest.raises(ValueError, match="symlink or junction"):
        append_jsonl(project / ".neuroforge" / "memory" / "notes.jsonl", {"unsafe": True})
    assert list(outside.iterdir()) == []


def test_project_state_jsonl_lock_cannot_be_redirected(tmp_path: Path) -> None:
    project = tmp_path / "project"
    state = project / ".neuroforge" / "trust"
    outside = tmp_path / "outside"
    state.mkdir(parents=True)
    outside.mkdir()
    lock_target = outside / "external.lock"
    lock_target.write_bytes(b"")
    try:
        (state / "approvals.jsonl.lock").symlink_to(lock_target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"file symlinks are unavailable: {exc}")

    with pytest.raises(ValueError, match="symlink or junction"):
        append_jsonl(state / "approvals.jsonl", {"approval": "not-written"})
    assert not (state / "approvals.jsonl").exists()
    assert lock_target.read_bytes() == b""


def test_project_initialization_refuses_symlinked_state_root(tmp_path: Path) -> None:
    project = tmp_path / "project"
    outside = tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    _make_directory_symlink(project / ".neuroforge", outside)

    with pytest.raises(ValueError, match="state directory"):
        init_project(project)
    assert list(outside.iterdir()) == []
    assert not (project / ".neurocode").exists()



def test_complete_project_state_file_path_rejects_symlink(tmp_path: Path) -> None:
    project = tmp_path / "project"
    state = project / ".neuroforge" / "qep"
    outside = tmp_path / "outside.txt"
    state.mkdir(parents=True)
    outside.write_text("keep", encoding="utf-8")
    try:
        (state / "handoff.md").symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"file symlinks are unavailable: {exc}")

    with pytest.raises(ValueError, match="symlink or junction"):
        safe_neuroforge_path(state / "handoff.md")
    with pytest.raises(ValueError, match="symlink or junction"):
        write_json(state / "handoff.md", {"unsafe": True})
    assert outside.read_text(encoding="utf-8") == "keep"



def test_project_initialization_refuses_symlinked_neurocode_file(tmp_path: Path) -> None:
    project = tmp_path / "project"
    outside = tmp_path / "outside.txt"
    project.mkdir()
    outside.write_text("preserve", encoding="utf-8")
    try:
        (project / ".neurocode").symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"file symlinks are unavailable: {exc}")

    with pytest.raises(ValueError, match="neurocode file"):
        init_project(project)
    assert outside.read_text(encoding="utf-8") == "preserve"
