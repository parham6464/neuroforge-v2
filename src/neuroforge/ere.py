from __future__ import annotations

import ast
import json
import re
from collections import Counter
from datetime import UTC, date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .analyzer import CODE_EXTS, iter_project_files
from .nfutil import safe_neuroforge_path, safe_project_state_path

ERE_MODES = ("inventory", "contracts", "schema", "risk", "plan", "deprecation", "run")
RISK_LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
DEPRECATION_STATES = ("ACTIVE", "DEPRECATED", "MIGRATION_PERIOD", "RETIRED")
CONTRACT_DIRECTIONS = ("response", "request")
SKIP_PARTS = {".neuroforge", ".git", "node_modules", ".venv", "venv", "dist", "build", "release", "runtime-dist"}

TRIGGER_PATTERNS: dict[str, str] = {
    "api_contract": (
        r"\bapi\b|endpoint|serializer|request\s+(?:body|schema|contract)|response\s+(?:body|schema|contract)|"
        r"json\s+(?:field|schema|contract|payload)|openapi|swagger|graphql|grpc|sdk|webhook|"
        r"contract\s+chang|breaking\s+change|backward\s+compat|forward\s+compat|api\s+version|"
        r"ویژگی|ویژگی‌های|قرارداد|وب‌هوک|وب هوک|جیسون|نسخه\s*بندی"
    ),
    "schema_migration": (
        r"\bmigration\b|migrate|schema\s+(?:change|evolution|version)|database\s+(?:change|schema|upgrade)|"
        r"alter\s+table|drop\s+(?:column|table)|rename\s+(?:column|field)|django\s+model|"
        r"فیلد|ستون|جدول|مایگریشن|مهاجرت|دیتابیس|ساختار\s*داده|مدل\s*جنگو"
    ),
    "client_compatibility": (
        r"backward|legacy\s+client|old\s+(?:app|client|mobile|version)|existing\s+(?:app|client|mobile|users)|"
        r"mobile\s+app|android|ios|flutter|app\s+version|client\s+version|"
        r"سازگاری|نسخه\s*قدیم|کلاینت|اپلیکیشن|اپ\s+موبایل|کاربران\s*فعلی"
    ),
    "release_deployment": (
        r"\brelease\b|\bdeploy|rollout|zero[- ]downtime|blue[- ]green|canary|rolling\s+deploy|"
        r"feature\s+flag|deployment|production\s+release|maintenance\s+window|"
        r"انتشار|دیپلوی|بدون\s*قطعی|رول‌اوت|فلگ|پروداکشن"
    ),
    "deprecation_rollback": (
        r"deprecat|sunset|retire|remove\s+(?:old|legacy|deprecated)|rollback|roll\s+back|recovery|restore|"
        r"برگرد|بازگشت|حذف\s*نسخه|منسوخ|بازیابی"
    ),
}

SCHEMA_TRIGGER_WORDS = (
    "change", "add", "remove", "rename", "alter", "drop", "update", "modify", "evolve", "replace",
    "تغییر", "اضافه", "حذف", "عوض", "ویرایش", "ارتقا", "مهاجرت", "اصلاح",
)
API_TRIGGER_WORDS = (
    "api", "endpoint", "serializer", "response", "request", "json", "webhook", "openapi", "schema",
    "contract", "field", "envelope", "payload", "webhook", "کلید", "فیلد", "پاسخ", "درخواست", "وب‌هوک",
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip())


def _read(path: Path, limit: int = 300_000) -> str:
    try:
        data = path.read_bytes()[:limit]
        return data.decode("utf-8", errors="replace")
    except OSError:
        return ""


def _rel(project: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def _files(project: Path) -> list[Path]:
    if not project.is_dir():
        return []
    return iter_project_files(project)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, max(0, index)) + 1


def _evidence(text: str, pattern: str, *, file: str = "", limit: int = 1) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    for match in list(re.finditer(pattern, text, re.I | re.M))[:limit]:
        line = _line_of(text, match.start())
        lines = text.splitlines()
        evidence.append({"file": file, "line": line, "excerpt": lines[line - 1].strip()[:180] if 0 < line <= len(lines) else ""})
    return evidence


def _candidate(path: Path, project: Path) -> str:
    rel = _rel(project, path)
    parts = Path(rel).parts
    return "" if any(part in SKIP_PARTS for part in parts) else rel


def detect_triggers(project: str | Path | None, request: str, *, files: list[str] | None = None) -> dict[str, Any]:
    text = str(request or "")
    low = text.lower()
    if project:
        project_path = Path(project).expanduser().resolve()
        rels = files if files is not None else ([_candidate(p, project_path) for p in _files(project_path)] if project_path.is_dir() else [])
    else:
        rels = list(files or [])
    request_triggers: list[str] = []
    file_triggers: list[str] = []
    evidence: list[dict[str, Any]] = []
    for name, pattern in TRIGGER_PATTERNS.items():
        if re.search(pattern, low, re.I):
            request_triggers.append(name)
    sensitive_file_patterns = {
        "schema_migration": r"(^|/)(migrations?/|models?\.py$|schema\.(?:sql|py|prisma)$|alembic/)",
        "api_contract": r"(^|/)(serializers?\.py$|schemas?\.py$|openapi|swagger|graphql|\.proto$|routes?/|controllers?/)",
        "release_deployment": r"(^|/)(dockerfile|docker-compose|k8s/|helm/|\.github/workflows/)",
    }
    for name, pattern in sensitive_file_patterns.items():
        match_files = [rel for rel in rels if rel and re.search(pattern, rel.lower())]
        if match_files:
            file_triggers.append(name)
            evidence.extend({"kind": "file_signal", "file": rel} for rel in match_files[:4])
    triggers = sorted(set(request_triggers + file_triggers))
    # Apply only when the request itself expresses an evolution/release compatibility concern;
    # a project merely containing migrations/Docker files must not trigger ERE for a text/color tweak.
    apply = bool(request_triggers)
    if apply and any(re.search(rf"(?<![\w]){re.escape(word)}(?![\w])", low) for word in SCHEMA_TRIGGER_WORDS):
        if any(word in low for word in ("database", "schema", "migration", "model", "column", "table", "دیتابیس", "جدول", "ستون", "مدل")):
            if "schema_migration" not in request_triggers:
                request_triggers.append("schema_migration")
    if apply and "deprecation_rollback" in request_triggers and not any(word in low for word in ("deprecat", "sunset", "retire", "rollback", "roll back", "recovery", "restore", "برگرد", "بازگشت", "منسوخ", "بازیابی")):
        apply = False
    return {
        "triggers": triggers,
        "request_triggers": sorted(set(request_triggers)),
        "file_triggers": sorted(set(file_triggers)),
        "apply": apply,
        "evidence": evidence,
        "change_verb_present": any(word in low for word in (*SCHEMA_TRIGGER_WORDS, "release", "deploy", "deprecat", "rollback")),
        "note": "Triggering is conservative: ERE applies only when the request involves API/schema/client/release/rollback compatibility, not every edit.",
    }


def _first_version(text: str, patterns: list[str]) -> tuple[str, int]:
    for pattern in patterns:
        match = re.search(pattern, text, re.M | re.I)
        if match:
            return (match.group(1) or match.group(0)).strip()[:120], _line_of(text, match.start())
    return "", 0


def _add_version(items: list[dict[str, Any]], kind: str, name: str, version: str, file: str, line: int, evidence: str = "") -> None:
    if version:
        items.append({"kind": kind, "name": name, "version": version, "file": file, "line": line, "evidence": evidence[:180]})


def _extract_migration_info(path: Path, project: Path) -> dict[str, Any]:
    rel = _rel(project, path)
    text = _read(path)
    suffix = path.suffix.lower()
    if suffix == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            return {"file": rel, "framework": "python", "parse_error": str(exc)[:160], "operations": [], "reversible": False, "risk": "MEDIUM", "note": "Unparsed migration; treat as unknown/risky."}
        ops: list[dict[str, Any]] = []
        reversible = True

        def dotted(node: ast.AST) -> str:
            if isinstance(node, ast.Name):
                return node.id
            if isinstance(node, ast.Attribute):
                return f"{dotted(node.value)}.{node.attr}"
            return ""

        def const(node: ast.AST) -> Any:
            try:
                return ast.literal_eval(node)
            except Exception:
                return None

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = dotted(node.func).split(".")[-1]
            if name not in {"AddField", "RemoveField", "AlterField", "RenameField", "DeleteModel", "CreateModel", "RenameModel", "RunPython", "RunSQL", "AddIndex", "RemoveIndex", "AddConstraint", "RemoveConstraint", "AlterUniqueTogether"}:
                continue
            args = [const(arg) for arg in node.args]
            kwargs = {kw.arg: const(kw.value) for kw in node.keywords if kw.arg}

            def arg(index: int, key: str = "", default: Any = "", _args: list[Any] = args, _kwargs: dict[str, Any] = kwargs) -> Any:
                if index < len(_args) and _args[index] is not None:
                    return _args[index]
                value = _kwargs.get(key)
                return default if value is None else value

            op: dict[str, Any] = {"op": name, "line": getattr(node, "lineno", 0)}
            if name in {"AddField", "RemoveField", "AlterField"}:
                op["model"] = str(arg(0, "model_name"))
                op["field"] = str(arg(1, "name"))
                if len(node.args) > 2:
                    op["field_expr"] = ast.unparse(node.args[2])[:240]
            elif name == "RenameField":
                op.update({"model": str(arg(0, "model_name")), "old_field": str(arg(1, "old_name")), "new_field": str(arg(2, "new_name"))})
            elif name == "CreateModel":
                op["model"] = str(arg(0, "name"))
            elif name == "DeleteModel":
                op["model"] = str(arg(0, "name"))
            elif name == "RenameModel":
                op.update({"old_model": str(arg(0, "old_name")), "new_model": str(arg(1, "new_name"))})
            elif name == "RunPython":
                reverse = None
                if len(node.args) > 1 and not (isinstance(node.args[1], ast.Constant) and node.args[1].value is None):
                    reverse = ast.unparse(node.args[1])[:140]
                if any(kw.arg == "reverse_code" for kw in node.keywords):
                    for kw in node.keywords:
                        if kw.arg == "reverse_code" and isinstance(kw.value, ast.Constant) and kw.value.value is None:
                            reverse = None
                op["reversible"] = bool(reverse)
                op["reverse_present"] = bool(reverse)
                if not reverse:
                    reversible = False
            elif name == "RunSQL":
                sql = str(arg(0, "sql"))
                reverse_sql = arg(1, "reverse_sql", None)
                op["sql"] = sql[:800]
                op["reversible"] = bool(reverse_sql) and not (isinstance(reverse_sql, str) and not reverse_sql.strip())
                if not op["reversible"]:
                    reversible = False
                op["sql_analysis"] = analyze_sql_text(sql, source=rel)
            ops.append(op)
        if not ops and not re.search(r"migrations\.", text):
            return {"file": rel, "framework": "python_non_migration", "operations": [], "reversible": True, "risk": "LOW"}
        return {"file": rel, "framework": "django", "operations": ops, "reversible": reversible, "risk": "LOW"}
    if suffix == ".sql":
        analysis = analyze_sql_text(text, source=rel)
        return {"file": rel, "framework": "sql", "operations": analysis["operations"], "reversible": analysis["reversible"], "risk": analysis["risk"]}
    if suffix in {".yaml", ".yml"}:
        return {"file": rel, "framework": "config", "operations": [], "reversible": True, "risk": "LOW"}
    return {"file": rel, "framework": suffix.lstrip(".") or "unknown", "operations": [], "reversible": True, "risk": "LOW"}


def _classify_operation(op: dict[str, Any]) -> dict[str, Any]:
    name = op.get("op") or ""
    field_expr = str(op.get("field_expr") or "")
    sql_ops = {
        "DROP_TABLE": ("destructive", True, "CRITICAL", False, "drops a table and its data"),
        "TRUNCATE_TABLE": ("destructive", True, "CRITICAL", False, "truncates every row in a table; stored data is lost"),
        "DROP_DATABASE": ("destructive", True, "CRITICAL", False, "drops an entire database and its data"),
        "DROP_SCHEMA": ("destructive", True, "CRITICAL", False, "drops a schema and may remove all contained objects"),
        "DROP_CONSTRAINT": ("lock_or_constraint", False, "MEDIUM", True, "removes a database constraint and weakens enforced data integrity"),
        "DROP_INDEX": ("lock_or_constraint", False, "MEDIUM", True, "removes an index and may materially change query performance"),
        "DROP_VIEW": ("breaking", False, "HIGH", True, "drops a database view that may be consumed by application code"),
        "DROP_COLUMN": ("destructive", True, "HIGH", False, "drops a column and its stored data"),
        "RENAME_COLUMN": ("breaking", False, "HIGH", True, "renames a column; legacy code/clients using the old name break"),
        "RENAME_TABLE": ("breaking", False, "HIGH", True, "renames a table; old consumers may break"),
        "ALTER_COLUMN_TYPE": ("potential_breaking", False, "HIGH", True, "changes column type; conversions can fail or break old readers"),
        "ADD_COLUMN": ("additive" if op.get("risk") == "LOW" else "risky_expand", False, str(op.get("risk") or "LOW"), True, str(op.get("reason") or "additive column")),
        "CREATE_INDEX": ("lock_or_constraint", False, "MEDIUM", True, "index creation can lock writes on large tables; rehearse"),
        "CREATE_TABLE": ("additive", False, "LOW", True, "new table is additive"),
        "DATA_BACKFILL_OR_MUTATION": ("data_migration", bool(op.get("destructive")), str(op.get("risk") or "MEDIUM"), not bool(op.get("destructive")), "data mutation/backfill must be idempotent and recoverable"),
    }
    if name in sql_ops:
        klass, data_loss, risk, reversible, reason = sql_ops[name]
        return {"class": klass, "data_loss": data_loss, "risk": risk, "reversible": reversible, "reason": reason}
    if name == "RemoveField":
        return {"class": "destructive", "data_loss": True, "risk": "HIGH", "reversible": False, "reason": "removes an existing database field; data can be lost and old code/clients may break"}
    if name == "DeleteModel":
        return {"class": "destructive", "data_loss": True, "risk": "CRITICAL", "reversible": False, "reason": "deletes an entire model/table and its data"}
    if name == "RenameField":
        return {"class": "breaking", "data_loss": False, "risk": "HIGH", "reversible": True, "reason": "renames a field/column; old code and legacy clients expect the old name"}
    if name == "RenameModel":
        return {"class": "breaking", "data_loss": False, "risk": "HIGH", "reversible": True, "reason": "renames a model/table; existing queries/consumers may reference the old name"}
    if name == "AlterField":
        return {"class": "potential_breaking", "data_loss": False, "risk": "HIGH", "reversible": True, "reason": "alters field definition (type/null/default/constraints); verify old application compatibility and backfill"}
    if name == "AddField":
        non_null = bool(re.search(r"null\s*=\s*False", field_expr)) and not re.search(r"default\s*=", field_expr)
        if non_null:
            return {"class": "risky_expand", "data_loss": False, "risk": "HIGH", "reversible": True, "reason": "adds a non-null field without an evident default; existing rows/migration may fail or lock"}
        return {"class": "additive", "data_loss": False, "risk": "LOW", "reversible": True, "reason": "additive nullable/defaulted field is Expand-compatible"}
    if name == "CreateModel":
        return {"class": "additive", "data_loss": False, "risk": "LOW", "reversible": True, "reason": "creates a new table/model; old code is unaffected unless names collide"}
    if name in {"AddIndex", "AddConstraint", "AlterUniqueTogether", "RemoveIndex", "RemoveConstraint"}:
        return {"class": "lock_or_constraint", "data_loss": False, "risk": "MEDIUM", "reversible": True, "reason": "index/constraint change can lock tables or reject existing rows; rehearse on a production-size copy"}
    if name == "RunPython":
        return {"class": "data_migration", "data_loss": not bool(op.get("reversible", True)), "risk": "MEDIUM" if op.get("reversible", True) else "HIGH", "reversible": bool(op.get("reversible", True)), "reason": "data migration; reversibility and rollback depend on explicit reverse logic"}
    if name == "RunSQL":
        sub = analyze_sql_text(str(op.get("sql") or ""), source=str(op.get("file") or ""))
        if sub["operations"]:
            return {"class": "sql", "data_loss": sub["data_loss"], "risk": sub["risk"], "reversible": bool(op.get("reversible", True)) and sub["reversible"], "reason": "raw SQL migration: " + ", ".join(item["op"] for item in sub["operations"])}
        return {"class": "data_migration", "data_loss": False, "risk": "MEDIUM", "reversible": bool(op.get("reversible", True)), "reason": "raw SQL without detected destructive DDL"}
    return {"class": "other", "data_loss": False, "risk": "LOW", "reversible": True, "reason": "operation has no detected compatibility impact"}


def _split_sql_statements(sql: str) -> list[tuple[str, int]]:
    """Split SQL without treating comment markers or semicolons inside literals as syntax."""
    source = str(sql or "")
    statements: list[tuple[str, int]] = []
    buffer: list[str] = []
    line = 1
    statement_line: int | None = None
    state = ""
    block_depth = 0
    dollar_delimiter = ""
    i = 0

    def finish_statement() -> None:
        nonlocal statement_line
        statement = "".join(buffer).strip()
        if statement and statement_line is not None:
            statements.append((statement, statement_line))
        buffer.clear()
        statement_line = None

    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""

        if state == "line_comment":
            if ch == "\n":
                buffer.append("\n")
                line += 1
                state = ""
            else:
                buffer.append(" ")
            i += 1
            continue

        if state == "block_comment":
            if source.startswith("/*", i):
                buffer.extend((" ", " "))
                block_depth += 1
                i += 2
            elif source.startswith("*/", i):
                buffer.extend((" ", " "))
                block_depth -= 1
                i += 2
                if block_depth == 0:
                    state = ""
            else:
                buffer.append("\n" if ch == "\n" else " ")
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if state == "single_quote":
            if ch == "\\" and nxt:
                buffer.append(" ")
                buffer.append("\n" if nxt == "\n" else " ")
                if nxt == "\n":
                    line += 1
                i += 2
            elif ch == "'" and nxt == "'":
                buffer.extend((" ", " "))
                i += 2
            elif ch == "'":
                buffer.append(" ")
                state = ""
                i += 1
            else:
                buffer.append("\n" if ch == "\n" else " ")
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if state in {"double_quote", "backtick", "bracket"}:
            closing = "]" if state == "bracket" else ("`" if state == "backtick" else '"')
            if ch == closing and nxt == closing:
                buffer.extend((ch, nxt))
                i += 2
            elif ch == closing:
                buffer.append(ch)
                state = ""
                i += 1
            else:
                buffer.append(ch)
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if state == "dollar_quote":
            if source.startswith(dollar_delimiter, i):
                buffer.extend(" " for _ in dollar_delimiter)
                i += len(dollar_delimiter)
                state = ""
                dollar_delimiter = ""
            else:
                buffer.append("\n" if ch == "\n" else " ")
                if ch == "\n":
                    line += 1
                i += 1
            continue

        if source.startswith("--", i):
            buffer.extend((" ", " "))
            state = "line_comment"
            i += 2
            continue
        if source.startswith("/*", i):
            buffer.extend((" ", " "))
            state = "block_comment"
            block_depth = 1
            i += 2
            continue
        if ch == "'":
            buffer.append(" ")
            state = "single_quote"
            i += 1
            continue
        if ch == '"':
            if statement_line is None:
                statement_line = line
            buffer.append(ch)
            state = "double_quote"
            i += 1
            continue
        if ch == "`":
            if statement_line is None:
                statement_line = line
            buffer.append(ch)
            state = "backtick"
            i += 1
            continue
        if ch == "[":
            if statement_line is None:
                statement_line = line
            buffer.append(ch)
            state = "bracket"
            i += 1
            continue
        if ch == "$":
            dollar_match = re.match(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$", source[i:])
            if dollar_match:
                dollar_delimiter = dollar_match.group(0)
                buffer.extend(" " for _ in dollar_delimiter)
                state = "dollar_quote"
                i += len(dollar_delimiter)
                continue
        if ch == ";":
            finish_statement()
            i += 1
            continue

        if not ch.isspace() and statement_line is None:
            statement_line = line
        buffer.append(ch)
        if ch == "\n":
            line += 1
        i += 1

    finish_statement()
    return statements


def analyze_sql_text(sql: str, *, source: str = "") -> dict[str, Any]:
    ops: list[dict[str, Any]] = []
    statements = _split_sql_statements(sql)
    for stmt, line in statements:
        low = stmt.lower()
        op: dict[str, Any] | None = None
        match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+drop\s+partition\s+(?:if\s+exists\s+)?[`\"\[]?([\w]+)", low)
        if match:
            op = {"op": "DROP_PARTITION", "table": match.group(1), "partition": match.group(2), "line": line, "destructive": True, "risk": "CRITICAL", "reason": "drops a table partition and all rows stored in it"}
        if not op:
            match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+truncate\s+partition\s+(?:if\s+exists\s+)?[`\"\[]?([\w]+)", low)
            if match:
                op = {"op": "TRUNCATE_PARTITION", "table": match.group(1), "partition": match.group(2), "line": line, "destructive": True, "risk": "CRITICAL", "reason": "truncates every row in a table partition"}
        if not op:
            match = re.search(r"^\s*drop\s+materialized\s+view\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_MATERIALIZED_VIEW", "view": match.group(1), "line": line, "destructive": False, "risk": "HIGH", "reason": "drops a materialized view and its stored query results"}
        if not op:
            match = re.search(r"^\s*drop\s+sequence\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_SEQUENCE", "sequence": match.group(1), "line": line, "destructive": True, "risk": "HIGH", "reason": "drops a sequence and its current generated-value state"}
        if not op:
            match = re.search(r"^\s*drop\s+type\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_TYPE", "type": match.group(1), "line": line, "destructive": "cascade" in low, "risk": "HIGH", "reason": "drops a database type; CASCADE may remove dependent columns or objects"}
        if not op:
            match = re.search(r"^\s*drop\s+(?:function|procedure)\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                object_type = "FUNCTION" if re.match(r"^\s*drop\s+function", low) else "PROCEDURE"
                op = {"op": f"DROP_{object_type}", "object": match.group(1), "line": line, "destructive": False, "risk": "HIGH", "reason": f"drops a database {object_type.lower()} used by application code or database workflows"}
        if not op:
            match = re.search(r"^\s*drop\s+trigger\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_TRIGGER", "trigger": match.group(1), "line": line, "destructive": False, "risk": "HIGH", "reason": "drops a trigger and may silently disable database-side behavior"}
        if not op:
            match = re.search(r"^\s*drop\s+event\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_EVENT", "event": match.group(1), "line": line, "destructive": False, "risk": "HIGH", "reason": "drops a scheduled database event"}
        if not op:
            match = re.search(r"^\s*drop\s+(?:user|role)\s+(?:if\s+exists\s+)?[`\"\[]?([\w@.%]+)", low)
            if match:
                op = {"op": "DROP_PRINCIPAL", "principal": match.group(1), "line": line, "destructive": "cascade" in low, "risk": "HIGH", "reason": "drops a database user or role and changes access ownership/permissions"}
        match = re.search(r"^\s*drop\s+table\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
        if match:
            op = {"op": "DROP_TABLE", "table": match.group(1), "line": line, "destructive": True, "risk": "CRITICAL", "reason": "drops a table and its data"}
        if not op:
            match = re.search(r"^\s*drop\s+database\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_DATABASE", "database": match.group(1), "line": line, "destructive": True, "risk": "CRITICAL", "reason": "drops an entire database and its data"}
        if not op:
            match = re.search(r"^\s*drop\s+schema\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_SCHEMA", "schema": match.group(1), "line": line, "destructive": True, "risk": "CRITICAL", "reason": "drops a schema and may remove all contained objects"}
        if not op:
            match = re.search(r"^\s*truncate\s+(?:table\s+)?(?:only\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "TRUNCATE_TABLE", "table": match.group(1), "line": line, "destructive": True, "risk": "CRITICAL", "reason": "truncates every row in a table; stored data is lost"}
        if not op:
            match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+drop\s+(?:column\s+)?(?!constraint\b|foreign\s+key\b|index\b|key\b|primary\s+key\b|check\b|partition\b)(?:if\s+exists\s+)?[`\"\[]?([\w]+)", low)
            if match:
                op = {"op": "DROP_COLUMN", "table": match.group(1), "column": match.group(2), "line": line, "destructive": True, "risk": "HIGH", "reason": "drops a column and its stored data"}
        if not op:
            match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+drop\s+(?:constraint|foreign\s+key|check)\s+(?:if\s+exists\s+)?[`\"\[]?([\w]+)", low)
            if match:
                op = {"op": "DROP_CONSTRAINT", "table": match.group(1), "constraint": match.group(2), "line": line, "destructive": False, "risk": "MEDIUM", "reason": "removes a database constraint and weakens enforced data integrity"}
        if not op:
            match = re.search(r'^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+drop\s+primary\s+key\b', low)
            if match:
                op = {"op": "DROP_CONSTRAINT", "table": match.group(1), "constraint": "PRIMARY KEY", "line": line, "destructive": False, "risk": "MEDIUM", "reason": "removes the table primary key and weakens enforced data integrity"}
        if not op:
            match = re.search(r'^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+drop\s+(?:index|key)\s+(?:if\s+exists\s+)?[`\"\[]?([\w]+)', low)
            if match:
                op = {"op": "DROP_INDEX", "table": match.group(1), "index": match.group(2), "line": line, "destructive": False, "risk": "MEDIUM", "reason": "removes an index and may materially change query performance"}
        if not op:
            match = re.search(r'^\s*drop\s+index\s+(?:concurrently\s+)?(?:if\s+exists\s+)?[`\"\[]?([\w.]+)', low)
            if match:
                op = {"op": "DROP_INDEX", "index": match.group(1), "line": line, "destructive": False, "risk": "MEDIUM", "reason": "removes an index and may materially change query performance"}
            match = re.search(r"^\s*drop\s+view\s+(?:if\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "DROP_VIEW", "view": match.group(1), "line": line, "destructive": False, "risk": "HIGH", "reason": "drops a database view that may be consumed by application code"}
        if not op:
            match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+rename\s+column\s+[`\"\[]?([\w]+)[`\"\]]?\s+to\s+[`\"\[]?([\w]+)", low)
            if match:
                op = {"op": "RENAME_COLUMN", "table": match.group(1), "column": match.group(2), "new_column": match.group(3), "line": line, "destructive": False, "risk": "HIGH", "reason": "renames a column; legacy code/clients using the old name break"}
        if not op:
            match = re.search(r"^\s*alter\s+(?:table\s+)?(?:[`\"\[]?([\w.]+)[`\"\]]?\s+)?(?:alter\s+)?column\s+[`\"\[]?([\w]+)[`\"\]]?\s+(?:set\s+data\s+)?type\s+([\w()\s,]+)", low)
            if match:
                op = {"op": "ALTER_COLUMN_TYPE", "table": match.group(1) or "", "column": match.group(2), "new_type": match.group(3).strip()[:80], "line": line, "destructive": False, "risk": "HIGH", "reason": "changes column type; conversions can fail or break old readers"}
        if not op:
            match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+rename\s+to\s+[`\"\[]?([\w.]+)", low)
            if match:
                op = {"op": "RENAME_TABLE", "table": match.group(1), "new_table": match.group(2), "line": line, "destructive": False, "risk": "HIGH", "reason": "renames a table; old consumers may break"}
        if not op:
            match = re.search(r"^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)[`\"\]]?\s+add\s+(?:column\s+)?(?:if\s+not\s+exists\s+)?[`\"\[]?([\w]+)[`\"\]]?([^;]*)", low)
            if match:
                rest = match.group(3)
                non_null = "not null" in rest and "default" not in rest
                op = {"op": "ADD_COLUMN", "table": match.group(1), "column": match.group(2), "line": line, "destructive": False, "risk": "HIGH" if non_null else "LOW", "reason": "adds a non-null column without default; existing rows need backfill/default" if non_null else "additive column is Expand-compatible"}
        if not op and re.search(r"^\s*create\s+(?:unique\s+)?index", low):
            op = {"op": "CREATE_INDEX", "line": line, "destructive": False, "risk": "MEDIUM", "reason": "index creation can lock writes on large tables; rehearse and plan online/concurrent creation"}
        if not op and re.search(r"^\s*create\s+table", low):
            name_m = re.search(r"create\s+table\s+(?:if\s+not\s+exists\s+)?[`\"\[]?([\w.]+)", low)
            op = {"op": "CREATE_TABLE", "table": name_m.group(1) if name_m else "", "line": line, "destructive": False, "risk": "LOW", "reason": "creates a new table; additive if names are new"}
        if not op and re.search(r"^\s*(?:update|insert\s+into|delete\s+from)\b", low):
            op = {"op": "DATA_BACKFILL_OR_MUTATION", "line": line, "destructive": "delete" in low[:10], "risk": "MEDIUM", "reason": "data mutation/backfill must be idempotent and reversible or forward-fixable"}
        if not op and re.match(r"^\s*drop\s+", low):
            object_match = re.match(r"^\s*drop\s+([a-z_]+)", low)
            object_type = object_match.group(1).upper() if object_match else "UNKNOWN"
            op = {"op": "DROP_OBJECT", "object_type": object_type, "line": line, "destructive": "cascade" in low, "risk": "HIGH", "reason": "unclassified DROP statement; treated as high risk until its database-specific effects are reviewed"}
        if not op and re.match(r"^\s*alter\s+", low):
            op = {"op": "UNCLASSIFIED_ALTER", "line": line, "destructive": bool(re.search(r"\b(?:drop|truncate)\b", low)), "risk": "HIGH", "reason": "unclassified ALTER statement; schema changes must not silently fall through as low risk"}
        if not op and re.match(r"^\s*rename\s+table\b", low):
            rename_match = re.match(r"^\s*rename\s+table\s+[`\"\[]?([\w.]+)[`\"\]]?\s+to\s+[`\"\[]?([\w.]+)", low)
            op = {
                "op": "RENAME_TABLE",
                "table": rename_match.group(1) if rename_match else "",
                "new_table": rename_match.group(2) if rename_match else "",
                "line": line,
                "destructive": False,
                "risk": "HIGH",
                "reason": "renames a table and can break existing application queries and integrations",
            }
        if not op and re.match(r"^\s*create\s+or\s+replace\b", low):
            object_match = re.match(r"^\s*create\s+or\s+replace\s+([a-z_]+)", low)
            object_type = object_match.group(1).upper() if object_match else "UNKNOWN"
            op = {
                "op": "CREATE_OR_REPLACE_OBJECT",
                "object_type": object_type,
                "line": line,
                "destructive": False,
                "risk": "HIGH",
                "reason": "replaces an existing database object and may change behavior or compatibility for current consumers",
            }
        if not op and re.match(r"^\s*(?:grant|revoke)\b", low):
            privilege_operation = re.match(r"^\s*(grant|revoke)\b", low)
            op = {
                "op": "PRIVILEGE_CHANGE",
                "operation": privilege_operation.group(1).upper() if privilege_operation else "UNKNOWN",
                "line": line,
                "destructive": False,
                "risk": "HIGH",
                "reason": "changes database privileges and may expose data or break application access",
            }
        if not op and re.match(r"^\s*create\s+", low):
            create_match = re.match(r"^\s*create\s+(?:temporary\s+|temp\s+|unique\s+)?(materialized\s+view|[a-z_]+)", low)
            object_type = create_match.group(1).upper().replace(" ", "_") if create_match else "UNKNOWN"
            high_risk_types = {"DATABASE", "SCHEMA", "USER", "ROLE", "LOGIN", "ACCOUNT", "EXTENSION", "FUNCTION", "PROCEDURE", "TRIGGER", "EVENT"}
            op = {
                "op": "CREATE_OBJECT",
                "object_type": object_type,
                "line": line,
                "destructive": False,
                "risk": "HIGH" if object_type in high_risk_types else "MEDIUM",
                "reason": "creates a database object; permissions, runtime behavior or compatibility may change",
            }
        if not op:
            op = {"op": "OTHER_SQL", "line": line, "destructive": False, "risk": "LOW", "reason": "no destructive DDL pattern detected"}
        additional_ops: list[dict[str, Any]] = []
        alter_table = re.match(r'^\s*alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[`\"\[]?([\w.]+)', low)
        if alter_table:
            table_name = alter_table.group(1)
            for extra_drop in re.finditer(r',\s*drop\s+(?:column\s+)?(?!constraint\b|foreign\s+key\b|index\b|key\b|primary\s+key\b|check\b|partition\b)(?:if\s+exists\s+)?[`\"\[]?([\w]+)', low):
                column_name = extra_drop.group(1)
                if op.get("op") == "DROP_COLUMN" and op.get("column") == column_name:
                    continue
                additional_ops.append({
                    "op": "DROP_COLUMN", "table": table_name, "column": column_name,
                    "line": line, "destructive": True, "risk": "HIGH",
                    "reason": "drops a column and its stored data in a multi-action ALTER TABLE statement",
                })
        op["source"] = source
        ops.append(op)
        for extra_op in additional_ops:
            extra_op["source"] = source
            ops.append(extra_op)
    order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    risk = max((item.get("risk", "LOW") for item in ops), key=lambda value: order.get(value, 0), default="LOW")
    destructive = any(item.get("destructive") for item in ops)
    return {
        "operations": ops,
        "risk": risk,
        "destructive": destructive,
        "data_loss": destructive or any(item["op"] == "DATA_BACKFILL_OR_MUTATION" for item in ops),
        "reversible": not destructive and not any(item["op"] in {"ALTER_COLUMN_TYPE", "RENAME_COLUMN", "RENAME_TABLE"} for item in ops),
    }


def _project_local_path(project: Path, candidate: Path) -> Path | None:
    """Return a canonical path only when it stays within the project root."""
    try:
        root = project.expanduser().resolve()
        resolved = candidate.expanduser().resolve(strict=False)
        resolved.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return None
    return resolved


def _discover_migration_files(project: Path, explicit: list[str] | None = None) -> list[Path]:
    root = project.expanduser().resolve()
    if explicit:
        found: list[Path] = []
        for raw in explicit:
            candidate = Path(raw)
            if not candidate.is_absolute():
                candidate = root / candidate
            candidate = _project_local_path(root, candidate)
            if candidate is None:
                continue
            if candidate.is_file():
                found.append(candidate)
            elif candidate.is_dir():
                for path in sorted(candidate.rglob("*")):
                    if not path.is_file() or path.suffix.lower() not in {".py", ".sql"} or path.name == "__init__.py":
                        continue
                    local = _project_local_path(root, path)
                    if local is not None:
                        found.append(local)
        return sorted(set(found))
    found = []
    for path in _files(root):
        rel = _rel(root, path).lower()
        if not rel or any(part in SKIP_PARTS for part in Path(rel).parts):
            continue
        if path.suffix.lower() == ".py" and re.search(r"(^|/)migrations/.+\.py$", rel) and path.name != "__init__.py":
            found.append(path)
        elif path.suffix.lower() == ".sql" and (re.search(r"(^|/)(migrations?|db/migrate|sql)/", rel) or re.search(r"(migrate|migration|schema|alter|drop|create_table)", path.name.lower())):
            found.append(path)
    return sorted(set(found))


def analyze_schema(project_path: str | Path, *, migration_files: list[str] | None = None, backup_verified: bool = False, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    paths = _discover_migration_files(project, migration_files)
    analyzed: list[dict[str, Any]] = []
    all_ops: list[dict[str, Any]] = []
    for path in paths:
        info = _extract_migration_info(path, project)
        classified_ops = []
        for op in info.get("operations") or []:
            classification = _classify_operation({**op, "file": info["file"]})
            merged = {**op, **classification, "file": info["file"]}
            classified_ops.append(merged)
            all_ops.append(merged)
        info["classified_operations"] = classified_ops
        order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
        info["risk"] = max([item.get("risk", "LOW") for item in classified_ops] + [info.get("risk", "LOW")], key=lambda value: order.get(value, 0))
        info["destructive"] = any(item.get("class") in {"destructive", "breaking", "potential_breaking"} or item.get("data_loss") for item in classified_ops)
        info["reversible"] = bool(info.get("reversible", True)) and all(item.get("reversible", True) for item in classified_ops)
        analyzed.append(info)
    # Legacy source dependencies on dropped/renamed fields/columns.
    code_files = [p for p in _files(project) if p.suffix.lower() in CODE_EXTS or p.suffix.lower() in {".sql", ".tsx", ".jsx"}]
    migration_rel = {item["file"] for item in analyzed}
    code_blob: list[tuple[str, str]] = []
    for path in code_files:
        rel = _rel(project, path)
        if rel in migration_rel or any(part in SKIP_PARTS for part in Path(rel).parts):
            continue
        code_blob.append((rel, _read(path, limit=160_000)))
    dependencies: list[dict[str, Any]] = []
    destructive_ops: list[dict[str, Any]] = []
    expand_contract_steps: list[dict[str, Any]] = []
    for op in all_ops:
        if op.get("class") in {"destructive", "breaking", "potential_breaking", "risky_expand"}:
            destructive_ops.append(op)
        if op.get("class") in {"destructive", "breaking", "potential_breaking"}:
            tokens = [str(op.get(key) or "") for key in ("field", "column", "old_field", "model", "table") if op.get(key)]
            tokens = [token for token in tokens if token]
            found_refs: list[dict[str, Any]] = []
            for token in tokens:
                for rel, text in code_blob:
                    if token and re.search(rf"\b{re.escape(token)}\b", text):
                        lines = text.splitlines()
                        line_no = next((i + 1 for i, line in enumerate(lines) if re.search(rf"\b{re.escape(token)}\b", line)), 0)
                        found_refs.append({"token": token, "file": rel, "line": line_no, "excerpt": lines[line_no - 1].strip()[:160] if line_no else ""})
                        if len(found_refs) >= 12:
                            break
                if len(found_refs) >= 12:
                    break
            for ref in found_refs:
                dependencies.append({"operation": op.get("op"), "source": op.get("file"), **ref, "kind": "legacy_code_reference"})
            name = op.get("new_field") or op.get("column") or op.get("field") or op.get("model") or op.get("table") or "field"
            expand_contract_steps.append({
                "for_operation": f"{op.get('op')} {name}",
                "source_migration": op.get("file"),
                "steps": [
                    {"stage": "Expand", "action": f"Add the replacement for `{name}` alongside the old structure; keep old columns/fields and compatible defaults.", "status": "planned"},
                    {"stage": "Backfill / dual-write", "action": "Backfill existing rows in batches and dual-write/dual-read during transition; validate counts and checksums.", "status": "planned"},
                    {"stage": "Switch", "action": "Deploy application code reading/writing the new structure while keeping compatibility adapters for old clients.", "status": "planned"},
                    {"stage": "Verify", "action": "Run contract, regression, migration rehearsal and consumer usage verification; require backup restore check.", "status": "planned"},
                    {"stage": "Contract", "action": f"Remove the old structure (`{name}`) only after zero-usage evidence, verified backup/restore and explicit approval; never run automatically.", "status": "planned"},
                ],
            })
    order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
    critical = any(item.get("risk") == "CRITICAL" for item in all_ops)
    high = any(item.get("risk") in {"HIGH", "CRITICAL"} for item in all_ops)
    if critical:
        overall = "CRITICAL"
    elif high:
        overall = "HIGH"
    elif any(item.get("risk") == "MEDIUM" for item in all_ops):
        overall = "MEDIUM"
    else:
        overall = "LOW"
    irreversible_ops = [item for item in all_ops if not item.get("reversible", True) or item.get("data_loss")]
    backup = {"verified": bool(backup_verified), "restore_tested": False, "note": "Caller supplied backup verification." if backup_verified else "No backup/restore evidence supplied; rollback is unverified."}
    db_rollback_possible = not irreversible_ops and not destructive_ops
    rollback = {
        "code_rollback": {"possible": "conditional_on_schema_compatibility" if critical else True, "requirements": ["Previous code must tolerate the current schema; old code and database rollback are separate."]},
        "database_rollback": {"possible": db_rollback_possible, "strategy": "revert additive DDL in a controlled migration or leave harmless expanded schema in place" if db_rollback_possible else "do_not_reverse_data_changes_blindly; prefer forward-compatible corrective migration", "backup_verified": bool(backup_verified), "restore_tested": False},
        "data_rollback": "forward_fix_preferred" if irreversible_ops or any(item.get("class") == "data_migration" for item in all_ops) else "possible_with_backup",
        "backup": backup,
        "irreversible_operations": [{k: item.get(k) for k in ("op", "file", "line", "field", "column", "model", "table", "reason")} for item in irreversible_ops],
        "rollback_verdict": "NOT_VERIFIED",
        "note": "Code rollback and database rollback are separate. Old code may not understand a newer schema; destructive/data migrations prefer forward-compatible corrective migrations.",
    }
    no_migrations = not analyzed
    return {
        "ok": True,
        "domain": "ERE",
        "mode": "schema",
        "project": str(project),
        "migration_files": [item["file"] for item in analyzed],
        "migration_count": len(analyzed),
        "migrations": analyzed,
        "operations": all_ops,
        "destructive_operations": destructive_ops,
        "legacy_dependencies": dependencies,
        "expand_contract": expand_contract_steps,
        "risk": overall if not no_migrations else "LOW",
        "risk_factors": (
            [f"{item['op']} {item.get('field') or item.get('column') or item.get('model') or item.get('table') or ''}: {item.get('reason', '')}".strip() for item in all_ops if item.get("risk") in {"HIGH", "CRITICAL"}][:12]
            + (["Legacy code references exist for changed schema objects: " + ", ".join(sorted({item["file"] for item in dependencies}))] if dependencies else [])
            + (["No migration files were discovered; schema evolution risk is unverified."] if no_migrations else [])
        ),
        "reversible_overall": bool(all(item.get("reversible", True) for item in all_ops)) and not any(item.get("data_loss") for item in all_ops),
        "rollback": rollback,
        "backup_verified": bool(backup_verified),
        "requires_contract_test": bool(destructive_ops),
        "migration_executed": False,
        "source_modified": False,
        "note": "Static migration analysis only. It never applies migrations and never calls a rollback safe without compatibility and restore evidence.",
    }


def _coerce_json(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    raw = str(value or "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    if candidate.is_file():
        raw = candidate.read_text(encoding="utf-8", errors="replace")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Contract must be JSON (or an existing JSON file): {exc}") from exc


def _schema_from_contract(value: Any, schema_name: str = "") -> tuple[dict[str, Any], str]:
    obj = _coerce_json(value)
    if not isinstance(obj, (dict, list)):
        raise ValueError("Contract schema must be a JSON object or array.")
    if isinstance(obj, dict) and ("openapi" in obj or "swagger" in obj or "components" in obj):
        components = obj.get("components") if isinstance(obj.get("components"), dict) else {}
        schemas = components.get("schemas") if isinstance(components.get("schemas"), dict) else {}
        if not schemas and isinstance(obj.get("definitions"), dict):
            schemas = obj["definitions"]
        if schema_name:
            if schema_name not in schemas:
                raise ValueError(f"Schema `{schema_name}` was not found in the OpenAPI document.")
            return schemas[schema_name], schema_name
        if len(schemas) == 1:
            name = next(iter(schemas))
            return schemas[name], name
        if not schemas:
            raise ValueError("OpenAPI document has no component schemas to compare.")
        raise ValueError("OpenAPI document has multiple schemas; provide --schema-name.")
    if isinstance(obj, dict) and any(key in obj for key in ("properties", "type", "enum", "oneOf", "anyOf", "allOf")):
        return obj, schema_name or "inline_schema"
    # Infer a structural schema from a sample JSON payload.
    def infer(sample: Any) -> dict[str, Any]:
        if sample is None:
            return {"type": "null"}
        if isinstance(sample, bool):
            return {"type": "boolean"}
        if isinstance(sample, int):
            return {"type": "integer"}
        if isinstance(sample, float):
            return {"type": "number"}
        if isinstance(sample, str):
            return {"type": "string"}
        if isinstance(sample, list):
            return {"type": "array", "items": infer(sample[0]) if sample else {}}
        if isinstance(sample, dict):
            props = {key: infer(val) for key, val in sample.items()}
            return {"type": "object", "properties": props, "required": list(props.keys()), "x-inferred-from-sample": True}
        return {}
    return infer(obj), schema_name or "inferred_sample"


def _resolve_local_ref(root_schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    seen = 0
    while isinstance(node, dict) and "$ref" in node and seen < 8:
        ref = str(node.get("$ref") or "")
        target: Any = root_schema
        if ref.startswith("#/"):
            for part in ref[2:].split("/"):
                if isinstance(target, dict):
                    target = target.get(part)
                else:
                    target = None
                    break
        if not isinstance(target, dict):
            return node
        node = target
        seen += 1
    return node


def _types_of(node: dict[str, Any]) -> list[str]:
    raw = node.get("type")
    types: list[str] = []
    if isinstance(raw, list):
        types.extend(str(item).lower() for item in raw)
    elif isinstance(raw, str):
        types.append(raw.lower())
    for combiner in ("anyOf", "oneOf"):
        options = node.get(combiner)
        if isinstance(options, list):
            for option in options:
                if isinstance(option, dict) and option.get("type") != "null":
                    types.extend(_types_of(option))
    if not types and "properties" in node:
        types = ["object"]
    if not types and "items" in node:
        types = ["array"]
    if not types and isinstance(node.get("enum"), list):
        sample = next((item for item in node["enum"] if item is not None), None)
        if isinstance(sample, bool):
            types = ["boolean"]
        elif isinstance(sample, int):
            types = ["integer"]
        elif isinstance(sample, float):
            types = ["number"]
        elif isinstance(sample, str):
            types = ["string"]
    # Preserve order, drop duplicates.
    return list(dict.fromkeys(types))


def _flatten_schema(schema: Any, root: dict[str, Any] | None = None, prefix: str = "") -> dict[str, dict[str, Any]]:
    root = root if isinstance(root, dict) else schema
    node = _resolve_local_ref(root, schema) if isinstance(schema, dict) else {}
    if not isinstance(node, dict):
        node = {}
    for combiner in ("allOf", "oneOf", "anyOf"):
        options = node.get(combiner)
        if isinstance(options, list) and len(options) == 1 and isinstance(options[0], dict):
            merged = _resolve_local_ref(root, options[0])
            node = {**merged, **{k: v for k, v in node.items() if k != combiner}}
    fields: dict[str, dict[str, Any]] = {}

    def walk(current: dict[str, Any], path: str, *, is_root: bool = False) -> None:
        resolved = _resolve_local_ref(root, current)
        if not isinstance(resolved, dict):
            return
        props = resolved.get("properties")
        required = set(resolved.get("required") or []) if isinstance(resolved.get("required"), list) else set()
        if isinstance(props, dict):
            for name, child in props.items():
                if not isinstance(child, dict):
                    continue
                child_path = f"{path}.{name}" if path else str(name)
                child_resolved = _resolve_local_ref(root, child)
                child_types = _types_of(child_resolved)
                fields[child_path] = {
                    "path": child_path,
                    "name": str(name),
                    "type": child_types,
                    "required": name in required,
                    "enum": list(child_resolved.get("enum") or []) if isinstance(child_resolved.get("enum"), list) else None,
                    "nullable": "null" in child_types or bool(child_resolved.get("nullable")),
                    "default": child_resolved.get("default") if "default" in child_resolved else None,
                    "has_default": "default" in child_resolved,
                    "description": str(child_resolved.get("description") or ""),
                    "renamed_from": str(child_resolved.get("x-renamed-from") or child_resolved.get("x-old-name") or ""),
                    "renamed_to": str(child_resolved.get("x-renamed-to") or child_resolved.get("x-new-name") or ""),
                    "semantic_breaking": bool(child_resolved.get("x-semantic-breaking")),
                    "removed_compatible": bool(child_resolved.get("x-compatible-removed")),
                    "read_only": bool(child_resolved.get("readOnly")),
                    "write_only": bool(child_resolved.get("writeOnly")),
                }
                walk(child_resolved, child_path)
        items = resolved.get("items")
        if isinstance(items, dict):
            item_resolved = _resolve_local_ref(root, items)
            array_path = f"{path}[]" if path else "[]"
            walk(item_resolved, array_path)

    walk(node, prefix, is_root=not bool(prefix))
    return fields


def _compatible_type(old: list[str], new: list[str]) -> tuple[bool, str]:
    old_non_null = [item for item in old if item != "null"]
    new_non_null = [item for item in new if item != "null"]
    if not old_non_null or not new_non_null:
        return False, "type is missing or empty"
    if set(old_non_null) == set(new_non_null):
        return True, ""
    if set(old_non_null) <= {"integer", "number"} and set(new_non_null) <= {"integer", "number"}:
        return True, "numeric widening is structurally compatible in JSON, but verify client parsing/precision"
    return False, f"type changed from {old_non_null} to {new_non_null}"


_FIELD_NAME_FAMILIES: tuple[set[str], ...] = (
    {"price", "cost", "amount", "total", "fee", "sum", "charge", "subtotal"},
    {"id", "identifier", "key", "uuid"},
    {"name", "title", "label"},
    {"email", "mail"},
    {"phone", "telephone", "mobile"},
    {"created", "createdat", "created_on", "createdon"},
    {"updated", "updatedat", "updated_on", "updatedon"},
    {"description", "desc", "details"},
    {"address", "location"},
    {"status", "state"},
    {"count", "quantity", "qty"},
)


def _field_name_tokens(value: str) -> set[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(value or ""))
    return {token for token in re.split(r"[^a-z0-9]+", spaced.casefold()) if token}


def _rename_similarity(old_name: str, new_name: str) -> float:
    old_norm = re.sub(r"[^a-z0-9]", "", str(old_name).casefold())
    new_norm = re.sub(r"[^a-z0-9]", "", str(new_name).casefold())
    if not old_norm or not new_norm:
        return 0.0
    if old_norm == new_norm or old_norm in new_norm or new_norm in old_norm:
        return 1.0
    score = SequenceMatcher(None, old_norm, new_norm).ratio()
    common_prefix = 0
    for left, right in zip(old_norm, new_norm):
        if left != right:
            break
        common_prefix += 1
    if common_prefix >= 4:
        score = max(score, 0.75)
    old_tokens = _field_name_tokens(old_name)
    new_tokens = _field_name_tokens(new_name)
    if old_tokens & new_tokens:
        score = max(score, 0.7)
    if any((old_tokens & family) and (new_tokens & family) for family in _FIELD_NAME_FAMILIES):
        score = max(score, 0.8)
    return score


def analyze_contracts(old_schema: Any, new_schema: Any, *, project: str | Path | None = None, direction: str = "response", schema_name: str = "", old_version: str = "", new_version: str = "") -> dict[str, Any]:
    direction = str(direction or "response").lower()
    if direction not in CONTRACT_DIRECTIONS:
        raise ValueError(f"direction must be one of {CONTRACT_DIRECTIONS}")
    old, old_name = _schema_from_contract(old_schema, schema_name=schema_name)
    new, new_name = _schema_from_contract(new_schema, schema_name=schema_name)
    old_fields = _flatten_schema(old)
    new_fields = _flatten_schema(new)
    changes: list[dict[str, Any]] = []

    def add(kind: str, path: str, classification: str, severity: str, reason: str, *, old_value: Any = None, new_value: Any = None, strategy: str = "", adapter: dict[str, Any] | None = None) -> None:
        item = {
            "kind": kind,
            "path": path,
            "classification": classification,
            "severity": severity,
            "reason": reason,
            "old": old_value,
            "new": new_value,
            "direction": direction,
            "recommended_strategy": strategy,
        }
        if adapter:
            item["adapter_mapping"] = adapter
        changes.append(item)

    removed_paths = [path for path in old_fields if path not in new_fields and not path.endswith("[]")]
    added_paths = [path for path in new_fields if path not in old_fields and not path.endswith("[]")]
    rename_candidates: dict[str, str] = {}
    for old_path in removed_paths:
        old_field = old_fields[old_path]
        explicit = old_field.get("renamed_to") or next((path for path in added_paths if new_fields[path].get("renamed_from") == old_field.get("name") or new_fields[path].get("renamed_from") == old_path), "")
        if explicit and explicit in new_fields:
            rename_candidates[old_path] = explicit
            continue
        if "." not in old_path and old_path not in {"[]"}:
            candidates = [path for path in added_paths if "." not in path and path not in rename_candidates.values() and set(old_field.get("type") or []) == set(new_fields[path].get("type") or [])]
            scored = [(_rename_similarity(old_path, candidate), candidate) for candidate in candidates]
            scored = [(score, candidate) for score, candidate in scored if score >= 0.6]
            if scored:
                scored.sort(key=lambda item: (-item[0], item[1]))
                rename_candidates[old_path] = scored[0][1]
    for old_path, old_field in old_fields.items():
        path = old_path
        if old_path not in new_fields:
            if old_path in rename_candidates:
                new_path = rename_candidates[old_path]
                removal_breaking = direction == "response" or bool(old_field.get("required")) or new.get("additionalProperties") is False
                classification = "breaking" if removal_breaking else "non_breaking"
                # A rename without a compatibility adapter is breaking only when removal breaks old consumers/requests.
                add(
                    "field_renamed",
                    old_path,
                    classification,
                    "HIGH" if classification == "breaking" else "LOW",
                    f"field appears renamed to `{new_path}` without an explicit compatibility guarantee",
                    old_value={"type": old_field.get("type"), "required": old_field.get("required")},
                    new_value={"renamed_to": new_path, "type": new_fields[new_path].get("type")},
                    strategy="compatibility_adapter_or_api_version",
                    adapter={"from": old_path, "to": new_path, "transform": "map old field name to new field (and reverse on response)"},
                )
                continue
            request_optional_removed = direction == "request" and not old_field.get("required") and new.get("additionalProperties") is not False
            if request_optional_removed:
                add(
                    "field_removed",
                    path,
                    "non_breaking",
                    "LOW",
                    "optional request field removed and new schema does not reject additional properties; verify runtime/serializer behavior",
                    old_value={"type": old_field.get("type"), "required": False},
                    new_value=None,
                    strategy="verify_legacy_requests",
                )
            else:
                add(
                    "field_removed",
                    path,
                    "breaking",
                    "HIGH",
                    "field removed from the new contract; old clients/requests may still depend on it",
                    old_value={"type": old_field.get("type"), "required": old_field.get("required")},
                    new_value=None,
                    strategy="compatibility_adapter_keep_legacy_field_until_usage_zero",
                    adapter={"from": path, "to": None, "transform": "keep accepting/emitting legacy field as an alias during migration"},
                )
            continue
        new_field = new_fields[path]
        # Type compatibility.
        types_ok, type_note = _compatible_type(old_field.get("type") or [], new_field.get("type") or [])
        if not types_ok:
            add(
                "field_type_changed",
                path,
                "breaking",
                "HIGH",
                type_note,
                old_value=old_field.get("type"),
                new_value=new_field.get("type"),
                strategy="compatibility_adapter_or_api_v2",
                adapter={"path": path, "transform": f"coerce {old_field.get('type')} <-> {new_field.get('type')} explicitly and test edge values"},
            )
        elif type_note:
            add("field_type_widened", path, "non_breaking", "LOW", type_note, old_value=old_field.get("type"), new_value=new_field.get("type"), strategy="verify_number_precision")
        # Requiredness.
        if direction == "request":
            if not old_field.get("required") and new_field.get("required"):
                has_safe_fallback = bool(new_field.get("nullable") or new_field.get("has_default"))
                add(
                    "required_field_added" if path not in old_fields else "optional_became_required",
                    path,
                    "non_breaking" if has_safe_fallback else "breaking",
                    "LOW" if has_safe_fallback else "HIGH",
                    "new request requires a field that old clients may omit" + (" (nullable/default exists, adapters must fill it)" if has_safe_fallback else " and no default/null fallback is declared"),
                    old_value={"required": False},
                    new_value={"required": True, "nullable": new_field.get("nullable"), "default": new_field.get("default")},
                    strategy="compatibility_adapter_default_fill" if has_safe_fallback else "compatibility_adapter_or_api_v2",
                    adapter={"path": path, "transform": "fill a documented default when legacy clients omit this field"},
                )
            elif old_field.get("required") and not new_field.get("required"):
                add("required_became_optional", path, "non_breaking", "LOW", "old required field is now optional; old clients remain accepted", old_value=True, new_value=False, strategy="none")
        elif old_field.get("nullable") and not new_field.get("nullable"):
            add("nullable_removed", path, "breaking", "MEDIUM", "new response may omit null handling expected by legacy clients", old_value={"nullable": True}, new_value={"nullable": False}, strategy="compatibility_adapter_or_verify")
        # Enum compatibility.
        old_enum = old_field.get("enum")
        new_enum = new_field.get("enum")
        if old_enum is not None and new_enum is not None:
            removed = [value for value in old_enum if value not in new_enum]
            added = [value for value in new_enum if value not in old_enum]
            if removed or (direction == "request" and added):
                if direction == "request":
                    reason = "new request schema rejects enum values old clients can still send" if removed else "new request accepts enum value; verify backend/domain tolerance"
                    classification = "breaking" if removed else "non_breaking"
                    severity = "HIGH" if removed else "LOW"
                else:
                    classification = "breaking" if removed or added else "non_breaking"
                    severity = "HIGH" if removed else "MEDIUM"
                    reason = "response enum values changed; strict legacy clients may reject removed/unknown values"
                add(
                    "enum_changed",
                    path,
                    classification,
                    severity,
                    reason,
                    old_value=old_enum,
                    new_value=new_enum,
                    strategy="compatibility_adapter_map_enum" if classification == "breaking" else "verify_enum_tolerance",
                    adapter={"path": path, "old_values": old_enum, "new_values": new_enum, "transform": "map removed values explicitly; never silently reinterpret legacy values"},
                )
        # Semantic changes: explicit flags or changed descriptions/format.
        if old_field.get("semantic_breaking") or new_field.get("semantic_breaking") or (old_field.get("description") and new_field.get("description") and old_field.get("description") != new_field.get("description")):
            breaking_semantic = bool(old_field.get("semantic_breaking") or new_field.get("semantic_breaking"))
            add(
                "semantic_change",
                path,
                "breaking" if breaking_semantic else "needs_review",
                "HIGH" if breaking_semantic else "MEDIUM",
                "field meaning/description changed even though the JSON shape may look compatible" if breaking_semantic else "description changed; verify whether semantics changed even without a structural diff",
                old_value=old_field.get("description"),
                new_value=new_field.get("description"),
                strategy="semantic_contract_review_and_versioning" if breaking_semantic else "confirm_semantics_with_consumers",
                adapter={"path": path, "transform": "explicitly document and map old/new meaning; do not rely on silent same-named fields"} if breaking_semantic else None,
            )
    for new_path in added_paths:
        if new_path in rename_candidates.values():
            continue
        new_field = new_fields[new_path]
        if direction == "request":
            safe = bool(new_field.get("required") is False or new_field.get("nullable") or new_field.get("has_default"))
            if not safe:
                add(
                    "required_field_added",
                    new_path,
                    "breaking",
                    "HIGH",
                    "new required request field added without default; legacy clients will fail validation",
                    old_value=None,
                    new_value={"type": new_field.get("type"), "required": new_field.get("required"), "default": new_field.get("default")},
                    strategy="compatibility_adapter_default_fill",
                    adapter={"path": new_path, "transform": "fill default for legacy requests"},
                )
            else:
                add(
                    "field_added",
                    new_path,
                    "non_breaking",
                    "LOW",
                    "optional/defaulted request field added; legacy clients remain compatible",
                    old_value=None,
                    new_value={"type": new_field.get("type"), "required": new_field.get("required"), "default": new_field.get("default")},
                    strategy="none",
                )
        else:
            add(
                "field_added",
                new_path,
                "non_breaking",
                "LOW",
                "additive response field; verify strict generated SDK clients before release",
                old_value=None,
                new_value={"type": new_field.get("type"), "required": new_field.get("required")},
                strategy="monitor_and_contract_test",
            )
    if not old_fields and not new_fields:
        add("empty_contract", "$", "needs_review", "MEDIUM", "no properties were detected in either schema; compare manual contract docs before release", strategy="manual_contract_review")
    breaking = [item for item in changes if item["classification"] == "breaking"]
    review = [item for item in changes if item["classification"] == "needs_review"]
    non_breaking = [item for item in changes if item["classification"] == "non_breaking"]
    risk = "LOW"
    if breaking:
        risk = "CRITICAL" if any(item["path"] in {"price", "amount", "total_amount"} or "auth" in item["path"].lower() or "token" in item["path"].lower() for item in breaking) and any("type" in item["kind"] or "renamed" in item["kind"] for item in breaking) else "HIGH"
    elif review:
        risk = "MEDIUM"
    adapters = [item["adapter_mapping"] for item in changes if item.get("adapter_mapping")]
    contract_versions = {"old": old_version or old_name, "new": new_version or new_name, "direction": direction}
    blocking = [item for item in breaking if item["severity"] in {"HIGH", "CRITICAL"}]
    result = {
        "ok": True,
        "domain": "ERE",
        "mode": "contracts",
        "direction": direction,
        "contract_versions": contract_versions,
        "old_schema_name": old_name,
        "new_schema_name": new_name,
        "fields_compared": {"old": len(old_fields), "new": len(new_fields)},
        "changes": changes,
        "breaking_changes": breaking,
        "review_changes": review,
        "non_breaking_changes": non_breaking,
        "breaking_count": len(breaking),
        "compatibility": "breaking_change" if breaking else ("needs_review" if review else "backward_compatible"),
        "backward_compatible": not breaking and not review,
        "versioning_needed": bool(blocking),
        "risk": risk,
        "adapter_plan": adapters,
        "generated_at": _now(),
        "strategies": [],
        "note": "Direction-aware structural/semantic contract comparison. It does not execute serializers or prove runtime compatibility; add contract tests.",
    }
    result["strategies"] = alternative_strategies(contract=result, request="")
    result["recommended_strategy"] = (result["strategies"][0] if result["strategies"] else None)
    if project:
        try:
            inv = build_inventory(project)
            result["compatibility_matrix"] = compatibility_matrix(inv, contract=result)
        except Exception as exc:
            result["compatibility_matrix"] = {"status": "unavailable", "error": str(exc)[:200]}
    else:
        result["compatibility_matrix"] = compatibility_matrix(None, contract=result)
    return result


def compatibility_matrix(inventory: dict[str, Any] | None, *, contract: dict[str, Any] | None = None) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    versioning_needed = bool((contract or {}).get("versioning_needed"))
    old_label = ((contract or {}).get("contract_versions") or {}).get("old") or "old_contract"
    new_label = ((contract or {}).get("contract_versions") or {}).get("new") or "new_contract"
    application = (inventory or {}).get("application") or {}
    backend_version = str(application.get("primary_version") or application.get("version") or "unknown")
    for client in (inventory or {}).get("clients") or []:
        version = str(client.get("version") or "unknown")
        rows.append({
            "client": client.get("name") or client.get("kind") or "client",
            "client_version": version,
            "api_contract": old_label,
            "backend": backend_version,
            "compatibility": "requires_adapter_or_upgrade" if versioning_needed else "structurally_compatible_runtime_unverified",
            "basis": "contract diff is breaking" if versioning_needed else "no breaking structural diff in supplied contract",
            "evidence": client.get("evidence") or [],
            "runtime_verified": False,
        })
    if contract is not None:
        rows.append({
            "client": "contract_probe",
            "client_version": old_label,
            "api_contract": new_label,
            "backend": backend_version,
            "compatibility": "breaking_without_adapter" if contract.get("breaking_count") else "compatible_or_review",
            "basis": f"{contract.get('breaking_count', 0)} breaking, {len(contract.get('review_changes') or [])} review change(s)",
            "evidence": [{"kind": "contract_diff", "changes": contract.get("breaking_count", 0)}],
            "runtime_verified": False,
        })
    if not rows:
        rows.append({"client": "unknown_consumers", "client_version": "unknown", "api_contract": old_label, "backend": backend_version, "compatibility": "unknown_no_client_evidence", "basis": "No client versions were discovered in repository evidence.", "evidence": [], "runtime_verified": False})
    return {
        "ok": True,
        "domain": "ERE",
        "rows": rows,
        "unknown_consumers": [row["client"] for row in rows if row["compatibility"].startswith("unknown")],
        "evidence_policy": "Known compatibility requires client/schema/contract evidence; runtime compatibility is never claimed from static inspection.",
        "generated_at": _now(),
    }


def _detect_deployment(project: Path, files: list[tuple[str, str]]) -> dict[str, Any]:
    rels = [rel for rel, _ in files]
    blobs = {rel: text for rel, text in files}
    evidence: list[dict[str, Any]] = []
    compose = [rel for rel in rels if re.search(r"(^|/)docker-compose[^/]*\.ya?ml$|(^|/)compose\.ya?ml$", rel.lower())]
    k8s_files = []
    for rel, text in files:
        if rel.lower().endswith((".yaml", ".yml")) and re.search(r"^\s*kind:\s*(Deployment|StatefulSet|DaemonSet|Service|Ingress)\s*$", text, re.M):
            k8s_files.append(rel)
    dockerfile = [rel for rel in rels if re.search(r"(^|/)dockerfile(\.|$)", rel.lower())]
    serverless = [rel for rel in rels if Path(rel).name.lower() in {"vercel.json", "netlify.toml", "serverless.yml", "serverless.yaml"} or rel.lower().startswith("functions/")]
    shared = [rel for rel in rels if Path(rel).name.lower() in {"wp-config.php", ".htaccess"} or "public_html" in rel.lower()]
    ci_workflows = [rel for rel in rels if rel.lower().startswith(".github/workflows/")] + [
        rel for rel in rels if Path(rel).name.lower() in {".gitlab-ci.yml", "azure-pipelines.yml", "jenkinsfile"}
    ]
    replicas = 1
    lb_evidence: list[str] = []
    for rel in compose:
        text = blobs.get(rel, "")
        match = re.search(r"deploy:\s*(?:\n\s+.*)*?replicas:\s*(\d+)", text)
        if match:
            replicas = max(replicas, int(match.group(1)))
        if re.search(r"\bnginx\b|\btraefik\b|\bhaproxy\b|\bproxy\b|\bload_balancer\b", text, re.I):
            lb_evidence.append(rel)
    for rel in k8s_files:
        text = blobs.get(rel, "")
        match = re.search(r"replicas:\s*(\d+)", text)
        if match:
            replicas = max(replicas, int(match.group(1)))
        if re.search(r"kind:\s*(Service|Ingress)\b|loadBalancer|trafficSplit|canary", text, re.I):
            lb_evidence.append(rel)
    for rel in blobs:
        if rel in lb_evidence:
            continue
        if re.search(r"nginx|traefik|haproxy|load\s*balanc|blue[-_ ]?green|canary|trafficSplit|service\s*mesh|istio|linkerd", rel + "\n" + blobs[rel][:4000], re.I):
            lb_evidence.append(rel)
    blue_green_marker = any(re.search(r"blue[-_ ]?green|green\s+deploy|slot\s*swap|deployment\s+slot", blobs.get(rel, ""), re.I) for rel in rels) or any(re.search(r"blue[-_ ]?green|trafficSplit|canary|istio|linkerd|deployment\s+slot", blobs.get(rel, ""), re.I) for rel in lb_evidence)
    canary_marker = any(re.search(r"canary|trafficSplit|flagger|argo\s+rollouts|weight:\s*\d+", blobs.get(rel, ""), re.I) for rel in rels + lb_evidence)
    feature_flags = []
    for rel, text in files:
        for match in re.finditer(r"\b(?:ENABLE|FEATURE)_[A-Z0-9_]{3,}\b|launchdarkly|unleash|growthbook|split\.io|flagsmith|featureflag", text, re.I):
            line = _line_of(text, match.start())
            flag_name = match.group(0)
            if not any(item["name"].lower() == flag_name.lower() and item["file"] == rel for item in feature_flags):
                feature_flags.append({"name": flag_name, "file": rel, "line": line, "kind": "code_config_flag"})
    if k8s_files:
        topology = "kubernetes"
    elif compose:
        topology = "docker_compose"
    elif serverless:
        topology = "serverless"
    elif shared:
        topology = "shared_hosting"
    elif dockerfile:
        topology = "container_single_or_unknown"
    elif any(rel.lower().endswith("manage.py") for rel in rels):
        topology = "single_instance_or_unknown"
    else:
        topology = "unknown"
    multi_instance = bool(replicas >= 2 or k8s_files and re.search(r"kind:\s*Deployment", " ".join(blobs.get(r, "") for r in k8s_files)))
    orchestrator = topology in {"kubernetes"} or (topology == "docker_compose" and bool(lb_evidence) and replicas >= 2)
    rolling_feasible = bool(orchestrator and multi_instance)
    blue_green_feasible = bool(topology == "kubernetes" and multi_instance) or bool(blue_green_marker and lb_evidence)
    canary_feasible = bool(topology == "kubernetes" and canary_marker) or bool(canary_marker and lb_evidence)
    zero_downtime = bool(rolling_feasible or blue_green_feasible or canary_feasible)
    if not evidence:
        for rel in (compose + k8s_files + dockerfile + serverless + shared + ci_workflows)[:6]:
            evidence.append({"file": rel})
    return {
        "topology": topology,
        "multi_instance": multi_instance,
        "replicas_evidence": replicas if (k8s_files or compose) else None,
        "load_balancer_evidence": sorted(set(lb_evidence))[:8],
        "orchestrator": orchestrator,
        "zero_downtime_evidence": zero_downtime,
        "capabilities": {
            "rolling": {"feasible": rolling_feasible, "reason": "multi-instance orchestrator with load balancing evidence" if rolling_feasible else "no verified multi-instance rolling mechanism"},
            "blue_green": {"feasible": blue_green_feasible, "reason": "blue-green/slot/dual-environment evidence" if blue_green_feasible else "no verified duplicate environment/traffic switch evidence"},
            "canary": {"feasible": canary_feasible, "reason": "canary/traffic-splitting evidence" if canary_feasible else "no verified canary/traffic-splitting mechanism"},
            "feature_flags": {"discovered": len(feature_flags), "code_flags": feature_flags[:16], "dedicated_tooling": any(item["kind"] == "dedicated_tooling" for item in feature_flags), "reason": "existing feature flag mechanism discovered" if feature_flags else "no existing feature-flag mechanism discovered"},
        },
        "files": {"compose": compose[:8], "kubernetes": k8s_files[:8], "dockerfile": dockerfile[:8], "serverless": serverless[:8], "shared_hosting": shared[:8], "ci": ci_workflows[:8]},
        "feature_flags": feature_flags[:30],
        "evidence": evidence,
        "limits": ["Infrastructure capabilities are inferred only from repository evidence; runtime infrastructure may differ and must be verified before release."],
    }


def build_inventory(project_path: str | Path, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    files = _files(project)
    file_data: list[tuple[str, str]] = []
    for path in files:
        rel = _rel(project, path)
        if any(part in SKIP_PARTS for part in Path(rel).parts) or not rel:
            continue
        rel_data = _read(path, limit=220_000)
        file_data.append((rel, rel_data))
    versions: list[dict[str, Any]] = []
    # Application versions.
    for rel, text in file_data:
        name = Path(rel).name.lower()
        if name == "version":
            value = text.strip().splitlines()[0][:120] if text.strip() else ""
            _add_version(versions, "application", Path(rel).parent.name or "app", value, rel, 1, text.strip()[:120])
        elif name == "package.json":
            version, line = _first_version(text, [r'"version"\s*:\s*"([^"]+)"'])
            _add_version(versions, "application", rel, version, rel, line or 1, '"version"')
        elif name == "pyproject.toml":
            version, line = _first_version(text, [r'^\s*version\s*=\s*["\']([^"\']+)["\']'])
            _add_version(versions, "application", rel, version, rel, line or 1, "project version")
        elif name == "pubspec.yaml":
            version, line = _first_version(text, [r'^\s*version:\s*([^\s#]+)'])
            _add_version(versions, "application", rel, version, rel, line or 1, "pubspec version")
        elif name == "cargo.toml":
            version, line = _first_version(text, [r'^\s*version\s*=\s*["\']([^"\']+)["\']'])
            _add_version(versions, "application", rel, version, rel, line or 1, "cargo version")
        elif name == "composer.json":
            version, line = _first_version(text, [r'"version"\s*:\s*"([^"]+)"'])
            _add_version(versions, "application", rel, version, rel, line or 1, '"version"')
        elif name == "build.gradle" or name == "build.gradle.kts":
            version, line = _first_version(text, [r'versionName\s*[=:]?\s*["\']([^"\']+)["\']', r'version\s*=\s*["\']([^"\']+)["\']'])
            _add_version(versions, "application", rel, version, rel, line or 1, "gradle version")
            code, code_line = _first_version(text, [r'versionCode\s*[=:]?\s*["\']?(\d+)'])
            _add_version(versions, "application", f"{rel}#versionCode", code, rel, code_line or 1, "versionCode")
        elif name == "info.plist":
            version, line = _first_version(text, [r"<key>CFBundleShortVersionString</key>\s*<string>([^<]+)</string>"])
            _add_version(versions, "application", rel, version, rel, line or 1, "CFBundleShortVersionString")
    # API contracts and versions.
    api_versions: list[dict[str, Any]] = []
    api_files: list[dict[str, Any]] = []
    for rel, text in file_data:
        lower = rel.lower()
        if re.search(r"(serializers?\.py$|schemas?\.py$|openapi|swagger|\.graphql$|\.proto$|api/v\d|routes?/|controllers?/|endpoints?/)", lower) or re.search(r"@(?:app|router)\.(?:get|post|put|patch|delete|route)\(", text):
            api_files.append({"file": rel, "kind": "openapi" if re.search(r"openapi|swagger", lower) else "serializer_or_route"})
        windows: set[str] = set()
        for match in re.finditer(r"['\"`](/api(?:/v\d+)?/[^'\"`\s<>]*)['\"`]", text):
            path = match.group(1)
            version_match = re.search(r"/v(\d+)(?=/|$)", path)
            if version_match:
                windows.add(f"v{version_match.group(1)}")
            else:
                windows.add("unversioned")
        for match in re.finditer(r"['\"`](/v\d+/[^'\"`\s<>]*)['\"`]", text):
            version_match = re.search(r"/v(\d+)/", match.group(1))
            if version_match:
                windows.add(f"v{version_match.group(1)}")
        if re.search(r"versioning_class|URLPathVersioning|NamespaceVersioning|HeaderVersioning|APIVersion", text):
            windows.add("drf_versioning")
        for ver in sorted(windows):
            api_versions.append({"version": ver, "file": rel, "line": _line_of(text, text.find(ver)) if ver in text else 1, "path_examples": [m.group(1) for m in list(re.finditer(r"['\"`](/api[^'\"`\s<>]*|/v\d+/[^'\"`\s<>]*)['\"`]", text))[:3]]})
    # Migrations/schema.
    migration_paths = _discover_migration_files(project)
    migrations = [_extract_migration_info(path, project) for path in migration_paths]
    schema_files = [rel for rel, _ in file_data if re.search(r"(^|/)(models?\.py|schema\.(?:sql|py|prisma)|alembic\.ini|migrations?/)", rel.lower())]
    # Clients.
    clients: list[dict[str, Any]] = []
    pkg_versions = {rel: text for rel, text in file_data if Path(rel).name.lower() == "package.json"}
    for rel, text in pkg_versions.items():
        version, line = _first_version(text, [r'"version"\s*:\s*"([^"]+)"'])
        if not version:
            continue
        kind = "web_client" if re.search(r"vite|react|vue|svelte|next|angular", text, re.I) else ("desktop_client" if "electron" in text.lower() else "js_client")
        clients.append({"name": f"{Path(rel).parent.name or 'root'}_package", "kind": kind, "version": version, "file": rel, "line": line or 1, "evidence": [{"file": rel, "line": line or 1, "excerpt": "package.json version"}], "runtime_verified": False})
    for rel, text in file_data:
        lower = rel.lower()
        if Path(rel).name.lower() == "pubspec.yaml":
            version, line = _first_version(text, [r'^\s*version:\s*([^\s#]+)'])
            if version:
                clients.append({"name": "flutter_app", "kind": "mobile_client", "framework": "Flutter", "version": version, "file": rel, "line": line or 1, "evidence": [{"file": rel, "line": line or 1, "excerpt": "pubspec version"}], "runtime_verified": False})
        if lower.endswith(".apk") or lower.endswith(".aab") or lower.endswith(".ipa"):
            clients.append({"name": Path(rel).name, "kind": "packaged_mobile_artifact", "version": "unknown", "file": rel, "line": 1, "evidence": [{"file": rel}], "runtime_verified": False})
    # Discover non-platform/mobile/external consumers from docs.
    for rel, text in file_data:
        if not rel.lower().endswith((".md", ".txt", ".rst")):
            continue
        for match in re.finditer(r"\b(?:mobile app|android app|ios app|legacy client|third[- ]party client|external consumer|external api consumer|partner integration)\b", text, re.I):
            line = _line_of(text, match.start())
            excerpt = text.splitlines()[line - 1].strip()[:180] if line <= len(text.splitlines()) else ""
            clients.append({"name": match.group(0).strip(), "kind": "documented_consumer", "version": "unknown", "file": rel, "line": line, "evidence": [{"file": rel, "line": line, "excerpt": excerpt}], "runtime_verified": False})
    # Deduplicate clients loosely.
    dedup_clients: list[dict[str, Any]] = []
    seen_clients: set[tuple[str, str, str]] = set()
    for item in clients:
        key = (str(item.get("name")), str(item.get("kind")), str(item.get("file")))
        if key not in seen_clients:
            seen_clients.add(key)
            dedup_clients.append(item)
    clients = dedup_clients
    # External integrations / side effects.
    integrations: list[dict[str, Any]] = []
    integration_patterns = {
        "webhook": r"webhooks?|callback\s+url|stripe|paypal|payment\s+gateway|درگاه|وب‌هوک",
        "message_broker": r"kafka|rabbitmq|celery|sqs|pub/?sub|message\s+queue",
        "external_api": r"https?://[^\s\"'<>]+|requests\.(?:get|post)|fetch\(",
    }
    for kind, pattern in integration_patterns.items():
        hits: list[dict[str, Any]] = []
        for rel, text in file_data:
            if not rel.lower().endswith((".py", ".js", ".ts", ".tsx", ".jsx", ".md", ".yml", ".yaml", ".json", ".env.example")):
                continue
            for match in list(re.finditer(pattern, text, re.I))[:2]:
                line = _line_of(text, match.start())
                excerpt = text.splitlines()[line - 1].strip()[:160] if line <= len(text.splitlines()) else ""
                if re.search(r"secret|api[_-]?key|password|token", excerpt, re.I):
                    excerpt = "[redacted line mentioning a credential]"
                hits.append({"file": rel, "line": line, "excerpt": excerpt})
        if hits:
            integrations.append({"kind": kind, "references": hits[:10], "count": len(hits), "runtime_verified": False})
    deployment = _detect_deployment(project, file_data)
    existing_users: list[dict[str, Any]] = []
    for rel, text in file_data:
        if not rel.lower().endswith((".md", ".txt", ".rst", ".py", ".ts", ".tsx", ".js", ".json", ".yml", ".yaml")):
            continue
        for match in list(re.finditer(r"\b(?:existing users?|existing customers?|current users?|live users?|production users?|in production|live product)\b|کاربران\s*فعلی|کاربران\s*واقعی|در\s*پروداکشن", text, re.I))[:2]:
            line = _line_of(text, match.start())
            existing_users.append({"file": rel, "line": line, "excerpt": text.splitlines()[line - 1].strip()[:180] if line <= len(text.splitlines()) else ""})
    # Schema / migration summary.
    schema_version_names = [Path(item["file"]).stem for item in migrations]
    app_versions = sorted({item["version"] for item in versions if item["kind"] == "application" and item.get("version") and "versionCode" not in item["name"]})
    unique_api_versions = sorted({item["version"] for item in api_versions})
    migration_risks = Counter()
    for item in migrations:
        for op in item.get("operations") or []:
            classification = _classify_operation(op)
            migration_risks[classification["risk"]] += 1
    summary = {
        "application_versions": app_versions,
        "api_contract_versions": unique_api_versions or ["unversioned_or_not_detected"],
        "schema_migrations": len(migrations),
        "discovered_clients": len(clients),
        "external_integration_kinds": [item["kind"] for item in integrations],
        "deployment_topology": deployment["topology"],
        "multi_instance": deployment["multi_instance"],
        "zero_downtime_evidence": deployment["zero_downtime_evidence"],
        "feature_flags_discovered": len(deployment["feature_flags"]),
        "existing_user_evidence": len(existing_users),
        "destructive_migration_operations": migration_risks.get("HIGH", 0) + migration_risks.get("CRITICAL", 0),
        "migration_risk_counts": dict(migration_risks),
    }
    return {
        "ok": True,
        "domain": "ERE",
        "mode": "inventory",
        "project": str(project),
        "generated_at": _now(),
        "application": {"versions": [item for item in versions if item["kind"] == "application"], "primary_version": app_versions[0] if app_versions else "unknown"},
        "api_contracts": {"versions": api_versions[:40], "version_tags": unique_api_versions, "files": api_files[:30], "evidence": api_versions[:8]},
        "schema": {"migrations": migrations, "schema_versions": schema_version_names[:30], "schema_files": schema_files[:25], "risk_counts": dict(migration_risks)},
        "clients": clients,
        "external_integrations": integrations,
        "deployment": deployment,
        "feature_flags": deployment["feature_flags"],
        "existing_users": existing_users[:12],
        "existing_users_signal": bool(existing_users),
        "versions": {
            "application_version": app_versions[0] if app_versions else "unknown",
            "api_contract_versions": unique_api_versions or ["unversioned_or_not_detected"],
            "schema_versions": schema_version_names[:20],
            "client_versions": [{"name": item["name"], "kind": item["kind"], "version": item.get("version") or "unknown"} for item in clients[:20]],
            "deployment_version": "unknown",
        },
        "summary": summary,
        "unknowns": [
            "External/unknown consumers are not visible from repository evidence.",
            "Runtime client versions and production traffic are not observed by this static inventory.",
            "Database backup/restore and infrastructure capabilities are not verified unless explicitly supplied.",
        ],
        "source_modified": False,
        "note": "Static evidence inventory. Unknown versions are labeled unknown and never inferred from package defaults.",
    }


def _score_option(name: str, *, correctness: int, compatibility: int, complexity: int, operational_risk: int, maintenance: int, effort: int, infrastructure_fit: int, feasible: bool, summary: str, tradeoffs: str, selected: bool = False, reasons: list[str] | None = None) -> dict[str, Any]:
    total = correctness + compatibility + (6 - complexity) + (6 - operational_risk) + (6 - maintenance) + (6 - effort) + infrastructure_fit
    return {
        "strategy": name,
        "feasible": feasible,
        "selected": selected,
        "summary": summary,
        "tradeoffs": tradeoffs,
        "rubric_scores": {
            "correctness": correctness,
            "compatibility": compatibility,
            "complexity": complexity,
            "operational_risk": operational_risk,
            "maintenance_cost": maintenance,
            "effort": effort,
            "infrastructure_fit": infrastructure_fit,
            "total": total,
        },
        "notes": reasons or [],
        "scoring_note": "Deterministic rubric (1-5 where higher is better except complexity/risk/cost/effort where 1 is best); total is not a probability.",
    }


def alternative_strategies(*, contract: dict[str, Any] | None = None, schema: dict[str, Any] | None = None, inventory: dict[str, Any] | None = None, request: str = "") -> list[dict[str, Any]]:
    contract = contract or {}
    schema = schema or {}
    deployment = (inventory or {}).get("deployment") or {}
    caps = deployment.get("capabilities") or {}
    topology = deployment.get("topology") or "unknown"
    strategies: list[dict[str, Any]] = []
    breaking = int(contract.get("breaking_count") or 0)
    review = len(contract.get("review_changes") or [])
    if contract:
        if breaking:
            adapter_notes: list[str] = []
            for item in contract.get("breaking_changes") or []:
                if item["kind"] == "field_renamed":
                    adapter_notes.append(f"map `{item['path']}` to `{((item.get('new') or {}).get('renamed_to') or 'new_field')}` in/out")
                elif item["kind"] == "field_type_changed":
                    adapter_notes.append(f"explicit type coercion for `{item['path']}`")
                elif item["kind"] in {"required_field_added", "optional_became_required"}:
                    adapter_notes.append(f"fill default for `{item['path']}` on legacy requests")
                elif item["kind"] == "enum_changed":
                    adapter_notes.append(f"explicit enum alias mapping for `{item['path']}`")
                else:
                    adapter_notes.append(f"preserve/alias `{item['path']}` until sunset")
            strategies.append(_score_option(
                "compatibility_adapter_preserve_old_contract",
                correctness=5, compatibility=5, complexity=3, operational_risk=2, maintenance=3, effort=2, infrastructure_fit=5,
                feasible=True, selected=True,
                summary="Add version-specific adapters to a canonical internal model so old and new JSON shapes both work without duplicating domain logic.",
                tradeoffs="Lowest disruption for existing clients; adds adapter code and requires contract tests for every mapped field.",
                reasons=adapter_notes + ["Keeps one canonical domain model and avoids duplicate business logic."],
            ))
            strategies.append(_score_option(
                "api_v2_with_legacy_v1_adapter",
                correctness=5, compatibility=5, complexity=4, operational_risk=2, maintenance=3, effort=4, infrastructure_fit=4,
                feasible=True,
                summary="Publish a versioned v2 contract and keep v1 served through explicit adapters until consumer usage is zero.",
                tradeoffs="Cleaner long-term contract boundary; more routing/versioning and lifecycle work than a single adapter layer.",
                reasons=["Use when old and new contracts must both be public for a long migration period."],
            ))
            strategies.append(_score_option(
                "hard_cutover_to_new_contract",
                correctness=3, compatibility=1, complexity=1, operational_risk=5, maintenance=2, effort=1, infrastructure_fit=5,
                feasible=True,
                summary="Replace the old contract immediately without an adapter or version split.",
                tradeoffs="Cheapest to build and breaks existing clients; only acceptable when there are zero active legacy consumers and explicit approval.",
                reasons=["Rejected for compatibility because old clients/requests can fail validation or misinterpret fields."],
            ))
        else:
            strategies.append(_score_option(
                "direct_additive_change_without_version_bump",
                correctness=5, compatibility=5, complexity=1, operational_risk=1, maintenance=1, effort=1, infrastructure_fit=5,
                feasible=True, selected=not review,
                summary="Keep the existing contract version and ship the additive/compatible change with contract tests.",
                tradeoffs="No versioning bureaucracy; still verify generated strict clients and runtime behavior.",
                reasons=["No breaking structural change was detected."],
            ))
            if review:
                strategies.append(_score_option(
                    "contract_review_before_release",
                    correctness=4, compatibility=3, complexity=2, operational_risk=2, maintenance=2, effort=2, infrastructure_fit=5,
                    feasible=True, selected=True,
                    summary="Confirm semantic changes and runtime consumer assumptions before choosing adapter vs version bump.",
                    tradeoffs="Requires consumer/semantic evidence; avoids accidental silent behavior break.",
                    reasons=["Unconfirmed semantic/review findings exist; do not claim compatibility yet."],
                ))
    if schema.get("migration_count"):
        ops = schema.get("operations") or []
        destructive = bool(schema.get("destructive_operations")) or any(item.get("data_loss") for item in ops)
        if destructive:
            strategies.append(_score_option(
                "expand_migrate_switch_contract",
                correctness=5, compatibility=5, complexity=3, operational_risk=2, maintenance=3, effort=3, infrastructure_fit=5,
                feasible=True, selected=True,
                summary="Expand schema compatibly, backfill/dual-write, switch application reads/writes, verify usage, then contract in a later release.",
                tradeoffs="More releases and temporary dual-write complexity; preserves existing data, clients and rollback options.",
                reasons=["Avoids destructive direct drops and keeps old application versions compatible during transition."],
            ))
            strategies.append(_score_option(
                "direct_destructive_migration",
                correctness=2, compatibility=1, complexity=1, operational_risk=5, maintenance=1, effort=1, infrastructure_fit=4,
                feasible=True,
                summary="Apply the drop/rename/type change directly in one migration.",
                tradeoffs="Irreversible data loss and legacy code/client failures; only safe with explicit zero-usage evidence and verified backups, still not recommended.",
                reasons=["Rejected for destructive operations because rollback/restore cannot recreate lost data or restore old schema compatibility."],
            ))
            strategies.append(_score_option(
                "forward_fix_corrective_migration",
                correctness=4, compatibility=4, complexity=3, operational_risk=3, maintenance=3, effort=3, infrastructure_fit=4,
                feasible=True,
                summary="Prefer a forward corrective migration over unsafe data rollback; keep backups for disaster recovery.",
                tradeoffs="Requires careful idempotent data repair; safer than reversing data/external side effects.",
                reasons=["Code rollback and database rollback are separate; external side effects may not be reversible."],
            ))
        else:
            strategies.append(_score_option(
                "additive_migration_with_rehearsal",
                correctness=5, compatibility=5, complexity=2, operational_risk=2, maintenance=2, effort=2, infrastructure_fit=5,
                feasible=True, selected=True,
                summary="Run additive migration after backup restore test and production-size rehearsal; keep previous code compatible.",
                tradeoffs="Low product risk; index/constraint operations still need lock/rehearsal checks.",
                reasons=["No destructive operation was detected, but backup/rehearsal and rollback checks remain required."],
            ))
    if any(word in str(request).lower() for word in ("release", "deploy", "zero-downtime", "blue-green", "canary", "rollout", "انتشار", "دیپلوی", "بدون قطعی")):
        if caps.get("blue_green", {}).get("feasible"):
            strategies.append(_score_option("blue_green_release", correctness=4, compatibility=5, complexity=4, operational_risk=2, maintenance=4, effort=3, infrastructure_fit=5, feasible=True, summary="Deploy new version in a separate environment and switch traffic after verification.", tradeoffs="Fast rollback via traffic switch; needs duplicate capacity and schema compatibility.", reasons=[caps["blue_green"].get("reason", "")]))
        if caps.get("canary", {}).get("feasible"):
            strategies.append(_score_option("canary_release", correctness=4, compatibility=4, complexity=4, operational_risk=2, maintenance=3, effort=4, infrastructure_fit=5, feasible=True, summary="Route a small traffic slice to the new version, monitor, then ramp.", tradeoffs="Early detection limits blast radius; needs traffic splitting and observability.", reasons=[caps["canary"].get("reason", "")]))
        if caps.get("rolling", {}).get("feasible"):
            strategies.append(_score_option("rolling_deployment", correctness=4, compatibility=4, complexity=3, operational_risk=2, maintenance=3, effort=2, infrastructure_fit=5, feasible=True, summary="Update instances gradually behind a load balancer so old and new versions coexist safely.", tradeoffs="No downtime; requires backward-compatible DB/API transition and health checks.", reasons=[caps["rolling"].get("reason", "")]))
        strategies.append(_score_option(
            "staged_maintenance_window",
            correctness=4, compatibility=4, complexity=1, operational_risk=3, maintenance=1, effort=1, infrastructure_fit=max(2, 5 if topology in {"shared_hosting", "single_instance_or_unknown", "container_single_or_unknown", "docker_compose"} else 3),
            feasible=topology not in {"kubernetes"} or not caps.get("rolling", {}).get("feasible"),
            selected=not (caps.get("rolling", {}).get("feasible") or caps.get("blue_green", {}).get("feasible") or caps.get("canary", {}).get("feasible")),
            summary="Use a planned maintenance window with backup, staged schema migration, deploy and smoke checks.",
            tradeoffs="Simple and feasible on shared hosting/single instance; brief downtime and no zero-downtime claim.",
            reasons=[f"Infrastructure evidence: topology={topology}; zero-downtime mechanisms are not verified." if topology not in {"kubernetes"} else "Use only if orchestrator capabilities are unavailable or unverified."],
        ))
    # Sort selected first, then total score; never mark a lower-fit hard-cutover as selected when adapter is feasible.
    strategies.sort(key=lambda item: (0 if item["selected"] else 1, -int(item["rubric_scores"]["total"])))
    return strategies[:8]


def _versioning_plan(contract: dict[str, Any], inventory: dict[str, Any] | None) -> dict[str, Any]:
    if not contract:
        return {"status": "not_analyzed", "versioning_needed": None, "note": "No contract diff supplied."}
    if not contract.get("versioning_needed"):
        return {
            "status": "no_new_version_required",
            "versioning_needed": False,
            "note": "No breaking contract change detected; do not add API versioning bureaucracy for an additive change. Still run contract tests.",
            "compatibility_adapters": contract.get("adapter_plan") or [],
        }
    return {
        "status": "compatibility_layer_required",
        "versioning_needed": True,
        "recommended": "Preserve the old contract through explicit version detection and adapters to a canonical DTO; add /api/v2 only if the old contract must remain public long-term.",
        "version_detection": ["URL path version (/api/v1 vs /api/v2) when public versioning is required", "or Accept/Content-Type media type / version header when URL stability is required", "explicit version field only if existing clients already send it"],
        "adapter_pipeline": [
            "Detect contract version at the API boundary; never scatter version branches in domain services.",
            "Validate the request with the version-specific schema/serializer.",
            "Transform legacy request JSON into a canonical internal DTO (map renames, enum aliases, defaults, explicit type conversions).",
            "Execute version-independent domain logic and persistence.",
            "Transform canonical output back to the version-specific response contract if legacy clients still consume the old shape.",
        ],
        "adapter_mappings": contract.get("adapter_plan") or [],
        "version_inventory": ((inventory or {}).get("api_contracts") or {}).get("version_tags") or [],
        "compatibility_matrix": contract.get("compatibility_matrix") or {},
        "deprecation_rule": "Keep legacy contract support until usage evidence is zero, sunset is announced, and removal prerequisites are verified.",
        "note": "Contract adapters avoid duplicating business logic; tests must exercise both old and new contracts.",
    }


def _release_deployment_plan(inventory: dict[str, Any], *, needs_compatibility: bool) -> dict[str, Any]:
    deployment = inventory.get("deployment") or {}
    caps = deployment.get("capabilities") or {}
    topology = deployment.get("topology") or "unknown"
    flags = deployment.get("feature_flags") or []
    if needs_compatibility:
        if caps.get("rolling", {}).get("feasible") or caps.get("blue_green", {}).get("feasible") or caps.get("canary", {}).get("feasible"):
            if caps.get("canary", {}).get("feasible"):
                strategy = "canary_or_rolling_with_backward_compatible_schema"
            elif caps.get("blue_green", {}).get("feasible"):
                strategy = "blue_green_with_compatible_schema"
            else:
                strategy = "rolling_deployment"
        else:
            strategy = "staged_maintenance_window"
    else:
        strategy = "standard_deployment_after_checks" if topology not in {"unknown"} else "verify_deployment_path"
    feasible = []
    for name in ("rolling", "blue_green", "canary"):
        cap = caps.get(name) or {}
        if cap.get("feasible"):
            feasible.append(name)
    feature_flag = None
    if flags:
        feature_flag = {"strategy": "feature_flag_first", "discovered_flags": [item["name"] for item in flags[:8]], "note": "Deploy behind an existing/added flag only if the flag covers the changed behavior; flags do not replace DB migration safety."}
    return {
        "topology": topology,
        "multi_instance": bool(deployment.get("multi_instance")),
        "zero_downtime_feasible": bool(deployment.get("zero_downtime_evidence")),
        "recommended_strategy": strategy,
        "feasible_strategies": feasible,
        "feature_flag_plan": feature_flag,
        "constraints": [
            f"Infrastructure evidence indicates `{topology}`; strategies without repository evidence are not recommended." if topology in {"shared_hosting", "single_instance_or_unknown", "container_single_or_unknown", "unknown"} else f"Topology `{topology}` supports {', '.join(feasible) or 'no verified zero-downtime strategy'}.",
            "Never claim zero-downtime deployment without concrete load-balancer/replica/orchestrator evidence and runtime validation.",
            "Schema changes must be compatible with both old and new application versions during rolling/blue-green/canary transitions.",
        ],
        "rollback_switch": "Keep previous application version deployable and able to run against the expanded schema until contract phase is complete."
        if topology != "shared_hosting" else "Keep a tested backup + previous package available; expect a short maintenance rollback window.",
        "requires_verification": True,
        "evidence": deployment.get("evidence") or [],
    }


def _verification_plan(project: Path, inventory: dict[str, Any], *, contract: dict[str, Any] | None, schema: dict[str, Any] | None, deployment_plan: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(name: str, why: str, *, required: bool = True, status: str = "not_run", command: str = "") -> None:
        checks.append({"name": name, "why": why, "required": required, "status": status, "command": command, "evidence": None})

    if contract:
        add("contract_compatibility_tests", "Exercise every old/new request and response contract, adapter mapping, default fill, enum mapping and error shape.", command="contract tests for both v1/old and new contracts")
    if schema and schema.get("migration_count"):
        add("migration_rehearsal_on_restore_copy", "Run the migration on a production-size copy/restored backup, measure duration/locks and verify row counts/checksums.", command="migrate on staging/copy; never first on production")
        add("migration_rollback_or_forward_fix_drill", "Prove the documented rollback/forward-fix procedure and data integrity checks on the copy.")
    active_clients = [client for client in inventory.get("clients") or [] if client.get("kind") in {"mobile_client", "web_client", "desktop_client", "documented_consumer"}]
    if contract and contract.get("breaking_count") and active_clients:
        add("cross_version_client_regression", f"Run discovered legacy client versions ({', '.join(str(c.get('name')) for c in active_clients[:4])}) against the new backend through adapter/versioning.", command="real old-client + new-backend integration tests")
    add("regression_test_suite", "Run the project's existing test suite and relevant integration/e2e checks after adapter/migration changes.", command="project test command discovered by verify --auto-discover")
    if contract:
        add("api_contract_and_monitoring", "Verify contract/schema snapshots in CI and monitor legacy version usage before any removal.")
    if deployment_plan.get("recommended_strategy") == "staged_maintenance_window":
        add("backup_restore_verification", "Take a consistent backup and verify restoration before maintenance-window release.")
    return {
        "ok": True,
        "checks": checks,
        "executed": False,
        "claims_runtime_verified": False,
        "note": "Plan only; the runtime does not run browser/DB/contract tests automatically. Execute checks and attach fresh evidence before release.",
    }


def _rollback_plan(inventory: dict[str, Any], schema: dict[str, Any] | None, contract: dict[str, Any] | None, deployment_plan: dict[str, Any], *, backup_verified: bool) -> dict[str, Any]:
    schema = schema or {}
    schema_rollback = schema.get("rollback") or {}
    breaking = bool(contract and contract.get("breaking_count"))
    data_ops = [item for item in schema.get("operations") or [] if item.get("data_loss") or item.get("class") == "data_migration"]
    irreversible = [item for item in schema.get("operations") or [] if not item.get("reversible", True) or item.get("data_loss")]
    return {
        "code_rollback": {
            "possible": True if not irreversible else "conditional_on_schema_compatibility",
            "requirements": [
                "Previous application package/container image remains deployable.",
                "Database schema remains backward-compatible with the previous application version (Expand phase)." if not irreversible else "Previous code must tolerate the expanded schema; an already contracted/dropped column cannot be assumed usable.",
                "Traffic switch/feature flag can route back without data loss." if not deployment_plan.get("recommended_strategy") == "staged_maintenance_window" else "Previous package and backup are ready for a maintenance rollback.",
            ],
            "post_recovery_checks": ["health/smoke checks", "error-rate/latency monitoring", "data integrity spot checks", "legacy-client smoke test"],
        },
        "database_rollback": {
            "possible": False if irreversible else True,
            "strategy": "do_not_reverse_data_changes_blindly; prefer forward-compatible corrective migration" if irreversible or data_ops else "revert additive DDL in a controlled migration or leave harmless expanded schema in place",
            "irreversible_operations": schema_rollback.get("irreversible_operations") or [],
            "backup_verified": bool(backup_verified),
            "restore_tested": bool(schema_rollback.get("backup", {}).get("restore_tested", False)),
        },
        "external_side_effects": {
            "kinds": [item["kind"] for item in inventory.get("external_integrations") or []],
            "rule": "External webhooks/payments/queues may have already acted; rollback must reconcile or compensate them explicitly rather than assuming reversibility.",
        },
        "data_rollback": schema_rollback.get("data_rollback") or ("forward_fix_preferred" if irreversible else "possible_with_backup"),
        "trigger_conditions": [
            "Smoke/health check failure after release", "contract error rate increase", "migration/backfill integrity mismatch", "elevated 5xx or latency after traffic switch",
        ],
        "rollback_verdict": "NOT_VERIFIED" if not backup_verified or irreversible or breaking else "CODE_ROLLBACK_PLAN_READY_BUT_BACKUP_AND_RESTORE_UNVERIFIED",
        "never_claim": "Code rollback and database rollback are not the same operation; do not claim rollback is safe without schema compatibility and restore evidence.",
        "note": "No production command is run by ERE.",
    }


def _deprecation_plan(inventory: dict[str, Any], contract: dict[str, Any] | None, request: str) -> dict[str, Any]:
    api_versions = ((inventory.get("api_contracts") or {}).get("version_tags") or [])
    items: list[dict[str, Any]] = []
    if len(api_versions) > 1 or (contract and contract.get("versioning_needed")):
        items.append({"target": "legacy_api_contract", "current_versions": api_versions, "lifecycle": "ACTIVE" if not contract else "DEPRECATED", "replacement": "versioned adapter/current contract", "sunset_date": None, "affected_consumers": [row["client"] for row in ((contract or {}).get("compatibility_matrix") or {}).get("rows", []) if row.get("compatibility") != "compatible_or_review"], "removal_prerequisites": ["replacement deployed and documented", "consumer usage evidence shows zero legacy calls", "sunset date announced/passed", "explicit removal approval", "regression/contract tests green"]})
    for op in (inventory.get("schema") or {}).get("migrations") or []:
        for item in op.get("operations") or []:
            if item.get("op") in {"RemoveField", "DeleteModel", "DROP_COLUMN", "DROP_TABLE"}:
                items.append({"target": f"schema:{item.get('field') or item.get('column') or item.get('model') or item.get('table') or 'object'}", "source": op["file"], "lifecycle": "ACTIVE", "replacement": "new structure (must be expanded and verified first)", "sunset_date": None, "removal_prerequisites": ["usage evidence zero", "backup restore verified", "adapter/old client removed", "explicit approval"]})
    return {
        "ok": True,
        "items": items,
        "states": list(DEPRECATION_STATES),
        "policy": "ACTIVE -> DEPRECATED -> MIGRATION_PERIOD -> RETIRED; removal requires sunset date passed, zero active usage evidence, replacement and explicit approval. ERE never deletes legacy fields/APIs automatically.",
        "tracked_fields": ["reason", "replacement", "affected_consumers", "sunset_date", "usage_evidence", "removal_prerequisites"],
        "suggested_request": request,
    }


def _feature_lifecycle(inventory: dict[str, Any]) -> dict[str, Any]:
    flags = inventory.get("feature_flags") or []
    return {
        "ok": True,
        "flags": [{"name": item["name"], "file": item["file"], "line": item["line"], "status": "active_or_discovered", "removal_requires": ["disabled rollout verified", "no remaining references/usage", "dead code cleanup approval"]} for item in flags],
        "count": len(flags),
        "policy": "Deployment and feature activation are distinct; add flags only when the change needs staged rollout/kill switch. Removing a flag is a separate cleanup after zero-usage evidence.",
        "note": "Feature-flag inventory is static; no flag is toggled by ERE.",
    }


def _risk_from(triggers: dict[str, Any], inventory: dict[str, Any], contract: dict[str, Any] | None, schema: dict[str, Any] | None, request: str) -> dict[str, Any]:
    points = 0
    factors: list[str] = []
    level = "LOW"
    if contract:
        breaking = int(contract.get("breaking_count") or 0)
        review = len(contract.get("review_changes") or [])
        if breaking:
            level = "HIGH"
            points += min(60, 25 + breaking * 10)
            factors.append(f"{breaking} breaking contract change(s) require adapter/versioning and consumer tests")
            if contract.get("risk") == "CRITICAL":
                level = "CRITICAL"
                points += 25
                factors.append("financial/auth-related field rename/type change increases data integrity exposure")
        elif review:
            level = "MEDIUM"
            points += 20
            factors.append("semantic contract change needs confirmation before compatibility is claimed")
        else:
            points += 5
            factors.append("contract diff is structurally backward-compatible; runtime tests still required")
    if schema and schema.get("migration_count"):
        srisk = schema.get("risk") or "LOW"
        if srisk == "CRITICAL":
            level = "CRITICAL"
            points += 65
        elif srisk == "HIGH":
            points += 40
            if level not in {"CRITICAL"}:
                level = "HIGH"
        elif srisk == "MEDIUM":
            points += 20
            if level == "LOW":
                level = "MEDIUM"
        if schema.get("destructive_operations"):
            factors.append(f"{len(schema['destructive_operations'])} destructive/breaking migration operation(s) require Expand/Contract and restore testing")
        if schema.get("legacy_dependencies"):
            factors.append(f"{len(schema['legacy_dependencies'])} legacy source reference(s) still touch changed schema objects")
            points += 10
            if level in {"LOW", "MEDIUM"}:
                level = "HIGH"
        if not schema.get("backup_verified"):
            factors.append("backup/restore verification evidence is missing")
    if inventory.get("existing_users_signal") and level in {"HIGH", "CRITICAL"}:
        points += 10
        factors.append("repository evidence mentions existing/live users; preserve compatibility and require explicit authorization")
    deployment = inventory.get("deployment") or {}
    if deployment.get("topology") in {"shared_hosting", "single_instance_or_unknown", "unknown", "container_single_or_unknown"} and (level in {"HIGH", "CRITICAL"} or "release_deployment" in triggers.get("triggers", [])):
        factors.append(f"deployment topology `{deployment.get('topology')}` has no verified zero-downtime strategy; plan a maintenance window or verify infrastructure")
        points += 8
    if contract is None and schema is not None and not schema.get("migration_count") and "api_contract" in triggers.get("triggers", []):
        factors.append("API/schema change was requested but no before/after contract diff or migration files were supplied; breaking impact is unverified")
        if level == "LOW":
            level = "MEDIUM"
        points += 15
    if contract is None and schema is None and triggers.get("triggers"):
        factors.append("No contract diff or migration files were supplied; evolution/breaking impact is unverified")
        points += 10
        if level == "LOW":
            level = "MEDIUM"
    if not factors:
        factors.append("No existing-system compatibility trigger was detected; no release-engineering workflow required")
    return {
        "level": level,
        "points": points,
        "factors": factors,
        "rubric": "Deterministic evidence-based risk level (LOW/MEDIUM/HIGH/CRITICAL); points are a rubric, not a statistical probability.",
    }


def _needs_release_workflow(triggers: dict[str, Any], contract: dict[str, Any] | None, schema: dict[str, Any] | None) -> bool:
    if contract and (contract.get("breaking_count") or contract.get("review_changes") or contract.get("versioning_needed")):
        return True
    if schema and (schema.get("destructive_operations") or schema.get("migration_count")):
        return True
    return bool(triggers.get("apply") and any(name in triggers.get("triggers", []) for name in ("api_contract", "schema_migration", "client_compatibility", "release_deployment", "deprecation_rollback")))


def release_plan(
    project_path: str | Path,
    request: str = "",
    *,
    old_contract: Any = None,
    new_contract: Any = None,
    direction: str = "response",
    schema_name: str = "",
    migration_files: list[str] | None = None,
    backup_verified: bool = False,
    inventory: dict[str, Any] | None = None,
    scanned: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    inv = inventory or build_inventory(project, scanned=scanned)
    seed_files = list(scanned.get("files")) if isinstance(scanned, dict) and scanned.get("files") is not None else None
    triggers = detect_triggers(project, request, files=seed_files)
    contract: dict[str, Any] | None = None
    has_contracts = old_contract not in (None, "") and new_contract not in (None, "")
    if has_contracts:
        contract = analyze_contracts(old_contract, new_contract, project=project, direction=direction, schema_name=schema_name)
    schema: dict[str, Any] | None = None
    request_for_schema = set(triggers.get("request_triggers") or [])
    if migration_files or (triggers.get("apply") and "schema_migration" in request_for_schema):
        schema = analyze_schema(project, migration_files=migration_files, backup_verified=backup_verified, scanned=scanned)
    # If no files were found and only contract was supplied, keep schema None (not a fake "no risk" schema).
    risk = _risk_from(triggers, inv, contract, schema, request)
    workflow_required = _needs_release_workflow(triggers, contract, schema)
    if not workflow_required:
        return {
            "ok": True,
            "domain": "ERE",
            "mode": "plan",
            "project": str(project),
            "request": request,
            "workflow_required": False,
            "skip_reason": "No API contract, schema migration, client compatibility or release/deployment impact was evidenced; avoid release-engineering bureaucracy for a trivial change.",
            "triggers": triggers,
            "risk": {"level": "LOW", "points": 0, "factors": ["No evolution-impact trigger detected."], "rubric": "Deterministic evidence-based risk rubric, not a statistical probability."},
            "inventory": {"summary": inv.get("summary"), "deployment": {"topology": (inv.get("deployment") or {}).get("topology")}},
            "contract_analysis": None,
            "schema_analysis": None,
            "source_modified": False,
            "production_executed": False,
            "generated_at": _now(),
        }
    # If the request implies a contract/schema change but no diff/migration files exist, keep honest unknowns.
    needs_compatibility = bool(contract and contract.get("versioning_needed")) or bool(schema and schema.get("destructive_operations"))
    deployment_plan = _release_deployment_plan(inv, needs_compatibility=needs_compatibility)
    verification = _verification_plan(project, inv, contract=contract, schema=schema, deployment_plan=deployment_plan)
    rollback = _rollback_plan(inv, schema, contract, deployment_plan, backup_verified=backup_verified)
    deprecation = _deprecation_plan(inv, contract, request)
    features = _feature_lifecycle(inv)
    compatibility = contract.get("compatibility_matrix") if contract else compatibility_matrix(inv)
    strategies = alternative_strategies(contract=contract, schema=schema, inventory=inv, request=request)
    versioning = _versioning_plan(contract or {}, inv)
    gates = [
        {"gate": "contract_compatibility_verified", "required": bool(contract), "status": "not_verified", "evidence": None},
        {"gate": "backup_restore_verified", "required": bool(schema and schema.get("migration_count")), "status": "not_verified" if not backup_verified else "caller_supplied_unverified_restore", "evidence": {"backup_verified": backup_verified}},
        {"gate": "migration_rehearsal_passed", "required": bool(schema and schema.get("migration_count")), "status": "not_verified", "evidence": None},
        {"gate": "legacy_client_tests_passed", "required": bool(contract and (contract.get("breaking_count") or (inv.get("clients") or []))), "status": "not_verified", "evidence": None},
        {"gate": "rollback_or_forward_fix_drill_passed", "required": True, "status": "not_verified", "evidence": None},
        {"gate": "post_deploy_health_checks_defined", "required": True, "status": "planned", "evidence": {"checks": ["smoke", "error rate", "latency", "data integrity", "legacy client"]}},
    ]
    artifact_bundle = {
        "change_summary": {"request": request, "triggers": triggers.get("triggers") or [], "contract_changes": len((contract or {}).get("changes") or []), "migration_operations": len((schema or {}).get("operations") or [])},
        "version_inventory": inv.get("versions") or {},
        "compatibility_assessment": {
            "contract_compatibility": contract.get("compatibility") if contract else "not_analyzed_no_contract_diff",
            "schema_reversible": schema.get("reversible_overall") if schema else None,
            "breaking_changes": contract.get("breaking_changes") if contract else [],
            "compatibility_matrix": compatibility,
        },
        "breaking_change_analysis": {
            "status": "analyzed" if contract else "not_analyzed",
            "reason": None if contract else "No before/after contract schemas were supplied. Do not claim compatibility or breaking changes without them.",
            "breaking_changes": (contract or {}).get("breaking_changes") or [],
            "review_changes": (contract or {}).get("review_changes") or [],
            "non_breaking_changes": (contract or {}).get("non_breaking_changes") or [],
        },
        "database_migration_plan": {
            "status": "analyzed" if schema else "not_analyzed_no_migration_files",
            "migrations": (schema or {}).get("migration_files") or [],
            "operations": (schema or {}).get("operations") or [],
            "expand_contract": (schema or {}).get("expand_contract") or [],
            "legacy_code_dependencies": (schema or {}).get("legacy_dependencies") or [],
            "risk": (schema or {}).get("risk") or "UNVERIFIED",
            "executed": False,
        },
        "api_evolution_plan": versioning,
        "deployment_strategy": deployment_plan,
        "verification_plan": verification,
        "rollback_and_recovery": rollback,
        "deprecation_plan": deprecation,
        "feature_lifecycle": features,
        "risk_assessment": risk,
        "alternative_strategies": strategies,
        "release_gates": gates,
    }
    return {
        "ok": True,
        "domain": "ERE",
        "mode": "plan",
        "project": str(project),
        "request": request,
        "workflow_required": True,
        "triggers": triggers,
        "risk": risk,
        "allowed_actions": ["analysis", "planning", "local implementation", "staging verification"],
        "prohibited_without_explicit_approval": ["production migration", "database deletion", "production deployment", "dropping legacy fields", "deprecated API removal", "rollback execution"],
        "inventory": inv,
        "contract_analysis": contract,
        "schema_analysis": schema,
        "compatibility_matrix": compatibility,
        "release_plan": artifact_bundle,
        "alternative_strategies": strategies,
        "release_gates": gates,
        "verification_plan": verification,
        "rollback": rollback,
        "deprecation_plan": deprecation,
        "feature_lifecycle": features,
        "deployment_strategy": deployment_plan,
        "api_evolution_plan": versioning,
        "source_modified": False,
        "production_executed": False,
        "generated_at": _now(),
        "limits": [
            "Static evidence only; no migrations, deployments, rollback or production calls are executed.",
            "Compatibility with real clients is verified only by real cross-version/contract/runtime tests.",
            "Unknown client versions/consumers and infrastructure capabilities remain labeled unknown.",
            "Risk points/levels use an explicit rubric, not statistical probability.",
        ],
    }


def _deprecation_path(project: Path) -> Path:
    return safe_project_state_path(project, "ere", "deprecations.json")


def _load_deprecations(project: Path) -> dict[str, Any]:
    path = _deprecation_path(project)
    if not path.is_file():
        return {"schema": "neuroforge-ere-deprecations/v1", "items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"schema": "neuroforge-ere-deprecations/v1", "items": []}
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return {"schema": "neuroforge-ere-deprecations/v1", "items": []}
    return data


def _save_deprecations(project: Path, data: dict[str, Any]) -> str:
    path = _deprecation_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def manage_deprecation(project_path: str | Path, action: str = "list", *, item_id: str = "", data: dict[str, Any] | None = None, as_of: str | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    store = _load_deprecations(project)
    items: list[dict[str, Any]] = store["items"]
    action = str(action or "list").lower()
    payload = dict(data or {})
    today = as_of or date.today().isoformat()
    if action == "list":
        return {"ok": True, "domain": "ERE", "items": items, "count": len(items), "policy": "No legacy API/schema/feature is removed automatically."}
    if action == "create":
        target = _norm(str(payload.get("target") or ""))
        if not target:
            raise ValueError("Deprecation target is required (API version, endpoint, field, feature or integration).")
        existing = next((item for item in items if item.get("id") == payload.get("id") or item.get("target") == target), None)
        if existing:
            raise ValueError(f"Deprecation target already exists: {target}")
        item = {
            "id": str(payload.get("id") or f"dep-{len(items) + 1}"),
            "target": target,
            "kind": str(payload.get("kind") or "api_contract"),
            "reason": str(payload.get("reason") or ""),
            "replacement": str(payload.get("replacement") or ""),
            "affected_consumers": list(payload.get("affected_consumers") or []),
            "sunset_date": str(payload.get("sunset_date") or ""),
            "usage_evidence": list(payload.get("usage_evidence") or []),
            "removal_prerequisites": list(payload.get("removal_prerequisites") or ["replacement documented", "usage evidence zero", "sunset date passed", "explicit removal approval"]),
            "lifecycle": "DEPRECATED" if payload.get("reason") or payload.get("replacement") else "ACTIVE",
            "removed": False,
            "created_at": _now(),
            "updated_at": _now(),
        }
        items.append(item)
        saved = _save_deprecations(project, store)
        return {"ok": True, "domain": "ERE", "item": item, "saved": saved}
    item = next((entry for entry in items if entry.get("id") == item_id), None)
    if not item:
        raise KeyError(f"Deprecation item not found: {item_id}")
    if action == "update":
        for key in ("reason", "replacement", "sunset_date", "affected_consumers", "removal_prerequisites"):
            if key in payload:
                item[key] = payload[key]
        item["updated_at"] = _now()
        saved = _save_deprecations(project, store)
        return {"ok": True, "domain": "ERE", "item": item, "saved": saved}
    if action == "usage":
        active_usage = payload.get("active_usage")
        try:
            active_usage = int(active_usage)
        except (TypeError, ValueError) as exc:
            raise ValueError("active_usage must be an integer count from a real usage source.") from exc
        evidence = {"observed_at": str(payload.get("observed_at") or _now()), "active_usage": max(0, active_usage), "source": str(payload.get("source") or "caller_supplied_usage_evidence"), "note": str(payload.get("note") or "")}
        item.setdefault("usage_evidence", []).append(evidence)
        item["updated_at"] = _now()
        saved = _save_deprecations(project, store)
        return {"ok": True, "domain": "ERE", "item": item, "saved": saved}
    if action == "assess":
        blockers: list[str] = []
        if item.get("lifecycle") == "RETIRED":
            blockers.append("item is already retired")
        if not item.get("replacement"):
            blockers.append("replacement is not documented")
        if not item.get("sunset_date") or str(item.get("sunset_date")) > today:
            blockers.append(f"sunset date has not passed (today={today}, sunset={item.get('sunset_date') or 'unset'})")
        evidence_rows = [entry for entry in item.get("usage_evidence") or [] if isinstance(entry, dict)]
        if not evidence_rows:
            blockers.append("no usage evidence recorded")
        elif int(evidence_rows[-1].get("active_usage") or 0) > 0:
            blockers.append(f"latest usage evidence still shows {evidence_rows[-1].get('active_usage')} active consumer(s)")
        elif any(int(entry.get("active_usage") or 0) == 0 for entry in evidence_rows[:-1]) and int(evidence_rows[-1].get("active_usage") or 0) != 0:
            blockers.append("latest usage is not zero")
        if payload.get("explicit_approval") is not True:
            blockers.append("explicit removal approval is missing")
        ready = not blockers
        return {"ok": True, "domain": "ERE", "item": item, "ready_to_retire": ready, "blockers": blockers, "assessed_as_of": today, "note": "Advisory only; ERE never removes code/fields automatically."}
    if action == "transition":
        to_state = str(payload.get("to_state") or "").upper()
        if to_state not in DEPRECATION_STATES:
            raise ValueError(f"to_state must be one of {DEPRECATION_STATES}")
        order = {state: index for index, state in enumerate(DEPRECATION_STATES)}
        if order[to_state] < order.get(str(item.get("lifecycle")), 0):
            raise ValueError("Deprecation lifecycle cannot move backwards without creating a new record.")
        if to_state in {"MIGRATION_PERIOD", "RETIRED"} and not item.get("replacement"):
            return {"ok": False, "domain": "ERE", "error": "replacement is required before MIGRATION_PERIOD/RETIRED", "item": item}
        if to_state == "RETIRED":
            assessment = manage_deprecation(project, "assess", item_id=item_id, data=payload, as_of=today)
            if not assessment.get("ready_to_retire"):
                return {"ok": False, "domain": "ERE", "error": "retirement prerequisites are not met", "blockers": assessment["blockers"], "item": item}
            item["retired_at"] = _now()
        item["lifecycle"] = to_state
        item["updated_at"] = _now()
        saved = _save_deprecations(project, store)
        return {"ok": True, "domain": "ERE", "item": item, "saved": saved}
    raise ValueError(f"Unsupported deprecation action: {action}")


def _artifact_markdown(bundle: dict[str, Any]) -> dict[str, str]:
    inv = bundle.get("inventory") or {"versions": {}, "summary": {}, "schema": {}, "deployment": {}, "unknowns": []}
    risk = bundle.get("risk") or {"level": "LOW", "points": 0, "factors": []}
    deployment = bundle.get("deployment_strategy") or {}
    strategies = bundle.get("alternative_strategies") or []
    checks = bundle.get("verification_plan") or {}
    rollback = bundle.get("rollback") or {}
    dep = bundle.get("deprecation_plan") or {}
    features = bundle.get("feature_lifecycle") or {}

    def bullets(items: list[Any], empty: str = "_None detected._") -> str:
        if not items:
            return empty
        return "\n".join(f"- {item}" for item in items[:40])

    version_lines = [
        f"- Application version: `{inv['versions'].get('application_version')}`",
        f"- API contract versions: `{', '.join(inv['versions'].get('api_contract_versions') or [])}`",
        f"- Schema migrations: {inv['summary'].get('schema_migrations')} ({len(inv['schema'].get('schema_versions') or [])} named)",
        f"- Clients discovered: {inv['summary'].get('discovered_clients')}",
        f"- Deployment topology: `{inv['deployment'].get('topology')}` (multi-instance={inv['deployment'].get('multi_instance')}, zero-downtime evidence={inv['deployment'].get('zero_downtime_evidence')})",
        f"- Feature flags discovered: {inv['summary'].get('feature_flags_discovered')}",
        f"- Existing-user evidence references: {inv['summary'].get('existing_user_evidence')}",
    ]
    matrix_rows = ["| Client | Version | API contract | Backend | Compatibility | Basis |", "|---|---|---|---|---|---|"]
    for row in (bundle.get("compatibility_matrix") or {}).get("rows") or []:
        matrix_rows.append(f"| {row.get('client')} | {row.get('client_version')} | {row.get('api_contract')} | {row.get('backend')} | {row.get('compatibility')} | {row.get('basis')} |")
    contract_rows = ["| Change | Path | Classification | Severity | Reason |", "|---|---|---|---|---|"]
    for change in ((bundle.get("contract_analysis") or {}).get("changes") or []):
        contract_rows.append(f"| {change['kind']} | `{change['path']}` | {change['classification']} | {change['severity']} | {change['reason']} |")
    schema_rows = ["| Migration | Operation | Target | Risk | Reversible | Reason |", "|---|---|---|---|---|---|"]
    for op in ((bundle.get("schema_analysis") or {}).get("operations") or []):
        target = op.get("field") or op.get("column") or op.get("model") or op.get("table") or ""
        schema_rows.append(f"| {op.get('file')} | {op.get('op')} | {target} | {op.get('risk')} | {op.get('reversible')} | {op.get('reason', '')} |")
    strategy_lines = "\n".join(f"- **{item['strategy']}** (selected={item['selected']}, feasible={item['feasible']}): {item['summary']} Tradeoff: {item['tradeoffs']}" for item in strategies[:8]) or "_No alternative strategies needed._"
    gate_lines = "\n".join(f"- `{gate['gate']}`: required={gate['required']}, status={gate['status']}" for gate in bundle.get("release_gates") or [])
    verify_lines = "\n".join(f"- `{check['name']}`: {check['why']} (status: {check['status']})" for check in checks.get("checks") or [])
    return {
        "VERSION_INVENTORY.md": "# Version Inventory\n\n" + "\n".join(version_lines) + "\n\n## Unknowns\n" + bullets(inv.get("unknowns") or []) + "\n",
        "COMPATIBILITY_MATRIX.md": "# Compatibility Matrix\n\n" + "\n".join(matrix_rows) + "\n\n" + ("\n".join(matrix_rows) if False else bullets((bundle.get("compatibility_matrix") or {}).get("unknown_consumers") or [], "_No unknown consumer rows._")) + "\n",
        "BREAKING_CHANGE_ANALYSIS.md": "# Breaking Change Analysis\n\n" + (f"- Contract compatibility: **{(bundle.get('contract_analysis') or {}).get('compatibility', 'not_analyzed')}**\n- Versioning needed: **{(bundle.get('contract_analysis') or {}).get('versioning_needed')}**\n\n" + "\n".join(contract_rows) if bundle.get("contract_analysis") else "- No before/after contract schemas were supplied; compatibility is not claimed.\n") + "\n",
        "MIGRATION_PLAN.md": "# Database Migration Plan\n\n" + (f"- Schema risk: **{(bundle.get('schema_analysis') or {}).get('risk')}**\n- Reversible overall: **{(bundle.get('schema_analysis') or {}).get('reversible_overall')}**\n- Executed: false\n\n" + "\n".join(schema_rows) + "\n\n## Expand / Contract\n" + ("\n".join(f"- For `{step['for_operation']}`: " + " -> ".join(f"{s['stage']}: {s['action']}" for s in step["steps"]) for step in (bundle.get("schema_analysis") or {}).get("expand_contract") or []) or "_No destructive migration detected._") if bundle.get("schema_analysis") else "- No migration files were supplied/discovered; migration risk is unverified.\n") + "\n",
        "RELEASE_PLAN.md": f"# Release Plan\n\n- Request: {bundle.get('request') or ''}\n- Domain: ERE\n- Risk: **{risk['level']}**\n- Triggers: {', '.join((bundle.get('triggers') or {}).get('triggers') or []) or 'none'}\n- Source modified: false; production executed: false\n\n## Risk factors\n" + bullets(risk.get("factors") or []) + "\n\n## Recommended deployment\n" + f"- Strategy: **{deployment.get('recommended_strategy', 'not_selected')}**\n- Topology: `{deployment.get('topology', 'unknown')}`\n- Zero-downtime feasible: **{deployment.get('zero_downtime_feasible', False)}**\n" + bullets(deployment.get("constraints") or []) + "\n\n## Alternative strategies\n" + strategy_lines + "\n\n## Release gates\n" + gate_lines + "\n",
        "ROLLBACK_PLAN.md": "# Rollback & Recovery Plan\n\n" + f"- Code rollback: `{rollback.get('code_rollback', {}).get('possible')}`\n- Database rollback: `{rollback.get('database_rollback', {}).get('possible')}` ({rollback.get('database_rollback', {}).get('strategy')})\n- Data rollback: `{rollback.get('data_rollback')}`\n- Verdict: **{rollback.get('rollback_verdict')}**\n\n## Trigger conditions\n" + bullets(rollback.get("trigger_conditions") or []) + "\n\n## External side effects\n" + bullets((rollback.get("external_side_effects") or {}).get("kinds") or []) + "\n\n" + (rollback.get("never_claim") or "") + "\n",
        "DEPRECATION_PLAN.md": "# Deprecation Plan\n\n" + (dep.get("policy") or "") + "\n\n" + bullets([f"{item['target']} — lifecycle={item['lifecycle']}, replacement={item.get('replacement') or 'unset'}, sunset={item.get('sunset_date') or 'unset'}" for item in dep.get("items") or []], "_No deprecation candidate detected._") + "\n",
        "FEATURE_LIFECYCLE.md": "# Feature Lifecycle\n\n" + (features.get("policy") or "") + "\n\n" + bullets([f"{item['name']} ({item['file']}:{item['line']}) — {item['status']}" for item in features.get("flags") or []], "_No feature flags discovered._") + "\n",
        "RISK_ASSESSMENT.md": f"# Risk Assessment\n\n- Level: **{risk['level']}**\n- Rubric points: {risk['points']} (not a statistical probability)\n\n## Factors\n" + bullets(risk.get("factors") or []) + "\n",
        "VERIFICATION_PLAN.md": "# Verification Plan\n\n- Executed: false; runtime verified: false\n\n" + verify_lines + "\n",
    }


def write_ere_artifacts(output_dir: str | Path, bundle: dict[str, Any]) -> dict[str, Any]:
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    markdown_map = _artifact_markdown(bundle)
    md_paths: dict[str, str] = {}
    json_paths: dict[str, str] = {}
    payloads = {
        "VERSION_INVENTORY": {"domain": "ERE", "inventory": bundle.get("inventory")},
        "COMPATIBILITY_MATRIX": bundle.get("compatibility_matrix"),
        "BREAKING_CHANGE_ANALYSIS": bundle.get("contract_analysis") or (bundle.get("release_plan") or {}).get("breaking_change_analysis"),
        "MIGRATION_PLAN": bundle.get("schema_analysis") or (bundle.get("release_plan") or {}).get("database_migration_plan"),
        "RELEASE_PLAN": bundle.get("release_plan") or {k: bundle.get(k) for k in ("request", "risk", "triggers", "deployment_strategy", "alternative_strategies", "release_gates", "verification_plan")},
        "ROLLBACK_PLAN": bundle.get("rollback"),
        "DEPRECATION_PLAN": bundle.get("deprecation_plan"),
        "FEATURE_LIFECYCLE": bundle.get("feature_lifecycle"),
        "RISK_ASSESSMENT": bundle.get("risk"),
        "VERIFICATION_PLAN": bundle.get("verification_plan"),
    }
    for name, markdown in markdown_map.items():
        stem = name[:-3]
        md_path = out / name
        json_path = out / f"{stem}.json"
        safe_neuroforge_path(md_path).write_text(markdown.rstrip() + "\n", encoding="utf-8")
        safe_neuroforge_path(json_path).write_text(json.dumps(payloads.get(stem), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        md_paths[stem] = str(md_path)
        json_paths[stem] = str(json_path)
    return {"directory": str(out), "markdown": md_paths, "json": json_paths}


def run_ere(
    project_path: str | Path,
    request: str = "",
    *,
    mode: str = "run",
    old_contract: Any = None,
    new_contract: Any = None,
    direction: str = "response",
    schema_name: str = "",
    migration_files: list[str] | None = None,
    backup_verified: bool = False,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    mode_norm = str(mode or "run").lower()
    if mode_norm not in ERE_MODES:
        raise ValueError(f"Unsupported ERE mode: {mode}. Expected one of {', '.join(ERE_MODES)}.")
    if mode_norm == "inventory":
        bundle = build_inventory(project)
        if output_dir is not None:
            bundle["artifacts"] = write_ere_artifacts(output_dir, {"inventory": bundle, "risk": {"level": "LOW", "points": 0, "factors": []}, "release_plan": {}})
        return bundle
    if mode_norm == "contracts":
        if old_contract in (None, "") or new_contract in (None, ""):
            raise ValueError("contracts mode requires both old and new contract schemas/JSON.")
        contract = analyze_contracts(old_contract, new_contract, project=project, direction=direction, schema_name=schema_name)
        if output_dir is not None:
            inv = build_inventory(project)
            plan = {"workflow_required": bool(contract.get("breaking_count") or contract.get("review_changes")), "contract_analysis": contract, "compatibility_matrix": contract.get("compatibility_matrix"), "inventory": inv}
            artifact_bundle = {
                "inventory": inv,
                "contract_analysis": contract,
                "compatibility_matrix": contract.get("compatibility_matrix"),
                "risk": {"level": contract.get("risk"), "points": 0, "factors": [item["reason"] for item in contract.get("breaking_changes") or []]},
                "release_plan": plan,
                "request": "",
                "triggers": {"triggers": ["api_contract"]},
                "deployment_strategy": _release_deployment_plan(inv, needs_compatibility=bool(contract.get("breaking_count"))),
                "alternative_strategies": contract.get("strategies") or [],
                "release_gates": [],
                "verification_plan": _verification_plan(project, inv, contract=contract, schema=None, deployment_plan={}),
                "rollback": _rollback_plan(inv, None, contract, {}, backup_verified=backup_verified),
                "deprecation_plan": _deprecation_plan(inv, contract, ""),
                "feature_lifecycle": _feature_lifecycle(inv),
            }
            contract["artifacts"] = write_ere_artifacts(output_dir, artifact_bundle)
        return contract
    if mode_norm == "schema":
        schema = analyze_schema(project, migration_files=migration_files, backup_verified=backup_verified)
        if output_dir is not None:
            inv = build_inventory(project)
            plan = {"workflow_required": bool(schema.get("migration_count")), "schema_analysis": schema, "inventory": inv}
            artifact_bundle = {
                "inventory": inv, "schema_analysis": schema, "compatibility_matrix": compatibility_matrix(inv, contract=None),
                "risk": {"level": schema.get("risk"), "points": 0, "factors": schema.get("risk_factors") or []},
                "release_plan": plan, "request": "", "triggers": {"triggers": ["schema_migration"]},
                "deployment_strategy": _release_deployment_plan(inv, needs_compatibility=bool(schema.get("destructive_operations"))),
                "alternative_strategies": alternative_strategies(schema=schema, inventory=inv),
                "release_gates": [], "verification_plan": _verification_plan(project, inv, contract=None, schema=schema, deployment_plan={}),
                "rollback": _rollback_plan(inv, schema, None, {}, backup_verified=backup_verified),
                "deprecation_plan": _deprecation_plan(inv, None, ""), "feature_lifecycle": _feature_lifecycle(inv),
            }
            schema["artifacts"] = write_ere_artifacts(output_dir, artifact_bundle)
        return schema
    if mode_norm == "risk":
        plan = release_plan(project, request, old_contract=old_contract, new_contract=new_contract, direction=direction, schema_name=schema_name, migration_files=migration_files, backup_verified=backup_verified)
        return {"ok": True, "domain": "ERE", "mode": "risk", "project": str(project), "risk": plan.get("risk"), "workflow_required": plan.get("workflow_required"), "triggers": plan.get("triggers"), "contract_breaking": (plan.get("contract_analysis") or {}).get("breaking_count") if plan.get("contract_analysis") else None, "schema_risk": (plan.get("schema_analysis") or {}).get("risk") if plan.get("schema_analysis") else None}
    if mode_norm == "plan":
        pre_triggers = detect_triggers(project, request)
        contract = analyze_contracts(old_contract, new_contract, project=project, direction=direction, schema_name=schema_name) if old_contract not in (None, "") and new_contract not in (None, "") else None
        has_schema_request = bool(migration_files) or ("schema_migration" in (pre_triggers.get("request_triggers") or []))
        schema = analyze_schema(project, migration_files=migration_files, backup_verified=backup_verified) if has_schema_request else None
        plan = release_plan(project, request, old_contract=old_contract, new_contract=new_contract, direction=direction, schema_name=schema_name, migration_files=migration_files, backup_verified=backup_verified)
        if contract is not None and plan.get("contract_analysis") is None:
            plan["contract_analysis"] = contract
        if schema is not None and plan.get("schema_analysis") is None:
            plan["schema_analysis"] = schema
        if output_dir is not None:
            if not plan.get("workflow_required") or "inventory" not in plan or not isinstance(plan.get("inventory"), dict) or "versions" not in plan["inventory"]:
                plan["inventory"] = build_inventory(project)
            plan["artifacts"] = write_ere_artifacts(output_dir, plan)
        return plan
    # run: full evidence bundle with artifacts when output provided.
    plan = release_plan(project, request, old_contract=old_contract, new_contract=new_contract, direction=direction, schema_name=schema_name, migration_files=migration_files, backup_verified=backup_verified)
    if not plan.get("workflow_required") or "inventory" not in plan or not isinstance(plan.get("inventory"), dict) or "versions" not in plan["inventory"]:
        plan["inventory"] = build_inventory(project)
    if output_dir is None:
        output_dir = safe_project_state_path(project, "ere")
    plan["artifacts"] = write_ere_artifacts(output_dir, plan)
    return plan


def quick_impact(project_path: str | Path, changed_files: list[str]) -> dict[str, Any]:
    files = [str(item).replace("\\", "/").lower() for item in changed_files or []]
    relevant = [item for item in files if re.search(r"(^|/)(migrations?/|models?\.py$|serializers?\.py$|schemas?\.py$|openapi|swagger|\.proto$|routes?/|controllers?/|docker-compose|dockerfile|\.github/workflows/)", item)]
    if not relevant:
        return {"relevant": False, "risk": "LOW", "reasons": [], "advisory": "No API/schema/migration/deployment evolution surface in changed files.", "requires_release_plan": False}
    risk = "MEDIUM"
    reasons = []
    if any("migration" in item for item in relevant):
        risk = "HIGH"
        reasons.append("Migration file changed: check Expand/Contract safety, old-code compatibility, backup restore and rehearsal.")
    if any(re.search(r"(serializers?\.py$|schemas?\.py$|openapi|swagger)", item) for item in relevant):
        reasons.append("API contract surface changed: compare before/after JSON schemas, preserve legacy fields with adapters and test old clients.")
        risk = "HIGH" if risk != "CRITICAL" else risk
    if any(re.search(r"(models?\.py$)", item) for item in relevant):
        reasons.append("Model/schema changed: check migration and legacy code references before deploying.")
    if any(re.search(r"(docker-compose|dockerfile|\.github/workflows/)", item) for item in relevant):
        reasons.append("Deployment/release configuration changed: verify deployment strategy feasibility and rollback path.")
    return {"relevant": True, "risk": risk, "reasons": reasons, "advisory": "Run `neuroforge ere plan --project <path> --request <change>` with contract/migration evidence before release.", "requires_release_plan": True}


def planner_advice(project_path: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    files = list(scanned.get("files")) if isinstance(scanned, dict) and scanned.get("files") is not None else None
    triggers = detect_triggers(project if project.is_dir() else None, request, files=files)
    if not triggers.get("apply"):
        return {
            "available": True,
            "domain": "ERE",
            "apply": False,
            "workflow_required": False,
            "risk": "LOW",
            "triggers": triggers.get("triggers") or [],
            "why_not": "No API/schema/client/release compatibility impact was evidenced; avoid unnecessary release workflow.",
            "route_card": "17_evolution_release_engineering/CONTEXT.md",
            "command": "neuroforge ere inventory|contracts|schema|plan|run --project <path> --json",
        }
    project_files = [path for path in _discover_migration_files(project)] if project.is_dir() else []
    return {
        "available": True,
        "domain": "ERE",
        "apply": True,
        "workflow_required": True,
        "risk": "HIGH" if any(name in triggers.get("triggers", []) for name in ("schema_migration", "api_contract")) and triggers.get("change_verb_present") else "MEDIUM",
        "triggers": triggers.get("triggers") or [],
        "trigger_evidence": triggers.get("evidence") or [],
        "migration_files_discovered": len(project_files),
        "likely_impacts": ["API contract/compatibility", "database schema/migration", "client compatibility", "release/deployment strategy", "rollback/recovery"],
        "recommended_action": "Inventory versions, compare contract schemas if changed, analyze migrations, assess risk and produce a release/rollback plan before modifying production-facing behavior.",
        "requires_contract_diff": "api_contract" in (triggers.get("triggers") or []),
        "requires_migration_review": "schema_migration" in (triggers.get("triggers") or []) or bool(project_files),
        "command": "neuroforge ere plan --project <path> --request <request> [--old-contract OLD --new-contract NEW] [--migration-file FILE] --json",
        "integration": {
            "dsi": "Use DSI for external source/architecture context when needed.",
            "pesm": "Apply only the compatible/authorized scope under PESM minimal-change and baseline audit.",
            "aeaf": "If compatibility conflicts with the first design, explore alternative strategies (see ERE alternative_strategies) instead of forcing a destructive change.",
            "pxi": "Preserve product experience and existing user workflows during evolution.",
            "operations": "Consume release_plan/deployment_strategy/rollback_and_recovery; production deployment requires explicit approval.",
        },
        "route_card": "17_evolution_release_engineering/CONTEXT.md",
        "policy": "Analysis/planning only by default. Never run production migrations, destructive schema changes, deployments, rollbacks or legacy removals automatically.",
    }


__all__ = [
    "ERE_MODES",
    "RISK_LEVELS",
    "DEPRECATION_STATES",
    "analyze_contracts",
    "analyze_schema",
    "analyze_sql_text",
    "alternative_strategies",
    "build_inventory",
    "compatibility_matrix",
    "detect_triggers",
    "manage_deprecation",
    "planner_advice",
    "quick_impact",
    "release_plan",
    "run_ere",
    "write_ere_artifacts",
]
