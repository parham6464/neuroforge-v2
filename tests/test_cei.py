from __future__ import annotations

import json
from pathlib import Path

from conftest import run_cli

from neuroforge import cei, csae
from neuroforge.planner import build_plan


def make_ui_project(root: Path, *, messy_css: bool = True) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "app").mkdir(exist_ok=True)
    (root / "app" / "__init__.py").write_text("", encoding="utf-8")
    (root / "README.md").write_text("# Demo Shop\n\nفروشگاه اینترنتی برای مشتریان ایرانی.\n", encoding="utf-8")
    if messy_css:
        css = ":root { --text: #777777; --bg: #888888; }\n" + "\n".join(f".c{i} {{ color: #{i:02x}{i % 10:01x}{i % 7:01x}; background: linear-gradient(#fff, #eee); }}" for i in range(10, 44))
        css += "\n" + "\n".join(f".g{i} {{ background: linear-gradient(90deg, #111, #222); }}" for i in range(10))
        css += "\n.a { font-family: Arial; } .b { font-family: Tahoma; } .c { font-family: Georgia; } .d { font-family: Courier; }\n"
        css += ".r1 { border-radius: 2px; } .r2 { border-radius: 4px; } .r3 { border-radius: 9px; } .r4 { border-radius: 13px; } .r5 { border-radius: 21px; } .r6 { border-radius: 33px; }\n"
        css += "@keyframes bob { from { transform: translateY(0); } to { transform: translateY(-6px); } }\n.hero { animation: bob 1.2s infinite; backdrop-filter: blur(8px); }\n"
        (root / "src" / "styles.css").write_text(css, encoding="utf-8")
        (root / "src" / "App.tsx").write_text("export function App() { return <main className='hero'>فروشگاه</main>; }\n", encoding="utf-8")
    else:
        (root / "src" / "styles.css").write_text(
            ":root { --bg: #ffffff; --surface: #f8fafc; --text: #101828; --muted: #545d6e; --primary: #2456e6; }\n"
            ".card { color: var(--text); background: var(--surface); border-radius: 14px; padding: 16px; }\n"
            "@media (max-width: 720px) { .card { padding: 12px; } }\n"
            "@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }\n",
            encoding="utf-8",
        )
        (root / "src" / "App.tsx").write_text("export function App() { return <main>Clean</main>; }\n", encoding="utf-8")
    return root


def test_cei_opportunities_are_context_aware_and_reject_dark_patterns(tmp_path: Path) -> None:
    project = make_ui_project(tmp_path / "restaurant")
    rest = cei.discover_opportunities(project, "برای رستوران‌مان تم مناسبتی نوروز و شب یلدا و منوی فصلی با پنل مدیریت می‌خواهم")
    assert rest["profile"]["product_category"] == "restaurant"
    assert rest["profile"]["primary_language"] == "fa" and rest["profile"]["direction"] == "rtl"
    assert rest["profile"]["timezone"] == "Asia/Tehran"
    assert "iran_persian_context" in rest["profile"]["region_hints"]
    cats = {o["category"] for o in rest["opportunities"]}
    assert {"seasonal_theme", "storytelling", "event_experience"} <= cats
    rec_titles = " ".join(o["title"] for o in rest["opportunities"] if o["id"] in rest["recommended"])
    assert "منوی فصلی" in rec_titles or "مناسبتی" in rec_titles
    for op in rest["opportunities"]:
        assert op["value_class"] in cei.VALUE_CLASSES
        assert op["status"] == "proposed"
        assert op["rationale"] and op["reusable_component"] and op["accessibility"] and op["performance"]
        assert set(op["factors"]) == {"business_value", "user_delight", "brand_fit", "effort"}
        assert isinstance(op["panel_controls_for_csae"], list)
    assert all(o["value_class"] != "NOT_RECOMMENDED" for o in rest["opportunities"])

    saas = cei.discover_opportunities(project, "Design a polished SaaS dashboard onboarding experience with plans and billing")
    assert saas["profile"]["product_category"] == "saas"
    saas_by_cat = {o["category"]: o for o in saas["opportunities"]}
    assert "onboarding" in saas_by_cat and saas_by_cat["onboarding"]["value_class"] == "HIGH_VALUE"
    assert "micro_interaction" in saas_by_cat
    not_rec = [o for o in saas["opportunities"] if o["value_class"] == "NOT_RECOMMENDED"]
    assert not_rec and "gamification" in not_rec[0]["category"]
    assert not_rec[0]["id"] not in saas["recommended"]
    assert any(item["id"] == not_rec[0]["id"] for item in saas["not_recommended"])
    # recommendations never include NOT_RECOMMENDED
    by_id = {o["id"]: o for o in saas["opportunities"]}
    assert all(by_id[i]["value_class"] in {"HIGH_VALUE", "CONTEXTUALLY_USEFUL"} for i in saas["recommended"])

    store = cei.discover_opportunities(project, "Build an ecommerce store; seasonal storefront for Black Friday and product storytelling")
    assert store["profile"]["product_category"] == "ecommerce"
    store_cats = {o["category"]: o for o in store["opportunities"]}
    assert "seasonal_theme" in store_cats and "storytelling" in store_cats and "campaign" in store_cats
    countdown = next(o for o in store["opportunities"] if "countdown" in o["reusable_component"].lower() or "شمارش" in o["title"])
    assert "deceptive" in countdown["safety_notes"].lower() or "fabricate" in countdown["safety_notes"].lower() or "never" in countdown["safety_notes"].lower()
    # Opportunities are proposals, never claimed as implemented.
    assert all(o["status"] == "proposed" for o in store["opportunities"])


def test_cei_theme_tokens_validate_contrast_and_block_unsafe_css(tmp_path: Path) -> None:
    assert cei.contrast_ratio("#000000", "#ffffff") == 21.0
    assert cei.contrast_ratio("#777777", "#888888") < 2
    for tid, theme in cei.THEME_PRESETS.items():
        v = cei.validate_theme({**theme, "id": tid})
        assert v["ok"] is True, (tid, v["issues"])
        assert v["contrast_checks"] and all(c["wcag_aa_text"] for c in v["contrast_checks"]), tid
    css = cei.theme_css("spring_nowruz")
    assert css["ok"] and css["safe_to_apply"] is True
    assert 'data-cei-theme="spring_nowruz"' in css["css_variables"]
    assert "--cei-primary:" in css["css_variables"] and "prefers-reduced-motion" in css["css_variables"]
    assert css["validation"]["reduced_motion_required"] is True
    # Low contrast theme is rejected with evidence.
    bad = json.loads(json.dumps(cei.THEME_PRESETS["brand_default"]))
    bad["tokens"]["colors"]["text"] = "#777777"
    bad["tokens"]["colors"]["bg"] = "#888888"
    bad["tokens"]["colors"]["surface"] = "#888888"
    v_bad = cei.validate_theme({"id": "bad", **bad})
    assert v_bad["ok"] is False and any("contrast" in i for i in v_bad["issues"])
    assert cei.theme_css("bad", {"id": "bad", **bad})["safe_to_apply"] is False
    # Arbitrary CSS/JS/template injection through token values is rejected.
    inject = json.loads(json.dumps(cei.THEME_PRESETS["brand_default"]))
    inject["tokens"]["colors"]["bg"] = "red; } body { display:none } .x { color: red"
    inject["tokens"]["typography"]["font_family"] = "Arial; background:url(javascript:alert(1))"
    inject["tokens"]["motion"]["duration"] = "999ms; animation: evil 1s"
    v_inject = cei.validate_theme({"id": "evil", **inject})
    assert v_inject["ok"] is False
    joined = " ".join(v_inject["issues"]).lower()
    assert "colors.bg" in joined and "font_family" in joined and "motion.duration" in joined
    assert "design tokens" in v_inject["mechanism"].lower()
    # Expressive/decorative motion triggers accessibility warnings.
    expressive = cei.validate_theme({"id": "x", **cei.THEME_PRESETS["black_friday"]})
    assert expressive["ok"] is True and any("reduced-motion" in w or "short" in w.lower() for w in expressive["warnings"])
    assert cei.theme_css("missing_theme")["ok"] is False


def test_cei_events_validate_and_schedule_deterministically_with_fallback(tmp_path: Path) -> None:
    project = make_ui_project(tmp_path / "events")
    profile = cei.profile_product(project, "فروشگاه اینترنتی ایرانی با تم نوروز و یلدا")
    events = cei.default_events(profile, year=2026)
    by_id = {e["id"]: e for e in events}
    assert by_id["nowruz"]["enabled"] is True and by_id["nowruz"]["requires_owner_approval"] is True
    assert by_id["yalda"]["enabled"] is True and by_id["nowruz"]["timezone"] == "Asia/Tehran"
    assert by_id["christmas"]["enabled"] is False and by_id["christmas"]["status"] == "draft_region_not_selected"
    assert any(v["ok"] for v in [cei.validate_event(e) for e in events]) and all(cei.validate_event(e)["ok"] for e in events)
    assert by_id["nowruz"]["date_mode"] != "fixed_gregorian"
    # invalid definitions rejected with clear reasons; unsafe keys forbidden
    start, end = by_id["spring_season"]["start"], by_id["spring_season"]["end"]
    bad_window = {**by_id["spring_season"], "start": end, "end": start}
    assert cei.validate_event(bad_window)["ok"] is False and any("end must be after start" in i for i in cei.validate_event(bad_window)["issues"])
    bad_theme = {**by_id["spring_season"], "theme_id": "no_such_theme"}
    assert any("unknown theme" in i for i in cei.validate_event(bad_theme)["issues"])
    bad_tz = {**by_id["spring_season"], "timezone": "Mars/Olympus"}
    assert any("timezone" in i for i in cei.validate_event(bad_tz)["issues"])
    bad_priority = {**by_id["spring_season"], "priority": "high"}
    assert any("priority" in i for i in cei.validate_event(bad_priority)["issues"])
    for key in ("custom_css", "script", "html", "template"):
        unsafe = {**by_id["spring_season"], key: "alert(1)"}
        v = cei.validate_event(unsafe)
        assert v["ok"] is False and "forbidden" in " ".join(v["issues"]).lower()
    unsafe_elements = {**by_id["spring_season"], "elements": ["theme_tokens", "custom_css"]}
    assert cei.validate_event(unsafe_elements)["ok"] is False

    # Draft/disabled cultural events never activate, even inside their window.
    draft_only = cei.resolve_active_event(events, "2026-03-25T10:00:00+00:00")
    assert draft_only["active_event"] is None and draft_only["resolved_theme_id"] == "brand_default" and draft_only["using_fallback"] is True
    assert draft_only["active_events"] == []
    scheduled_events = [({**e, "status": "scheduled"} if e["enabled"] and not e["requires_owner_approval"] else ({**e, "status": "approved"} if e["enabled"] else e)) for e in events]
    active = cei.resolve_active_event(scheduled_events, "2026-03-25T10:00:00+00:00")
    assert active["active_event"]["id"] == "nowruz" and active["resolved_theme_id"] == "spring_nowruz"
    active_ids = [e["id"] for e in active["active_events"]]
    assert "nowruz" in active_ids and "spring_season" in active_ids
    assert any({c["a"], c["b"]} == {"nowruz", "spring_season"} for c in active["conflicts"])
    assert active["using_fallback"] is False and active["fallback_theme_id"] == "brand_default"
    assert "highest priority" in active["resolution_rule"]

    # Deterministic tie-breaking: higher priority, then later start, then id.
    tie_a = {"id": "a_event", "name": "A", "kind": "custom", "start": "2026-05-01T00:00:00", "end": "2026-05-10T00:00:00", "timezone": "UTC", "priority": 50, "theme_id": "summer_breeze", "pages": ["home"], "elements": ["theme_tokens"], "enabled": True, "status": "scheduled"}
    tie_b = {**tie_a, "id": "b_event", "start": "2026-05-02T00:00:00", "end": "2026-05-10T00:00:00", "theme_id": "premium_editorial"}
    resolved = cei.resolve_active_event([tie_a, tie_b, bad_window], "2026-05-05T12:00:00+00:00")
    assert resolved["active_event"]["id"] == "b_event" and resolved["resolved_theme_id"] == "premium_editorial"
    assert len(resolved["conflicts"]) == 1 and resolved["conflicts"][0]["same_priority"] is True
    assert any(s["id"] == "spring_season" and "invalid" in s["reason"] for s in resolved["expired_or_inactive"])
    # Expired campaign falls back cleanly to the brand theme (no partial state).
    after = cei.resolve_active_event([{**e, "status": "active"} for e in scheduled_events], "2027-02-01T12:00:00+00:00")
    assert after["active_event"] is None and after["resolved_theme_id"] == "brand_default" and after["using_fallback"] is True
    assert "fallback" in after["consistency_guarantee"].lower()
    # Timezone-aware boundary: local end 2026-03-21T00:00 Asia/Tehran == 2026-03-20T20:30 UTC.
    boundary = [{**by_id["nowruz"], "status": "approved", "enabled": True, "start": "2026-03-20T00:00:00", "end": "2026-03-21T00:00:00"}]
    inside = cei.resolve_active_event(boundary, "2026-03-20T20:00:00+00:00")
    outside = cei.resolve_active_event(boundary, "2026-03-20T21:00:00+00:00")
    assert inside["active_event"]["id"] == "nowruz" and outside["active_event"] is None
    # Disabled events never activate.
    disabled = [{**by_id["nowruz"], "status": "approved", "enabled": False}]
    assert cei.resolve_active_event(disabled, "2026-03-25T10:00:00+00:00")["active_event"] is None
    # bad 'now' is rejected instead of guessing
    assert cei.resolve_active_event(boundary, "not-a-date")["ok"] is False


def test_cei_aesthetic_audit_is_static_only_and_creative_studio_uses_csae(tmp_path: Path) -> None:
    messy = make_ui_project(tmp_path / "messy", messy_css=True)
    audit = cei.aesthetic_audit(messy)
    assert audit["has_ui"] is True and audit["visual_verification"] == "not_performed"
    assert audit["status"] == "issues_detected" and audit["counts"]["total"] >= 5
    evidence_all = " ".join(f["evidence"] for f in audit["findings"]).lower()
    assert "distinct hex colors" in evidence_all and audit["metrics"]["distinct_hex_colors"] >= 28
    assert "font-family" in evidence_all and audit["metrics"]["font_families"] >= 4
    assert "gradient" in evidence_all and audit["metrics"]["gradient_usages"] >= 8
    assert "prefers-reduced-motion" in evidence_all and audit["metrics"]["has_prefers_reduced_motion"] is False
    assert any("contrast" in f["evidence"].lower() for f in audit["findings"])
    dims = audit["dimensions"]
    assert dims["accessibility_baseline"]["status"] == "FAIL"
    assert dims["motion_quality"]["status"] == "WARNING"
    assert dims["brand_consistency"]["measured"] is False and dims["brand_consistency"]["status"] == "UNVERIFIED"
    assert dims["visual_hierarchy"]["status"] == "UNVERIFIED" and dims["information_density"]["status"] == "UNVERIFIED"
    assert any("browser" in x.lower() for x in audit["limitations"])
    assert audit["counts"]["high"] >= 1

    clean = make_ui_project(tmp_path / "clean", messy_css=False)
    clean_audit = cei.aesthetic_audit(clean)
    assert clean_audit["status"] == "no_static_issues_detected" and clean_audit["counts"]["high"] == 0
    assert clean_audit["visual_verification"] == "not_performed"
    assert clean_audit["metrics"]["has_prefers_reduced_motion"] is True
    assert clean_audit["dimensions"]["brand_consistency"]["status"] == "UNVERIFIED"

    profile = cei.profile_product(messy, "فروشگاه اینترنتی با تم نوروز")
    studio = cei.creative_studio_plan(profile)
    menu_ids = [m["id"] for m in studio["menu"]]
    assert menu_ids == ["themes", "events", "campaigns", "preview", "history"]
    assert "CSAE" in studio["integration_boundary"] and "No second admin system" in studio["integration_boundary"]
    forbidden = " ".join(studio["forbidden_controls"]).lower()
    assert "arbitrary css/js" in forbidden and "fake countdown" in forbidden and "auto-activating cultural" in forbidden
    fields = {f["key"]: f for f in studio["csae_configuration_fields"]}
    assert "creative.theme.active" in fields and fields["creative.theme.active"]["safe_tokens_only"] is True
    assert "creative.events" in fields and fields["creative.events"]["timezone_required"] is True
    cls = csae.classify_change("Activate Nowruz seasonal theme and schedule a campaign from the admin panel", "ecommerce")
    assert cls["change_class"] == "content" and cls["deploy_required"] is False and cls["admin_setting_possible"] is True
    assets = cei.asset_plan(profile, "spring_nowruz")
    roles = [a["role"] for a in assets["assets"]]
    assert {"hero_banner", "decorative_motif", "short_ambient_video"} <= set(roles)
    assert "public accessibility does not imply" in assets["licensing_policy"]["rule"].lower()
    assert any("size_budget_kb" in a for a in assets["assets"]) and assets["performance_budget"]["hero_image_kb"] == 180
    motif = next(a for a in assets["assets"] if a["role"] == "decorative_motif")
    assert motif["alt_text_required"] is False
    hero = next(a for a in assets["assets"] if a["role"] == "hero_banner")
    assert hero["lazy_load"] is False and hero["alt_text_required"] is True


def test_cei_trends_evidence_aware_planner_artifacts_cli_and_mcp(tmp_path: Path) -> None:
    project = make_ui_project(tmp_path / "cei")
    profile = cei.profile_product(project, "Build a restaurant website with seasonal theme")
    trends = [
        {"name": "Glassmorphism everywhere", "description": "blurred cards on every surface"},
        {"name": "Scroll hijack storytelling", "description": "scroll hijacking vertical sections", "source_url": "https://example.org/pattern", "implementation_cost": 5, "performance": 1},
        {"name": "Fake countdown urgency", "description": "fake countdown scarcity dark pattern", "source_url": "https://example.org/dark"},
        {"name": "CSS design tokens with class theming", "description": "accessible lightweight theme tokens with keyboard focus support", "source_url": "https://example.org/tokens", "maturity": "established", "implementation_cost": 2, "performance": 5, "accessibility": 5, "business_value": 5},
    ]
    evaluated = cei.evaluate_trends(trends, profile)
    rows = {r["name"]: r for r in evaluated["trends"]}
    assert rows["Glassmorphism everywhere"]["evidence_status"] == "missing_source_evidence"
    assert rows["Glassmorphism everywhere"]["verdict"] == "monitor"
    assert rows["Scroll hijack storytelling"]["verdict"] in {"monitor", "avoid"} and any("performance" in f or "usability" in f for f in rows["Scroll hijack storytelling"]["risk_flags"])
    assert rows["Fake countdown urgency"]["verdict"] == "avoid"
    assert rows["CSS design tokens with class theming"]["verdict"] in {"adopt_or_pilot", "pilot"} and rows["CSS design tokens with class theming"]["evidence_status"] == "provided"
    assert all(r["verdict"] != "adopt_or_pilot" for r in evaluated["trends"] if r["evidence_status"] == "missing_source_evidence")
    assert evaluated["curated_candidates"] and any("hypothesis" in c for c in evaluated["curated_candidates"])
    assert "never invents" in evaluated["note"].lower() or "never" in evaluated["note"].lower()
    # empty trend list does not invent research
    empty = cei.evaluate_trends([], profile)
    assert empty["trend_count"] == 0 and empty["trends"] == []

    plan = build_plan(project, "Design a Nowruz seasonal theme and event campaign for our restaurant website with an admin panel")
    assert plan["cei"]["apply"] is True
    ids = [item["id"] for item in plan["route"]["maps"]]
    assert {"NF-20", "NF-21", "NF-19", "NF-06"} <= set(ids)
    assert ids.index("NF-20") < ids.index("NF-21") < ids.index("NF-19") < ids.index("NF-06")
    assert any("CEI" in risk for risk in plan["blueprint"]["risks"])
    assert any("CEI" in c for c in plan["blueprint"]["acceptance_criteria"])
    assert plan["advanced_capabilities"]["creative_experience"]["command"].startswith("neuroforge cei")
    internal = build_plan(project, "Refactor internal cache eviction algorithm in the library")
    assert internal["cei"]["apply"] is False and "NF-21" not in [i["id"] for i in internal["route"]["maps"]]
    # NF-21 alone (no CSAE) still lands before verification.
    theme_only = build_plan(project, "Change the theme animation of the landing page and make it more delightful")
    assert theme_only["cei"]["apply"] is True and "NF-21" in [i["id"] for i in theme_only["route"]["maps"]]
    tids = [i["id"] for i in theme_only["route"]["maps"]]
    assert tids.index("NF-21") < tids.index("NF-06")

    completed = run_cli(["cei", "run", "--project", str(project), "--request", "فروشگاه اینترنتی با تم نوروز، کریسمس و کمپین مناسبتی", "--now", "2026-03-25T10:00:00+00:00", "--json"])
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    payload = json.loads(completed.stdout.decode("utf-8"))
    assert payload["domain"] == "CEI" and payload["mode"] == "run" and payload["source_modified"] is False
    assert payload["profile"]["product_category"] == "ecommerce" and payload["profile"]["primary_language"] == "fa"
    assert payload["invalid_themes"] == [] and payload["event_validations_failed"] == []
    assert payload["aesthetic"]["visual_verification"] == "not_performed"
    assert payload["schedule_now"]["using_fallback"] is True and payload["schedule_now"]["resolved_theme_id"] == "brand_default"  # all events are drafts until owner schedules/approves
    art = Path(payload["artifacts"]["directory"])
    for name in ("CREATIVE_BRIEF.md", "CREATIVE_BRIEF.json", "THEME_PACK.json", "EVENT_CALENDAR.json", "CREATIVE_STUDIO_PLAN.json", "AESTHETIC_QUALITY_REPORT.md", "AESTHETIC_QUALITY_REPORT.json", "ASSET_PLAN.md", "ASSET_PLAN.json", "TREND_EVALUATION.json"):
        assert (art / name).is_file(), name
    brief = (art / "CREATIVE_BRIEF.md").read_text(encoding="utf-8")
    assert "Creative Brief" in brief and "not_performed" in brief and "prefers-reduced-motion" in brief
    aesthetic_md = (art / "AESTHETIC_QUALITY_REPORT.md").read_text(encoding="utf-8")
    assert "not_performed" in aesthetic_md
    # CLI schedule with explicit scheduled events file
    events_file = tmp_path / "events.json"
    events_file.write_text(json.dumps([{"id": "n", "name": "Nowruz", "kind": "cultural", "start": "2026-03-18T00:00:00", "end": "2026-04-03T23:59:59", "timezone": "Asia/Tehran", "priority": 60, "theme_id": "spring_nowruz", "pages": ["home"], "elements": ["theme_tokens"], "enabled": True, "status": "scheduled", "requires_owner_approval": False}], ensure_ascii=False), encoding="utf-8")
    sched = run_cli(["cei", "schedule", "--project", str(project), "--now", "2026-03-25T10:00:00+00:00", "--events", str(events_file), "--json"])
    assert sched.returncode == 0
    sdata = json.loads(sched.stdout.decode("utf-8"))
    assert sdata["active_event"]["id"] == "n" and sdata["resolved_theme_id"] == "spring_nowruz" and sdata["using_fallback"] is False
    themes = json.loads(run_cli(["cei", "themes", "--json"]).stdout.decode("utf-8"))
    assert len(themes["themes"]) == len(cei.THEME_PRESETS) and all(t["validation"]["ok"] for t in themes["themes"])

    from neuroforge.mcp import TOOL_SCHEMAS, call_tool

    assert "cei" in TOOL_SCHEMAS and TOOL_SCHEMAS["cei"]["inputSchema"]["properties"]["action"]["enum"] == cei.CEI_MODES
    mcp = call_tool("cei", {"action": "opportunities", "request": "restaurant seasonal menu experience"}, str(project))
    assert mcp["domain"] == "CEI" and mcp["opportunities"]
    mcp_sched = call_tool("cei", {"action": "schedule", "now": "2026-03-25T10:00:00+00:00"}, str(project))
    assert mcp_sched["resolved_theme_id"] == "brand_default" and mcp_sched["using_fallback"] is True
    caps = json.loads(run_cli(["capabilities", "--json"]).stdout.decode("utf-8"))
    assert any(item["command"] == "cei" and item["mcp_tool"] == "cei" for item in caps["native_commands"])


def test_cei_design_diversity_engine_and_anti_generic_fingerprint(tmp_path: Path) -> None:
    project = make_ui_project(tmp_path / "div")
    luxury = cei.design_directions(project, "Build a luxury fashion boutique ecommerce store with an editorial premium look")
    assert luxury["selected_direction"]["id"] == "editorial_luxury"
    assert len(luxury["directions"]) == 3 and luxury["directions_are_distinct"] is True
    ids = [d["id"] for d in luxury["directions"]]
    assert len(set(ids)) == 3
    for pair in luxury["pairwise_diversity"]:
        assert pair["different_layout"] and pair["different_palette"]
    for d in luxury["directions"]:
        assert d["layout_archetype"] and d["palette_family"] and d["typography"] and d["signature_components"] and d["anti_generic_guardrails"]
        assert d["theme_validation"] is True and d["status"] == "proposed_direction"
        assert set(d["distinctiveness_attributes"]) == {"layout", "palette_family", "typography", "image_treatment", "shape_motion"}
    assert luxury["generic_ai_patterns_to_avoid"] and any("purple" in x.lower() for x in luxury["generic_ai_patterns_to_avoid"])
    assert luxury["visual_verification"] == "not_performed"
    assert "not an automatic redesign" in luxury["selection_rule"] or "owner to confirm" in luxury["selection_rule"]

    fintech = cei.design_directions(project, "Build a fintech trading dashboard with analytics data tables and reports")
    assert fintech["selected_direction"]["id"] == "data_precision"
    assert "data_precision" in [d["id"] for d in fintech["directions"]]
    assert fintech["selected_direction"]["id"] != luxury["selected_direction"]["id"], "different business domains must not default to the same visual direction"
    saas = cei.design_directions(project, "Design a clean minimal SaaS dashboard for project management")
    assert saas["selected_direction"]["id"] in {"data_precision", "minimal_architectural"}
    rest = cei.design_directions(project, "Build a warm artisanal cafe and restaurant website with menu and story")
    assert rest["selected_direction"]["id"] in {"warm_craft", "immersive_storytelling"}
    for item in (fintech, saas, rest):
        assert item["directions_are_distinct"] is True

    # Static fingerprint / anti-generic tells on a typical purple-gradient rounded-card front-end
    generic = tmp_path / "generic_ui"
    (generic / "src").mkdir(parents=True)
    css = """:root { --primary: #7c3aed; --accent: #6366f1; }
    body { font-family: Inter, sans-serif; }
    .hero { text-align: center; background: linear-gradient(135deg, #667eea, #764ba2); }
    .btn { background: linear-gradient(90deg, #8b5cf6, #6366f1); }
    .card { border-radius: 24px; box-shadow: 0 8px 24px rgba(99,102,241,.2); }
    """
    (generic / "src" / "styles.css").write_text(css, encoding="utf-8")
    (generic / "src" / "App.tsx").write_text(
        "export function App(){ return <main className='hero text-center'><h1>AI Platform</h1><div className='grid grid-cols-3'>{[1,2,3,4,5,6].map(i => <div key={i} className='card rounded-2xl bg-gradient-to-r from-purple-500 to-indigo-500'><h3>Feature</h3></div>)}</div></main> }\n",
        encoding="utf-8",
    )
    audit = cei.design_diversity_audit(generic)
    fp = audit["design_fingerprint"]
    assert fp["schema"] == "cei-design-fingerprint/v1"
    assert "purple_indigo" in fp["palette_families"]
    assert fp["layout_style"] in {"centered_hero", "structured_grid"}
    assert fp["typography_style"] == "sans_only"
    assert audit["generic_ai_tells"], "purple gradients + rounded 3-col cards + centered hero must produce anti-generic tells"
    assert any("purple" in x.lower() or "rounded" in x.lower() for x in audit["generic_ai_tells"])
    assert audit["distinctiveness"]["static_score"] < 1.0
    assert audit["visual_verification"] == "not_performed" and any("browser" in r.lower() or "screenshots" in r.lower() for r in audit["recommendations"])
    # Cross-project history overlap raises a warning instead of silently repeating the same design
    overlap = cei.design_diversity_audit(generic, history=[{"project": "old-shop", "design_fingerprint": fp}])
    assert overlap["overlap_risk_vs_history"] == "high"
    assert overlap["overlaps"][0]["project"] == "old-shop" and overlap["overlaps"][0]["similarity"] == 1.0
    assert overlap["distinctiveness"]["static_score"] < audit["distinctiveness"]["static_score"]
    assert any("previously delivered" in r.lower() or "fingerprint" in r.lower() for r in overlap["recommendations"])
    # clean editorial project has fewer / no generic tells
    clean = make_ui_project(tmp_path / "editorial_clean", messy_css=False)
    (clean / "src" / "styles.css").write_text(
        ":root { --bg: #f6f4ef; --text: #1a1917; --accent: #b08d57; }\n.hero { display: grid; grid-template-columns: 7fr 5fr; text-align: left; } h1 { font-family: Georgia, serif; font-size: 56px; }\n@media (max-width: 760px) { .hero { grid-template-columns: 1fr; } }\n",
        encoding="utf-8",
    )
    clean_audit = cei.design_diversity_audit(clean)
    assert clean_audit["generic_ai_tells"] == []
    assert clean_audit["design_fingerprint"]["typography_style"] == "serif_display"
    assert clean_audit["design_fingerprint"]["layout_style"] == "editorial_asymmetric"
    assert clean_audit["distinctiveness"]["static_score"] >= audit["distinctiveness"]["static_score"]

    # full run artifacts include design directions + diversity
    payload = cei.run_cei(clean, "Build a boutique fashion shop with editorial storytelling", mode="run")
    art = Path(payload["artifacts"]["directory"])
    assert (art / "DESIGN_DIRECTIONS.md").is_file() and (art / "DESIGN_DIRECTIONS.json").is_file()
    assert payload["selected_design_direction"]["id"] == "editorial_luxury"
    assert len(payload["design_direction_ids"]) == 3
    assert payload["design_diversity"]["design_fingerprint"]["typography_style"] == "serif_display"
    md = (art / "DESIGN_DIRECTIONS.md").read_text(encoding="utf-8")
    assert "Design Directions" in md and "not_performed" in md
    # CLI + MCP expose directions
    cli_dirs = json.loads(run_cli(["cei", "directions", "--project", str(clean), "--request", "fintech analytics dashboard with reports", "--json"]).stdout.decode("utf-8"))
    assert cli_dirs["mode"] == "directions" and cli_dirs["selected_direction"]["id"] == "data_precision" and "design_diversity" in cli_dirs
    from neuroforge.mcp import TOOL_SCHEMAS, call_tool
    assert "directions" in TOOL_SCHEMAS["cei"]["inputSchema"]["properties"]["action"]["enum"]
    mcp_dirs = call_tool("cei", {"action": "directions", "request": "restaurant cafe warm artisanal menu"}, str(clean))
    assert mcp_dirs["ok"] and mcp_dirs["directions_are_distinct"] is True
