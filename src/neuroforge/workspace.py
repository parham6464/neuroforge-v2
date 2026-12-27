from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from .paths import workspace_root

MODE_VALUES = {"report", "debug", "full_engineering"}


def normalize_text(text: str) -> str:
    value = str(text or "").lower()
    value = value.replace("ي", "ی").replace("ك", "ک").replace("ۀ", "ه").replace("ة", "ه")
    value = value.replace("\u200c", " ").replace("\u200f", " ").replace("\u200e", " ")
    value = re.sub(r"[\u064b-\u065f]", "", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            front: dict[str, str] = {}
            for line in text[3:end].splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    front[key.strip()] = value.strip().strip('"').strip("'")
            return front, text[end + 4 :]
    return {}, text


def split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def markdown_tables(text: str) -> list[list[list[str]]]:
    """Return all pipe tables as lists of rows (header included, separator omitted)."""
    tables: list[list[list[str]]] = []
    current: list[list[str]] = []
    for line in text.splitlines():
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = split_table_row(line)
            if all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells if cell):
                continue
            current.append(cells)
        else:
            if current:
                tables.append(current)
                current = []
    if current:
        tables.append(current)
    return tables


def _safe_map_path(base: Path, raw_path: str) -> Path | None:
    raw = str(raw_path or "").strip()
    if not raw:
        return None
    windows_path = PureWindowsPath(raw)
    if raw.startswith("/") or Path(raw).is_absolute() or windows_path.is_absolute() or windows_path.drive:
        return None
    normalized = raw.replace("\\", "/")
    relative = PurePosixPath(normalized)
    if ".." in relative.parts or relative.parts in {(), (".",)}:
        return None
    root = base.resolve()
    try:
        candidate = (root / Path(*relative.parts)).resolve()
        candidate.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return None
    try:
        return candidate if candidate.is_file() else None
    except OSError:
        return None


def load_maps(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or workspace_root()
    text = (base / "MAP.md").read_text(encoding="utf-8")
    maps: list[dict[str, Any]] = []
    for table in markdown_tables(text):
        if not table or len(table[0]) < 5 or "ID" not in table[0][0]:
            continue
        for row in table[1:]:
            if len(row) < 5:
                continue
            id_match = re.search(r"`(NF-\d+)`", row[0])
            link_match = re.search(r"\]\(([^)]+)\)", row[2])
            if not id_match or not link_match:
                continue
            relative_file = link_match.group(1).strip()
            resolved_file = _safe_map_path(base, relative_file)
            if resolved_file is None:
                continue
            maps.append(
                {
                    "id": id_match.group(1),
                    "area": row[1].strip(),
                    "file": relative_file,
                    "path": str(resolved_file),
                    "read_when": row[3].strip(),
                    "check": row[4].strip(),
                }
            )
    return maps


def map_by_id(id: str, root: Path | None = None) -> dict[str, Any] | None:
    for item in load_maps(root):
        if item["id"].lower() == id.lower():
            return item
    return None


def load_routing(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or workspace_root()
    text = (base / "01_intake" / "ROUTING.md").read_text(encoding="utf-8")
    routes: list[dict[str, Any]] = []
    for table in markdown_tables(text):
        if not table or len(table[0]) < 3 or "Signals" not in table[0][0]:
            continue
        for row in table[1:]:
            if len(row) < 3:
                continue
            keywords = [normalize_text(part) for part in re.split(r"[,،]", row[0]) if normalize_text(part)]
            mode_hint = row[1].strip().lower()
            maps = re.findall(r"`(NF-\d+)`", row[2])
            routes.append({"signals": row[0].strip(), "keywords": keywords, "mode_hint": mode_hint, "maps": maps})
    return routes


DEBUG_WORDS = [
    "bug", "error", "crash", "traceback", "fail", "debug", "root cause", "regression",
    "باگ", "خطا", "کرش", "رفع", "دیباگ", "کار نمی‌کند", "کار نمی کند", "خراب",
]
REPORT_WORDS = [
    "report", "review", "inspect", "status", "audit", "explain", "read-only", "read only", "analyze only",
    "گزارش", "بررسی", "وضعیت", "بازبینی", "تحلیل کن", "بدون تغییر", "فقط تحلیل",
]


def detect_language(text: str) -> str:
    return "fa" if re.search(r"[\u0600-\u06FF]", text or "") else "en"


def detect_mode(text: str) -> str:
    norm = normalize_text(text)
    report_hit = any(word in norm for word in REPORT_WORDS)
    debug_hit = any(word in norm for word in DEBUG_WORDS)
    if debug_hit and not report_hit:
        return "debug"
    if report_hit and not debug_hit:
        return "report"
    if debug_hit and report_hit:
        return "debug"
    return "full_engineering"


def select_route(text: str, mode: str | None = None, root: Path | None = None) -> dict[str, Any]:
    base = root or workspace_root()
    selected_mode = mode.lower().strip() if mode else detect_mode(text)
    if selected_mode not in MODE_VALUES:
        selected_mode = "full_engineering"
    norm = normalize_text(text)
    maps = {item["id"]: item for item in load_maps(base)}
    ordered = ["NF-00", "NF-01"]
    base_maps = {
        "report": ["NF-02", "NF-04", "NF-08"],
        "debug": ["NF-02", "NF-15", "NF-07", "NF-03", "NF-05", "NF-06"],
        "full_engineering": ["NF-02", "NF-17", "NF-15", "NF-03", "NF-04", "NF-05", "NF-06"],
    }[selected_mode]
    ordered.extend(base_maps)
    matched_rows: list[dict[str, Any]] = []
    for row in load_routing(base):
        hint = row["mode_hint"]
        if hint not in {"any", selected_mode}:
            continue
        hits = [kw for kw in row["keywords"] if kw and kw in norm]
        if hits:
            matched_rows.append({"signals": row["signals"], "mode_hint": hint, "maps": row["maps"], "hits": hits})
            for map_id in row["maps"]:
                if map_id not in ordered:
                    ordered.append(map_id)
    if selected_mode == "report":
        ordered = [map_id for map_id in ordered if map_id != "NF-05"]
    selected = [maps[map_id] for map_id in ordered if map_id in maps]
    return {
        "mode": selected_mode,
        "language": detect_language(text),
        "request": text,
        "maps": selected,
        "matched_routes": matched_rows,
        "root": str(base),
    }


def one_job(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    match = re.search(r"One job:\s*(.+)", text)
    if match:
        return match.group(1).strip()
    _, body = parse_frontmatter(text)
    for line in body.splitlines():
        clean = line.strip()
        if clean and not clean.startswith("#"):
            return clean[:180]
    return ""


def steering_context(text: str, mode: str | None = None, root: Path | None = None, *, extra_map_ids: list[str] | None = None) -> str:
    base = root or workspace_root()
    route = select_route(text, mode, base)
    if extra_map_ids:
        existing = {item["id"] for item in route["maps"]}
        for map_id in extra_map_ids:
            if map_id in existing:
                continue
            item = map_by_id(map_id, base)
            if item:
                route["maps"].append(item)
                existing.add(map_id)
    lines = [
        "# NeuroForge v2 steering pack",
        "",
        "Identity: AI-First, NeuroForge-Assisted. The AI and human keep decision authority.",
        f"Mode: `{route['mode']}` · Language: `{route['language']}`",
        f"Master map: `{Path(route['root']) / 'MAP.md'}`",
        "",
        "## Read only these route cards, in this order",
        "",
        "| Map | Open this file | Why / stop at |",
        "|---|---|---|",
    ]
    for item in route["maps"]:
        rel = item["file"]
        job = one_job(Path(item["path"]))
        lines.append(f"| `{item['id']}` | `{rel}` | {item['read_when']} · {job} |")
    lines += [
        "",
        "## How to use this pack",
        "1. Open the selected `CONTEXT.md` and only the reference files it lists; do not load the whole workspace.",
        "2. Follow numbered steps in order and stop at each check; run the thin runtime when a deterministic scan or command is named.",
        "3. Preserve one home per fact; record project decisions and evidence under the target project's `.neuroforge/`.",
        "4. Do not claim completion unless the selected verification check passes with fresh evidence.",
    ]
    return "\n".join(lines)


def extract_sections(path: Path, heading: str) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    pattern = re.compile(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s+|\Z)", re.M | re.S)
    match = pattern.search(text)
    return match.group(1).strip() if match else ""
