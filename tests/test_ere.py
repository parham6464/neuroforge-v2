from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_evolving_project(root: Path) -> Path:
    _write(root / "package.json", json.dumps({"name": "orders-web", "version": "2.4.0", "dependencies": {"react": "19.0.0", "vite": "6.0.0"}}))
    _write(root / "VERSION", "2.4.0\n")
    _write(root / "README.md", "# Orders Platform\n\nUsed by existing customers in production. Public API v1 and v2. External partners receive webhooks.\n")
    _write(root / "Dockerfile", "FROM python:3.13\nCMD [\"python\", \"manage.py\", \"runserver\"]\n")
    _write(root / "docker-compose.yml", "services:\n  web:\n    build: .\n    environment:\n      ENABLE_NEW_TOTALS: \"true\"\n")
    _write(root / "manage.py", "import os\n")
    _write(root / "orders" / "models.py", "from django.db import models\n\n\nclass Order(models.Model):\n    price = models.IntegerField()\n    status = models.CharField(max_length=20)\n")
    _write(root / "orders" / "serializers.py", "from rest_framework import serializers\n\n\nclass OrderSerializer(serializers.Serializer):\n    price = serializers.IntegerField()\n    user_id = serializers.IntegerField()\n")
    _write(root / "orders" / "api.py", "from django.urls import path\n\nurlpatterns = [path('/api/v1/orders/', lambda r: None), path('/api/v2/orders/', lambda r: None)]\n")
    _write(root / "orders" / "migrations" / "0001_initial.py", "from django.db import migrations, models\n\n\nclass Migration(migrations.Migration):\n    initial = True\n    operations = [migrations.CreateModel(name='Order', fields=[])]\n")
    _write(root / "orders" / "migrations" / "0002_remove_price.py", "from django.db import migrations\n\n\nclass Migration(migrations.Migration):\n    dependencies = [('orders', '0001_initial')]\n    operations = [\n        migrations.AddField(model_name='order', name='total_amount', field=models.IntegerField(null=True)),\n        migrations.RemoveField(model_name='order', name='price'),\n    ]\n")
    _write(root / "mobile" / "pubspec.yaml", "name: orders_mobile\nversion: 1.8.0+18\n")
    _write(root / "web" / "package.json", json.dumps({"name": "orders-web", "version": "1.4.2", "dependencies": {"react": "18.0.0", "vite": "5.0.0"}}))
    _write(root / "orders" / "payments.py", "def notify_partner(url):\n    # webhook callback for payment\nexisting_partner_webhook = True\n    return url\n")
    _write(root / "tests" / "test_orders.py", "def test_total():\n    assert 2 + 3 == 5\n")
    return root


OLD_ORDER_RESPONSE = {
    "type": "object",
    "required": ["id", "price", "status"],
    "properties": {
        "id": {"type": "integer"},
        "price": {"type": "integer"},
        "status": {"type": "string", "enum": ["pending", "paid", "cancelled"]},
        "customer": {
            "type": "object",
            "required": ["id"],
            "properties": {"id": {"type": "integer"}, "email": {"type": "string"}},
        },
    },
}

NEW_ORDER_RESPONSE = {
    "type": "object",
    "required": ["id", "total_amount", "status", "customer"],
    "properties": {
        "id": {"type": "integer"},
        "total_amount": {"type": "integer"},
        "status": {"type": "string", "enum": ["pending", "paid"]},
        "customer": {
            "type": "object",
            "required": ["id"],
            "properties": {"id": {"type": "integer"}, "email": {"type": "string"}, "phone": {"type": "string"}},
        },
        "currency": {"type": "string"},
    },
}


def test_ere_inventory_versions_clients_deployment_and_evidence(tmp_path: Path) -> None:
    from neuroforge import ere

    project = make_evolving_project(tmp_path / "orders")
    inv = ere.build_inventory(project)
    assert inv["ok"] and inv["domain"] == "ERE"
    assert "2.4.0" in inv["summary"]["application_versions"]
    assert {"v1", "v2"} <= set(inv["summary"]["api_contract_versions"])
    assert inv["summary"]["schema_migrations"] == 2
    client_kinds = {item["kind"] for item in inv["clients"]}
    assert {"web_client", "mobile_client"} <= client_kinds
    mobile = next(item for item in inv["clients"] if item["kind"] == "mobile_client")
    assert mobile["version"] == "1.8.0+18" and mobile["evidence"]
    assert inv["deployment"]["topology"] == "docker_compose"
    assert inv["deployment"]["zero_downtime_evidence"] is False
    assert inv["deployment"]["capabilities"]["rolling"]["feasible"] is False
    assert inv["deployment"]["capabilities"]["blue_green"]["feasible"] is False
    assert any(item["name"] == "ENABLE_NEW_TOTALS" for item in inv["feature_flags"])
    assert inv["existing_users_signal"] is True
    assert any(item["kind"] == "webhook" for item in inv["external_integrations"])
    assert inv["source_modified"] is False
    assert "unknown" in " ".join(inv["unknowns"]).lower()


def test_ere_contract_breaking_changes_adapters_and_no_unnecessary_versioning(tmp_path: Path) -> None:
    from neuroforge import ere

    project = make_evolving_project(tmp_path / "orders")
    result = ere.analyze_contracts(OLD_ORDER_RESPONSE, NEW_ORDER_RESPONSE, project=project, direction="response", old_version="v1", new_version="v2")
    kinds = {item["kind"] for item in result["changes"]}
    assert "field_renamed" in kinds and "enum_changed" in kinds
    assert "field_added" in kinds
    assert any(item["path"] == "price" and item["classification"] == "breaking" for item in result["changes"])
    assert any(item["path"] == "status" and item["classification"] == "breaking" for item in result["changes"])
    assert any(item["path"] == "currency" and item["classification"] == "non_breaking" for item in result["changes"])
    assert any(item["path"] == "customer.phone" and item["classification"] == "non_breaking" for item in result["changes"])
    assert result["compatibility"] == "breaking_change" and result["versioning_needed"] is True
    assert result["adapter_plan"] and any(item.get("to") == "total_amount" for item in result["adapter_plan"])
    strategies = result["strategies"]
    selected = [item for item in strategies if item["selected"]]
    assert selected and selected[0]["strategy"] in {"compatibility_adapter_preserve_old_contract", "api_v2_with_legacy_v1_adapter"}
    assert all(item["strategy"] != "hard_cutover_to_new_contract" for item in selected)
    rows = result["compatibility_matrix"]["rows"]
    assert rows and all(row["runtime_verified"] is False for row in rows)
    assert any(row["compatibility"] == "requires_adapter_or_upgrade" for row in rows)

    # Type changes and required request additions are breaking; optional request additions are compatible.
    old = {"type": "object", "properties": {"count": {"type": "integer"}, "mode": {"type": "string"}}, "required": ["count"]}
    new = {"type": "object", "properties": {"count": {"type": "string"}, "mode": {"type": "string"}, "note": {"type": "string"}, "must": {"type": "string"}}, "required": ["count", "must"]}
    req = ere.analyze_contracts(old, new, direction="request")
    kinds = {item["kind"] for item in req["changes"]}
    assert "field_type_changed" in kinds and "required_field_added" in kinds
    assert any(item["path"] == "note" and item["classification"] == "non_breaking" for item in req["changes"])
    assert any(item["path"] == "must" and item["classification"] == "breaking" for item in req["changes"])

    sample_old = {"price": 250000, "user_id": 12}
    sample_new = {"total_amount": 250000, "customer": {"id": 12}}
    inferred = ere.analyze_contracts(sample_old, sample_new, direction="response")
    assert inferred["breaking_count"] >= 1 and inferred["adapter_plan"]

    additive_old = {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}
    additive_new = {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}, "nickname": {"type": "string"}}}
    additive = ere.analyze_contracts(additive_old, additive_new, direction="response")
    assert additive["backward_compatible"] is True
    assert additive["versioning_needed"] is False
    assert additive["recommended_strategy"]["strategy"] == "direct_additive_change_without_version_bump"
    assert additive["recommended_strategy"]["selected"] is True

    semantic_old = {"type": "object", "properties": {"amount": {"type": "integer", "description": "minor units"}}}
    semantic_new = {"type": "object", "properties": {"amount": {"type": "integer", "description": "major currency units"}}}
    semantic = ere.analyze_contracts(semantic_old, semantic_new, direction="response")
    assert any(item["kind"] == "semantic_change" and item["classification"] == "needs_review" for item in semantic["changes"])
    assert semantic["backward_compatible"] is False and semantic["compatibility"] == "needs_review"


def test_ere_schema_migration_analysis_expand_contract_and_unsafe_rollback(tmp_path: Path) -> None:
    from neuroforge import ere

    project = make_evolving_project(tmp_path / "orders")
    schema = ere.analyze_schema(project)
    assert schema["migration_count"] == 2
    ops = {op["op"]: op for op in schema["operations"]}
    assert ops["RemoveField"]["risk"] == "HIGH" and ops["RemoveField"]["data_loss"] is True
    assert ops["AddField"]["class"] == "additive" and ops["AddField"]["risk"] == "LOW"
    assert schema["risk"] == "HIGH"
    assert schema["destructive_operations"]
    assert schema["expand_contract"] and [step["stage"] for step in schema["expand_contract"][0]["steps"]] == ["Expand", "Backfill / dual-write", "Switch", "Verify", "Contract"]
    assert any(dep["token"] == "price" and dep["file"].endswith("models.py") for dep in schema["legacy_dependencies"])
    assert schema["backup_verified"] is False
    assert schema["rollback"]["rollback_verdict"] == "NOT_VERIFIED"
    assert schema["rollback"]["database_rollback"]["possible"] is False
    assert schema["rollback"]["data_rollback"] == "forward_fix_preferred"
    assert schema["migration_executed"] is False and schema["source_modified"] is False

    # Irreversible data migration and destructive SQL.
    sql_dir = tmp_path / "sqlproj"
    _write(sql_dir / "app.py", "def reader():\n    return 'DROP_COLUMN users.legacy_email'\n")
    _write(sql_dir / "migrations" / "001_drop.sql", "ALTER TABLE users DROP COLUMN legacy_email;\nALTER TABLE users ADD COLUMN nickname TEXT;\nCREATE INDEX idx_users_nickname ON users(nickname);\n")
    sql_schema = ere.analyze_schema(sql_dir, migration_files=["migrations/001_drop.sql"], backup_verified=True)
    sql_ops = {op["op"]: op for op in sql_schema["operations"]}
    assert sql_ops["DROP_COLUMN"]["risk"] == "HIGH" and sql_ops["DROP_COLUMN"]["data_loss"] is True
    assert sql_ops["ADD_COLUMN"]["class"] == "additive"
    assert sql_ops["CREATE_INDEX"]["risk"] == "MEDIUM"
    assert sql_schema["legacy_dependencies"], "static references to dropped columns must be detected"
    assert sql_schema["backup_verified"] is True and sql_schema["rollback"]["rollback_verdict"] == "NOT_VERIFIED"

    # Destructive DDL that does not use DROP TABLE must never fall through as low risk.
    truncate = ere.analyze_sql_text("TRUNCATE TABLE public.orders RESTART IDENTITY CASCADE;")
    assert truncate["operations"][0]["op"] == "TRUNCATE_TABLE"
    assert truncate["risk"] == "CRITICAL" and truncate["destructive"] is True and truncate["data_loss"] is True
    assert truncate["reversible"] is False

    drop_database = ere.analyze_sql_text("DROP DATABASE IF EXISTS production;")
    assert drop_database["operations"][0]["op"] == "DROP_DATABASE"
    assert drop_database["risk"] == "CRITICAL" and drop_database["data_loss"] is True

    drop_schema = ere.analyze_sql_text("DROP SCHEMA IF EXISTS tenant_data CASCADE;")
    assert drop_schema["operations"][0]["op"] == "DROP_SCHEMA"
    assert drop_schema["risk"] == "CRITICAL" and drop_schema["data_loss"] is True

    mysql_drop_column = ere.analyze_sql_text("ALTER TABLE users DROP legacy_email;")
    assert mysql_drop_column["operations"][0]["op"] == "DROP_COLUMN"
    assert mysql_drop_column["data_loss"] is True and mysql_drop_column["risk"] == "HIGH"

    mysql_drop_primary = ere.analyze_sql_text("ALTER TABLE users DROP PRIMARY KEY;")
    assert mysql_drop_primary["operations"][0]["op"] == "DROP_CONSTRAINT"
    assert mysql_drop_primary["data_loss"] is False and mysql_drop_primary["risk"] == "MEDIUM"

    mysql_drop_index = ere.analyze_sql_text("ALTER TABLE users DROP INDEX idx_users_email;")
    assert mysql_drop_index["operations"][0]["op"] == "DROP_INDEX"
    assert mysql_drop_index["data_loss"] is False and mysql_drop_index["risk"] == "MEDIUM"

    drop_constraint = ere.analyze_sql_text("ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_total_check;")
    assert drop_constraint["operations"][0]["op"] == "DROP_CONSTRAINT"
    assert drop_constraint["risk"] == "MEDIUM" and drop_constraint["data_loss"] is False

    drop_index = ere.analyze_sql_text("DROP INDEX IF EXISTS idx_orders_created;")
    assert drop_index["operations"][0]["op"] == "DROP_INDEX"
    assert drop_index["risk"] == "MEDIUM" and drop_index["data_loss"] is False

    multi_action_drop = ere.analyze_sql_text(
        "ALTER TABLE users ADD COLUMN nickname TEXT, DROP COLUMN legacy_email, DROP legacy_phone;"
    )
    assert [op["op"] for op in multi_action_drop["operations"]] == ["ADD_COLUMN", "DROP_COLUMN", "DROP_COLUMN"]
    assert {op["column"] for op in multi_action_drop["operations"] if op["op"] == "DROP_COLUMN"} == {"legacy_email", "legacy_phone"}
    assert multi_action_drop["risk"] == "HIGH" and multi_action_drop["destructive"] is True
    assert multi_action_drop["data_loss"] is True and multi_action_drop["reversible"] is False

    drop_view = ere.analyze_sql_text("DROP VIEW IF EXISTS active_orders;")
    assert drop_view["operations"][0]["op"] == "DROP_VIEW"
    assert drop_view["risk"] == "HIGH" and drop_view["data_loss"] is False

    # Other destructive/behavioral DDL must not be mislabeled as harmless OTHER_SQL.
    ddl_cases = (
        ("DROP MATERIALIZED VIEW IF EXISTS public.order_summary;", "DROP_MATERIALIZED_VIEW", "HIGH", False),
        ("DROP SEQUENCE IF EXISTS public.order_number_seq;", "DROP_SEQUENCE", "HIGH", True),
        ("DROP TYPE IF EXISTS public.order_state CASCADE;", "DROP_TYPE", "HIGH", True),
        ("DROP FUNCTION IF EXISTS public.recalculate_total(integer);", "DROP_FUNCTION", "HIGH", False),
        ("DROP PROCEDURE IF EXISTS public.archive_orders();", "DROP_PROCEDURE", "HIGH", False),
        ("DROP TRIGGER IF EXISTS update_orders ON orders;", "DROP_TRIGGER", "HIGH", False),
        ("DROP EVENT IF EXISTS cleanup_orders;", "DROP_EVENT", "HIGH", False),
        ("DROP USER IF EXISTS legacy_app;", "DROP_PRINCIPAL", "HIGH", False),
        ("ALTER TABLE orders DROP PARTITION p2024;", "DROP_PARTITION", "CRITICAL", True),
        ("ALTER TABLE orders TRUNCATE PARTITION p2024;", "TRUNCATE_PARTITION", "CRITICAL", True),
        ("DROP INDEX CONCURRENTLY IF EXISTS idx_orders_created;", "DROP_INDEX", "MEDIUM", False),
        ("DROP OPERATOR IF EXISTS custom_operator;", "DROP_OBJECT", "HIGH", False),
        ("ALTER TABLE orders SET (fillfactor=80);", "UNCLASSIFIED_ALTER", "HIGH", False),
        ("RENAME TABLE orders TO archived_orders;", "RENAME_TABLE", "HIGH", False),
        ("CREATE OR REPLACE VIEW public.order_summary AS SELECT id FROM orders;", "CREATE_OR_REPLACE_OBJECT", "HIGH", False),
        ("GRANT SELECT ON TABLE orders TO app_role;", "PRIVILEGE_CHANGE", "HIGH", False),
        ("REVOKE ALL PRIVILEGES ON TABLE orders FROM app_role;", "PRIVILEGE_CHANGE", "HIGH", False),
        ("CREATE SCHEMA reporting;", "CREATE_OBJECT", "HIGH", False),
        ("CREATE USER app_reader;", "CREATE_OBJECT", "HIGH", False),
        ("CREATE VIEW active_orders AS SELECT id FROM orders;", "CREATE_OBJECT", "MEDIUM", False),
        ("CREATE MATERIALIZED VIEW order_summary AS SELECT id FROM orders;", "CREATE_OBJECT", "MEDIUM", False),
    )
    for statement, expected_op, expected_risk, expected_data_loss in ddl_cases:
        analyzed = ere.analyze_sql_text(statement)
        assert analyzed["operations"][0]["op"] == expected_op, statement
        assert analyzed["risk"] == expected_risk, statement
        assert analyzed["data_loss"] is expected_data_loss, statement


    multiline = ere.analyze_sql_text("-- schema cleanup\n\nTRUNCATE TABLE orders;\n\nDROP VIEW active_orders;")
    assert [op["line"] for op in multiline["operations"]] == [3, 5]

    # Comment markers and semicolons inside quoted literals must not hide later DDL.
    inline_comment_marker = ere.analyze_sql_text(
        "INSERT INTO audit_log(message) VALUES ('-- not a comment'); DROP TABLE users;"
    )
    assert [op["op"] for op in inline_comment_marker["operations"]] == ["DATA_BACKFILL_OR_MUTATION", "DROP_TABLE"]
    assert inline_comment_marker["operations"][1]["line"] == 1
    literal_semicolon = ere.analyze_sql_text(
        "INSERT INTO audit_log(message) VALUES ('text; DROP TABLE ghost; still text');"
    )
    assert len(literal_semicolon["operations"]) == 1
    assert literal_semicolon["operations"][0]["op"] == "DATA_BACKFILL_OR_MUTATION"

    block_comment = ere.analyze_sql_text("/* ignored; DROP TABLE ghost */\nDROP TABLE real;")
    assert len(block_comment["operations"]) == 1
    assert block_comment["operations"][0]["op"] == "DROP_TABLE"
    assert block_comment["operations"][0]["table"] == "real"
    assert block_comment["operations"][0]["line"] == 2

    dollar_quoted_body = ere.analyze_sql_text(
        "DO $body$ BEGIN RAISE NOTICE 'DROP TABLE ghost;'; END $body$;\nDROP TABLE real;"
    )
    assert [op["op"] for op in dollar_quoted_body["operations"]] == ["OTHER_SQL", "DROP_TABLE"]
    assert dollar_quoted_body["operations"][1]["line"] == 2

    quoted_keyword = ere.analyze_sql_text('SELECT "DROP TABLE users" AS label;')
    assert len(quoted_keyword["operations"]) == 1
    assert quoted_keyword["operations"][0]["op"] == "OTHER_SQL"

    rename_column = ere.analyze_sql_text("ALTER TABLE users RENAME COLUMN old_email TO email;")
    assert rename_column["operations"][0]["op"] == "RENAME_COLUMN"
    assert rename_column["operations"][0]["table"] == "users"
    assert rename_column["operations"][0]["column"] == "old_email"
    assert rename_column["operations"][0]["new_column"] == "email"

    django_dir = tmp_path / "django_irreversible"
    _write(django_dir / "migrations" / "0001_data.py", "from django.db import migrations\n\n\ndef forward(apps, schema_editor):\n    pass\n\n\nclass Migration(migrations.Migration):\n    operations = [migrations.RunPython(forward)]\n")
    data_schema = ere.analyze_schema(django_dir)
    assert data_schema["operations"][0]["op"] == "RunPython"
    assert data_schema["operations"][0]["reversible"] is False
    assert data_schema["rollback"]["data_rollback"] == "forward_fix_preferred"

    additive_dir = tmp_path / "additive"
    _write(additive_dir / "migrations" / "0001_add.py", "from django.db import migrations, models\n\n\nclass Migration(migrations.Migration):\n    operations = [migrations.AddField(model_name='order', name='note', field=models.TextField(null=True, default=''))]\n")
    additive = ere.analyze_schema(additive_dir)
    assert additive["risk"] == "LOW" and additive["reversible_overall"] is True
    assert additive["rollback"]["rollback_verdict"] == "NOT_VERIFIED"


def test_ere_release_plan_infrastructure_risk_and_strategy_selection(tmp_path: Path) -> None:
    from neuroforge import ere

    project = make_evolving_project(tmp_path / "orders")
    plan = ere.release_plan(
        project,
        "Change Order API response and run the database migration for existing production customers",
        old_contract=OLD_ORDER_RESPONSE,
        new_contract=NEW_ORDER_RESPONSE,
        direction="response",
        backup_verified=False,
    )
    assert plan["workflow_required"] is True and plan["risk"]["level"] in {"HIGH", "CRITICAL"}
    assert plan["risk"]["rubric"].startswith("Deterministic")
    dep = plan["deployment_strategy"]
    assert dep["recommended_strategy"] == "staged_maintenance_window"
    assert dep["zero_downtime_feasible"] is False
    assert plan["api_evolution_plan"]["versioning_needed"] is True
    assert "canonical" in json.dumps(plan["api_evolution_plan"]).lower()
    assert plan["rollback"]["rollback_verdict"] == "NOT_VERIFIED"
    assert all(gate["status"] != "passed" for gate in plan["release_gates"])
    assert plan["verification_plan"]["executed"] is False and plan["verification_plan"]["checks"]
    assert plan["source_modified"] is False and plan["production_executed"] is False
    assert all(item["status"] == "not_run" for item in plan["verification_plan"]["checks"])

    trivial = ere.release_plan(project, "Change the homepage heading color to blue")
    assert trivial["workflow_required"] is False and trivial["risk"]["level"] == "LOW"
    assert "bureaucracy" in trivial["skip_reason"]

    unknown = ere.release_plan(project, "Add a field to the API response contract")
    assert unknown["workflow_required"] is True
    assert unknown["contract_analysis"] is None
    assert unknown["risk"]["level"] in {"MEDIUM", "HIGH"}
    assert "unverified" in " ".join(unknown["risk"]["factors"]).lower()
    assert unknown["release_plan"]["breaking_change_analysis"]["status"] == "not_analyzed"

    # Kubernetes multi-instance infrastructure unlocks rolling/blue-green; no zero-downtime claim for single compose.
    k8s_dir = tmp_path / "k8s_project"
    _write(k8s_dir / "app.py", "def handler():\n    return {'ok': True}\n")
    _write(k8s_dir / "k8s" / "deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: web\nspec:\n  replicas: 3\n")
    _write(k8s_dir / "k8s" / "service.yaml", "apiVersion: v1\nkind: Service\nmetadata:\n  name: web\nspec:\n  type: LoadBalancer\n")
    inv = ere.build_inventory(k8s_dir)
    assert inv["deployment"]["topology"] == "kubernetes" and inv["deployment"]["multi_instance"] is True
    assert inv["deployment"]["capabilities"]["rolling"]["feasible"] is True
    assert inv["deployment"]["capabilities"]["blue_green"]["feasible"] is True
    kplan = ere.release_plan(k8s_dir, "Release the new API with zero-downtime rollout", old_contract=OLD_ORDER_RESPONSE, new_contract=NEW_ORDER_RESPONSE)
    assert kplan["deployment_strategy"]["zero_downtime_feasible"] is True
    assert kplan["deployment_strategy"]["recommended_strategy"] in {"rolling_deployment", "blue_green_with_compatible_schema"}


def test_ere_deprecation_lifecycle_and_usage_gates(tmp_path: Path) -> None:
    from neuroforge import ere

    project = make_evolving_project(tmp_path / "orders")
    created = ere.manage_deprecation(project, "create", data={
        "target": "GET /api/v1/orders/",
        "kind": "api_endpoint",
        "reason": "Replaced by /api/v2/orders/",
        "replacement": "/api/v2/orders/",
        "affected_consumers": ["mobile 1.8", "external partner"],
        "sunset_date": "2027-01-01",
    })
    item = created["item"]
    assert item["lifecycle"] == "DEPRECATED" and item["removed"] is False
    assert Path(created["saved"]).is_file()
    early = ere.manage_deprecation(project, "assess", item_id=item["id"], as_of="2026-12-24", data={"explicit_approval": True})
    assert early["ready_to_retire"] is False and any("sunset" in blocker for blocker in early["blockers"])
    moved = ere.manage_deprecation(project, "transition", item_id=item["id"], data={"to_state": "MIGRATION_PERIOD"})
    assert moved["ok"] is True and moved["item"]["lifecycle"] == "MIGRATION_PERIOD"
    ere.manage_deprecation(project, "usage", item_id=item["id"], data={"active_usage": 12, "source": "gateway metrics"})
    in_use = ere.manage_deprecation(project, "assess", item_id=item["id"], as_of="2027-02-01", data={"explicit_approval": True})
    assert in_use["ready_to_retire"] is False and any("still shows 12" in blocker for blocker in in_use["blockers"])
    ere.manage_deprecation(project, "usage", item_id=item["id"], data={"active_usage": 0, "source": "gateway metrics"})
    no_approval = ere.manage_deprecation(project, "assess", item_id=item["id"], as_of="2027-02-01", data={"explicit_approval": False})
    assert no_approval["ready_to_retire"] is False and any("approval" in blocker for blocker in no_approval["blockers"])
    blocked = ere.manage_deprecation(project, "transition", item_id=item["id"], data={"to_state": "RETIRED", "explicit_approval": False}, as_of="2027-02-01")
    assert blocked["ok"] is False and "blockers" in blocked
    retired = ere.manage_deprecation(project, "transition", item_id=item["id"], data={"to_state": "RETIRED", "explicit_approval": True}, as_of="2027-02-01")
    assert retired["ok"] is True and retired["item"]["lifecycle"] == "RETIRED" and retired["item"]["removed"] is False
    listed = ere.manage_deprecation(project, "list")
    assert listed["count"] == 1 and listed["items"][0]["target"] == "GET /api/v1/orders/"
    # The project source files are untouched; only .neuroforge/ere/deprecations.json is written.
    assert (project / ".neuroforge" / "ere" / "deprecations.json").is_file()
    assert "/api/v1/orders/" in (project / "orders" / "api.py").read_text(encoding="utf-8")


def test_ere_run_artifacts_cli_plan_and_impact_integration(tmp_path: Path) -> None:
    from neuroforge import ere
    from neuroforge.impact import analyze_impact
    from neuroforge.planner import build_plan

    project = make_evolving_project(tmp_path / "orders")
    old_path = tmp_path / "old.json"
    new_path = tmp_path / "new.json"
    old_path.write_text(json.dumps(OLD_ORDER_RESPONSE), encoding="utf-8")
    new_path.write_text(json.dumps(NEW_ORDER_RESPONSE), encoding="utf-8")

    inventory = ere.build_inventory(project)
    plan = build_plan(project, "Change Order API JSON response fields and run the database migration safely for existing clients")
    assert any(step["map"] == "NF-18" for step in plan["blueprint"]["steps"])
    assert plan["ere"]["available"] is True and plan["ere"]["apply"] is True
    assert plan["ere"]["triggers"]
    trivial = build_plan(project, "Change the dashboard button text color", mode="full_engineering")
    assert trivial["ere"]["apply"] is False
    assert all(step["map"] != "NF-18" for step in trivial["blueprint"]["steps"])
    assert "ere" in plan and inventory["summary"]["schema_migrations"] == 2

    impact = analyze_impact(project, ["orders/models.py", "orders/api.py"])
    assert impact["ok"] and "evolution_impact" in impact
    assert impact["evolution_impact"]["relevant"] is True
    assert impact["evolution_impact"]["risk"] in {"HIGH", "MEDIUM"}
    plain_impact = analyze_impact(project, ["orders/payments.py"])
    assert plain_impact["evolution_impact"]["relevant"] is False

    run = ere.run_ere(
        project,
        "Release new Order API with compatibility adapter and migration plan",
        old_contract=old_path,
        new_contract=new_path,
        backup_verified=False,
        output_dir=str(tmp_path / "ere-out"),
    )
    assert run["ok"] and run["domain"] == "ERE" and run["workflow_required"] is True
    artifacts = run["artifacts"]
    expected = {"VERSION_INVENTORY", "COMPATIBILITY_MATRIX", "BREAKING_CHANGE_ANALYSIS", "MIGRATION_PLAN", "RELEASE_PLAN", "ROLLBACK_PLAN", "DEPRECATION_PLAN", "FEATURE_LIFECYCLE", "RISK_ASSESSMENT", "VERIFICATION_PLAN"}
    assert expected <= set(artifacts["markdown"]) and expected <= set(artifacts["json"])
    for path in artifacts["markdown"].values():
        assert Path(path).is_file() and Path(path).read_text(encoding="utf-8").strip()
    release_md = Path(artifacts["markdown"]["RELEASE_PLAN"]).read_text(encoding="utf-8")
    assert "staged_maintenance_window" in release_md and "Source modified: false" in release_md
    rollback_md = Path(artifacts["markdown"]["ROLLBACK_PLAN"]).read_text(encoding="utf-8")
    assert "NOT_VERIFIED" in rollback_md and "not the same operation" in rollback_md

    cli_inv = run_cli(["ere", "inventory", "--project", str(project), "--json"])
    assert cli_inv.returncode == 0, cli_inv.stderr.decode("utf-8", "replace")
    payload = json.loads(cli_inv.stdout.decode("utf-8"))
    assert payload["domain"] == "ERE" and payload["summary"]["schema_migrations"] == 2
    cli_contracts = run_cli(["ere", "contracts", "--project", str(project), "--old-contract", str(old_path), "--new-contract", str(new_path), "--json"])
    assert cli_contracts.returncode == 0, cli_contracts.stderr.decode("utf-8", "replace")
    cdata = json.loads(cli_contracts.stdout.decode("utf-8"))
    assert cdata["compatibility"] == "breaking_change" and cdata["versioning_needed"] is True
    cli_plan = run_cli(["ere", "plan", "--project", str(project), "--request", "Update public API and database schema for legacy clients", "--old-contract", str(old_path), "--new-contract", str(new_path), "--json"])
    assert cli_plan.returncode == 0, cli_plan.stderr.decode("utf-8", "replace")
    pdata = json.loads(cli_plan.stdout.decode("utf-8"))
    assert pdata["workflow_required"] is True and pdata["release_gates"]
    cli_schema = run_cli(["ere", "schema", "--project", str(project), "--json"])
    assert cli_schema.returncode == 0
    sdata = json.loads(cli_schema.stdout.decode("utf-8"))
    assert sdata["risk"] == "HIGH" and sdata["expand_contract"]

    from neuroforge.mcp import TOOL_SCHEMAS, call_tool

    assert "ere" in TOOL_SCHEMAS
    mcp_inventory = call_tool("ere", {"action": "inventory", "project": str(project)}, str(project))
    assert mcp_inventory["domain"] == "ERE" and mcp_inventory["summary"]["schema_migrations"] == 2
    mcp_contracts = call_tool(
        "ere",
        {"action": "contracts", "project": str(project), "old_contract": OLD_ORDER_RESPONSE, "new_contract": NEW_ORDER_RESPONSE, "direction": "response"},
        str(project),
    )
    assert mcp_contracts["breaking_count"] >= 1 and mcp_contracts["versioning_needed"] is True
    caps = json.loads(run_cli(["capabilities", "--json"]).stdout.decode("utf-8"))
    assert any(item["command"] == "ere" for item in caps["native_commands"])


def test_ere_explicit_migration_paths_cannot_escape_project(tmp_path: Path) -> None:
    from neuroforge import ere
    project = tmp_path / "migration-project"
    (project / "migrations").mkdir(parents=True)
    outside = tmp_path / "outside.sql"
    outside.write_text("DROP TABLE production_accounts;", encoding="utf-8")

    direct = ere.analyze_schema(project, migration_files=[str(outside)])
    traversal = ere.analyze_schema(project, migration_files=["../outside.sql"])
    directory = ere.analyze_schema(project, migration_files=[str(tmp_path)])
    assert direct["migration_count"] == 0 and direct["operations"] == []
    assert traversal["migration_count"] == 0 and traversal["operations"] == []
    assert directory["migration_count"] == 0 and directory["operations"] == []

    link = project / "migrations" / "outside.sql"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        return  # Symlink creation may be unavailable on restricted Windows runners.
    symlinked = ere.analyze_schema(project, migration_files=["migrations/outside.sql"])
    assert symlinked["migration_count"] == 0 and symlinked["operations"] == []
