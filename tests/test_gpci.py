"""Tests for GPCI — Game Product Completeness Intelligence (NF-23)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from neuroforge import gpci

ROOT = Path(__file__).resolve().parents[1]


def run_cli(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-X", "utf8", "-m", "neuroforge", *args], cwd=str(ROOT), env=env, capture_output=True)


def make_game(base: Path, name: str = "castle_game", *, files: dict[str, str] | None = None, renderer: str = "forward_plus") -> Path:
    project = base / name
    (project / "scenes").mkdir(parents=True)
    (project / "project.godot").write_text(
        f'config_version=5\n[application]\nconfig/name="{name}"\n[rendering]\nrenderer/rendering_method="{renderer}"\n', encoding="utf-8",
    )
    (project / "scenes" / "main.tscn").write_text("[gd_scene format=3]\n[node name=\"Main\" type=\"Node3D\"]\n", encoding="utf-8")
    for rel, content in (files or {}).items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return project


def row(payload: dict, fid: str) -> dict:
    return next(r for r in payload["matrix"] if r["feature_id"] == fid)


def test_gpci_discovery_genre_platform_and_assumptions(tmp_path: Path) -> None:
    proj = make_game(tmp_path)
    d = gpci.discover_product(proj, "بازی موبایل پازل بدون دیالوگ بساز")
    assert d["domain"] == "GPCI" and d["engine"] == "godot"
    assert d["genre"] == "puzzle" and d["genre_source"] == "request"
    assert d["platforms"] == ["mobile"] and d["platform_source"] == "request"
    assert d["has_dialogue"] is False and d["dialogue_source"] == "request_no_dialogue"
    assert d["multiplayer"] is False
    assert d["has_voice"] is False

    # request with Darksiders hint → action_adventure + PC + multiplayer inferred from single-player absent? default single-player assumption recorded
    d2 = gpci.discover_product(proj, "یه بازی در سبک Darksiders Genesis برای PC بساز")
    assert d2["genre"] == "action_adventure" and d2["platform_source"] == "request" and "pc" in d2["platforms"]
    assert d2["multiplayer"] is False and d2["multiplayer_source"] == "default_single_player_assumed"
    assert any(a.startswith("single_player_assumed") for a in d2["assumptions"])

    # no signals at all → unknown genre, assumed pc flagged, open questions present
    empty = tmp_path / "no_signals_game"
    empty.mkdir()
    d3 = gpci.discover_product(empty, "")
    assert d3["genre"] == "unknown" and d3["genre_source"] == "not_detected"
    assert d3["platform_source"] == "assumed_default_pc" and any("platform_assumed_pc" in a for a in d3["assumptions"])
    assert d3["open_questions"]

    # project code evidence: multiplayer network + dialogue + voice files + export presets + 2D nodes
    rich = make_game(
        tmp_path, "online_story",
        files={
            "export_presets.cfg": '[preset.0]\nname="Windows Desktop"\n[preset.1]\nname="Android"\n',
            "network.gd": "extends Node\nvar peer = ENetMultiplayerPeer.new()\nfunc host(): peer.create_server(7777)\n",
            "dialogue.gd": "extends Node\nfunc show_dialogue(text): pass\nvar subtitle_label: Label\n",
            "voice/dialogue_voice_01.ogg": "",
            "sprite.gd": "extends Node2D\nextends CharacterBody2D\n",
            "translations/fa.csv": "keys,fa\nhello,سلام\n",
            "translations/en.csv": "keys,en\nhello,hello\n",
        },
    )
    d4 = gpci.discover_product(rich, "بازی داستانی چند نفره با دوبله فارسی و انگلیسی")
    assert d4["multiplayer"] is True
    # platforms from export presets (pc + mobile) when request has no platform keyword
    assert "pc" in d4["platforms"] and "mobile" in d4["platforms"] and d4["platform_source"] == "export_presets"
    assert d4["has_dialogue"] is True and d4["dialogue_source"] == "project_code"
    assert d4["has_voice"] is True and d4["has_audio"] is True
    assert d4["is_2d"] is True
    assert d4["rtl_requested"] is True and "fa" in d4["languages"] and "en" in d4["languages"] and d4["multi_language"] is True
    assert d4["systems"]["multiplayer_network"] and d4["systems"]["dialogue_or_caption_system"]


def test_gpci_singleplayer_mobile_nodialogue_do_not_get_irrelevant_requirements(tmp_path: Path) -> None:
    proj = make_game(tmp_path)
    payload = gpci.run_gpci(proj, "بازی موبایل پازل بدون دیالوگ بساز", has_voice=False)
    assert payload["ok"] and payload["mode"] == "run"
    # single-player: no multiplayer / voice chat / lobby requirements
    for fid in ("voice_chat_volume", "multiplayer_lobby", "matchmaking", "reconnect_handling", "network_status", "account_management", "privacy_settings", "anti_cheat", "parental_controls"):
        assert row(payload, fid)["priority"] == "NOT_APPLICABLE", fid
        assert row(payload, fid)["product_status"] == "NOT_APPLICABLE"
    # mobile: no PC resolution / window / refresh / mouse-only / PC keyboard-only PC display settings
    for fid in ("resolution_selection", "window_modes", "refresh_rate", "vsync", "fps_limit", "graphics_quality_presets", "texture_quality", "shadow_quality", "anti_aliasing", "fov", "mouse_sensitivity", "mod_support", "keyboard_remap"):
        assert row(payload, fid)["priority"] == "NOT_APPLICABLE", fid
    assert row(payload, "touch_controls")["priority"] == "REQUIRED"
    assert row(payload, "mobile_performance_settings")["priority"] == "STRONGLY_RECOMMENDED"
    assert row(payload, "orientation_handling")["priority"] == "STRONGLY_RECOMMENDED"
    # no dialogue: no dialogue subtitles, no speaker names, no audio language, no dialogue volume
    for fid in ("dialogue_subtitles", "environmental_captions", "speaker_names", "audio_language", "subtitle_language", "dialogue_volume", "hearing_accessibility"):
        assert row(payload, fid)["priority"] == "NOT_APPLICABLE", fid
    # no camera in a puzzle 2D game → camera shake / FOV not applicable
    assert row(payload, "camera_shake_reduction")["priority"] == "NOT_APPLICABLE"
    # missing accessibility still distinguished from irrelevant accessibility
    assert row(payload, "colorblind_modes")["priority"] == "REQUIRED" and row(payload, "colorblind_modes")["product_status"] != "NOT_APPLICABLE"
    assert row(payload, "adjustable_text_size")["priority"] == "REQUIRED"
    assert row(payload, "controller_support")["priority"] == "OPTIONAL"
    assert row(payload, "touch_controls")["product_status"] in {"NOT_IMPLEMENTED", "BLOCKED"}
    # NOT_APPLICABLE never reduces readiness; no single overall percentage
    assess = payload["assessment"]
    assert assess["overall_percentage"] is None
    assert "no single arbitrary completeness percentage" in assess["no_single_score_note"].lower() or "no single arbitrary" in assess["no_single_score_note"].lower()
    assert assess["counts"]["not_applicable"] > 20
    assert all(v["not_applicable"] > 0 or v["applicable"] > 0 for v in assess["dimensions"].values())
    # excluded features are listed with reasons in the artifact
    md = Path(payload["artifacts"]["requirements_md"]).read_text(encoding="utf-8")
    assert "Excluded / not-applicable features" in md and "single-player product" in md and "platform not targeted" in md
    assert "no dialogue/cutscene system" in md
    # mobile platforms excluded from PC-only feature rows' limitations? excluded list mentions platform
    assert row(payload, "resolution_selection")["priority_reason"].startswith("platform not targeted")


def test_gpci_genre_platform_voice_and_unsupported_engine_capabilities(tmp_path: Path) -> None:
    proj = make_game(tmp_path)
    # PC action-adventure first-person voiced single-player
    pc = gpci.run_gpci(proj, "بازی اکشن ماجراجویی اول شخص برای PC با دوبله انگلیسی و دیالوگ بساز")
    assert pc["context"]["genre"] == "action_adventure" and pc["context"]["has_voice"] is True and pc["context"]["has_dialogue"] is True
    assert row(pc, "resolution_selection")["priority"] == "REQUIRED"
    assert row(pc, "window_modes")["priority"] == "REQUIRED"
    assert row(pc, "fov")["priority"] in {"STRONGLY_RECOMMENDED", "OPTIONAL"} and row(pc, "fov")["priority"] != "NOT_APPLICABLE"
    assert row(pc, "dialogue_volume")["priority"] == "REQUIRED"
    assert row(pc, "dialogue_subtitles")["priority"] == "REQUIRED"
    assert row(pc, "subtitles_toggle")["priority"] == "REQUIRED"
    assert row(pc, "speaker_names")["priority"] == "STRONGLY_RECOMMENDED"
    assert row(pc, "camera_shake_reduction")["priority"] != "NOT_APPLICABLE"
    assert row(pc, "voice_chat_volume")["priority"] == "NOT_APPLICABLE"
    # Godot: native frame generation unsupported → NOT_APPLICABLE (never offered as available); upscaling CONDITIONAL
    fg = row(pc, "frame_generation")
    assert fg["priority"] == "NOT_APPLICABLE" and "not natively supported" in fg["priority_reason"] and "Godot" in fg["priority_reason"]
    assert row(pc, "upscaling")["priority"] == "CONDITIONAL" and "only when supported" in row(pc, "upscaling")["priority_reason"]
    # no voice → audio_language not applicable even with dialogue
    unvoiced = gpci.run_gpci(proj, "بازی اکشن ماجراجویی برای PC با دیالوگ ولی بدون دوبله", has_voice=False)
    assert row(unvoiced, "audio_language")["priority"] == "NOT_APPLICABLE"
    assert row(unvoiced, "dialogue_volume")["priority"] == "OPTIONAL"
    assert row(unvoiced, "dialogue_subtitles")["priority"] == "REQUIRED"

    # 2D platformer → FOV / motion blur / view distance N/A; puzzle → leaderboards optional, camera shake N/A
    p2d = gpci.run_gpci(proj, "بازی پلتفرمر دوبعدی برای PC بساز")
    assert row(p2d, "fov")["priority"] == "NOT_APPLICABLE"
    assert row(p2d, "motion_blur")["priority"] == "NOT_APPLICABLE"
    assert row(p2d, "view_distance")["priority"] == "NOT_APPLICABLE"

    # Competitive multiplayer → network features required/recommended; difficulty assist conditional; pause-speed N/A
    comp = gpci.run_gpci(proj, "بازی آنلاین رقابتی چند نفره برای PC بساز")
    assert comp["context"]["genre"] == "competitive_multiplayer" and comp["context"]["multiplayer"] is True
    for fid in ("multiplayer_lobby", "matchmaking", "reconnect_handling", "network_status"):
        assert row(comp, fid)["priority"] in {"REQUIRED", "STRONGLY_RECOMMENDED"}, fid
        assert row(comp, fid)["priority"] != "NOT_APPLICABLE"
    assert row(comp, "voice_chat_volume")["priority"] == "STRONGLY_RECOMMENDED"
    assert row(comp, "difficulty_assistance")["priority"] == "CONDITIONAL"
    assert row(comp, "pause_speed_adjust")["priority"] == "NOT_APPLICABLE"
    assert row(comp, "anti_cheat")["priority"] == "OPTIONAL"

    # Console target: controller support REQUIRED, mod support NOT_APPLICABLE; Unreal frame generation conditional
    unreal = tmp_path / "unreal_game"
    unreal.mkdir()
    (unreal / "Ruin.uproject").write_text(json.dumps({"EngineAssociation": "5.4"}), encoding="utf-8")
    console = gpci.run_gpci(unreal, "بازی اکشن ماجراجویی برای PlayStation 5 بساز")
    assert console["context"]["engine"] == "unreal" and "console" in console["context"]["platforms"]
    assert row(console, "controller_support")["priority"] == "REQUIRED"
    assert row(console, "resolution_selection")["priority"] == "NOT_APPLICABLE"
    assert row(console, "mod_support")["priority"] == "NOT_APPLICABLE"
    assert row(console, "frame_generation")["priority"] == "CONDITIONAL"
    assert row(console, "vibration")["priority"] == "REQUIRED"
    assert row(console, "voice_chat_volume")["priority"] == "NOT_APPLICABLE"  # single-player assumed


def test_gpci_menu_only_is_not_implemented_and_verification_requires_evidence(tmp_path: Path) -> None:
    ui_only = make_game(tmp_path, "menu_only", files={
        "ui/settings_menu.gd": 'extends Control\nfunc _ready():\n\tvar label = Label.new()\n\tlabel.text = "Subtitles"\n\tadd_child(label)\n\t# Resolution / V-Sync / Master Volume / Colorblind Mode labels only\n',
    })
    payload = gpci.run_gpci(ui_only, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    sub = row(payload, "dialogue_subtitles")
    assert sub["ui_signal"] is True and sub["logic_signal"] is False
    assert sub["implementation_status"] == "PARTIALLY_IMPLEMENTED"
    assert sub["product_status"] == "PARTIALLY_IMPLEMENTED"
    assert sub["menu_only_suspected"] is True
    assert sub["product_status"] not in {"IMPLEMENTED", "VERIFIED"}
    res = row(payload, "resolution_selection")
    assert res["priority"] == "REQUIRED" and res["product_status"] != "IMPLEMENTED" and res["menu_only_suspected"] is True
    # static only is never auto-verified
    auto = gpci.run_gpci(ui_only, "", mode="verify", feature="resolution_selection", evidence="x", passed=True, auto_verify_from_static=True)
    assert auto["ok"] is False and "never" in auto["error"].lower()

    wired = make_game(tmp_path, "wired_game", files={
        "ui/settings_menu.gd": 'extends Control\nfunc apply_settings():\n\tDisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)\n\tDisplayServer.window_set_size(Vector2i(1280,720))\n\tAudioServer.set_bus_volume_db(0, linear_to_db(0.8))\n',
        "autoload/settings_manager.gd": 'extends Node\nfunc save_settings():\n\tvar cfg = ConfigFile.new()\n\tcfg.save("user://settings.cfg")\nfunc load_settings():\n\tvar cfg = ConfigFile.new()\n\tcfg.load("user://settings.cfg")\n',
    })
    wired_payload = gpci.run_gpci(wired, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    # "Subtitles" label missing in wired? Add ui-only subtitle text into wired to prove logic+ui matters
    (wired / "ui" / "subtitle_ui.gd").write_text('extends CanvasLayer\nvar subtitles_enabled := true\nvar subtitle_label: Label\nfunc show_subtitle(text):\n\tsubtitle_label.text = text\n\tsubtitle_label.visible = subtitles_enabled\n', encoding="utf-8")
    wired_payload = gpci.run_gpci(wired, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    res2 = row(wired_payload, "resolution_selection")
    assert res2["logic_signal"] is True and res2["implementation_status"] == "IMPLEMENTED_STATIC_ONLY" and res2["product_status"] == "IMPLEMENTED"
    assert res2["product_status"] != "VERIFIED"
    assert row(wired_payload, "master_volume")["implementation_status"] == "IMPLEMENTED_STATIC_ONLY"
    assert row(wired_payload, "dialogue_subtitles")["product_status"] == "IMPLEMENTED"
    assert row(wired_payload, "main_menu")["product_status"] != "IMPLEMENTED"
    # dependency present for audio (AudioServer) & display API; input not present → keyboard_remap BLOCKED
    assert row(wired_payload, "keyboard_remap")["missing_dependencies"] == ["input_action_system"]
    assert row(wired_payload, "keyboard_remap")["product_status"] == "BLOCKED"
    # verification without evidence fails and does not change status
    bad = gpci.run_gpci(wired, "", mode="verify", feature="resolution_selection", evidence="", method="engine_run", passed=True)
    assert bad["ok"] is False and bad["functional_verification"] == "not_performed"
    unknown = gpci.run_gpci(wired, "", mode="verify", feature="not_a_feature", evidence="ran", passed=True)
    assert unknown["ok"] is False
    # failed verification keeps not verified
    failed = gpci.run_gpci(wired, "", mode="verify", feature="resolution_selection", evidence="Selected 4K on 1080p monitor: option listed but no display mode exists and game crashed", method="engine_run", passed=False)
    assert failed["ok"] is True and failed["functional_verification"] == "failed" and failed["entry"]["verdict"] == "failed"
    after_fail = gpci.run_gpci(wired, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    assert row(after_fail, "resolution_selection")["product_status"] not in {"VERIFIED", "IMPLEMENTED"}
    # passed verification with evidence → VERIFIED, assessment counts update
    ok = gpci.run_gpci(wired, "", mode="verify", feature="resolution_selection", evidence="Ran engine: switched 1280x720→1920x1080, window/rendering changed, UI usable, reverted unsupported mode, persisted after restart", method="engine_run", passed=True)
    assert ok["ok"] is True and ok["functional_verification"] == "verified" and ok["entry"]["verdict"] == "verified"
    after_ok = gpci.run_gpci(wired, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    rr = row(after_ok, "resolution_selection")
    assert rr["product_status"] == "VERIFIED" and rr["implementation_status"] == "VERIFIED" and rr["verified_evidence"].startswith("Ran engine")
    assert "resolution_selection" in after_ok["assessment"]["dimensions"]["player_settings"]["verified_features"]
    assert after_ok["assessment"]["dimensions"]["player_settings"]["verified"] >= 1
    assert after_ok["functional_verification"] == "partially_recorded_with_evidence"
    log = json.loads((wired / ".neuroforge" / "gpci" / "verification-log.json").read_text(encoding="utf-8"))
    assert log["schema"] == "gpci-verification-log/v1" and len(log["entries"]) == 2


def test_gpci_dependencies_discovery_roguelike_and_unknown_genre(tmp_path: Path) -> None:
    empty = make_game(tmp_path, "empty_game")
    payload = gpci.run_gpci(empty, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    # empty project: display API missing → resolution BLOCKED with sequence; audio bus missing → master volume BLOCKED
    res = row(payload, "resolution_selection")
    assert res["product_status"] == "BLOCKED" and res["missing_dependencies"] == ["display_api"] and res["blocked_reason"]
    deps = payload["dependencies"]
    gap_subs = {g["subsystem"]: g for g in deps["dependency_gaps"]}
    assert "display_api" in gap_subs and "audio_bus_system" in gap_subs and "dialogue_or_caption_system" in gap_subs
    display_gap = gap_subs["display_api"]
    assert "resolution_selection" in display_gap["needed_by"] and len(display_gap["proposed_sequence"]) == 3
    assert "window_modes" in display_gap["needed_by"]
    assert gap_subs["dialogue_or_caption_system"]["needed_by"] and "dialogue_subtitles" in gap_subs["dialogue_or_caption_system"]["needed_by"]
    assert deps["missing_subsystems"] and "implement" in display_gap["why"].lower() or "fake" in display_gap["why"].lower()
    # snapshot isolation check after pause menu exists in code
    with_pause = make_game(tmp_path, "pause_game", files={"pause.gd": 'extends Node\nfunc pause_menu():\n\tget_tree().paused = true\n\tTime.time_scale = 0\n'})
    p2 = gpci.run_gpci(with_pause, "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی بساز")
    assert row(p2, "pause_menu")["logic_signal"] is True and row(p2, "pause_menu")["product_status"] == "IMPLEMENTED"
    assert row(p2, "main_menu")["product_status"] != "IMPLEMENTED"

    # roguelike discovery: design-conditional features listed; save_load NOT_APPLICABLE; leaderboards recommended
    rog = gpci.run_gpci(empty, "بازی راگ‌لایک برای PC بساز")
    assert rog["context"]["genre"] == "roguelike"
    feats = rog["feature_discovery"]
    ids = {f["id"] for f in feats["expected_features"]}
    assert {"run_progression", "meta_progression", "run_statistics"} <= ids
    assert any(f.get("design_conditional") for f in feats["expected_features"])
    assert row(rog, "save_load_system")["priority"] == "NOT_APPLICABLE"
    assert row(rog, "leaderboards")["priority"] == "OPTIONAL"
    assert row(rog, "autosave")["priority"] == "STRONGLY_RECOMMENDED"

    # unknown genre: genre-dependent features NEEDS_USER_DECISION, core/accessibility still decided
    unk = gpci.run_gpci(empty, "")
    assert unk["context"]["genre"] == "unknown"
    assert row(unk, "fov")["priority"] == "NEEDS_USER_DECISION" and row(unk, "fov")["product_status"] == "NEEDS_USER_DECISION"
    assert row(unk, "colorblind_modes")["priority"] == "REQUIRED"
    assert row(unk, "master_volume")["priority"] == "REQUIRED"
    assert unk["assessment"]["counts"]["needs_user_decision"] > 0
    assert any("genre" in q.lower() or "Genre" in q for q in unk["open_questions"])
    assert any("platform" in q.lower() for q in unk["open_questions"])
    # owner override resolves unknown genre and records it
    ov = gpci.run_gpci(empty, "", genre="platformer", platforms=["console"], multiplayer=False)
    assert ov["context"]["genre"] == "platformer" and ov["context"]["genre_source"] == "owner_override" and "console" in ov["context"]["platforms"]
    assert "genre=platformer" in ov["context"]["overrides"] and row(ov, "fov")["priority"] != "NEEDS_USER_DECISION"
    assert row(ov, "controller_support")["priority"] == "REQUIRED"

    # dependency mode alone works
    dep = gpci.run_gpci(empty, "بازی پازل موبایل بدون دیالوگ", mode="dependencies")
    assert dep["ok"] and "missing_subsystems" in dep and "dependency_gaps" in dep


def test_gpci_cli_mcp_planner_artifacts(tmp_path: Path) -> None:
    proj = make_game(tmp_path, "steam_game", files={
        "ui/settings_menu.gd": 'extends Control\nfunc apply_settings():\n\tDisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)\n\tDisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED)\n\tEngine.max_fps = 60\n',
    })
    r = run_cli(["gpci", "discover", "--project", str(proj), "--request", "Prepare this game for PC release on Steam with controller support and subtitles", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    disc = json.loads(r.stdout.decode("utf-8"))
    assert disc["mode"] == "discover" and "pc" in disc["platforms"] and disc["multiplayer"] is False
    # CLI run + artifact files
    r = run_cli(["gpci", "run", "--project", str(proj), "--request", "بازی اکشن ماجراجویی برای PC با دیالوگ انگلیسی و دوبله، آماده انتشار روی Steam", "--genre", "action_adventure", "--languages", "en,fa", "--distribution", "steam", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    full = json.loads(r.stdout.decode("utf-8"))
    assert full["domain"] == "GPCI" and full["context"]["genre"] == "action_adventure" and full["context"]["has_voice"] is True
    assert full["source_modified"] is False
    md_path = Path(full["artifacts"]["requirements_md"])
    js_path = Path(full["artifacts"]["requirements_json"])
    assert md_path.is_file() and js_path.is_file()
    md = md_path.read_text(encoding="utf-8")
    assert "# GAME_PRODUCT_REQUIREMENTS" in md and "Completeness assessment" in md and "Feature dependency plan" in md and "Verification protocol" in md
    assert "no single arbitrary completeness percentage" in md.lower() or "NO single arbitrary" in md
    assert "menu option alone is NOT implemented" in md
    assert "achievements" in md and "GAMEPAD" not in md
    ach = row(full, "achievements")
    assert ach["priority"] == "STRONGLY_RECOMMENDED"  # steam/console store achievements
    assert row(full, "frame_generation")["priority"] == "NOT_APPLICABLE"
    # CLI verify without evidence exits 1; with evidence exits 0 and marks verified
    r = run_cli(["gpci", "verify", "--project", str(proj), "--feature", "vsync", "--evidence", "", "--passed", "--json"])
    assert r.returncode == 1
    r = run_cli(["gpci", "verify", "--project", str(proj), "--feature", "vsync", "--evidence", "Ran the game: toggled V-Sync, tearing/frame pacing changed, persisted after restart", "--method", "engine_run", "--passed", "--json"])
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    ver = json.loads(r.stdout.decode("utf-8"))
    assert ver["ok"] is True and ver["functional_verification"] == "verified"

    # MCP
    from neuroforge.mcp import TOOL_SCHEMAS, call_tool
    assert "gpci" in TOOL_SCHEMAS and "verify" in TOOL_SCHEMAS["gpci"]["inputSchema"]["properties"]["action"]["enum"]
    m = call_tool("gpci", {"action": "assess", "request": "بازی پازل موبایل بدون دیالوگ"}, str(proj))
    assert m["ok"] and m["assessment"]["overall_percentage"] is None and m["functional_verification"] in {"partially_recorded_with_evidence", "not_performed"}
    m2 = call_tool("gpci", {"action": "verify", "feature": "vsync", "evidence": ""}, str(proj))
    assert m2["ok"] is False

    # planner: game product request routes NF-23; pure visual GVEI request doesn't force GPCI
    from neuroforge.planner import build_plan
    plan = build_plan(proj, "بازی من تنظیمات صدا و زیرنویس و رزولوشن نداره؛ امکانات استاندارد و دسترسی‌پذیری رو کامل کن", mode="task")
    ids = [x["id"] for x in plan["route"]["maps"]]
    assert "NF-23" in ids, ids
    assert plan["gpci"]["apply"] is True and plan["gpci"]["domain"] == "GPCI" and plan["gpci"]["engine"] == "godot"
    assert any("GPCI" in r for r in plan["risks"])
    assert any("GPCI" in a for a in plan["blueprint"]["acceptance_criteria"])
    assert plan["advanced_capabilities"]["game_product_completeness"]["command"].startswith("neuroforge gpci")
    if "NF-22" in ids:
        assert ids.index("NF-22") < ids.index("NF-23")
    if "NF-19" in ids:
        assert ids.index("NF-23") < ids.index("NF-19")
    visual_only = build_plan(proj, "میخوام گرافیک بازی طبیعی‌تر و نورپردازی سینمایی‌تر بشه", mode="task")
    assert visual_only["gvei"]["apply"] is True and visual_only["gpci"]["apply"] is False
    logic_only = build_plan(proj, "باگ ذخیره بازی رو در کد GDScript درست کن", mode="task")
    assert logic_only["gpci"]["apply"] is False and "NF-23" not in [x["id"] for x in logic_only["route"]["maps"]]
