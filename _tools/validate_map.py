#!/usr/bin/env python3
"""Validate the NeuroForge v2 ICM workspace: maps, contracts, links' targets, coverage, workbooks.

Standard library only. Run from anywhere: python -I _tools/validate_map.py [--json]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from neuroforge.mcp import TOOL_SCHEMAS  # noqa: E402
from neuroforge.workspace import load_maps, load_routing  # noqa: E402
from neuroforge.xlsx import read_xlsx  # noqa: E402

REQUIRED_LEGACY = [
    "mcp", "version", "init", "status", "analyze", "impact", "product", "plan", "report", "debug",
    "inspect", "repair", "improve", "resume", "mission-status", "maturity", "verify", "review",
    "security", "loadtest", "deps", "contract", "capacity", "deploy-review", "deploy-strategy",
    "runbook", "cost", "benchmark", "sources", "ui-audit", "ui-repair", "business-analyze",
    "generate-business-tests", "test-quality", "mutation", "performance-audit", "security-audit",
    "health", "infra-assess", "delivery-plan", "benchmark-engineering", "self-guard",
    "benchmark-ai-first", "assist", "memory", "tech", "research", "llm", "eval", "harness",
    "capabilities", "agents",
]
REQUIRED_MCP = {
    "plan", "analyze", "impact", "verify", "memory_search", "record_decision", "tech_recommend",
    "research_latest", "inspect", "repair", "improve", "resume", "mission_status", "maturity",
    "dsi", "pesm", "aeaf", "pxi", "ere", "peig", "graph", "git", "observe", "trust", "twin",
    "knowledge", "repro", "arch", "econ", "csae", "cei", "gvei", "gpci", "qep", "antislop",
}
REQUIRED_TEMPLATES = [
    ".neurocode.template", "blueprint.md", "adr.md", "handover.md", "runbook.md", "debug-log.md",
    "check.md", "project-smoke-test.py", "neurocode.json",
]


def parse_rows(path: Path) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped[1:-1].split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                continue
            rows.append(cells)
    return rows


def main() -> int:
    as_json = "--json" in sys.argv[1:]
    errors: list[str] = []
    checks: dict[str, object] = {}

    for name in ("AGENTS.md", "MAP.md", "CONTEXT.md", "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "pyproject.toml", "VERSION"):
        if not (ROOT / name).is_file():
            errors.append(f"root file missing: {name}")
    agents_path = ROOT / "AGENTS.md"
    if agents_path.is_file():
        agents_text = agents_path.read_text(encoding="utf-8")
        agents_lines = agents_text.splitlines()
        checks["agents_lines"] = len(agents_lines)
        if len(agents_lines) > 70:
            errors.append(f"AGENTS.md is {len(agents_lines)} lines; keep entry file compact")
        for target in ("MAP.md", "CONTEXT.md", "01_intake/ROUTING.md"):
            if target not in agents_text:
                errors.append(f"AGENTS.md does not point to {target}")
    else:
        checks["agents_lines"] = 0

    maps = load_maps(ROOT) if (ROOT / "MAP.md").is_file() else []
    checks["maps"] = len(maps)
    if len(maps) < 13:
        errors.append(f"MAP.md has too few routes: {len(maps)}")
    map_ids = {m["id"] for m in maps}
    for item in maps:
        path = Path(item["path"])
        if not path.is_file():
            errors.append(f"route {item['id']} file missing: {item['file']}")
            continue
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            errors.append(f"route {item['id']} missing frontmatter: {item['file']}")

    contracts = sorted(p for p in ROOT.iterdir() if p.is_dir() and re.match(r"^\d\d_", p.name))
    checks["numbered_folders"] = len(contracts)
    for folder in contracts:
        context = folder / "CONTEXT.md"
        if not context.is_file():
            errors.append(f"folder {folder.name} has no CONTEXT.md")
            continue
        text = context.read_text(encoding="utf-8")
        if "One job:" not in text:
            errors.append(f"{folder.name}/CONTEXT.md missing 'One job:'")
        for section in ("Inputs", "Process", "Outputs", "Check"):
            if not re.search(rf"^##\s+{section}\s*$", text, re.M):
                errors.append(f"{folder.name}/CONTEXT.md missing section: {section}")

    routes = load_routing(ROOT) if (ROOT / "01_intake" / "ROUTING.md").is_file() else []
    checks["routing_rows"] = len(routes)
    if len(routes) < 10:
        errors.append(f"ROUTING.md has too few signal rows: {len(routes)}")
    allowed_modes = {"any", "report", "debug", "full_engineering"}
    for row in routes:
        if row["mode_hint"] not in allowed_modes:
            errors.append(f"ROUTING.md invalid mode hint: {row['mode_hint']}")
        for map_id in row["maps"]:
            if map_id not in map_ids:
                errors.append(f"ROUTING.md references unknown map id: {map_id}")

    legacy_path = ROOT / "12_capabilities" / "legacy-command-map.md"
    rows = parse_rows(legacy_path) if legacy_path.is_file() else []
    if not legacy_path.is_file():
        errors.append("legacy command coverage map missing: 12_capabilities/legacy-command-map.md")
    commands: dict[str, dict[str, str]] = {}
    for row in rows:
        if len(row) < 3 or not row[0].startswith("`"):
            continue
        command = row[0].strip("`")
        if command in commands:
            errors.append(f"duplicate legacy command row: {command}")
        commands[command] = {"status": row[1].strip("`").lower(), "home": row[2]}
    checks["legacy_commands"] = len(commands)
    for command in REQUIRED_LEGACY:
        if command not in commands:
            errors.append(f"legacy command missing from coverage map: {command}")
    for command in commands:
        if command not in REQUIRED_LEGACY:
            errors.append(f"unexpected legacy command in map: {command}")
        status = commands[command]["status"]
        if status not in {"runtime", "hybrid", "playbook"}:
            errors.append(f"legacy command {command} has invalid status: {status}")
        for ref in re.findall(r"(?:[0-9A-Za-z_]+/)+[A-Za-z0-9_.-]+\.md", commands[command]["home"]):
            if not (ROOT / ref).is_file():
                errors.append(f"legacy command {command} home missing: {ref}")

    checks["mcp_tools"] = len(TOOL_SCHEMAS)
    if set(TOOL_SCHEMAS) != REQUIRED_MCP:
        errors.append(f"MCP tools mismatch: missing={sorted(REQUIRED_MCP - set(TOOL_SCHEMAS))} extra={sorted(set(TOOL_SCHEMAS) - REQUIRED_MCP)}")
    for name, schema in TOOL_SCHEMAS.items():
        if "description" not in schema or "inputSchema" not in schema:
            errors.append(f"MCP tool {name} missing schema fields")

    packs = sorted((ROOT / "09_product" / "packs").glob("*.md"))
    checks["domain_packs"] = len(packs)
    if len(packs) < 10:
        errors.append(f"expected 10 domain packs, found {len(packs)}")
    for pack in packs:
        text = pack.read_text(encoding="utf-8")
        if "## Requirements" not in text or "| ID | Category |" not in text:
            errors.append(f"domain pack missing requirements table: {pack.name}")
        elif len(parse_rows(pack)) < 5:
            errors.append(f"domain pack has too few requirement rows: {pack.name}")

    corpus = sorted((ROOT / "08_knowledge" / "corpus").glob("*.md"))
    checks["corpus_cards"] = len(corpus)
    if len(corpus) < 11:
        errors.append(f"corpus cards missing: {len(corpus)}")

    for name in REQUIRED_TEMPLATES:
        if not (ROOT / "_templates" / name).is_file():
            errors.append(f"template missing: _templates/{name}")

    for rel in ("09_product/domain_packs.xlsx", "12_capabilities/capability_matrix.xlsx"):
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"workbook missing: {rel}")
            continue
        try:
            sheets = read_xlsx(path)
            if not sheets:
                errors.append(f"workbook has no sheets: {rel}")
            checks[rel] = {k: max(0, len(v) - 1) for k, v in sheets.items()}
        except Exception as exc:
            errors.append(f"workbook unreadable {rel}: {type(exc).__name__}: {exc}")

    result = {"ok": not errors, "errors": errors, "checks": checks, "root": str(ROOT)}
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"VALIDATION {'PASS' if not errors else 'FAIL'} · maps={checks.get('maps')} folders={checks.get('numbered_folders')} routing={checks.get('routing_rows')} legacy={checks.get('legacy_commands')} mcp={checks.get('mcp_tools')} domains={checks.get('domain_packs')} corpus={checks.get('corpus_cards')}")
        for err in errors:
            print(" -", err)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
