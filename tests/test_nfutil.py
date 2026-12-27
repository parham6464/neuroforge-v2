from __future__ import annotations

import json
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from neuroforge.nfutil import read_jsonl  # noqa: E402


def test_read_jsonl_keeps_only_the_latest_bounded_tail(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.jsonl"
    lines = [json.dumps({"index": index}) for index in range(5000)]
    lines.insert(100, "not valid json")
    lines.insert(200, json.dumps(["not", "an", "object"]))
    ledger.write_text("\\n".join(lines) + "\\n", encoding="utf-8")

    assert read_jsonl(ledger, limit=3) == [{"index": 4997}, {"index": 4998}, {"index": 4999}]
    assert read_jsonl(ledger, limit=0) == []
    assert read_jsonl(ledger, limit=-5) == []
