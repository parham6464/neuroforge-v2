#!/usr/bin/env python3
"""Rebuild the .xlsx workbooks from Markdown sources (no third-party dependency)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from neuroforge.domains import load_domain_packs  # noqa: E402
from neuroforge.mcp import TOOL_SCHEMAS  # noqa: E402
from neuroforge.workspace import load_maps, load_routing, markdown_tables  # noqa: E402
from neuroforge.xlsx import write_xlsx  # noqa: E402


def main() -> int:
    # Product domain workbook.
    packs = load_domain_packs(ROOT)
    domains_rows = [["Domain", "Title", "Keywords", "Requirement count", "Source pack"]]
    requirement_rows = [["Domain", "ID", "Category", "Requirement", "Rationale", "Risk if missing", "Signals"]]
    for pack in packs:
        domains_rows.append([pack["domain"], pack["title"], ", ".join(pack["keywords"]), len(pack["requirements"]), Path(pack["path"]).relative_to(ROOT).as_posix()])
        for req in pack["requirements"]:
            requirement_rows.append([pack["domain"], req["id"], req["category"], req["title"], req["rationale"], req["risk_if_missing"], ", ".join(req["signals"])])
    write_xlsx(ROOT / "09_product" / "domain_packs.xlsx", {"Domains": domains_rows, "Requirements": requirement_rows})

    # Capability matrix workbook.
    legacy_path = ROOT / "12_capabilities" / "legacy-command-map.md"
    command_rows = [["Legacy command", "V2 status", "V2 home / behavior"]]
    for table in markdown_tables(legacy_path.read_text(encoding="utf-8")):
        if table and table[0] and table[0][0] == "Legacy command":
            for row in table[1:]:
                if len(row) >= 3:
                    command_rows.append([row[0].strip("`"), row[1].strip("`"), row[2]])
            break
    mcp_rows = [["Tool", "Description", "Input schema fields"]]
    for name, schema in TOOL_SCHEMAS.items():
        props = schema.get("inputSchema", {}).get("properties", {})
        mcp_rows.append([name, schema["description"], ", ".join(props.keys())])
    map_rows = [["ID", "Area", "Entry file", "Read when", "Check / output"]]
    for item in load_maps(ROOT):
        map_rows.append([item["id"], item["area"], item["file"], item["read_when"], item["check"]])
    route_rows = [["Signals", "Mode hint", "Map IDs"]]
    for row in load_routing(ROOT):
        route_rows.append([row["signals"], row["mode_hint"], ", ".join(row["maps"])])
    studio_rows = [["Bridge method", "CLI", "Required JSON fields"]]
    studio_text = (ROOT / "12_capabilities" / "studio-integration.md").read_text(encoding="utf-8")
    for table in markdown_tables(studio_text):
        if table and table[0] and table[0][0] == "Method":
            for row in table[1:]:
                if len(row) >= 3:
                    studio_rows.append([row[0].strip("`"), row[1].strip("`"), row[2]])
            break
    write_xlsx(
        ROOT / "12_capabilities" / "capability_matrix.xlsx",
        {"Commands": command_rows, "MCP_Tools": mcp_rows, "ICM_Maps": map_rows, "Routing": route_rows, "Studio_Bridge": studio_rows},
    )
    print("workbooks written: 09_product/domain_packs.xlsx, 12_capabilities/capability_matrix.xlsx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
