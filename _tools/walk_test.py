#!/usr/bin/env python3
"""Cold walk test: an agent with no memory must orient, act and report status from files alone."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from neuroforge.workspace import load_maps, select_route, steering_context  # noqa: E402

SAMPLES = [
    ("یک باگ ورود کاربران را رفع کن", "debug", {"NF-00", "NF-01", "NF-02", "NF-07", "NF-05", "NF-06"}),
    ("یک گزارش بررسی امنیت پروژه بده", None, {"NF-00", "NF-01", "NF-02", "NF-08"}),
    ("یک فروشگاه اینترنتی با پرداخت آنلاین طراحی کن", "full_engineering", {"NF-00", "NF-01", "NF-03", "NF-09", "NF-06"}),
    ("اتصال MCP و CLI استودیو را بررسی کن", None, {"NF-00", "NF-01", "NF-12"}),
]


def main() -> int:
    errors: list[str] = []
    checks = 0
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for target in ("MAP.md", "CONTEXT.md", "01_intake/ROUTING.md"):
        checks += 1
        if target not in agents:
            errors.append(f"entry does not route to {target}")
    maps = load_maps(ROOT)
    checks += 1
    if len(maps) < 13:
        errors.append("master map has fewer than 13 routes")
    for item in maps:
        checks += 1
        path = Path(item["path"])
        if not path.is_file():
            errors.append(f"{item['id']} missing: {item['file']}")
        else:
            text = path.read_text(encoding="utf-8")
            if "One job:" not in text and item["id"] != "NF-13":
                errors.append(f"{item['id']} card carries no one-job statement")
    for text, explicit_mode, required in SAMPLES:
        checks += 1
        route = select_route(text, explicit_mode, ROOT)
        ids = {m["id"] for m in route["maps"]}
        if not required.issubset(ids):
            errors.append(f"route for {text!r} missing {sorted(required - ids)}; got {sorted(ids)}")
        pack = steering_context(text, explicit_mode, ROOT)
        checks += 1
        if "Read only these route cards" not in pack or len(pack) > 8000:
            errors.append("steering pack is missing instructions or too large")
        for item in route["maps"]:
            if Path(item["path"]).suffix == ".md" and not Path(item["path"]).is_file():
                errors.append(f"selected map does not resolve: {item['file']}")
    # A map card plus its key inputs stays small.
    sample = ROOT / "05_implementation" / "CONTEXT.md"
    total_chars = len(sample.read_text(encoding="utf-8")) + len((ROOT / "05_implementation" / "playbooks" / "backend.md").read_text(encoding="utf-8")) + len(agents)
    checks += 1
    if total_chars > 32000:  # ~8k tokens heuristic
        errors.append(f"sample step context too large: {total_chars} chars")
    print(f"WALK TEST {'PASS' if not errors else 'FAIL'} · {checks} checks · sample_step_chars={total_chars}")
    for err in errors:
        print(" -", err)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
