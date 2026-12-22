from __future__ import annotations

import os
import sys
from pathlib import Path


class WorkspaceNotFound(RuntimeError):
    """Raised when the MAP.md workspace root cannot be located."""


def workspace_root() -> Path:
    """Locate the NeuroForge v2 ICM workspace root from source or frozen bundle."""
    env = os.environ.get("NEUROFORGE_HOME", "").strip()
    if env:
        candidate = Path(env).expanduser().resolve()
        if (candidate / "MAP.md").is_file():
            return candidate
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", ""))
        candidates = [
            meipass / "neuroforge" / "workspace",
            meipass / "workspace",
            Path(sys.executable).resolve().parent / "neuroforge-workspace",
        ]
        for candidate in candidates:
            if (candidate / "MAP.md").is_file():
                return candidate
    here = Path(__file__).resolve()
    for base in (here.parent, *here.parents):
        if (base / "MAP.md").is_file() and (base / "_tools").is_dir():
            return base
    packaged = here.parent / "workspace"
    if (packaged / "MAP.md").is_file():
        return packaged
    raise WorkspaceNotFound(
        "NeuroForge workspace (MAP.md) was not found. Set NEUROFORGE_HOME to the folder that contains MAP.md."
    )


def project_root(project: str | Path | None = None) -> Path:
    return Path(project or os.getcwd()).expanduser().resolve()


def rel_posix(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()
