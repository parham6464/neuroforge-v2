from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .analyzer import scan_project
from .paths import workspace_root
from .workspace import markdown_tables, normalize_text, parse_frontmatter


def _matches(haystack: str, keyword: str) -> bool:
    kw = normalize_text(keyword)
    if not kw:
        return False
    if re.search(r"[a-z0-9]", kw):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", haystack))
    return kw in haystack


def load_domain_packs(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or workspace_root()
    packs: list[dict[str, Any]] = []
    for path in sorted((base / "09_product" / "packs").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        front, _ = parse_frontmatter(text)
        domain = front.get("domain") or path.stem
        keywords: list[str] = []
        for line in text.splitlines():
            if line.strip().startswith(("- Keywords:", "- کلیدواژه‌ها:")):
                keywords += [part.strip() for part in line.split(":", 1)[1].split(",") if part.strip()]
        requirements: list[dict[str, Any]] = []
        for table in markdown_tables(text):
            if not table or "ID" not in table[0][0] or "Requirement" not in " ".join(table[0]):
                continue
            for row in table[1:]:
                if len(row) < 6:
                    continue
                requirements.append(
                    {
                        "id": row[0].strip("`"),
                        "category": row[1].strip().lower(),
                        "title": row[2].strip(),
                        "rationale": row[3].strip(),
                        "risk_if_missing": row[4].strip(),
                        "signals": [s.strip() for s in row[5].split(",") if s.strip()],
                        "domain": domain,
                    }
                )
        packs.append({"domain": domain, "title": front.get("title") or domain, "path": str(path), "keywords": sorted(set(keywords)), "requirements": requirements})
    return packs


def match_domains(text: str, root: Path | None = None, limit: int = 3) -> list[dict[str, Any]]:
    haystack = normalize_text(text)
    scored: list[tuple[int, dict[str, Any], list[str]]] = []
    for pack in load_domain_packs(root):
        hits = [kw for kw in pack["keywords"] if _matches(haystack, kw)]
        if hits:
            scored.append((len(hits), pack, hits))
    scored.sort(key=lambda item: (-item[0], item[1]["domain"]))
    return [{"domain": pack["domain"], "title": pack["title"], "hits": hits[:12], "pack": pack} for _, pack, hits in scored[:limit]]


def _project_evidence(project_path: str | Path) -> str:
    scanned = scan_project(project_path)
    return normalize_text(
        " ".join(
            [
                scanned["public"]["architecture"].get("primary_language") or "",
                " ".join(scanned["public"]["architecture"].get("stack") or []),
                " ".join(scanned["files"]),
                " ".join(" ".join(v) for v in scanned["symbols"].values()),
                " ".join(str(route.get("path") + " " + route.get("file")) for route in scanned["public"]["routes"]),
                " ".join(str(model.get("name") + " " + model.get("file")) for model in scanned["public"]["models"]),
            ]
        )
    )


def discover_requirements(project_path: str | Path | None, text: str, root: Path | None = None, limit: int = 12) -> dict[str, Any]:
    matched_domains = match_domains(text, root=root, limit=3)
    if not matched_domains:
        return {"domains": [], "requirements": []}
    project_blob = _project_evidence(project_path) if project_path else normalize_text(text)
    requirements: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in matched_domains:
        for req in match["pack"]["requirements"]:
            if req["id"] in seen:
                continue
            seen.add(req["id"])
            covered_hit = next((signal for signal in req["signals"] if _matches(project_blob, signal)), "")
            if not covered_hit and not project_path:
                covered_hit = next((signal for signal in req["signals"] if _matches(normalize_text(text), signal)), "")
            requirements.append(
                {
                    "id": req["id"],
                    "title": req["title"],
                    "category": req["category"],
                    "domain": match["domain"],
                    "coverage": "covered" if covered_hit else "missing",
                    "evidence": f"signal: {covered_hit}" if covered_hit else "no matching code/test signal found in the lightweight scan",
                    "risk_if_missing": req["risk_if_missing"],
                    "rationale": req["rationale"],
                }
            )
            if len(requirements) >= limit:
                break
        if len(requirements) >= limit:
            break
    return {
        "domains": [{"domain": m["domain"], "title": m["title"], "hits": m["hits"][:8]} for m in matched_domains],
        "requirements": requirements,
    }
