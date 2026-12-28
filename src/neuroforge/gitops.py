"""Safe, local-only Git version control helpers (status, identity, checkpoint, restore).

NeuroForge never rewrites remote history, force-pushes, or invents a Git identity.
Checkpoints are local commits made with the repository's existing identity and require an exact single-use Trust approval;
restores are destructive local operations that require explicit confirmation plus a single-use Trust approval and keep
a safety stash of uncommitted work by default.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from typing import Any

from . import trust
from .nfutil import now

AGENT_IDENTITY_RE = re.compile(r"(?i)(neuroforge|opencode|claude|anthropic|copilot|openai|chatgpt|\[bot\]|noreply@anthropic)")


def _git(project: Path, args: list[str], timeout: int = 25) -> dict[str, Any]:
    try:
        proc = subprocess.run(["git", "-C", str(project), *args], capture_output=True, timeout=timeout)
    except FileNotFoundError:
        return {"ok": False, "returncode": 127, "stdout": "", "stderr": "git executable not found", "args": args}
    except subprocess.TimeoutExpired:
        return {"ok": False, "returncode": 124, "stdout": "", "stderr": "git command timed out", "args": args}
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout": proc.stdout.decode("utf-8", errors="replace"),
        "stderr": proc.stderr.decode("utf-8", errors="replace"),
        "args": args,
    }


def _config(project: Path, key: str, scope: str = "") -> str:
    args = ["config"]
    if scope:
        args.append(f"--{scope}")
    args.extend(["--get", key])
    res = _git(project, args)
    return res["stdout"].strip() if res["ok"] else ""


def is_repo(project: str | Path) -> bool:
    project = Path(project).expanduser().resolve()
    res = _git(project, ["rev-parse", "--is-inside-work-tree"])
    return res["ok"] and res["stdout"].strip() == "true"


def _operations_in_progress(project: Path) -> list[str]:
    out: list[str] = []
    res = _git(project, ["rev-parse", "--git-path", "MERGE_HEAD"])
    if res["ok"] and res["stdout"].strip():
        candidate = Path(res["stdout"].strip())
        if not candidate.is_absolute():
            candidate = (project / candidate).resolve()
        if candidate.exists():
            out.append("merge")
    for name in ("rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        res = _git(project, ["rev-parse", "--git-path", name])
        if res["ok"] and res["stdout"].strip():
            candidate = Path(res["stdout"].strip())
            if not candidate.is_absolute():
                candidate = (project / candidate).resolve()
            if candidate.exists():
                out.append({"rebase-merge": "rebase", "rebase-apply": "rebase", "CHERRY_PICK_HEAD": "cherry-pick", "REVERT_HEAD": "revert"}[name])
    return sorted(set(out))


def _is_internal_state_path(value: str) -> bool:
    normalized = str(value or "").replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return (
        normalized == ".neuroforge"
        or normalized.startswith(".neuroforge/")
        or "/.neuroforge/" in normalized
        or normalized.endswith("/.neuroforge")
    )


def _porcelain(project: Path) -> list[dict[str, str]]:
    res = _git(project, ["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    if not res["ok"]:
        return []
    rows: list[dict[str, str]] = []
    parts = [p for p in res["stdout"].split("\0") if p]
    index = 0
    while index < len(parts):
        entry = parts[index]
        index += 1
        if len(entry) < 4:
            continue
        code = entry[:2]
        path = entry[3:]
        original = ""
        if code[0] in {"R", "C"} and index < len(parts):
            original = parts[index]
            index += 1
        normalized_path = path.replace("\\", "/")
        normalized_original = original.replace("\\", "/")
        # Untracked NeuroForge state is runtime/audit data, never project source.
        if code == "??" and _is_internal_state_path(normalized_path):
            continue
        rows.append({"code": code, "path": normalized_path, "original": normalized_original})
    return rows


def status(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    if not is_repo(project):
        return {"ok": True, "is_repo": False, "project": str(project), "note": "Not a Git repository; no version-control state is available."}
    branch = _git(project, ["rev-parse", "--abbrev-ref", "HEAD"])["stdout"].strip() or "HEAD"
    if branch == "HEAD":
        symbolic = _git(project, ["symbolic-ref", "--short", "HEAD"])["stdout"].strip()
        if symbolic:
            branch = symbolic
    head = _git(project, ["rev-parse", "--short", "HEAD"])["stdout"].strip()
    subject = _git(project, ["log", "-1", "--format=%s"])["stdout"].strip()
    remotes = [line.strip() for line in _git(project, ["remote", "-v"])["stdout"].splitlines() if line.strip()]
    rows = _porcelain(project)
    staged = [r["path"] for r in rows if r["code"][0] not in {" ", "?"}]
    unstaged = [r["path"] for r in rows if r["code"][1] not in {" ", "?"}]
    untracked = [r["path"] for r in rows if r["code"] == "??"]
    in_progress = _operations_in_progress(project)
    return {
        "ok": True,
        "is_repo": True,
        "project": str(project),
        "branch": branch,
        "head": head,
        "subject": subject,
        "dirty": bool(rows),
        "clean": not rows,
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
        "changes": rows[:200],
        "remotes": remotes,
        "operations_in_progress": in_progress,
        "safe_to_checkpoint": not in_progress,
        "note": "Local status only; nothing is fetched, pushed or reset.",
    }


def identity(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    local_name = _config(project, "user.name", "local")
    local_email = _config(project, "user.email", "local")
    global_name = _config(project, "user.name", "global")
    global_email = _config(project, "user.email", "global")
    effective_name = _config(project, "user.name") or local_name or global_name
    effective_email = _config(project, "user.email") or local_email or global_email
    last: dict[str, str] = {}
    if is_repo(project):
        res = _git(project, ["log", "-1", "--format=%an%x00%ae%x00%cn%x00%ce%x00%H"])
        if res["ok"] and res["stdout"].strip():
            parts = (res["stdout"].rstrip("\n").split("\x00") + ["", "", "", "", ""])[:5]
            last = {"author_name": parts[0], "author_email": parts[1], "committer_name": parts[2], "committer_email": parts[3], "commit": parts[4][:12]}
    findings: list[str] = []
    if not effective_name or not effective_email:
        findings.append("Git user.name/user.email is not configured; commits would fail or use an inherited identity.")
    if last:
        if effective_email and last.get("author_email") and effective_email.lower() != last["author_email"].lower():
            findings.append(f"Configured email {effective_email} differs from last commit author email {last['author_email']}.")
        if effective_name and last.get("author_name") and effective_name.lower() != last["author_name"].lower():
            findings.append(f"Configured name {effective_name} differs from last commit author name {last['author_name']}.")
        if last.get("author_name") and last.get("committer_name") and last["author_name"].lower() != last["committer_name"].lower():
            findings.append("Last commit Author name and Committer name differ; keep that distinction intentional and never rewrite history to hide it.")
        if last.get("author_email") and last.get("committer_email") and last["author_email"].lower() != last["committer_email"].lower():
            findings.append("Last commit Author and Committer differ; keep that distinction intentional and never rewrite history to hide it.")
    agent_like = bool(AGENT_IDENTITY_RE.search(f"{effective_name} {effective_email}")) or bool(AGENT_IDENTITY_RE.search(f"{last.get('author_name', '')} {last.get('author_email', '')}"))
    last_agent_like = bool(AGENT_IDENTITY_RE.search(f"{last.get('author_name', '')} {last.get('author_email', '')} {last.get('committer_name', '')} {last.get('committer_email', '')}"))
    return {
        "ok": True,
        "project": str(project),
        "configured": bool(effective_name and effective_email),
        "local": {"name": local_name, "email": local_email},
        "global": {"name": global_name, "email": global_email},
        "effective": {"name": effective_name, "email": effective_email},
        "last_commit": last,
        "agent_like_identity": agent_like,
        "last_commit_agent_like": last_agent_like,
        "consistent": bool(effective_name and effective_email and (not last or (effective_email.lower() == (last.get("author_email") or "").lower()))),
        "findings": findings,
        "identity_changed": False,
        "policy": "Never alter git config, never rewrite history, never invent an identity; ask the owner when identity is missing or mismatched.",
    }


def log(project: str | Path, limit: int = 15) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    if not is_repo(project):
        return {"ok": True, "is_repo": False, "commits": []}
    res = _git(project, ["log", f"-{max(1, min(int(limit or 15), 100))}", "--format=%h%x00%an%x00%ae%x00%cI%x00%s"])
    commits: list[dict[str, str]] = []
    for line in res["stdout"].splitlines():
        parts = (line.split("\x00") + ["", "", "", "", ""])[:5]
        if parts[0]:
            commits.append({"sha": parts[0], "author": parts[1], "email": parts[2], "date": parts[3], "subject": parts[4]})
    return {"ok": True, "is_repo": True, "count": len(commits), "commits": commits}


def _checkpoint_state_fingerprint(project: Path) -> tuple[str | None, str]:
    """Hash HEAD plus changed-path working-tree bytes, including untracked files."""
    root = project.resolve()
    top = _git(project, ["rev-parse", "--show-toplevel"])
    if top["ok"] and top["stdout"].strip():
        root = Path(top["stdout"].strip()).resolve()
    head = _git(project, ["rev-parse", "HEAD"])
    if head["ok"]:
        head_value = head["stdout"].strip()
    elif _git(project, ["symbolic-ref", "--short", "HEAD"])["ok"]:
        # A freshly initialized repository has a valid branch but no first commit.
        head_value = "UNBORN"
    else:
        return None, "Could not read the current Git HEAD or unborn branch."
    rows = _porcelain(project)
    if any(_is_internal_state_path(row.get("path", "")) or _is_internal_state_path(row.get("original", "")) for row in rows):
        return None, "Tracked .neuroforge runtime state is protected and cannot be included in a Git checkpoint."
    paths: set[str] = set()
    for row in rows:
        if row.get("path"):
            paths.add(row["path"])
        if row.get("original"):
            paths.add(row["original"])
    state: list[dict[str, str]] = []
    try:
        for relative in sorted(paths):
            candidate = root / relative
            if candidate.is_symlink():
                parent = candidate.parent.resolve()
                if root not in parent.parents and parent != root:
                    return None, f"Changed path escapes the project: {relative}"
                payload = ("symlink:" + os.readlink(candidate)).encode("utf-8", errors="surrogateescape")
                mode = "symlink"
            elif candidate.exists():
                resolved = candidate.resolve()
                if root not in resolved.parents:
                    return None, f"Changed path escapes the project: {relative}"
                if candidate.is_file():
                    digest = hashlib.sha256()
                    with candidate.open("rb") as handle:
                        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                            digest.update(chunk)
                    payload = digest.digest()
                    mode = str(stat.S_IMODE(candidate.stat().st_mode))
                elif (candidate / ".git").exists():
                    sub_head = _git(candidate, ["rev-parse", "HEAD"])
                    if not sub_head["ok"]:
                        return None, f"Could not fingerprint nested repository: {relative}"
                    payload = sub_head["stdout"].strip().encode("ascii", errors="replace")
                    mode = "submodule"
                else:
                    payload = b"directory"
                    mode = "directory"
            else:
                payload = b"deleted"
                mode = "deleted"
            state.append({"path": relative, "mode": mode, "sha256": hashlib.sha256(payload).hexdigest()})
    except OSError as exc:
        return None, f"Could not fingerprint changed files: {type(exc).__name__}"
    material = json.dumps(
        {"head": head_value, "files": state},
        sort_keys=True, ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(material).hexdigest(), ""


def create_checkpoint(
    project: str | Path,
    message: str = "",
    *,
    allow_empty: bool = False,
    approval_id: str = "",
) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    st = status(project)
    if not st.get("is_repo"):
        return {"ok": False, "error": "Not a Git repository; initialize one or add the project to Git before checkpointing."}
    if st.get("operations_in_progress"):
        return {"ok": False, "error": "A Git operation is in progress; finish or abort it before checkpointing.", "operations_in_progress": st["operations_in_progress"]}
    ident = identity(project)
    if not ident.get("configured"):
        return {"ok": False, "error": "Git identity is not configured (user.name/user.email). NeuroForge will not invent an identity; configure it for this repository first.", "identity": ident}
    if not st.get("dirty") and not allow_empty:
        return {"ok": False, "error": "Nothing to checkpoint; the working tree is clean.", "status": st}

    final_message = (message or "").strip() or "chore: checkpoint before NeuroForge changes"
    state_fingerprint, fingerprint_error = _checkpoint_state_fingerprint(project)
    if not state_fingerprint:
        return {"ok": False, "error": fingerprint_error or "Could not fingerprint the checkpoint state."}
    decision = trust.evaluate(
        project,
        actor="ai_agent",
        tool="git.local",
        action=f"create local checkpoint: {final_message}; state={state_fingerprint}; allow_empty={bool(allow_empty)}",
        path=".git/index",
        approval_id=approval_id,
    )
    if not decision.get("allowed"):
        return {
            "ok": False,
            "requires_approval": decision.get("decision") == "require_approval",
            "error": "Checkpoint was blocked by NeuroForge Trust; an exact, unexpired, single-use approval token is required.",
            "request_id": decision.get("request_id"),
            "message": final_message,
            "state_fingerprint": state_fingerprint,
            "trust_decision": decision,
        }

    # Re-check after consuming approval and before staging to narrow the race window.
    current_fingerprint, fingerprint_error = _checkpoint_state_fingerprint(project)
    if current_fingerprint != state_fingerprint:
        return {
            "ok": False,
            "error": fingerprint_error or "Working-tree state changed after approval; no commit was created. Request a fresh approval.",
            "request_id": decision.get("request_id"),
            "trust_decision": decision,
        }
    add = _git(project, ["add", "-A", "--", ".", ":(exclude).neuroforge", ":(exclude).neuroforge/**"])
    if not add["ok"]:
        return {"ok": False, "error": "git add failed: " + add["stderr"].strip()[:300]}
    staged_fingerprint, fingerprint_error = _checkpoint_state_fingerprint(project)
    if staged_fingerprint != state_fingerprint:
        return {
            "ok": False,
            "error": fingerprint_error or "Working-tree state changed while staging; no commit was created. Review the index and request a fresh approval.",
            "request_id": decision.get("request_id"),
            "trust_decision": decision,
        }
    commit = _git(project, ["commit", "-m", final_message], timeout=60)
    if not commit["ok"] and not allow_empty:
        return {"ok": False, "error": "git commit failed: " + (commit["stderr"] or commit["stdout"]).strip()[:400]}
    if not commit["ok"] and allow_empty:
        commit = _git(project, ["commit", "--allow-empty", "-m", final_message], timeout=60)
    if not commit["ok"]:
        return {"ok": False, "error": "git commit failed: " + (commit["stderr"] or commit["stdout"]).strip()[:400]}
    sha = _git(project, ["rev-parse", "--short", "HEAD"])["stdout"].strip()
    return {
        "ok": True,
        "created": True,
        "sha": sha,
        "message": final_message,
        "branch": st.get("branch"),
        "files_checkpointed": len(st.get("changes") or []),
        "author": ident.get("effective"),
        "pushed": False,
        "trust_decision": decision,
        "note": "Checkpoint is a local commit using the repository's existing identity and an exact single-use Trust approval; nothing was pushed.",
    }


def restore(
    project: str | Path,
    ref: str,
    *,
    confirm: bool = False,
    keep_backup: bool = True,
    approval_id: str = "",
) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    ref_text = str(ref or "").strip()
    if not ref_text:
        return {"ok": False, "error": "A commit ref (sha, HEAD~1, branch or tag) is required to restore."}
    if ref_text.startswith("-") or any(ord(ch) < 32 or ord(ch) == 127 for ch in ref_text) or ".." in ref_text:
        return {"ok": False, "error": "Invalid commit ref: option-like, control-character or range refs are rejected."}
    st = status(project)
    if not st.get("is_repo"):
        return {"ok": False, "error": "Not a Git repository."}
    if st.get("operations_in_progress"):
        return {"ok": False, "error": "A Git operation is in progress; finish or abort it before restoring.", "operations_in_progress": st["operations_in_progress"]}
    tracked_runtime = _git(project, ["ls-files", "--", ".neuroforge"])
    if not tracked_runtime["ok"]:
        return {"ok": False, "error": "Could not verify whether NeuroForge runtime state is tracked; refusing destructive restore."}
    if tracked_runtime["stdout"].strip() or any(
        _is_internal_state_path(row.get("path", "")) or _is_internal_state_path(row.get("original", ""))
        for row in _porcelain(project)
    ):
        return {"ok": False, "error": "Restore is blocked because NeuroForge runtime state is tracked by Git; protect it outside the repository before restoring."}
    resolved = _git(project, ["rev-parse", "--verify", "--end-of-options", f"{ref_text}^{{commit}}"])
    if not resolved["ok"]:
        return {"ok": False, "error": f"Unknown commit ref: {ref_text}"}
    target_sha = resolved["stdout"].strip()
    if target_sha == _git(project, ["rev-parse", "HEAD"])["stdout"].strip() and not st.get("dirty"):
        return {"ok": True, "restored": False, "message": "Already at the requested commit with a clean working tree.", "target": target_sha[:12]}
    diff_stat = _git(project, ["diff", "--stat", target_sha, "--"]).get("stdout", "").strip()
    commits_between = _git(project, ["rev-list", "--count", f"{target_sha}..HEAD"]).get("stdout", "0").strip()
    untracked = st.get("untracked") or []
    state_fingerprint, fingerprint_error = _checkpoint_state_fingerprint(project)
    if not state_fingerprint:
        return {"ok": False, "error": fingerprint_error or "Could not fingerprint the restore state."}
    preview = {
        "target": target_sha[:12],
        "current_head": st.get("head"),
        "branch": st.get("branch"),
        "commits_discarded_from_branch": int(commits_between) if commits_between.isdigit() else 0,
        "dirty_files": len(st.get("changes") or []),
        "untracked_files": len(untracked),
        "diff_stat": diff_stat[:2000],
        "state_fingerprint": state_fingerprint,
    }

    # A boolean confirm flag is not authorization. Trust binds a one-time owner
    # approval to this exact project, target commit, dirty working-tree snapshot and reset.
    decision = trust.evaluate(
        project,
        actor="ai_agent",
        tool="git.local",
        action=f"restore local working tree: state={state_fingerprint}; keep_backup={bool(keep_backup)}",
        path=".git",
        command=f"git reset --hard {target_sha}",
        approval_id=approval_id if confirm else "",
    )
    if not confirm:
        return {
            "ok": False,
            "requires_confirmation": True,
            "requires_approval": decision.get("decision") == "require_approval",
            "error": "Restore is destructive (git reset --hard); review the preview, approve the Trust request, then retry with --confirm and the returned approval token.",
            "preview": preview,
            "request_id": decision.get("request_id"),
            "trust_decision": decision,
        }
    if not decision.get("allowed"):
        return {
            "ok": False,
            "requires_confirmation": True,
            "requires_approval": decision.get("decision") == "require_approval",
            "error": "Restore was blocked by NeuroForge Trust; an exact, unexpired, single-use owner approval token is required.",
            "preview": preview,
            "request_id": decision.get("request_id"),
            "trust_decision": decision,
        }

    current_fingerprint, fingerprint_error = _checkpoint_state_fingerprint(project)
    if current_fingerprint != state_fingerprint:
        return {
            "ok": False,
            "error": fingerprint_error or "Working-tree state changed after approval; restore was not performed. Request a fresh approval.",
            "request_id": decision.get("request_id"),
            "trust_decision": decision,
            "preview": preview,
        }
    backup_sha = ""
    if keep_backup and st.get("dirty"):
        stash = _git(project, ["stash", "push", "--include-untracked", "-m", f"neuroforge-safety-backup-{now()}", "--", ".", ":(exclude).neuroforge", ":(exclude).neuroforge/**"], timeout=60)
        if not stash["ok"]:
            return {"ok": False, "error": "Could not create the safety stash of uncommitted work; refusing destructive restore: " + stash["stderr"].strip()[:300], "preview": preview}
        backup_sha = _git(project, ["rev-parse", "stash@{0}"])["stdout"].strip()
    reset = _git(project, ["reset", "--hard", target_sha], timeout=60)
    if not reset["ok"]:
        return {"ok": False, "error": "git reset failed: " + reset["stderr"].strip()[:400], "backup_stash": backup_sha, "preview": preview}
    new_head = _git(project, ["rev-parse", "--short", "HEAD"])["stdout"].strip()
    return {
        "ok": True,
        "restored": True,
        "restored_to": new_head,
        "target_full": target_sha,
        "backup_stash": backup_sha,
        "safety_backup": bool(backup_sha),
        "preview": preview,
        "pushed": False,
        "trust_decision": decision,
        "note": "Local-only restore performed with an exact single-use Trust approval and explicit confirmation; remote history was not touched."
        + (f" Uncommitted work is preserved in stash {backup_sha}." if backup_sha else ""),
    }


__all__ = ["create_checkpoint", "identity", "is_repo", "log", "restore", "status"]
