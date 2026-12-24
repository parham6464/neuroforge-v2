from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_project(root: Path) -> Path:
    _write(root / "app" / "__init__.py", "")
    _write(
        root / "app" / "calc.py",
        "def add(a: int, b: int) -> int:\n    return a + b\n\n\ndef subtract(a: int, b: int) -> int:\n    return a - b\n",
    )
    _write(
        root / "app" / "service.py",
        "from .calc import add\n\n\ndef total(a: int, b: int) -> int:\n    return add(a, b)\n\n\ndef total_twice(a: int, b: int) -> int:\n    value = total(a, b)\n    return value + total(a, b)\n",
    )
    _write(
        root / "app" / "models.py",
        "class Base:\n    pass\n\n\nclass UserModel(Base):\n    def __init__(self, name: str) -> None:\n        self.name = name\n",
    )
    _write(
        root / "app" / "api.py",
        "from .models import UserModel\nfrom .service import total\n\napp = object()\n\n\n@app.get('/totals')\ndef get_totals(a: int, b: int) -> int:\n    UserModel('demo')\n    return total(a, b)\n",
    )
    _write(
        root / "tests" / "test_calc.py",
        "from app.calc import add\n\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n",
    )
    _write(
        root / "tests" / "test_service.py",
        "from app.service import total\n\n\ndef test_total() -> None:\n    assert total(2, 3) == 5\n",
    )
    _write(root / "tests" / "test_models.py", "from app.models import UserModel\n\n\ndef test_model() -> None:\n    assert UserModel('x').name == 'x'\n")
    _write(root / "migrations" / "0001_init.sql", "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT);\n")
    _write(root / "unrelated.py", "def untouched() -> str:\n    return 'keep'\n")
    _write(
        root / "frontend" / "Button.tsx",
        "export function Button({ label }: { label: string }) {\n  return <button className=\"nf-button\">{label}</button>;\n}\n",
    )
    _write(root / "frontend" / "theme.css", ":root {\n  --color-bg: #0b1220;\n  --radius-md: 10px;\n}\n.nf-button {\n  border-radius: var(--radius-md);\n}\n")
    _write(root / "docs" / "notes.md", "# Notes\n\nUnrelated notes.\n")
    return root


def test_pesm_change_map_scope_conventions_and_production_impacts(tmp_path: Path) -> None:
    from neuroforge import pesm

    project = make_project(tmp_path / "project")
    scope = pesm.build_change_map(project, "Add a safe total helper in service", files=["app/service.py"])

    assert scope["principle"] == "Understand Everything. Change Only What Is Necessary. Preserve Everything Else."
    assert scope["workflow"] == ["UNDERSTAND", "TRACE", "MAP", "ASSESS", "PLAN", "MODIFY", "VERIFY", "AUDIT"]
    assert scope["explicit_requirements"] == ["Add a safe total helper in service"]
    assert "app/service.py" in scope["directly_required"]
    assert scope["technically_dependent"] or scope["indirectly_affected"]
    assert any("test" in path for path in scope["technically_dependent"] + scope["indirectly_affected"] + scope["impacted_tests"])
    assert scope["must_preserve"] and scope["verification_requirements"]
    assert scope["strict_boundaries"] and len(scope["additional_change_conditions"]) >= 6
    assert scope["allowed_scope"] and "app/service.py" in scope["allowed_scope"]
    assert "unrelated.py" in scope["unrelated_observations"]
    assert scope["production_impacts"]["api"]["review_required"] is True
    assert scope["production_impacts"]["database"]["review_required"] is False

    conventions = scope["conventions"]
    assert conventions["python"]["indentation"] == "4 spaces"
    assert conventions["python"]["function_naming"] == "snake_case"
    assert conventions["python"]["type_annotations"] is True
    assert conventions["evidence"]
    ui_scope = pesm.build_change_map(project, "Adjust button style", files=["frontend/Button.tsx"])
    assert ui_scope["conventions"]["frontend"]["component_style"] == "React/TSX function components"
    assert "--color-bg" in ui_scope["conventions"]["frontend"]["css_tokens"]

    model_scope = pesm.build_change_map(project, "Add a user field", files=["app/models.py"])
    assert model_scope["production_impacts"]["database"]["review_required"] is True
    assert model_scope["production_impacts"]["database"]["migration_review_required"] is True
    assert model_scope["migration_required"] is True
    assert any("rollback" in item.lower() for item in model_scope["verification_requirements"] + model_scope["production_impacts"]["database"]["notes"])
    assert model_scope["production_safety"]["claims_production_safe"] is False


def test_pesm_baseline_scope_audit_flags_unrelated_and_risky_changes(tmp_path: Path) -> None:
    from neuroforge import pesm

    project = make_project(tmp_path / "project")
    baseline = pesm.capture_baseline(project, allowed_scope=["app/service.py", "tests/test_service.py"])
    assert baseline["ok"] is True and baseline["file_count"] >= 8
    assert Path(baseline["baseline_file"]).is_file()

    service = project / "app" / "service.py"
    service.write_text(service.read_text(encoding="utf-8") + "\n\ndef extra(a: int) -> int:\n    return a + 1\n", encoding="utf-8")
    test_service = project / "tests" / "test_service.py"
    test_service.write_text(test_service.read_text(encoding="utf-8") + "\n\ndef test_extra() -> None:\n    assert True\n", encoding="utf-8")
    clean = pesm.audit_changes(project)
    assert clean["ok"] is True
    assert clean["modified"] and "app/service.py" in clean["modified"]
    assert clean["out_of_scope_files"] == []
    assert clean["scope_compliance"] is True
    assert clean["requires_approval"] is False
    assert clean["changed_files"]

    (project / "unrelated.py").write_text("def untouched() -> str:\n    return 'changed'\n", encoding="utf-8")
    dirty = pesm.audit_changes(project)
    assert dirty["scope_compliance"] is False
    assert "unrelated.py" in dirty["out_of_scope_files"]
    assert dirty["requires_approval"] is True

    test_service.write_text(
        "from app.service import total\nimport pytest\n\n\n@pytest.mark.skip(reason='temporary')\ndef test_total() -> None:\n    assert total(2, 3) == 5\n\n\ndef test_extra() -> None:\n    print('debug')\n    assert True\n",
        encoding="utf-8",
    )
    service.write_text(service.read_text(encoding="utf-8") + "\n\ndef debug_value():\n    print('debug print added')\n    return 1\n", encoding="utf-8")
    (project / "tests" / "test_calc.py").unlink()
    risky = pesm.audit_changes(project)
    assert "tests/test_calc.py" in risky["suspicious_changes"]["deleted_test_files"]
    assert risky["suspicious_changes"]["new_skipped_tests"]
    assert risky["suspicious_changes"]["new_debug_prints"]
    assert risky["suspicious_changes"]["removed_test_assertions"]
    assert risky["requires_approval"] is True
    assert "tests/test_calc.py" not in risky["unchanged_files"]


def test_pesm_verify_gate_integration_and_cli(tmp_path: Path) -> None:
    from neuroforge import pesm
    from neuroforge.verify import run_verify

    project = make_project(tmp_path / "project")
    pesm.capture_baseline(project, allowed_scope=["app/service.py"])
    (project / "unrelated.py").write_text("def untouched() -> str:\n    return 'changed'\n", encoding="utf-8")

    failed = run_verify(project, label="pesm-scope", test_cmd="exit 0", pesm_baseline="default")
    assert failed["status"] == "FAIL"
    scope_check = next(item for item in failed["checks"] if item["name"] == "scope_audit")
    assert scope_check["status"] == "failed"
    assert "unrelated.py" in scope_check["out_of_scope_files"]

    clean_project = make_project(tmp_path / "project2")
    pesm.capture_baseline(clean_project, allowed_scope=["app/service.py"])
    service = clean_project / "app" / "service.py"
    service.write_text(service.read_text(encoding="utf-8") + "\n# in scope edit\n", encoding="utf-8")
    passed = run_verify(clean_project, label="pesm-scope-ok", test_cmd="exit 0", pesm_baseline="default")
    assert passed["status"] == "PASS"
    assert any(item["name"] == "scope_audit" and item["status"] == "passed" for item in passed["checks"])

    cli_scope = run_cli(["pesm", "scope", "--project", str(project), "--request", "Add safe total", "--files", "app/service.py", "--json"])
    assert cli_scope.returncode == 0, cli_scope.stderr.decode("utf-8", "replace")
    scope_payload = json.loads(cli_scope.stdout.decode("utf-8"))
    assert scope_payload["ok"] is True and "app/service.py" in scope_payload["directly_required"]
    cli_base = run_cli(["pesm", "baseline", "--project", str(project), "--scope", "app/service.py", "--json"])
    assert cli_base.returncode == 0, cli_base.stderr.decode("utf-8", "replace")
    assert json.loads(cli_base.stdout.decode("utf-8"))["ok"] is True
    (project / "unrelated.py").write_text("def untouched() -> str:\n    return 'changed after baseline'\n", encoding="utf-8")
    cli_audit = run_cli(["pesm", "audit", "--project", str(project), "--json"])
    assert cli_audit.returncode == 0, cli_audit.stderr.decode("utf-8", "replace")
    audit_payload = json.loads(cli_audit.stdout.decode("utf-8"))
    assert audit_payload["ok"] is True and "unrelated.py" in audit_payload["out_of_scope_files"]
