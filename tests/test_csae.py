from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli

from neuroforge import csae
from neuroforge.planner import build_plan


def make_shop_project(root: Path) -> Path:
    (root / "app").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "app" / "__init__.py").write_text("", encoding="utf-8")
    (root / "app" / "models.py").write_text(
        "from pydantic import BaseModel\n\n\nclass Product(BaseModel):\n    id: int\n    price: float\n\n\nclass Order(BaseModel):\n    id: int\n    total: float\n",
        encoding="utf-8",
    )
    (root / "app" / "routes.py").write_text(
        "from fastapi import APIRouter\n\nrouter = APIRouter()\n\n\n@router.get('/api/products')\ndef products():\n    return []\n",
        encoding="utf-8",
    )
    (root / "requirements.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")
    return root


def test_csae_admin_map_is_domain_specific_not_one_template(tmp_path: Path) -> None:
    project = make_shop_project(tmp_path / "generic")
    corporate = csae.build_admin_capability_map(project, "Build a corporate company website with about us, blog, portfolio and contact page")
    corp_modules = {m["id"] for m in corporate["admin_modules"]}
    assert corporate["product_context"]["category"] == "corporate_site"
    assert {"pages", "blog", "media", "navigation", "contact_info", "seo"} <= corp_modules
    assert not ({"products", "inventory", "subscriptions", "plans", "tables", "menu"} & corp_modules), "corporate site must not get ecommerce/SaaS/restaurant admin modules"
    assert {"products", "inventory", "subscriptions", "plans", "tables", "reservations"} <= set(corporate["excluded_modules"])
    assert "content" in {o["change_class"] for o in corporate["operations"]}

    saas = csae.build_admin_capability_map(project, "Build a SaaS subscription platform with plans, billing, usage limits and users")
    saas_modules = {m["id"] for m in saas["admin_modules"]}
    assert saas["product_context"]["category"] == "saas"
    assert {"plans", "subscriptions", "billing", "users", "usage_limits", "feature_flags", "payments"} <= saas_modules
    assert not ({"menu", "tables", "reservations", "products"} & saas_modules)
    assert any(r["name"] == "finance_manager" for r in saas["roles_permissions"]["roles"])

    restaurant = csae.build_admin_capability_map(project, "Build a restaurant website with online ordering, table reservations and delivery")
    rest_modules = {m["id"] for m in restaurant["admin_modules"]}
    assert restaurant["product_context"]["category"] == "restaurant"
    assert {"menu", "availability", "hours", "tables", "reservations", "orders", "delivery", "payments"} <= rest_modules
    assert not ({"subscriptions", "plans", "feature_flags", "courses"} & rest_modules)

    store = csae.build_admin_capability_map(project, "Build an ecommerce online store with products, cart, checkout and shipping")
    store_modules = {m["id"] for m in store["admin_modules"]}
    assert store["product_context"]["category"] == "ecommerce"
    assert {"products", "pricing", "orders", "payments", "shipping", "discounts"} <= store_modules
    assert not ({"menu", "reservations", "subscriptions", "tables"} & store_modules)
    assert "universal admin template" in restaurant["philosophy"].lower()
    assert restaurant["source_modified"] is False


def test_csae_operations_roles_and_configuration_security(tmp_path: Path) -> None:
    project = make_shop_project(tmp_path / "cfg")
    cmap = csae.build_admin_capability_map(project, "Build an online store with payment gateway, SMS OTP and shipping fees")
    ops = cmap["operations"]
    for op in ops:
        assert op["change_class"] in csae.CHANGE_CLASSES
        assert op["independence"] in csae.INDEPENDENCE_LEVELS
        assert op["importance"] in {1, 2, 3}
        assert op["lifecycle"] and op["status"] in {"recommended", "implemented_in_code", "tested_static_evidence", "verified"}
    assert any(op["independence"] == "DEVELOPER_REQUIRED" and op["change_class"] == "structural" and op["status"] == "recommended" for op in ops)
    payment_ops = [op for op in ops if op["module"] == "payments"]
    assert payment_ops and all(op["requires_approval"] and op["risk"] == "critical" for op in payment_ops)
    assert any(op["module"] == "notifications" and op["change_class"] == "integration_config" for op in ops)
    sensitive = " ".join(cmap["sensitive_operations"])
    assert "درگاه" in sensitive or "پرداخت" in sensitive

    roles = {r["name"]: r for r in cmap["roles_permissions"]["roles"]}
    assert {"owner", "content_manager", "editor", "finance_manager", "integration_manager", "auditor"} <= set(roles)
    assert "delete" not in roles["editor"]["permissions"] and "publish" not in roles["editor"]["permissions"] and "configure" not in roles["editor"]["permissions"]
    assert "configure" not in roles["content_manager"]["permissions"]
    assert "manage_integrations" in roles["integration_manager"]["permissions"] and "manage_users" not in roles["integration_manager"]["permissions"]
    assert "refund" not in " ".join(roles["content_manager"]["permissions"])
    assert roles["auditor"]["permissions"] == ["view", "export"]
    assert all(r["deny_by_default"] is True for r in roles.values())
    matrix = cmap["roles_permissions"]["matrix"]
    assert "payments" in matrix and "owner" in matrix["payments"] and "editor" not in matrix["payments"]
    enforcement = " ".join(cmap["roles_permissions"]["enforcement"]).lower()
    assert "backend" in enforcement and "hiding a menu item is not security" in enforcement
    assert "separation_of_duties" in cmap["roles_permissions"]

    fields = {f["key"]: f for f in cmap["configuration_schema"]}
    assert fields["business.tax_percent"]["type"] == "number" and fields["business.tax_percent"]["validation"]["max"] == 100
    assert fields["contact.email"]["validation"]["format"] == "email"
    payment_key = fields["integrations.payment.api_key"]
    sms_key = fields["integrations.sms.api_key"]
    smtp_password = fields["integrations.smtp.password"]
    for secret_field in (payment_key, sms_key, smtp_password):
        assert secret_field["secret"] is True and secret_field["validation"]["write_only"] is True and secret_field["validation"]["masked"] is True
        assert "owner" in secret_field["editable_by"] and "editor" not in secret_field["editable_by"]
        assert "رمزنگاری" in secret_field["runtime_effect"] or "write-only" in json.dumps(secret_field, ensure_ascii=False).lower() or "رمزنگاری‌شده" in secret_field["runtime_effect"]
        assert "default" not in secret_field or not secret_field["default"], "secret fields must never ship with a default credential value"
    assert fields["integrations.payment.provider"]["requires_approval"] is True and "zibal" in fields["integrations.payment.provider"]["options"]
    assert fields["integrations.payment.enabled"]["runtime_effect"]

    integrations = cmap["integrations"]
    assert "zarinpal" in integrations["providers"]["payment_gateway"]["providers"] and "zibal" in integrations["providers"]["payment_gateway"]["providers"]
    assert "kavenegar" in integrations["providers"]["sms"]["providers"]
    zibal = integrations["providers"]["payment_gateway"]["providers"]["zibal"]
    assert zibal["test_connection"]["uses_stored_secret_server_side"] is True and zibal["test_connection"]["never_returns_or_logs_secret"] is True
    assert any(f["secret"] for f in zibal["fields"])
    secret_policy = integrations["secret_management"]
    assert secret_policy["at_rest"] == "encrypted" and secret_policy["api"].startswith("write-only")
    assert "exclude" in secret_policy["exports"].lower() or "exclude" in secret_policy["exports"].lower()
    assert secret_policy["rotate_and_revoke"] is True and "do not build a second secret store" in secret_policy["reuse_existing"].lower()
    # schema never contains real secret values
    blob = json.dumps(cmap, ensure_ascii=False).lower()
    for marker in ("sk_live_", "ghp_", "-----begin private key"):
        assert marker not in blob


def test_csae_change_classification_is_honest_about_developer_dependencies() -> None:
    content = csae.classify_change("Change the about us page text and replace the hero image", "corporate_site")
    assert content["change_class"] == "content" and content["deploy_required"] is False and content["code_change_required"] is False
    assert content["admin_setting_possible"] is True and content["risk"] == "low"
    price = csae.classify_change("Update product prices and discount rules for Nowruz", "ecommerce")
    assert price["change_class"] == "business_config" and price["deploy_required"] is False and price["requires_approval"] is True
    gateway = csae.classify_change("Switch the payment gateway from Zarinpal to Zibal and enter the new merchant API key", "ecommerce")
    assert gateway["change_class"] == "integration_config" and gateway["deploy_required"] is False
    assert gateway["requires_connection_test"] is True and gateway["risk"] == "critical" and gateway["requires_approval"] is True
    assert "write-only" in gateway["secret_handling"].lower() and "encrypted" in gateway["secret_handling"].lower()
    assert any("test connection" in step for step in gateway["lifecycle"])
    sms = csae.classify_change("Change the SMS provider to Kavenegar and set the OTP template", "saas")
    assert sms["change_class"] == "integration_config" and sms["risk"] == "high" and sms["requires_connection_test"] is True
    structural = csae.classify_change("Add a new booking entity and workflow with deposits", "service_app")
    assert structural["change_class"] == "structural" and structural["deploy_required"] is True and structural["requires_approval"] is True
    assert structural["admin_setting_possible"] is False
    assert "never promise" in structural["honesty_rule"].lower()
    deploy = csae.classify_change("Upgrade runtime dependencies and migrate PostgreSQL server to a bigger infrastructure", "saas")
    assert deploy["change_class"] == "deployment_dependent" and deploy["deploy_required"] is True and deploy["admin_setting_possible"] is False
    assert csae.classify_change("")["ok"] is False


def test_csae_client_independence_score_is_weighted_evidence_based_and_never_self_verified(tmp_path: Path) -> None:
    project = make_shop_project(tmp_path / "indep")
    empty = csae.assess_independence(project, "Build a restaurant website with menu management, ordering and payment")
    ci = empty["client_independence"]
    assert ci["not_measured_by_settings_count"] is True
    assert ci["current_percent"] == 0.0, "nothing is implemented yet in the project, so current independence must be 0"
    assert 0 < ci["target_score"] < 1.0
    # recompute the formula transparently from per-operation rows
    applicable = [r for r in empty["operations"] if r["applicable"]]
    total_w = sum(r["importance"] for r in applicable)
    assert round(sum(r["importance"] * r["target_factor"] for r in applicable) / total_w, 3) == ci["target_score"]
    assert empty["verified_operations"] == []
    assert all(r["status"] != "verified" for r in empty["operations"])
    dev_required = [r for r in empty["operations"] if r["independence"] == "DEVELOPER_REQUIRED"]
    assert dev_required and all(r["status_factor"] == 0.0 for r in dev_required)
    gains = [m["gain_if_implemented"] for m in empty["missing_capabilities_by_impact"]]
    assert gains == sorted(gains, reverse=True) and all(g > 0 for g in gains)
    assert empty["still_requires_developer"]
    assert empty["self_service_with_approval"]
    assert "structural" in " ".join(empty["explanations"]["developer_required_reasons"]).lower()

    # Add real static admin evidence: a menu admin module + guard + audit + admin test.
    (project / "app" / "admin_menu.py").write_text(
        "from fastapi import APIRouter, Depends\n\nrouter = APIRouter(prefix='/admin')\n\ndef require_admin():\n    return True\n\n@router.get('/admin/menu')\ndef admin_menu(user=Depends(require_admin)):\n    return []\n",
        encoding="utf-8",
    )
    (project / "app" / "audit.py").write_text("class AuditLog:\n    pass\n", encoding="utf-8")
    (project / "tests" / "test_admin_menu.py").write_text("def test_admin_menu_requires_role():\n    assert True\n", encoding="utf-8")
    after = csae.assess_independence(project, "Build a restaurant website with menu management, ordering and payment")
    ci2 = after["client_independence"]
    assert ci2["current_score"] > 0 and ci2["current_score"] < ci2["target_score"]
    menu_ops = [r for r in after["operations"] if r["module"] == "menu"]
    assert menu_ops and all(r["status"] in {"implemented_in_code", "tested_static_evidence"} for r in menu_ops)
    assert after["verified_operations"] == []
    assert after["status_counts"].get("verified", 0) == 0
    verification = csae.verify_admin_implementation(project, "restaurant website")
    checks = {c["check"]: c["status"] for c in verification["checks"]}
    assert verification["verification_level"] == "static_evidence_only"
    assert verification["operations_verified"] == 0
    assert checks["admin_surface_detected"] == "passed"
    assert checks["audit_log_detected"] == "passed"
    assert checks["admin_tests_detected"] == "passed"
    assert checks["runtime_admin_e2e"] == "not_run"
    assert "not_run" in checks["backend_auth_guard_patterns"] or checks["backend_auth_guard_patterns"] == "passed"
    assert any("never" in c["rule"].lower() or "never" in c["rule"].lower() for c in [verification])


def test_csae_planner_route_artifacts_cli_and_mcp(tmp_path: Path) -> None:
    project = make_shop_project(tmp_path / "planner")
    plan = build_plan(project, "Build a restaurant ordering website with an admin panel so the owner can manage menu, prices, payment gateway and SMS")
    assert plan["csae"]["apply"] is True
    ids = [item["id"] for item in plan["route"]["maps"]]
    assert "NF-20" in ids and "NF-19" in ids and "NF-06" in ids
    assert ids.index("NF-20") < ids.index("NF-19") < ids.index("NF-06")
    assert any("CSAE" in risk for risk in plan["blueprint"]["risks"])
    assert any("CSAE" in criterion for criterion in plan["blueprint"]["acceptance_criteria"])
    assert plan["advanced_capabilities"]["client_self_service_admin"]["command"].startswith("neuroforge csae")
    internal = build_plan(project, "Refactor internal cache eviction algorithm in the library")
    assert internal["csae"]["apply"] is False
    assert "NF-20" not in [item["id"] for item in internal["route"]["maps"]]

    completed = run_cli(["csae", "run", "--project", str(project), "--request", "Build a restaurant website with menu, orders, reservations, delivery and SMS", "--json"])
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    payload = json.loads(completed.stdout.decode("utf-8"))
    assert payload["domain"] == "CSAE" and payload["product_context"]["category"] == "restaurant"
    assert payload["source_modified"] is False
    assert payload["verification"]["verification_level"] == "static_evidence_only"
    art = Path(payload["artifacts"]["directory"])
    for name in ("ADMIN_CAPABILITY_MAP.md", "ADMIN_CAPABILITY_MAP.json", "CONFIGURATION_SCHEMA.json", "ROLE_PERMISSION_MATRIX.json", "CLIENT_INDEPENDENCE_ASSESSMENT.md", "CLIENT_INDEPENDENCE_ASSESSMENT.json", "ADMIN_VERIFICATION_REPORT.md"):
        assert (art / name).is_file(), name
    md = (art / "ADMIN_CAPABILITY_MAP.md").read_text(encoding="utf-8")
    assert "Client Independence by Design" in md and "Admin Capability Map" in md
    # CLI classify + map + independence
    classified = json.loads(run_cli(["csae", "classify", "--change", "Switch the payment gateway to Zibal and rotate the API key", "--json"]).stdout.decode("utf-8"))
    assert classified["change_class"] == "integration_config" and classified["requires_connection_test"] is True
    mapped = json.loads(run_cli(["csae", "map", "--project", str(project), "--request", "SaaS subscription platform with plans and usage limits", "--json"]).stdout.decode("utf-8"))
    assert mapped["product_context"]["category"] == "saas"
    indep = json.loads(run_cli(["csae", "independence", "--project", str(project), "--request", "SaaS subscription platform", "--json"]).stdout.decode("utf-8"))
    assert indep["client_independence"]["not_measured_by_settings_count"] is True

    from neuroforge.mcp import TOOL_SCHEMAS, call_tool

    assert "csae" in TOOL_SCHEMAS and TOOL_SCHEMAS["csae"]["inputSchema"]["properties"]["action"]["enum"] == csae.CSAE_MODES
    mcp = call_tool("csae", {"action": "roles", "request": "restaurant website"}, str(project))
    assert mcp["domain"] == "CSAE" and mcp["roles_permissions"]["roles"]
    caps = json.loads(run_cli(["capabilities", "--json"]).stdout.decode("utf-8"))
    assert any(item["command"] == "csae" and item["mcp_tool"] == "csae" for item in caps["native_commands"])
