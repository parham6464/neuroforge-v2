"""Dependency-free minimal .xlsx writer/reader (inline strings, multiple sheets)."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape


def _col_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _safe_text(value: Any) -> str:
    text = "" if value is None else str(value)
    # Strip XML-illegal control characters.
    return "".join(ch for ch in text if ch in "\t\n\r" or ord(ch) >= 32)


def write_xlsx(path: Path, sheets: dict[str, list[list[Any]]]) -> None:
    """Write an xlsx workbook with one inline-string worksheet per key."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet_names = list(sheets.keys())
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for idx in range(1, len(sheet_names) + 1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    content_types.append("</Types>")

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    workbook_parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>',
    ]
    wb_rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    ]
    for idx, name in enumerate(sheet_names, start=1):
        safe_name = re.sub(r"[\[\]:*?/\\]", "_", name)[:31] or f"Sheet{idx}"
        workbook_parts.append(f'<sheet name="{escape(safe_name)}" sheetId="{idx}" r:id="rId{idx}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>'
        )
    wb_rels.append(
        f'<Relationship Id="rId{len(sheet_names) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    )
    workbook_parts.append("</sheets></workbook>")
    wb_rels.append("</Relationships>")
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
        "</styleSheet>"
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "".join(content_types))
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", "".join(workbook_parts))
        archive.writestr("xl/_rels/workbook.xml.rels", "".join(wb_rels))
        archive.writestr("xl/styles.xml", styles)
        for idx, name in enumerate(sheet_names, start=1):
            rows_xml: list[str] = []
            for row_idx, row in enumerate(sheets[name], start=1):
                cells: list[str] = []
                for col_idx, value in enumerate(row):
                    if value is None:
                        continue
                    ref = f"{_col_name(col_idx)}{row_idx}"
                    text = _safe_text(value)
                    style = ' s="1"' if row_idx == 1 else ""
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        cells.append(f'<c r="{ref}"{style}><v>{value}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(text)}</t></is></c>')
                rows_xml.append(f'<row r="{row_idx}">{"".join(cells)}</row>')
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(rows_xml)}</sheetData></worksheet>'
            )
            archive.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_xml)


def _text_from_node(xml: str) -> str:
    return "".join(re.findall(r"<t[^>]*>(.*?)</t>", xml, flags=re.S)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def read_xlsx(path: Path) -> dict[str, list[list[str]]]:
    """Read simple inline/shared-string xlsx workbooks back into rows of text."""
    result: dict[str, list[list[str]]] = {}
    with zipfile.ZipFile(Path(path), "r") as archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            raw = archive.read("xl/sharedStrings.xml").decode("utf-8", "replace")
            shared = [_text_from_node(item) for item in re.findall(r"<si[^>]*>(.*?)</si>", raw, flags=re.S)]
        wb = archive.read("xl/workbook.xml").decode("utf-8", "replace")
        rels_raw = archive.read("xl/_rels/workbook.xml.rels").decode("utf-8", "replace")
        rels = {m.group(1): m.group(2) for m in re.finditer(r'<Relationship[^>]*Id="([^"]+)"[^>]*Target="([^"]+)"', rels_raw)}
        for match in re.finditer(r'<sheet[^>]*name="([^"]+)"[^>]*r:id="([^"]+)"', wb):
            name, rid = match.group(1), match.group(2)
            target = rels.get(rid, "")
            if not target:
                continue
            member = "xl/" + target.lstrip("/") if not target.startswith("xl/") else target
            if member not in archive.namelist():
                continue
            sheet_raw = archive.read(member).decode("utf-8", "replace")
            rows: list[list[str]] = []
            for row_xml in re.findall(r"<row[^>]*>(.*?)</row>", sheet_raw, flags=re.S):
                cells: list[tuple[int, str]] = []
                for cm in re.finditer(r'<c[^>]*r="([A-Z]+)\d+"([^>]*)>(.*?)</c>', row_xml, flags=re.S):
                    col_letters, attrs, inner = cm.group(1), cm.group(2), cm.group(3)
                    col_index = 0
                    for ch in col_letters:
                        col_index = col_index * 26 + (ord(ch) - 64)
                    if 't="inlineStr"' in attrs:
                        value = _text_from_node(inner)
                    elif 't="s"' in attrs:
                        vm = re.search(r"<v>(\d+)</v>", inner)
                        value = shared[int(vm.group(1))] if vm and int(vm.group(1)) < len(shared) else ""
                    else:
                        vm = re.search(r"<v>(.*?)</v>", inner, flags=re.S)
                        value = vm.group(1) if vm else ""
                    cells.append((col_index - 1, value))
                if cells:
                    width = max(idx for idx, _ in cells) + 1
                    row = [""] * width
                    for idx, value in cells:
                        row[idx] = value
                    rows.append(row)
            result[name] = rows
    return result


def iter_dicts(rows: Iterable[list[str]]) -> list[dict[str, str]]:
    rows = list(rows)
    if not rows:
        return []
    headers = rows[0]
    return [{headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers))} for row in rows[1:]]
