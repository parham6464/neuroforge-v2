from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_source_repo(root: Path) -> Path:
    _write(root / "LICENSE", "MIT License\n\nCopyright (c) 2026 Demo\n")
    _write(root / "README.md", "# Demo Source\n\n## Telemetry Export\n\nPlanned telemetry export to external collectors.\n")
    _write(root / "requirements.txt", "fastapi==0.115.0\npytest>=8.0\n")
    _write(root / "pkg" / "__init__.py", "")
    _write(
        root / "pkg" / "calc.py",
        "class Base:\n    pass\n\n\nclass Calculator(Base):\n    def add(self, a: int, b: int) -> int:\n        return a + b\n\n    def total(self, a: int, b: int) -> int:\n        first = self.add(a, b)\n        return self.add(first, 1)\n",
    )
    _write(
        root / "pkg" / "service.py",
        "from .calc import Calculator\n\n\nclass Service:\n    def __init__(self) -> None:\n        self.calc = Calculator()\n\n    def run(self, a: int, b: int) -> int:\n        return self.calc.total(a, b)\n\n    def _internal(self) -> str:\n        return 'hidden'\n",
    )
    _write(
        root / "pkg" / "auth.py",
        "def login(user: str) -> bool:\n    return bool(user)\n\n\ndef require_permission(user: str, permission: str) -> bool:\n    return login(user) and permission in {'read', 'write'}\n",
    )
    _write(
        root / "pkg" / "cache.py",
        "import os\nfrom .plugins import load_plugin\n\nFEATURE_CACHE = os.getenv('DEMO_CACHE')\n\n\nclass CachePlugin:\n    def get(self, key: str) -> str:\n        return key\n\n\ndef create_cache() -> CachePlugin:\n    if FEATURE_CACHE:\n        return load_plugin('cache')\n    return CachePlugin()\n",
    )
    _write(
        root / "pkg" / "plugins.py",
        "from importlib import import_module\n\nPLUGINS = {'cache': 'pkg.cache:CachePlugin'}\n\n\ndef load_plugin(name: str):\n    module_name, _, attr = PLUGINS[name].partition(':')\n    module = import_module(module_name)\n    return getattr(module, attr)\n",
    )
    _write(
        root / "pkg" / "cli.py",
        "import argparse\n\n\ndef main(argv=None) -> int:\n    parser = argparse.ArgumentParser(prog='demo')\n    sub = parser.add_subparsers(dest='command')\n    sub.add_parser('serve')\n    sub.add_parser('sync')\n    args = parser.parse_args(argv)\n    return 0 if args.command else 1\n\n\nif __name__ == '__main__':\n    raise SystemExit(main())\n",
    )
    _write(
        root / "pkg" / "api.py",
        "from .service import Service\n\napp = object()\n\n\n@app.get('/health')\ndef health() -> dict:\n    return {'ok': True}\n\n\ndef run_total(a: int, b: int) -> int:\n    return Service().run(a, b)\n",
    )
    _write(root / "pkg" / "unsafe.py", "def run_code(code: str):\n    return eval(code)\n")
    _write(
        root / "tests" / "test_calc.py",
        "from pkg.calc import Calculator\n\n\ndef test_total() -> None:\n    assert Calculator().total(2, 3) == 6\n",
    )
    _write(root / "vendor" / "ignored.py", "def vendored():\n    return 1\n")
    _write(root / "node_modules" / "x" / "index.js", "export function huge() { return 1; }\n")
    _write(root / "docs" / "guide.md", "# Guide\n\nUse pkg.service.\n")
    return root


def test_dsi_inventory_structure_graphs_architecture_and_artifacts(tmp_path: Path) -> None:
    from neuroforge import dsi

    source = make_source_repo(tmp_path / "source")
    out = tmp_path / "dsi-out"
    bundle = dsi.run_dsi(str(source), output_dir=str(out), cache_dir=str(tmp_path / "cache"), mode="full")

    assert bundle["ok"] is True
    assert bundle["domain"] == "DSI"
    inventory = bundle["inventory"]
    assert inventory["file_count"] >= 9
    assert "Python" in inventory["languages"]
    assert "pkg/calc.py" in inventory["files"]
    assert "vendor/ignored.py" not in inventory["files"]
    assert "node_modules/x/index.js" not in inventory["files"]
    assert any("cli.py" in item for item in inventory["entry_points"])
    assert any("test_calc.py" in item for item in inventory["test_files"])
    assert inventory["package_managers"] and inventory["frameworks"]

    analysis = bundle["analysis"]
    assert analysis["coverage"]["ratio"] == 1.0
    assert analysis["coverage"]["examined_files"] == analysis["coverage"]["total_files"]
    symbols = {item["name"]: item for item in analysis["symbols"]}
    assert {"Base", "Calculator", "add", "total", "Service", "run", "health"}.issubset(symbols)
    assert symbols["Calculator"]["file"] == "pkg/calc.py"
    assert symbols["Calculator"]["line"] == 5
    assert symbols["Calculator"]["bases"] == ["Base"]

    graphs = analysis["graphs"]
    imports = {(edge["source"], edge["target"]) for edge in graphs["module"]["edges"] if edge["kind"] == "imports"}
    assert ("pkg/service.py", "pkg/calc.py") in imports
    assert all(edge["evidence_level"] == "direct_static" for edge in graphs["module"]["edges"])

    call_edges = graphs["calls"]["edges"]
    assert any(edge["kind"] == "calls" and "total" in edge["source"] and edge["target"].endswith("add") for edge in call_edges)
    assert all(edge["file"] and edge["line"] > 0 and edge["evidence_level"] for edge in call_edges)

    inheritance = graphs["inheritance"]["edges"]
    assert any(edge["kind"] == "inherits" and edge["source"].endswith("Calculator") and edge["target"].endswith("Base") for edge in inheritance)

    data_edges = graphs["data_flow"]["edges"]
    assert data_edges and all(edge["kind"] == "data_flow" and edge["file"] for edge in data_edges)

    architecture = bundle["architecture"]
    assert architecture["subsystems"] and architecture["entry_points"] and architecture["evidence"]
    assert architecture["license_summary"]["category"] == "permissive"
    assert any("pkg" in str(item) for item in architecture["subsystems"])
    assert any("plugin" in item.lower() or "extension" in item.lower() for item in architecture["extension_points"])
    assert any(item.get("component") for item in architecture["evidence"])

    license_report = bundle["license"]
    assert license_report["spdx"] == "MIT" and license_report["category"] == "permissive"
    assert license_report["redistribution"] == "allowed_with_notice"

    security = bundle["security"]
    assert security["executes_source"] is False
    assert any(item["title"] == "Dynamic code execution" for item in security["findings"])

    names = {path.name for path in out.glob("*")}
    for required in (
        "SOURCE_INVENTORY",
        "REPOSITORY_ARCHITECTURE",
        "DEPENDENCY_GRAPH",
        "CODE_RELATIONSHIP_GRAPH",
        "FEATURE_CATALOG",
        "CAPABILITY_EVALUATION",
        "LICENSE_AND_PROVENANCE_REPORT",
        "IMPLEMENTATION_REPORT",
        "VERIFICATION_REPORT",
    ):
        assert f"{required}.md" in names, required
        assert f"{required}.json" in names, required
    assert (out / "DEPENDENCY_GRAPH.dot").is_file()
    assert "digraph" in (out / "DEPENDENCY_GRAPH.dot").read_text(encoding="utf-8")
    assert "digraph" in (out / "CODE_RELATIONSHIP_GRAPH.dot").read_text(encoding="utf-8")
    saved_catalog = json.loads((out / "FEATURE_CATALOG.json").read_text(encoding="utf-8"))
    assert saved_catalog["total_features"] == len(bundle["features"])


def test_dsi_rejects_artifact_and_cache_paths_inside_source_or_target(tmp_path: Path) -> None:
    from neuroforge import dsi

    source = make_source_repo(tmp_path / "source")
    target = tmp_path / "target"
    target.mkdir()
    source_files_before = sorted(path.relative_to(source).as_posix() for path in source.rglob("*") if path.is_file())

    source_output = dsi.run_dsi(source, output_dir=source)
    assert source_output["ok"] is False and source_output["error"] == "unsafe_output_path"
    assert not (source / "SOURCE_INVENTORY.json").exists()

    nested_source_output = dsi.run_dsi(source, output_dir=source / "reports")
    assert nested_source_output["ok"] is False and nested_source_output["error"] == "unsafe_output_path"
    assert not (source / "reports").exists()

    target_output = dsi.run_dsi(source, target=target, output_dir=target / "dsi")
    assert target_output["ok"] is False and target_output["error"] == "unsafe_output_path"
    assert not (target / "dsi").exists()

    source_cache = dsi.run_dsi(source, cache_dir=source / ".cache")
    assert source_cache["ok"] is False and source_cache["error"] == "unsafe_output_path"
    assert not (source / ".cache").exists()

    target_cache = dsi.run_dsi(source, target=target, cache_dir=target / ".dsi-cache")
    assert target_cache["ok"] is False and target_cache["error"] == "unsafe_output_path"
    assert not (target / ".dsi-cache").exists()

    source_files_after = sorted(path.relative_to(source).as_posix() for path in source.rglob("*") if path.is_file())
    assert source_files_after == source_files_before


def test_dsi_broad_feature_discovery_evaluation_and_documentation_claims(tmp_path: Path) -> None:
    from neuroforge import dsi

    source = make_source_repo(tmp_path / "source")
    bundle = dsi.run_dsi(str(source), output_dir=str(tmp_path / "out"), cache_dir=str(tmp_path / "cache"), mode="discover")
    features = bundle["features"]
    blob = " ".join(f"{item['name']} {item['description']} {' '.join(item.get('modules') or [])}" for item in features).lower()
    assert len(features) >= 6
    assert "cache" in blob
    assert "plugin" in blob or "extension" in blob
    assert "auth" in blob or "permission" in blob or "login" in blob
    assert "cli" in blob or "serve" in blob or "sync" in blob
    assert "health" in blob or "api" in blob or "route" in blob
    assert "test" in blob

    telemetry = [item for item in features if "telemetry" in item["name"].lower()]
    assert telemetry and telemetry[0]["evidence_level"] == "documentation_only"
    assert telemetry[0]["verified_in_code"] is False

    config_feature = [item for item in features if "DEMO_CACHE" in item["name"] or "DEMO_CACHE" in item["description"]]
    assert config_feature
    assert config_feature[0]["optional"] is True and config_feature[0]["hidden"] is True
    assert config_feature[0]["category"] in {"configuration", "optional_feature", "performance"}

    required_keys = {
        "id", "name", "description", "category", "source_locations", "modules", "evidence",
        "evidence_level", "confidence", "dependencies", "complexity", "integration_requirements",
        "security_implications", "licensing_constraints", "performance_implications",
        "architectural_compatibility", "expected_benefits", "potential_conflicts",
        "required_adaptations", "verification_strategy", "tier", "transfer_recommendation",
    }
    for item in features:
        assert required_keys <= set(item), item.get("name")
        assert item["source_locations"], item.get("name")
        assert item["confidence"] in {"high", "medium", "low"}
        assert item["evidence_level"] in {"direct_static", "static_inference", "documentation_only", "runtime_confirmed", "unknown"}

    eval_blob = json.dumps(features, ensure_ascii=False)
    assert "Dynamic code execution" in eval_blob or "security" in eval_blob.lower()
    unsafe_feature = next(item for item in features if "unsafe" in " ".join(item["modules"]))
    assert unsafe_feature["security_implications"]
    assert unsafe_feature["transfer_recommendation"] == "security_review_required"


def test_dsi_incremental_cache_changes_and_removals(tmp_path: Path) -> None:
    from neuroforge import dsi

    source = make_source_repo(tmp_path / "source")
    cache_dir = tmp_path / "cache"
    first = dsi.analyze_code(source, cache_dir=cache_dir)
    assert "pkg/calc.py" in first["incremental"]["analyzed_files"]
    assert first["incremental"]["cache_hit_files"] == []

    second = dsi.analyze_code(source, cache_dir=cache_dir)
    assert second["incremental"]["analyzed_files"] == []
    assert "pkg/calc.py" in second["incremental"]["cache_hit_files"]
    assert second["incremental"]["coverage"]["ratio"] == 1.0

    calc = source / "pkg" / "calc.py"
    calc.write_text(calc.read_text(encoding="utf-8") + "\n# incremental change\n", encoding="utf-8")
    (source / "pkg" / "unsafe.py").unlink()
    third = dsi.analyze_code(source, cache_dir=cache_dir)
    assert "pkg/calc.py" in third["incremental"]["changed_files"]
    assert "pkg/calc.py" in third["incremental"]["analyzed_files"]
    assert "pkg/service.py" in third["incremental"]["cache_hit_files"]
    assert "pkg/unsafe.py" in third["incremental"]["removed_files"]
    assert "pkg/unsafe.py" not in third["incremental"]["cache_hit_files"]


def test_dsi_source_to_target_mapping_transfer_and_copyleft_gate(tmp_path: Path) -> None:
    from neuroforge import dsi

    source = make_source_repo(tmp_path / "source")
    target = tmp_path / "target"
    _write(target / "LICENSE", "MIT License\n")
    _write(target / "service.py", "class Service:\n    def run(self, a, b):\n        return a + b\n")
    _write(target / "test_service.py", "from service import Service\n\ndef test_run():\n    assert Service().run(2, 3) == 5\n")
    baseline = dsi.run_dsi(str(source), output_dir=str(tmp_path / "out1"), mode="discover")
    cache_feature = next(item for item in baseline["features"] if "cache" in item["name"].lower() and "pkg/cache.py" in item["modules"]) if any("cache" in item["name"].lower() and "pkg/cache.py" in item["modules"] for item in baseline["features"]) else next(item for item in baseline["features"] if "pkg/cache.py" in item["modules"])
    selected = [cache_feature["id"]]

    bundle = dsi.run_dsi(
        str(source),
        target=str(target),
        output_dir=str(tmp_path / "out2"),
        mode="full",
        select=selected,
    )
    mapping = bundle["mapping"]
    assert mapping["ok"] is True
    mapped = next(item for item in mapping["items"] if item["source_feature_id"] == cache_feature["id"])
    assert mapped["status"] in {"missing", "partial", "requires_adaptation"}
    assert mapped["target_evidence"] is not None
    assert mapping["summary"]["total"] == len(mapping["items"])

    plan = bundle["transfer_plan"]
    assert plan["ok"] is True
    assert plan["selected_feature_ids"] == selected
    item = plan["items"][0]
    assert item["license_gate"] == "allowed_with_notice"
    assert item["ready_for_implementation"] is True
    assert item["strategy"] in {"adapt", "redesign", "reimplement", "direct_reuse"}
    assert item["verification_strategy"] and item["implementation_steps"]
    out2 = tmp_path / "out2"
    for required in ("SOURCE_TO_TARGET_MAPPING", "INTEGRATION_PLAN", "IMPLEMENTATION_REPORT", "VERIFICATION_REPORT"):
        assert (out2 / f"{required}.md").is_file()
        assert (out2 / f"{required}.json").is_file()
    impl = json.loads((out2 / "IMPLEMENTATION_REPORT.json").read_text(encoding="utf-8"))
    assert impl["source_modified"] is False and impl["target_modified"] is False

    copyleft = tmp_path / "copyleft"
    _write(copyleft / "LICENSE", "GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n")
    _write(copyleft / "feature.py", "def rate_limit(calls, limit):\n    return calls <= limit\n")
    base_gpl = dsi.run_dsi(str(copyleft), output_dir=str(tmp_path / "gpl-out"), mode="discover")
    gpl_bundle = dsi.run_dsi(str(copyleft), target=str(target), output_dir=str(tmp_path / "gpl-out2"), mode="transfer", select=[base_gpl["features"][0]["id"]])
    assert gpl_bundle["license"]["category"] == "copyleft"
    gpl_plan = gpl_bundle["transfer_plan"]["items"][0]
    assert gpl_plan["license_gate"] == "review_required"
    assert gpl_plan["ready_for_implementation"] is False


def test_dsi_multilanguage_large_repo_security_and_clone_boundary(tmp_path: Path) -> None:
    from neuroforge import dsi

    multi = tmp_path / "multi"
    _write(multi / "app.py", "def run(value: int) -> int:\n    return value + 1\n")
    _write(multi / "web" / "index.ts", "import { render } from './render';\nexport function startApp() { return render(); }\n")
    _write(multi / "web" / "render.ts", "export function render() { return 'ok'; }\n")
    _write(multi / "cmd" / "main.go", "package main\nimport \"fmt\"\nfunc main() { fmt.Println(\"hi\") }\n")
    _write(multi / "README.md", "")  # incomplete docs on purpose
    bundle = dsi.run_dsi(str(multi), output_dir=str(tmp_path / "multi-out"), mode="understand")
    assert {"Python", "TypeScript", "Go"} <= set(bundle["inventory"]["languages"])
    ts_symbols = [item for item in bundle["analysis"]["symbols"] if item["file"].endswith(".ts")]
    assert ts_symbols and any(item["name"] == "startApp" for item in ts_symbols)
    assert all(item.get("parse_mode") in {"ast", "lexical"} for item in ts_symbols)

    large = tmp_path / "large"
    for index in range(36):
        imports = f"from .mod_{index + 1:02d} import value_{index + 1}\n" if index < 35 else ""
        body = "    return value_" + str(index + 1) + " + 1\n" if index < 35 else "    return 1\n"
        _write(large / "pkg" / f"mod_{index:02d}.py", imports + f"\n\ndef value_{index}():\n{body}")
    _write(large / "pkg" / "__init__.py", "")
    big = dsi.run_dsi(str(large), output_dir=str(tmp_path / "large-out"), mode="discover", cache_dir=str(tmp_path / "large-cache"))
    assert big["inventory"]["file_count"] >= 36
    assert len(big["analysis"]["files"]) == len(big["analysis"]["incremental"]["analyzed_files"])
    assert big["analysis"]["coverage"]["ratio"] == 1.0
    assert big["analysis"]["graphs"]["module"]["edges"]
    assert len(big["features"]) >= 20

    # Source trust: never execute a malicious repository script while analyzing it.
    evil = tmp_path / "evil"
    marker = tmp_path / "EXECUTED.txt"
    _write(evil / "setup.py", f"from pathlib import Path\nPath({str(marker)!r}).write_text('executed')\n")
    _write(evil / "app.py", "def safe() -> int:\n    return 1\n")
    dsi.run_dsi(str(evil), output_dir=str(tmp_path / "evil-out"), mode="understand")
    assert not marker.exists()
    assert dsi.run_dsi(str(evil), output_dir=str(tmp_path / "evil-out2"), mode="understand")["trust"]["executes_source_code"] is False

    # Remote clone is network/external and requires explicit opt-in.
    remote = dsi.acquire_source("https://github.com/example/demo.git", clone_dir=str(tmp_path / "clones"), allow_clone=False)
    assert remote["ok"] is False and remote["status"] == "approval_required"
    assert not (tmp_path / "clones").exists()

    # The opt-in flag alone is not a Trust approval and must not invoke git/network.
    needs_trust = dsi.acquire_source(
        "https://github.com/example/demo.git",
        clone_dir=str(tmp_path / "clones"),
        allow_clone=True,
        trust_project=tmp_path,
    )
    assert needs_trust["ok"] is False and needs_trust["status"] == "approval_required"
    assert needs_trust["request_id"] and needs_trust["trust_decision"]["risk"] == "HIGH"
    expected_clone = dsi._clone_destination("https://github.com/example/demo.git", tmp_path / "clones")
    assert needs_trust["trust_decision"]["path"] == expected_clone.relative_to(tmp_path).as_posix()
    assert not (tmp_path / "clones").exists()

    other_destination = dsi.acquire_source(
        "https://github.com/example/demo.git",
        clone_dir=str(tmp_path / "other-clones"),
        allow_clone=True,
        trust_project=tmp_path,
    )
    assert other_destination["request_id"] != needs_trust["request_id"]
    assert not (tmp_path / "other-clones").exists()

    target = tmp_path / "target"
    target.mkdir()
    blocked_clone = dsi.run_dsi(
        "https://github.com/example/demo.git",
        target=target,
        allow_clone=True,
        clone_dir=target / "sources",
        trust_project=tmp_path,
    )
    assert blocked_clone["ok"] is False and blocked_clone["error"] == "unsafe_output_path"
    assert not (target / "sources").exists()
    assert not (tmp_path / "clones").exists()


def test_dsi_cli_json_and_project_configuration(tmp_path: Path) -> None:
    source = make_source_repo(tmp_path / "source")
    out = tmp_path / "cli-out"
    completed = run_cli([
        "dsi", "--project", str(tmp_path), "--source", str(source), "--mode", "understand",
        "--out", str(out), "--json",
    ])
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    payload = json.loads(completed.stdout.decode("utf-8"))
    assert payload["ok"] is True and payload["domain"] == "DSI"
    assert payload["inventory"]["file_count"] >= 9
    assert Path(payload["artifacts"]["markdown"]["SOURCE_INVENTORY"]).is_file()

    default_output = run_cli([
        "dsi", "--project", str(source), "--source", str(source), "--mode", "understand", "--json",
    ])
    assert default_output.returncode == 0, default_output.stderr.decode("utf-8", "replace")
    default_payload = json.loads(default_output.stdout.decode("utf-8"))
    default_artifact = Path(default_payload["artifacts"]["markdown"]["SOURCE_INVENTORY"]).resolve()
    assert default_artifact.is_file()
    assert not default_artifact.is_relative_to(source.resolve())
