from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .nfutil import safe_neuroforge_path, safe_project_state_path


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def memory_root(project_path: str | Path) -> Path:
    return safe_project_state_path(project_path, "memory")


def ensure_memory(project_path: str | Path) -> Path:
    root = memory_root(project_path)
    for sub in ("decisions", "lessons", "sessions", "notes"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF_-]+", "-", str(value or "note")).strip("-")
    return (slug[:60] or "note").lower()


def next_adr_number(project_path: str | Path) -> int:
    root = memory_root(project_path) / "decisions"
    numbers = [int(m.group(1)) for p in root.glob("*.md") if (m := re.match(r"^(\d+)-", p.name))]
    return max(numbers, default=0) + 1


def add_memory(project_path: str | Path, kind: str, title: str, content: str, *, tags: list[str] | None = None, source: str = "", status: str = "active") -> dict[str, Any]:
    root = ensure_memory(project_path)
    kind_norm = (kind or "note").strip().lower()
    mapping = {"adr": "decisions", "decision": "decisions", "lesson": "lessons", "failure": "lessons", "session": "sessions", "note": "notes"}
    folder = mapping.get(kind_norm, "notes")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    if folder == "decisions":
        number = next_adr_number(project_path)
        rel = f"decisions/{number:04d}-{_slug(title)}.md"
        doc_id = f"ADR-{number:04d}"
    else:
        rel = f"{folder}/{stamp}-{_slug(title)}.md"
        doc_id = f"{folder}-{stamp}"
    path = safe_neuroforge_path(root / rel)
    tags_text = ", ".join(tags or [])
    text = (
        "---\n"
        f"id: {doc_id}\n"
        f"type: {folder[:-1] if folder.endswith('s') else folder}\n"
        f'title: "{title.replace(chr(34), chr(39))}"\n'
        f"date: {_now()}\n"
        f"status: {status}\n"
        f"tags: [{tags_text}]\n"
        "---\n"
        f"# {title}\n\n"
        f"{content.strip()}\n"
    )
    if source:
        text += f"\n## Source\n- {source}\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return {"ok": True, "id": doc_id, "title": title, "kind": kind_norm, "path": str(path), "project": str(Path(project_path).expanduser().resolve())}


def list_memory(project_path: str | Path) -> list[dict[str, Any]]:
    root = memory_root(project_path)
    if not root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*.md")):
        try:
            text = safe_neuroforge_path(path).read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        title_match = re.search(r"^#\s+(.+)$", text, re.M)
        id_match = re.search(r"^id:\s*(.+)$", text, re.M)
        date_match = re.search(r"^date:\s*(.+)$", text, re.M)
        body = re.sub(r"^---.*?---\s*", "", text, count=1, flags=re.S)
        items.append(
            {
                "id": id_match.group(1).strip() if id_match else path.stem,
                "title": title_match.group(1).strip() if title_match else path.stem,
                "path": str(path),
                "relative": path.relative_to(root).as_posix(),
                "date": date_match.group(1).strip() if date_match else "",
                "body": body.strip(),
            }
        )
    items.sort(key=lambda item: item["date"], reverse=True)
    return items


def search_memory(project_path: str | Path, query: str = "", limit: int = 20) -> dict[str, Any]:
    terms = [t for t in re.split(r"\s+", (query or "").lower().strip()) if t]
    hits: list[dict[str, Any]] = []
    for item in list_memory(project_path):
        haystack = (item["title"] + "\n" + item["body"]).lower()
        score = sum(haystack.count(term) for term in terms) if terms else 1
        if terms and score == 0:
            continue
        snippet = re.sub(r"\s+", " ", item["body"])[:350]
        hits.append({"id": item["id"], "title": item["title"], "path": item["path"], "relative": item["relative"], "date": item["date"], "score": score, "snippet": snippet})
    hits.sort(key=lambda item: (-int(item["score"]), item["title"]))
    return {"ok": True, "project": str(Path(project_path).expanduser().resolve()), "query": query, "count": len(hits), "items": hits[: max(1, limit)]}
