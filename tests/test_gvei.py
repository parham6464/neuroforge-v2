"""Tests for GVEI — Game Visual & Experience Intelligence (NF-22)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from neuroforge import gvei

ROOT = Path(__file__).resolve().parents[1]


def run_cli(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "neuroforge", *args], cwd=str(ROOT), env=env, capture_output=True)


def make_godot_project(base: Path, *, renderer: str = "forward_plus") -> Path:
    project = base / "castle_game"
    (project / "scenes").mkdir(parents=True)
    (project / "project.godot").write_text(
        f'config_version=5\n[application]\nconfig/name="Castle"\n[rendering]\nrenderer/rendering_method="{renderer}"\n',
        encoding="utf-8",
    )
    (project / "scenes" / "forest.tscn").write_text("[gd_scene format=3]\n[node name=\"Forest\" type=\"Node3D\"]\n", encoding="utf-8")
    (project / "player.gd").write_text("extends CharacterBody3D\nvar speed := 4.0\n", encoding="utf-8")
    return project


def test_gvei_intent_distinguishes_dimensions_and_never_assumes_engine_upgrade(tmp_path: Path) -> None:
    proj = make_godot_project(tmp_path)
    better = gvei.analyze_intent("گرافیک بازی رو بهتر کن")
    assert better["primary_dimension"] == "visual_quality"
    assert "engine_or_renderer_upgrade_not_implied" in better["non_goals"]
    assert any("better graphics" in x for x in better["must_not_assume"])
    real = gvei.analyze_intent("محیط بازی واقعی‌تر و طبیعی‌تر باشه، سنگ‌ها قدیمی به نظر برسن")
    assert real["primary_dimension"] in {"photorealism", "naturalism"}
    dims = {d["id"] for d in real["dimensions"]}
    assert "naturalism" in dims and "photorealism" in dims
    cin = gvei.analyze_intent("نورپردازی سینمایی‌تر بشه")
    assert cin["primary_dimension"] == "cinematic"
    art = gvei.analyze_intent("میخوام سبک هنری بازی متمایزتر و هنری‌تر بشه", stylized_hint=True)
    assert art["primary_dimension"] == "artistic_stylization"
    assert "do_not_force_photorealism" in art["non_goals"]
    detail = gvei.analyze_intent("جزئیات بیشتر برای محیط اضافه کن")
    assert detail["primary_dimension"] == "detail_density"
    perf = gvei.analyze_intent("گرافیک بهتر بدون افت fps و فریم")
    assert "performance_quality" in {d["id"] for d in perf["dimensions"]}
    generic = gvei.analyze_intent("یه چیزی درست کن")
    assert generic["ambiguous"] is True and generic["clarification_questions"]

    # "more realistic" must NOT recommend engine upgrade by default
    plan = gvei.visual_plan(proj, "محیط قلعه واقعی‌تر و طبیعی‌تر به نظر برسه")
    assert plan["engine_upgrade"]["recommended"] is False
    assert "engine" not in {a["dimension"] for a in plan["planned_actions"]}
    assert plan["engine"]["engine"] == "godot"
    # cheap-first ordering: low before medium/high
    costs = [a["cost"] for a in plan["planned_actions"]]
    order = {"low": 0, "low-medium": 1, "medium": 2, "high": 3}
    assert costs == sorted(costs, key=lambda c: order[c])
    assert plan["source_modified"] is False and plan["visual_verification"] == "not_performed"

    # naturalism must not be reduced to "just add more objects"
    nat = gvei.visual_plan(proj, "جنگل طبیعی‌تر باشه")
    env_actions = [a for a in nat["planned_actions"] if a["dimension"] == "environment_vegetation"]
    assert env_actions and "تنوع" in env_actions[0]["title"]
    assert any("هزاران درخت یکسان" in h or "variation" in h.lower() for h in env_actions[0]["engine_hint"] + [env_actions[0]["what_to_change"]])

    # explicit engine change request flagged for approval
    eng = gvei.visual_plan(proj, "میخوام موتور بازی رو عوض کنی", engine_change_requested=True)
    assert eng["engine_upgrade"]["recommended"] is True and eng["engine_upgrade"]["requires_explicit_approval"] is True
    eng_actions = [a for a in eng["planned_actions"] if a["dimension"] == "engine"]
    assert eng_actions and eng_actions[0]["requires_approval"] is True and eng_actions[0]["cost"] == "high"


def test_gvei_detects_engines_unreal_unity_unknown(tmp_path: Path) -> None:
    godot = make_godot_project(tmp_path / "g", renderer="mobile")
    g = gvei.detect_engine(godot)
    assert g["engine"] == "godot" and g["confidence"] == "high" and g["details"]["renderer"] == "mobile"
    assert any("Forward+" in n for n in g["capabilities"]["performance_notes"])

    unreal = tmp_path / "u" / "Ruin"
    unreal.mkdir(parents=True)
    (unreal / "Ruin.uproject").write_text(json.dumps({"EngineAssociation": "5.4"}), encoding="utf-8")
    u = gvei.detect_engine(unreal)
    assert u["engine"] == "unreal" and u["version"] == "5.4"
    assert any("Lumen" in n for n in u["capabilities"]["lighting_notes"])
    assert any("Default RHI" in n for n in u["capabilities"]["high_impact_approval"])

    unity = tmp_path / "y" / "Game"
    (unity / "ProjectSettings").mkdir(parents=True)
    (unity / "Assets").mkdir()
    (unity / "ProjectSettings" / "ProjectVersion.txt").write_text("m_EditorVersion: 2022.3.10f1\n", encoding="utf-8")
    y = gvei.detect_engine(unity)
    assert y["engine"] == "unity" and y["version"] == "2022.3.10f1"
    assert any("URP" in n for n in y["capabilities"]["material_notes"])
    assert any("pipeline" in n.lower() for n in y["capabilities"]["high_impact_approval"])

    empty = tmp_path / "empty"
    empty.mkdir()
    unk = gvei.detect_engine(empty)
    assert unk["engine"] == "unknown" and unk["confidence"] == "unknown" and unk["capabilities"]["strengths"] == []


def test_gvei_reference_roles_composition_and_no_fabricated_analysis() -> None:
    # Without observations static GVEI must not fabricate image analysis
    raw = gvei.analyze_reference("lighting", label="Ref A", image_path="refs/night_castle.png")
    assert raw["status"] == "needs_visual_analysis"
    assert all(v is None for v in raw["observations"].values())
    assert raw["evidence"]["type"] == "image_file_only"
    assert "for_host_ai_vision" in raw["vision_request_template"]
    assert "observable evidence" in raw["vision_request_template"]["for_host_ai_vision"]
    assert "exact shader parameters" in raw["confidence"]["cannot_infer"]
    assert "texture resolution (px)" in raw["confidence"]["cannot_infer"]

    lit = gvei.analyze_reference("lighting", label="Ref A", image_path="a.png", observations={"lighting": "warm low sun from left, soft long shadows; cool bounce in shadow", "atmosphere": "light mist in distance", "materials": "rough wet stone"}, transfer=["lighting direction and softness", "atmosphere"], keep_unchanged=["palette", "camera"], source="host_ai_vision")
    arch = gvei.analyze_reference("architecture", label="Ref B", observations={"architecture": "12th-century stone keep, irregular blocks, human scale doors", "materials": "chipped limestone with dirt in joints"}, transfer=["architecture proportions", "stone weathering"], keep_unchanged=["lighting"])
    mat = gvei.analyze_reference("material", label="Ref C", observations={"materials": "rough matte granite, subtle specular on worn edges, moss in damp crevices"}, transfer=["all materials"], keep_unchanged=["lighting", "architecture"])
    assert lit["status"] == "interpreted_by_host_ai_vision" and lit["observations"]["lighting"].startswith("warm low sun")
    assert lit["confidence"]["observed"] == ["atmosphere", "lighting", "materials"]
    assert lit["transfer_these"] == ["lighting direction and softness", "atmosphere"]
    assert lit["keep_unchanged"] == ["palette", "camera"]

    comp = gvei.compose_references([lit, arch, mat], target_label="old castle")
    assert comp["roles"]["lighting"] == ["Ref A"] and comp["roles"]["architecture"] == ["Ref B"] and comp["roles"]["material"] == ["Ref C"]
    # lighting from A wins for lighting; architecture from B; materials from C (role priority)
    assert comp["composed"]["lighting"]["from"] == "Ref A"
    assert comp["composed"]["atmosphere"]["from"] == "Ref A"
    assert comp["composed"]["architecture"]["from"] == "Ref B"
    assert comp["composed"]["materials"]["from"] == "Ref C" and "granite" in str(comp["composed"]["materials"]["value"])
    # material conflict between Ref A and Ref C resolved in favor of role=material; others kept
    conflict = next(c for c in comp["conflicts"] if c["field"] == "materials")
    assert conflict["chosen_from"] == "Ref C" and conflict["chosen_role"] == "material"
    assert any(o["from"] == "Ref A" for o in conflict["others"])
    # multiple refs without overlap keep only their own roles
    refs = gvei.compose_references([lit, gvei.analyze_reference("lighting", label="Ref D", observations={"lighting": "overcast diffuse cool daylight", "palette": "desaturated blue-grey"})])
    assert next(c for c in refs["conflicts"] if c["field"] == "lighting")["chosen_from"] == "Ref A"
    assert refs["composed"]["palette"]["from"] == "Ref D"  # color_grading/mood maps to palette role only if present; otherwise first contributor kept


def test_gvei_visual_bible_is_per_project_owner_gated_and_preserves_history(tmp_path: Path) -> None:
    game_a = make_godot_project(tmp_path / "a")
    game_b = tmp_path / "b" / "other_game"
    game_b.mkdir(parents=True)
    (game_b / "project.godot").write_text('config_version=5\n[application]\nconfig/name="Other"\n', encoding="utf-8")

    view = gvei.run_gvei(game_a, "بازی", mode="bible")
    assert view["exists"] is False and view["bible"]["project"] == "castle_game"
    assert view["bible"]["realism_scale"] is None

    upd = gvei.update_bible(game_a, {"art_direction": "grounded medieval realism with muted autumn palette", "realism_scale": 0.85, "lighting_language": ["low warm sun", "soft shadows", "cool bounce"], "performance_budget": {"target_fps": 60}, "target_platforms": ["PC"]}, approved_by="owner")
    assert upd["ok"] and set(upd["changed"]) == {"art_direction", "realism_scale", "lighting_language", "performance_budget", "target_platforms"}
    assert upd["bible"]["approved_decisions"][0]["by"] == "owner"
    md = Path(upd["artifacts"]["markdown"]).read_text(encoding="utf-8")
    assert "# GAME_VISUAL_BIBLE" in md and "grounded medieval realism" in md and "realism_scale" not in md.lower().split("## target realism")[0]
    # update again, lock requires approval
    locked = gvei.update_bible(game_a, {"locked_by_owner": True})
    assert locked["ok"] is False
    locked_ok = gvei.update_bible(game_a, {"locked_by_owner": True}, approved_by="owner", reason="direction approved")
    assert locked_ok["ok"] and locked_ok["bible"]["locked_by_owner"] is True
    assert len(locked_ok["bible"]["approved_decisions"]) == 2
    # unknown patch keys ignored; realism clamped
    clamped = gvei.update_bible(game_a, {"realism_scale": 5, "injected": "nope"})
    assert clamped["bible"]["realism_scale"] == 1.0 and "injected" not in clamped["bible"]
    assert "injected" not in clamped["changed"]

    # per-project isolation: game B does not inherit game A's Visual Bible
    vb = gvei.run_gvei(game_b, "", mode="bible")
    assert vb["exists"] is False and vb["bible"]["art_direction"] == "" and vb["bible"]["realism_scale"] is None
    assert "grounded medieval realism" not in json.dumps(vb["bible"])
    # stylized project is not pushed to photorealism: plan mentions non-goal / preserves style
    gvei.update_bible(game_b, {"realism_scale": 0.2, "art_direction": "stylized hand-painted"}, approved_by="owner")
    b_plan = gvei.visual_plan(game_b, "محیط واقعی‌تر به نظر برسه")
    assert b_plan["intent"]["ambiguous"] is True
    assert any("سبک هنری" in q for q in b_plan["clarification_questions"])
    assert "do_not_force_photorealism" in b_plan["intent"]["non_goals"]


def test_gvei_gap_validation_requires_real_output_evidence(tmp_path: Path) -> None:
    proj = make_godot_project(tmp_path)
    empty = gvei.gap_analysis(proj, "محیط واقعی‌تر باشه")
    assert empty["evidence_status"] == "no_observations" and empty["gaps"] == [] and empty["visual_verification"] == "not_performed"

    gap = gvei.gap_analysis(
        proj,
        "سنگ‌های قلعه قدیمی و طبیعی به نظر برسن",
        current={"materials": "uniform glossy grey blocks, no wear, sharp edges", "lighting": "flat bright ambient, hard shadows", "environment": "trees placed in a regular grid, identical scale"},
        target={"materials": "weathered rough stone with dirt in joints, chipped edges", "lighting": "warm directional key with soft shadows and cool bounce", "environment": "irregular clusters with varied species and scale"},
    )
    assert gap["evidence_status"] == "reported_observations"
    dims = {g["dimension"] for g in gap["gaps"]}
    assert {"materials", "lighting", "environment"} <= dims
    mat_gap = next(g for g in gap["gaps"] if g["dimension"] == "materials")
    assert mat_gap["evidence_status"] == "user_reported"
    assert "roughness" in " ".join(mat_gap["what_is_missing"]).lower() or "زبری" in " ".join(mat_gap["what_is_missing"])
    assert mat_gap["how_to_verify"] and "before/after" in mat_gap["how_to_verify"]
    assert mat_gap["engine_hint"], "Godot engine hints must be attached"
    assert gap["scores"]["per_dimension_status"]["materials"] == "different"
    assert "not an objective photorealism score" in gap["scores"]["note"] or "Subjective" in gap["scores"]["note"]
    assert gap["visual_verification"] == "not_performed"

    # gap from references only (no current observation) does not invent current facts
    ref_gap = gvei.gap_analysis(proj, "like reference", references=[{"role": "lighting", "label": "A", "observations": {"lighting": "moody rim light"}}])
    assert ref_gap["gaps"] and ref_gap["gaps"][0]["evidence_status"] == "reference_reported_target_only"
    assert "نامشخص" in ref_gap["gaps"][0]["current"] and ref_gap["visual_verification"] == "not_performed"

    # validation without evidence fails honestly
    no_ev = gvei.record_validation(proj, iteration=1, action="lighting", verdict="improved")
    assert no_ev["ok"] is False and no_ev["visual_verification"] == "not_performed" and no_ev["verdict"] == "unverified"
    only_paths = gvei.record_validation(proj, iteration=1, action="lighting", before="before.png", after="after.png")
    assert only_paths["ok"] is False and only_paths["visual_verification"] == "not_performed"
    log_path = proj / ".neuroforge" / "gvei" / "validation-log.json"
    assert not log_path.exists()
    # validation with reported observations records partial honestly
    partial = gvei.record_validation(proj, iteration=1, action="warm key light + soft shadows", before="before.png", after="after.png", observations={"lighting": {"before": "flat hard shadows", "after": "soft directional shadows, better form; materials still plastic"}, "materials": {"verdict": "still artificial"}}, target={"lighting": "warm soft", "materials": "weathered"}, verdict="partial", notes="نور بهتر شد ولی متریال هنوز مصنوعی است")
    assert partial["ok"] is True and partial["verdict"] == "partial"
    assert partial["visual_verification"] == "performed_reported_observations"
    assert partial["record"]["honesty"].startswith("Visual improvement is claimed only")
    assert "هنوز" in partial["next_step"]
    stored = json.loads(log_path.read_text(encoding="utf-8"))
    assert stored["schema"] == "gvei-validation-log/v1" and len(stored["entries"]) == 1
    worse = gvei.record_validation(proj, iteration=2, action="aggressive bloom", before="a.png", after="b.png", observations={"lighting": "washed out"}, verdict="worse")
    assert worse["verdict"] == "worse" and "ردشده" in worse["next_step"]
    # iteration 3 with pixel evidence
    pix = gvei.record_validation(proj, iteration=3, action="grading", before="a.png", after="c.png", observations={"palette": "matched"}, verdict="improved", pixel_evidence=True)
    assert pix["visual_verification"] == "verified_with_pixel_evidence" and len(json.loads(log_path.read_text(encoding="utf-8"))["entries"]) == 3


def test_gvei_cli_mcp_planner_and_full_run(tmp_path: Path) -> None:
    proj = make_godot_project(tmp_path)
    # CLI intent
    r = run_cli(["gvei", "intent", "--project", str(proj), "--request", "گرافیک بازی بهتر بشه ولی موتور رو عوض نکن", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    intent = json.loads(r.stdout.decode("utf-8"))
    assert intent["primary_dimension"] == "visual_quality" and "engine_or_renderer_upgrade_not_implied" in intent["non_goals"]
    # CLI run writes artifacts
    r = run_cli(["gvei", "run", "--project", str(proj), "--request", "محیط قلعه طبیعی‌تر و سینمایی‌تر بشه", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    full = json.loads(r.stdout.decode("utf-8"))
    assert full["engine"]["engine"] == "godot" and full["domain"] == "GVEI"
    assert full["plan"]["engine_upgrade"]["recommended"] is False
    assert full["source_modified"] is False and full["visual_verification"] == "not_performed"
    report_md = Path(full["artifacts"]["report_md"])
    assert report_md.is_file() and Path(full["artifacts"]["report_json"]).is_file()
    md = report_md.read_text(encoding="utf-8")
    assert "Engine-aware plan" in md and "not_performed" in md and "Godot" in md
    # CLI engines via MCP
    from neuroforge.mcp import TOOL_SCHEMAS, call_tool
    assert "gvei" in TOOL_SCHEMAS and "reference" in TOOL_SCHEMAS["gvei"]["inputSchema"]["properties"]["action"]["enum"]
    m = call_tool("gvei", {"action": "engines"}, str(proj))
    assert m["ok"] and m["engine"] == "godot"
    m2 = call_tool("gvei", {"action": "plan", "request": "make the forest more natural"}, str(proj))
    assert m2["ok"] and m2["engine_upgrade"]["recommended"] is False and m2["planned_actions"]
    m3 = call_tool("gvei", {"action": "validate", "validation": {"before": "a.png", "after": "b.png"}}, str(proj))
    assert m3["ok"] is False and m3["visual_verification"] == "not_performed"
    # planner routing
    from neuroforge.planner import build_plan
    plan = build_plan(proj, "میخوام گرافیک بازی طبیعی‌تر و نورپردازی سینمایی‌تر بشه", mode="task")
    ids = [x["id"] for x in plan["route"]["maps"]]
    assert "NF-22" in ids, ids
    assert plan["gvei"]["apply"] is True and plan["gvei"]["engine"] == "godot"
    assert ids.index("NF-22") < ids.index("NF-19") if "NF-19" in ids else True
    assert any("GVEI" in r for r in plan["risks"])
    assert any("GVEI" in a for a in plan["blueprint"]["acceptance_criteria"])
    assert plan["advanced_capabilities"]["game_visual_experience"]["command"].startswith("neuroforge gvei")
    # gameplay-only request must not force GVEI
    logic = build_plan(proj, "باگ ذخیره بازی رو در کد GDScript درست کن", mode="task")
    assert logic["gvei"]["apply"] is False and "NF-22" not in [x["id"] for x in logic["route"]["maps"]]
