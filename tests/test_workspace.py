from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from neuroforge.workspace import load_maps, load_routing, map_by_id, select_route, steering_context  # noqa: E402


def test_tools_execute_from_cold_shell() -> None:
    links = subprocess.run([sys.executable, "-I", str(ROOT / "_tools" / "links.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert links.returncode == 0, links.stdout + links.stderr
    assert "broken" in links.stdout and " 0 broken" in links.stdout
    validation = subprocess.run([sys.executable, "-I", str(ROOT / "_tools" / "validate_map.py"), "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert validation.returncode == 0, validation.stdout + validation.stderr
    payload = json.loads(validation.stdout)
    assert payload["ok"] is True and payload["errors"] == []
    assert payload["checks"]["maps"] == 25
    assert payload["checks"]["mcp_tools"] == 35
    assert payload["checks"]["legacy_commands"] == 52
    assert payload["checks"]["domain_packs"] == 10
    assert payload["checks"]["corpus_cards"] == 11
    walk = subprocess.run([sys.executable, "-I", str(ROOT / "_tools" / "walk_test.py")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert walk.returncode == 0, walk.stdout + walk.stderr
    assert "WALK TEST PASS" in walk.stdout


def test_every_map_route_and_routing_target_resolves() -> None:
    maps = load_maps(ROOT)
    ids = {m["id"] for m in maps}
    assert ids == {f"NF-{i:02d}" for i in range(25)}
    for item in maps:
        assert Path(item["path"]).is_file()
        assert item["area"] and item["read_when"] and item["check"]
    rows = load_routing(ROOT)
    assert len(rows) == 23
    for row in rows:
        assert row["mode_hint"] in {"any", "report", "debug", "full_engineering"}
        assert row["maps"] and set(row["maps"]) <= ids
    assert map_by_id("NF-06")["file"] == "06_verification/CONTEXT.md"


def test_modes_and_routes_steer_expected_playbooks() -> None:
    debug = select_route("این باگ ورود کاربران خطا می‌دهد، رفع کن", root=ROOT)
    assert debug["mode"] == "debug"
    assert {"NF-07", "NF-05", "NF-06"} <= {m["id"] for m in debug["maps"]}

    report = select_route("فقط یک گزارش بررسی امنیت پروژه بده، بدون تغییر", root=ROOT)
    assert report["mode"] == "report"
    ids = {m["id"] for m in report["maps"]}
    assert "NF-08" in ids and "NF-05" not in ids

    shop = select_route("یک فروشگاه اینترنتی با درگاه پرداخت طراحی کن", root=ROOT)
    ids = {m["id"] for m in shop["maps"]}
    assert shop["mode"] == "full_engineering"
    assert {"NF-03", "NF-09", "NF-06"} <= ids

    pack = steering_context("یک فروشگاه اینترنتی با درگاه پرداخت طراحی کن", root=ROOT)
    assert "Read only these route cards" in pack
    assert "01_intake" not in pack or "MAP.md" in pack
    assert len(pack) < 8000


def test_contract_cards_are_small_and_complete() -> None:
    root_context = (ROOT / "CONTEXT.md").read_text(encoding="utf-8")
    assert "Do NOT load" in root_context
    assert len((ROOT / "AGENTS.md").read_text(encoding="utf-8").splitlines()) <= 70
    for folder in sorted(p for p in ROOT.iterdir() if p.is_dir() and p.name[:2].isdigit()):
        text = (folder / "CONTEXT.md").read_text(encoding="utf-8")
        assert "One job:" in text
        for heading in ("## Inputs", "## Process", "## Outputs", "## Check"):
            assert heading in text, (folder.name, heading)



def test_map_links_cannot_escape_workspace_root(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside-secret.md"
    outside.write_text("DO NOT LOAD OUTSIDE WORKSPACE", encoding="utf-8")
    safe = root / "safe.md"
    safe.write_text("Safe route card", encoding="utf-8")

    rows = [
        ("NF-00", "../../outside-secret.md"),
        ("NF-01", str(outside)),
        ("NF-02", "/etc/passwd"),
        ("NF-03", r"C:\\Users\\Public\\secret.md"),
        ("NF-04", "./safe.md"),
    ]
    try:
        (root / "linked.md").symlink_to(outside)
        rows.append(("NF-05", "linked.md"))
    except (OSError, NotImplementedError):
        pass

    table = [
        "| ID | Area | Context | Read when | Check |",
        "|---|---|---|---|---|",
        *[f"| `{map_id}` | Test | [Open]({path}) | Needed | Verify |" for map_id, path in rows],
    ]
    (root / "MAP.md").write_text("\n".join(table), encoding="utf-8")

    maps = load_maps(root)
    assert [item["id"] for item in maps] == ["NF-04"]
    assert Path(maps[0]["path"]).resolve() == safe.resolve()
    assert all(Path(item["path"]).resolve().is_relative_to(root.resolve()) for item in maps)
