from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
ENV = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def run_cli(args: list[str], *, cwd: Path | None = None, timeout: int = 60) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "neuroforge", *args], cwd=str(cwd or ROOT), env=ENV, capture_output=True, timeout=timeout)
