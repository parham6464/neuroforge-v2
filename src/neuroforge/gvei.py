"""GVEI · Game Visual & Experience Intelligence (NF-22).

Understands what a game developer means by "better graphics", "more realistic",
"more natural", "cinematic", "stylized" or "closer to this reference" — then turns
that intent into engine-aware, smallest-effective, reversible engineering steps and
an evidence-based validation loop. It never assumes a request for better visuals
means upgrading the engine/renderer, never forces photorealism on stylized games, and
never fabricates image analysis or visual validation without real evidence.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .nfutil import clip, now, read, read_json, safe_neuroforge_path, safe_project_state_path, write_json

GVEI_MODES = ["run", "intent", "reference", "bible", "engines", "gap", "plan", "validate"]

DIMENSIONS: list[tuple[str, str]] = [
    ("visual_quality", "کیفیت کلی ارائهٔ بصری"),
    ("photorealism", "واقع‌گرایی / شباهت به جهان واقعی"),
    ("naturalism", "طبیعی‌بودن و حذف ظاهر مصنوعی"),
    ("cinematic", "کیفیت سینمایی (نور، ترکیب‌بندی، اتمسفر)"),
    ("artistic_stylization", "هویت هنری و سبک متمایز"),
    ("detail_density", "تراکم جزئیات در سطح مناسب"),
    ("performance_quality", "کارایی و پایداری فریم"),
]
DIM_LABEL = dict(DIMENSIONS)

REFERENCE_FIELDS = ["lighting", "shadows", "palette", "materials", "architecture", "composition", "atmosphere", "camera", "detail_distribution", "mood"]
REFERENCE_ROLES = ["overall", "lighting", "architecture", "material", "vegetation", "environment", "character", "animation", "color_grading", "composition"]

ENGINE_CAPABILITIES: dict[str, dict[str, Any]] = {
    "godot": {
        "name": "Godot", "renderers": ["forward_plus", "mobile", "gl_compatibility"],
        "strengths": ["fast iteration", "WorldEnvironment (sky, fog, glow, tonemap, SSAO/SSIL/SSR on Forward+)", "lightmap GI / VoxelGI / SDFGI on Forward+", "PBR StandardMaterial3D / ORM materials", "MultiMesh vegetation"],
        "lighting_notes": ["DirectionalLight3D + soft shadows + Sky/Environment ambient", "WorldEnvironment: fog/volumetric fog, glow, tonemap (ACES/AgX), SSAO/SSIL, SSR, SDFGI/VoxelGI only on Forward+"],
        "material_notes": ["StandardMaterial3D / ORM: albedo, roughness, metallic, normal map, AO; detail & roughness variation via noise textures", "avoid increasing texture resolution alone; prefer roughness/normal variation and weathering masks"],
        "post_notes": ["ColorRect + canvas shader or WorldEnvironment adjustments; keep restrained; test mobile fallback"],
        "performance_notes": ["gl_compatibility/mobile skip Forward+ only effects; measure frame time; use MultiMesh + LOD/visibility ranges"],
        "high_impact_approval": ["changing rendering_method/renderer in project.godot", "enabling SDFGI/VoxelGI/SSR on low-end targets", "switching to Forward+ when target is web/mobile"],
    },
    "unreal": {
        "name": "Unreal Engine",
        "strengths": ["Lumen/Nanite (UE5)", "Virtual Shadow Maps", "Post Process Volumes", "Material Instances", "Substrate/legacy materials", "PCG foliage", "Landscape"],
        "lighting_notes": ["Directional + Sky Light + Sky Atmosphere + Exponential Height Fog + Post Process Volume (exposure, bloom, color grading)", "Lumen GI/reflections when project & target hardware support it; combine multiple local lights and indirect bounce for edge detail"],
        "material_notes": ["Material Instance parameters: roughness/normal intensity, dirt/weathering masks, macro variation; layer blends for stone/soil", "Nanite is optional, not a default answer to 'more realistic'"],
        "post_notes": ["Post Process Volume: color grading, filmic tonemap, bloom, lens/ambient occlusion — subtle, scene-specific"],
        "performance_notes": ["Scalability groups and frame-time budgets; Lumen/Nanite cost on low-end GPUs; prefer material/lighting improvements before heavy features"],
        "high_impact_approval": ["changing Default RHI / rendering path", "enabling Nanite/Lumen/Ray Tracing across the project", "engine version upgrade"],
    },
    "unity": {
        "name": "Unity",
        "strengths": ["URP/HDRP", "Baked + Realtime GI", "Shader Graph", "Terrain & Terrain Details", "Post Processing Volume (URP/HDRP)"],
        "lighting_notes": ["Mixed lighting with baked GI + soft shadows; Light Probes/Reflection Probes; Post-process Volume for color grading/atmosphere"],
        "material_notes": ["URP/HDRP Lit material parameters (smoothness, normal/bent normal, detail maps, dirt masks); avoid plastic look via roughness variation and edge wear"],
        "post_notes": ["Volume overrides: tone mapping, bloom (low), color adjustments, fog/volumetric fog if HDRP"],
        "performance_notes": ["Avoid switching URP↔HDRP for a visual tweak; measure on target hardware; LOD groups, GPU instancing for vegetation"],
        "high_impact_approval": ["changing render pipeline (Built-in/URP/HDRP)", "upgrading Unity/Unity 6 renderer features", "global quality tier changes"],
    },
    "unknown": {"name": "Unknown engine", "strengths": [], "lighting_notes": ["Detect engine/manifest first before engine-specific advice"], "material_notes": ["Use PBR texture sets with roughness/normal variation; keep changes reversible"], "post_notes": ["Apply restrained color grading/fog only after identifying renderer"], "performance_notes": ["Measure baseline frame time on target hardware before visual changes"], "high_impact_approval": ["any engine/renderer change"]},
}


def detect_engine(project: str | Path) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    evidence: list[str] = []
    engine, version, details = "unknown", "", {}
    if (project / "project.godot").is_file():
        text = read(project / "project.godot", 80_000)
        engine = "godot"
        m = re.search(r'(?m)^config/features=PackedStringArray\(([^)]*)\)', text)
        if m:
            version = clip(m.group(1), 80)
        rm = re.search(r'(?m)^(?:rendering/)?renderer/rendering_method(?:\.[\w]+)?\s*=\s*"([^"]+)"', text)
        renderer = rm.group(1) if rm else "forward_plus (default if not set)"
        details = {"renderer": renderer, "renderer_explicit": bool(rm), "has_environment_files": bool(list(project.rglob("*.tres"))[:200]), "file": "project.godot"}
        evidence += ["project.godot", f"rendering_method={renderer}"]
        if rm:
            evidence.append(rm.group(0))
        if m:
            evidence.append(m.group(0))
    elif list(project.glob("*.uproject")):
        up = list(project.glob("*.uproject"))[0]
        try:
            import json as _json
            data = _json.loads(read(up, 60_000))
            version = str(data.get("EngineAssociation") or "")
        except Exception:
            version = ""
        engine, details, evidence = "unreal", {"uproject": up.name, "engine_association": version}, [up.name] + ([f"EngineAssociation={version}"] if version else [])
    elif (project / "ProjectSettings" / "ProjectVersion.txt").is_file() or (project / "Assets").is_dir():
        pv = read(project / "ProjectSettings" / "ProjectVersion.txt", 2000) if (project / "ProjectSettings" / "ProjectVersion.txt").is_file() else ""
        m = re.search(r"m_EditorVersion:\s*(\S+)", pv)
        version = m.group(1) if m else ""
        engine, details = "unity", {"project_version": version, "has_assets": (project / "Assets").is_dir(), "has_packages_manifest": (project / "Packages" / "manifest.json").is_file()}
        evidence = ([("ProjectSettings/ProjectVersion.txt" + (f" → {version}" if version else ""))] if pv else []) + (["Assets/"] if (project / "Assets").is_dir() else [])
    else:
        # light heuristics without claiming certainty
        names = {p.name.lower() for p in project.iterdir() if p.is_file()} if project.is_dir() else set()
        if any(n.endswith((".tscn", ".gd")) for n in names) or list(project.glob("*.gd"))[:1]:
            engine, evidence = "godot", ["*.gd / *.tscn files (heuristic — project.godot missing)"]
        elif any(n.endswith(".unity") for n in names):
            engine, evidence = "unity", ["*.unity scene (heuristic — ProjectSettings missing)"]
    cap = ENGINE_CAPABILITIES[engine]
    return {"ok": True, "engine": engine, "engine_name": cap["name"], "version": version, "details": details, "evidence": evidence, "confidence": "high" if engine != "unknown" and not any("heuristic" in e for e in evidence) else ("low" if engine != "unknown" else "unknown"), "capabilities": {k: cap[k] for k in ("strengths", "lighting_notes", "material_notes", "post_notes", "performance_notes", "high_impact_approval")}, "note": "Engine detected from project files only. Never change engine/renderer merely because a visual request was made."}


def analyze_intent(request: str, *, stylized_hint: bool = False) -> dict[str, Any]:
    text = str(request or "").strip()
    low = text.lower()
    hits: dict[str, list[str]] = {k: [] for k, _ in DIMENSIONS}
    rules: list[tuple[str, str]] = [
        ("visual_quality", r"(?i)(گرافیک(?:ش|شون|یش)?\s*(?:بهتر|بالاتر|قوی‌?تر|بیشتر)|بهتر\s*به\s*نظر\s*برسه|higher graphics|better graphics|better visuals|improve (?:the )?graphics|graphics quality|visual quality|ارتقای گرافیک)"),
        ("photorealism", r"(?i)(واقعی‌?تر|واقع گرای|رئال|photoreal|realistic|more real|true.to.life|واقع‌گرایانه)"),
        ("naturalism", r"(?i)(طبیعی‌?تر|طبیعی به نظر|مصنوعی نباشه|پلاستیکی نباشه|natural|less artificial|less plastic|organic|باورپذیر|باور پذیر|قدیمی به نظر|فرسوده)"),
        ("cinematic", r"(?i)(سینمایی|سینمای|cinematic|film look|filmic|دراماتیک|اتمسفر|atmosphere|هالیوودی)"),
        ("artistic_stylization", r"(?i)(هنری‌?تر|سبک(?: هنری)?|استایل|stylized|stylised|artistic|art direction|هویت بصری)"),
        ("detail_density", r"(?i)(جزئیات|دیتیل|detail|denser|richness|شفافیت بافت|بافت)"),
        ("performance_quality", r"(?i)(بدون افت|فری?م|fps|performance|سبک‌تر|روان|lag|stutter|optimize)"),
    ]
    for dim, pattern in rules:
        for m in re.finditer(pattern, text if pattern.startswith("(?i)") else text):
            hits[dim].append(m.group(0)[:40])
            if len(hits[dim]) >= 3:
                break
    found = [d for d, _ in DIMENSIONS if hits[d]]
    primary = max(found, key=lambda d: len(hits[d])) if found else "visual_quality"
    if not found and text:
        primary = "visual_quality"
        hits["visual_quality"].append("(interpreted as general presentation polish)")
    # "Make the graphics better" ≠ photorealism ≠ engine upgrade
    ambiguities: list[str] = []
    clarifications: list[str] = []
    if not found:
        ambiguities.append("درخواست کلی است؛ مشخص نیست کدام بُعد بصری مدنظر است.")
        clarifications += ["کدام بخش بیشتر آزار می‌دهد: نورپردازی، جنس متریال‌ها، طبیعی‌بودن محیط، ترکیب‌بندی دوربین یا جزئیات؟", "یک تصویر/اسکرین‌شات از خروجی فعلی و یک مرجع از نتیجهٔ دلخواه داری؟"]
    if "photorealism" in found and stylized_hint:
        ambiguities.append("پروژه نشانه‌هایی از سبک هنری غیرواقع‌گرا دارد؛ واقع‌گرایی‌تر ممکن است به معنی شباهت فیزیکی‌تر متریال/نور باشد نه فوتورئالیسم کامل.")
        clarifications.append("منظورت از واقعی‌تر، نور و متریال باورپذیرتر در همین سبک هنری است یا تغییر کامل به فوتورئالیسم؟")
    if len(found) > 2:
        clarifications.append("چند هدف هم‌زمان داری؛ اولویت اول کدام است؟ (پیشنهاد: اول نورپردازی/ترکیب‌بندی سپس متریال و جزئیات)")
    if any(k in low for k in ("موتور", "گرافیک موتور", "رندرر", "ray tracing", "engine")):
        ambiguities.append("درخواست به موتور/گریفیکس موتور اشاره دارد؛ قبل از تغییر موتور، هدف بصری و شواهد لازم بررسی شود.")
    non_goals: list[str] = []
    if not re.search(r"(?i)((ارتقا|عوض|تغییر|آپدیت).{0,15}(موتور|engine)|upgrade (the )?engine|ray ?tracing|change renderer|رندرر)", text):
        non_goals.append("engine_or_renderer_upgrade_not_implied")
    if (not re.search(r"(?i)(فوتورئال|photoreal|واقعی‌?تر|رئال)", text) and "artistic_stylization" in found) or (stylized_hint and "photorealism" in found):
        non_goals.append("do_not_force_photorealism")
    understanding = {
        "visual_quality": "ارتقای کیفیت کلی ارائه (شفافیت، انسجام و پختگی بصری) — نه لزوماً واقعی‌تر شدن.",
        "photorealism": "نزدیک‌تر شدن متریال، نور، تناسبات و رفتار فیزیکی به جهان واقعی.",
        "naturalism": "حذف الگوهای تکراری و ظاهر مصنوعی؛ تنوع ارگانیک در چیدمان، گیاهان، فرسایش و متریال.",
        "cinematic": "نورپردازی، ترکیب‌بندی، عمق میدان/اتمسفر و رنگ‌بندی سینمایی با هدف روایی.",
        "artistic_stylization": "تقویت هویت هنری و سبک متمایز؛ واقع‌گرایی فوتو در اولویت نیست.",
        "detail_density": "افزایش اطلاعات بصری در فاصلهٔ دید مناسب، بدون شلوغی بی‌هدف.",
        "performance_quality": "حفظ/بهبود فریم‌ریت و مصرف منابع هنگام تغییرات بصری.",
    }
    return {
        "ok": True, "domain": "GVEI", "request": text, "dimensions": [{"id": d, "label": DIM_LABEL[d], "hits": hits[d][:3]} for d in found] or [{"id": primary, "label": DIM_LABEL[primary], "hits": hits[primary]}],
        "primary_dimension": primary, "primary_label": DIM_LABEL[primary], "ambiguous": bool(ambiguities), "ambiguities": ambiguities, "clarification_questions": clarifications[:3],
        "understanding_simple": understanding[primary] + (f" (ابعاد همراه: {'، '.join(DIM_LABEL[d] for d in found if d != primary)})" if len(found) > 1 else ""),
        "non_goals": non_goals, "must_not_assume": ["better graphics ≠ engine upgrade", "more realistic ≠ more polygons", "more natural ≠ simply more objects", "stylized projects are not forced toward photorealism"],
        "policy": "Understand the intended dimension first; choose the smallest effective, reversible intervention and verify against real output evidence.",
    }


def _empty_reference(role: str, label: str = "") -> dict[str, Any]:
    return {
        "id": "ref-" + re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:24] + "-" + role,
        "label": label or role, "role": role if role in REFERENCE_ROLES else "overall", "source_path": "", "status": "needs_visual_analysis",
        "observations": {k: None for k in REFERENCE_FIELDS}, "transfer_these": [], "keep_unchanged": [],
        "evidence": {"type": "none", "note": "No visual observation supplied yet."},
        "confidence": {"observed": [], "inferred": [], "cannot_infer": ["exact shader parameters", "engine settings", "texture resolution (px)", "polygon counts", "light intensity values"]},
    }


def analyze_reference(role: str = "overall", *, label: str = "", image_path: str = "", observations: dict[str, Any] | None = None, transfer: list[str] | None = None, keep_unchanged: list[str] | None = None, source: str = "user_reported") -> dict[str, Any]:
    """Structure a reference by role. The static runtime has no vision model: it never fabricates extracted visual facts.

    Host AI vision (or the owner) supplies structured observations; without them the reference stays needs_visual_analysis.
    """
    role = role if role in REFERENCE_ROLES else "overall"
    ref = _empty_reference(role, label)
    ref["source_path"] = str(image_path or "")
    clean_obs: dict[str, Any] = {}
    for key, value in (observations or {}).items():
        if key in REFERENCE_FIELDS and value not in (None, "", [], {}):
            clean_obs[key] = value if isinstance(value, (dict, list)) else clip(str(value), 400)
    if clean_obs:
        ref["observations"].update(clean_obs)
        ref["status"] = "interpreted_from_reported_observations" if source != "host_ai_vision" else "interpreted_by_host_ai_vision"
        ref["evidence"] = {"type": source, "note": "Values come from supplied observations; they are not objective image measurements."}
        ref["confidence"] = {"observed": sorted(clean_obs.keys()), "inferred": [], "cannot_infer": ref["confidence"]["cannot_infer"]}
        ref["transfer_these"] = [t for t in (transfer or []) if t][:12]
        ref["keep_unchanged"] = [t for t in (keep_unchanged or []) if t][:12]
    elif image_path:
        ref["source_path"] = str(image_path)
        ref["evidence"] = {"type": "image_file_only", "note": "Image file referenced but no visual observations supplied; static GVEI has no built-in vision. Send it to the host AI vision model (or fill observations) — no analysis is fabricated."}
    ref["vision_request_template"] = {"for_host_ai_vision": "Analyze the attached image only as a visual reference and fill these fields with observable evidence (mark uncertain items as assumptions): " + ", ".join(REFERENCE_FIELDS) + ". Do not infer exact engine settings, shader parameters, texture resolution or polygon counts."}
    return ref


def compose_references(references: list[dict[str, Any]], *, target_label: str = "") -> dict[str, Any]:
    roles: dict[str, list[str]] = {}
    for ref in references or []:
        roles.setdefault(str(ref.get("role") or "overall"), []).append(str(ref.get("label") or ref.get("id") or "?"))
    merged: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    for field in REFERENCE_FIELDS:
        contributors = [(str(r.get("label") or r.get("id") or "?"), str(r.get("role") or "overall"), r.get("observations", {}).get(field)) for r in references or [] if isinstance(r.get("observations"), dict) and r.get("observations", {}).get(field)]
        if not contributors:
            continue
        primary_role = {"lighting": "lighting", "shadows": "lighting", "materials": "material", "architecture": "architecture", "atmosphere": "lighting", "palette": "color_grading", "composition": "composition", "camera": "composition"}.get(field, "overall")
        chosen = next((c for c in contributors if c[1] == primary_role), contributors[0])
        merged[field] = {"value": chosen[2], "from": chosen[0], "from_role": chosen[1], "evidence_type": "reported_observation"}
        if len(contributors) > 1 and len({str(c[2])[:80] for c in contributors}) > 1:
            conflicts.append({"field": field, "chosen_from": chosen[0], "chosen_role": chosen[1], "others": [{"from": c[0], "role": c[1], "value": clip(str(c[2]), 120)} for c in contributors if c is not chosen], "resolution": f"priority by role '{primary_role}' for {field}; other references kept for their own roles"})
    missing = [f for f in REFERENCE_FIELDS if f not in merged]
    return {
        "ok": True, "domain": "GVEI", "target": target_label, "references": [{"label": r.get("label"), "role": r.get("role"), "status": r.get("status"), "observed_fields": [k for k, v in (r.get("observations") or {}).items() if v]} for r in references or []],
        "roles": roles, "composed": merged, "conflicts": conflicts, "missing_fields": missing,
        "rule": "Preserve each reference's intended role: transfer only the listed properties from each reference, keep everything else from the project's Visual Bible. Never blindly copy one reference or mix incompatible styles.",
        "limitations": ["Composition is only as reliable as the supplied observations; static runtime does not analyze image pixels." if any(r.get("status") == "needs_visual_analysis" for r in references or []) else "Merged observations are reported interpretations, not objective measurements."],
    }


def _bible_path(project: Path) -> Path:
    return safe_project_state_path(project, "gvei", "visual-bible.json")


def default_bible(project: Path, engine: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": "gvei-visual-bible/v1", "project": project.name, "project_path": str(project), "updated_at": now(),
        "art_direction": "", "realism_scale": None, "target_platforms": [], "performance_budget": {"target_fps": None, "notes": "Measure frame time on target hardware before and after any visual change."},
        "approved_references": [], "lighting_language": [], "material_standards": [], "palette": {"notes": "", "swatches": []},
        "architecture": [], "environment_vegetation": [], "proportions": [], "camera_composition": [], "motion_animation": [], "ui_notes": [],
        "approved_decisions": [], "rejected_experiments": [], "known_inconsistencies": [], "locked_by_owner": False,
        "engine_at_creation": {"engine": engine.get("engine"), "version": engine.get("version"), "details": engine.get("details")},
        "isolation_note": "This Visual Bible is stored inside this project's .neuroforge/gvei and never shared with other games automatically.",
    }


def read_bible(project: str | Path) -> dict[str, Any] | None:
    data = read_json(_bible_path(Path(project).expanduser().resolve()), None)
    return data if isinstance(data, dict) else None


def update_bible(project: str | Path, patch: dict[str, Any], *, approved_by: str = "", reason: str = "") -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    engine = detect_engine(project)
    bible = read_bible(project) or default_bible(project, engine)
    allowed = {"art_direction", "realism_scale", "target_platforms", "performance_budget", "lighting_language", "material_standards", "palette", "architecture", "environment_vegetation", "proportions", "camera_composition", "motion_animation", "ui_notes", "approved_references", "known_inconsistencies", "locked_by_owner"}
    changed: list[str] = []
    for key, value in (patch or {}).items():
        if key not in allowed:
            continue
        if key == "realism_scale" and value is not None:
            try:
                value = max(0.0, min(1.0, float(value)))
            except (TypeError, ValueError):
                continue
        if key == "locked_by_owner" and value is True and not approved_by.strip():
            return {"ok": False, "error": "قفل‌کردن هویت بصری فقط با تأیید صاحب پروژه (approved_by) مجاز است."}
        if key in {"approved_references", "known_inconsistencies"}:
            value = list(value or []) if isinstance(value, list) else [value]
        bible[key] = value
        changed.append(key)
    if changed:
        bible.setdefault("approved_decisions", []).append({"at": now(), "by": approved_by.strip() or "unspecified", "changed": changed, "reason": clip(reason, 300)})
        bible["approved_decisions"] = bible["approved_decisions"][-60:]
    bible["updated_at"] = now()
    out_dir = safe_project_state_path(project, "gvei")
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(_bible_path(project), bible)
    md = render_bible_md(bible)
    safe_neuroforge_path(out_dir / "GAME_VISUAL_BIBLE.md").write_text(md, encoding="utf-8")
    return {"ok": True, "domain": "GVEI", "bible": bible, "changed": changed, "artifacts": {"json": str(_bible_path(project)), "markdown": str(out_dir / "GAME_VISUAL_BIBLE.md")}, "note": "Visual identity is stored per project; rejected experiments are recorded with reasons and never become universal rules."}


def render_bible_md(bible: dict[str, Any]) -> str:
    lines = [f"# GAME_VISUAL_BIBLE — {bible.get('project', '')}", "", f"_Updated: {bible.get('updated_at', '')} · schema {bible.get('schema', '')}_", ""]
    def block(title: str, value: Any) -> None:
        lines.append(f"## {title}")
        if value in (None, "", [], {}):
            lines.append("- _Not defined yet._")
        elif isinstance(value, list):
            lines.extend(f"- {item}" for item in value)
        elif isinstance(value, dict):
            lines.extend(f"- **{k}**: {v}" for k, v in value.items())
        else:
            lines.append(str(value))
        lines.append("")
    block("Art Direction", bible.get("art_direction"))
    block("Target Realism / Stylization (0 stylized … 1 photoreal)", bible.get("realism_scale"))
    block("Target Platforms", bible.get("target_platforms"))
    block("Performance Budget", bible.get("performance_budget"))
    block("Approved References", bible.get("approved_references"))
    block("Lighting Language", bible.get("lighting_language"))
    block("Material Standards", bible.get("material_standards"))
    block("Color Palette", bible.get("palette"))
    block("Architecture", bible.get("architecture"))
    block("Environment & Vegetation", bible.get("environment_vegetation"))
    block("Proportions", bible.get("proportions"))
    block("Camera & Composition", bible.get("camera_composition"))
    block("Motion & Animation", bible.get("motion_animation"))
    block("UI Notes", bible.get("ui_notes"))
    block("Known Inconsistencies", bible.get("known_inconsistencies"))
    block("Rejected Experiments", bible.get("rejected_experiments"))
    block("Approval History", bible.get("approved_decisions"))
    lines.append(f"_Owner lock: {bible.get('locked_by_owner', False)} · {bible.get('isolation_note', '')}_")
    return "\n".join(lines) + "\n"


def gap_analysis(project: str | Path, request: str = "", *, current: dict[str, Any] | None = None, target: dict[str, Any] | None = None, references: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Compare desired target observations with current output observations. Static facts are never invented."""
    project = Path(project).expanduser().resolve()
    intent = analyze_intent(request)
    engine = detect_engine(project)
    current = current if isinstance(current, dict) else {}
    target = target if isinstance(target, dict) else {}
    gaps: list[dict[str, Any]] = []
    cause_map = [
        ("lighting", "نورپردازی", ["جهت/شدت/نرمی نور و سایه", "نور غیرمستقیم و bounce", "دمای رنگ و کنتراست"], ["بررسی جهت نور کلید و سایه‌های نرم؛ افزودن نور پرکننده/rim و نور محیطی غیرمستقیم", "تنظیم fog/اتمسفر و color grading ملایم برای عمق"]),
        ("shadows", "سایه‌ها", ["نرمی و جهت سایه", "کیفیت تماس و AO"], ["soft shadow / contact shadow", "فعال‌سازی AO ملایم فقط در حد نیاز"]),
        ("materials", "متریال‌ها", ["زبری و بازتاب (roughness/reflectivity)", "تنوع سطح، فرسودگی و لبه‌ها", "مقیاس بافت و نرمال‌مپ"], ["افزودن تنوع زبری و نویز به roughness؛ نرمال‌مپ/فرسودگی/لکه‌گذاری در درزها", "کاهش ظاهر پلاستیکی با شکستن یکنواختی و افزودن edge wear"]),
        ("architecture", "معماری و تناسبات", ["مقیاس انسانی", "فرم و تکرار", "جزئیات سازه‌ای"], ["اصلاح مقیاس/تناسبات نسبت به قد انسان", "افزودن فرسایش، شکستگی لبه و تنوع بلوک‌ها بدون افزایش کورکورانه پالیگان"]),
        ("composition", "ترکیب‌بندی و کادر", ["نقطهٔ کانونی", "عمق و لایه‌بندی", "زاویهٔ دوربین"], ["تعیین نقطهٔ کانونی و مسیر نگاه", "چیدمان لایه‌های پیش/میان/پس‌زمینه"]),
        ("atmosphere", "اتمسفر", ["مه/گردوغبار/رطوبت", "عمق میدان و پراکندگی نور"], ["fog ملایم و عمق اتمسفری", "کاهش اشباع پس‌زمینه برای حس فاصله"]),
        ("palette", "پالت رنگ", ["دمای رنگ", "هماهنگی و کنتراست"], ["پالت محدود و هدفمند؛ color grading سینمایی ملایم"]),
        ("environment", "چیدمان محیط و پوشش گیاهی", ["تنوع اندازه/چرخش/گونه‌ها", "توزیع طبیعی نه شبکه‌ای", "ترکیب با سنگ/خاک/نور"], ["MultiMesh/PCG/GPU instancing با تنوع محلی و تراکم نامنظم", "حذف تکرار قابل‌مشاهده و شکستن الگو"]),
        ("vegetation", "پوشش گیاهی", ["تنوع گونه/اندازه", "توزیع نامنظم", "تعامل با نور"], ["افزایش تنوع به‌جای افزایش صرف تعداد", "چیدمان خوشه‌ای نامنظم و لایه‌بندی ارتفاعی"]),
        ("motion", "انیمیشن و حرکت", ["وزن و اینرسی", "شتاب/کاهش سرعت", "تماس پا و برخورد"], ["اصلاح easing و timing و secondary motion؛ این مشکل با تنظیمات گرافیکی حل نمی‌شود"]),
        ("detail", "تراکم جزئیات", ["جزئیات نزدیک/دور", "شلوغی بی‌هدف"], ["افزایش جزئیات در فواصل نزدیک و ساده‌سازی هوشمندانه در دور با LOD"]),
        ("performance", "کارایی", ["frame time", "حافظه/draw call"], ["اندازه‌گیری baseline روی سخت‌افزار هدف؛ اولویت با تغییرات کم‌هزینه"]),
    ]
    for key, title, checks, actions in cause_map:
        cur_val = current.get(key)
        tgt_val = target.get(key)
        if cur_val is None and tgt_val is None:
            continue
        cur_s = clip(str(cur_val), 200) if cur_val is not None else "نامشخص (مشاهده‌ای ثبت نشده)"
        tgt_s = clip(str(tgt_val), 200) if tgt_val is not None else "نامشخص"
        differs = (cur_val is not None and tgt_val is not None and str(cur_val).strip().lower() != str(tgt_val).strip().lower()) or (cur_val is None and tgt_val is not None)
        if not differs:
            continue
        gaps.append({
            "id": f"GAP-{len(gaps) + 1:02d}", "dimension": key, "title": title, "desired": tgt_s, "current": cur_s,
            "what_is_missing": checks, "likely_causes": actions[:2], "evidence_status": "user_reported" if (cur_val is not None or tgt_val is not None) else "unverified",
            "how_to_verify": "Compare before/after screenshots from the same camera/lighting/time-of-day with identical post settings.",
            "engine_hint": engine["capabilities"]["lighting_notes" if key in {"lighting", "shadows", "atmosphere", "palette"} else ("material_notes" if key in {"materials", "architecture", "vegetation", "environment", "detail"} else "performance_notes")][:2] if engine["engine"] != "unknown" else [],
        })
    # Reference-driven gaps when target fields come from composed references
    refs = compose_references(references or []) if references else None
    if refs and refs.get("composed"):
        for field, entry in refs["composed"].items():
            key = {"materials": "materials", "lighting": "lighting", "shadows": "shadows", "palette": "palette", "architecture": "architecture", "composition": "composition", "camera": "composition", "atmosphere": "atmosphere", "detail_distribution": "detail", "mood": "palette"}.get(field)
            if not key or any(g["dimension"] == key for g in gaps):
                continue
            gaps.append({"id": f"GAP-{len(gaps) + 1:02d}", "dimension": key, "title": dict(cause_map)[key][1] if False else key, "desired": clip(str(entry["value"]), 200), "current": "نامشخص — خروجی فعلی باید با اسکرین‌شات بررسی شود", "evidence_status": "reference_reported_target_only", "from_reference": entry["from"], "how_to_verify": "Capture current output at the same camera angle; compare this dimension only.", "engine_hint": []})
    has_output_evidence = bool(current) and any(v not in (None, "") for v in current.values())
    if not gaps:
        return {"ok": True, "domain": "GVEI", "engine": engine["engine"], "intent": intent, "gaps": [], "scores": None, "visual_verification": "not_performed", "evidence_status": "no_observations", "note": "برای تحلیل فاصلهٔ بصری، مشاهدهٔ خروجی فعلی (current) و هدف (target/references) لازم است؛ حدس ساخته نمی‌شود. با اسکرین‌شات فعلی/مرجع و پر کردن مشاهدات دوباره اجرا کن.", "limitations": ["Static runtime does not inspect image pixels or render frames; observations must come from the owner or host AI vision."]}
    scores = None
    if has_output_evidence and target:
        matched = sum(1 for k, v in target.items() if v not in (None, "") and current.get(k) not in (None, "") and str(current.get(k)).strip().lower() == str(v).strip().lower())
        comparable = sum(1 for k, v in target.items() if v not in (None, "") and k in current)
        scores = {"matched_dimensions": matched, "comparable_dimensions": comparable, "per_dimension_status": {k: ("aligned" if current.get(k) is not None and str(current.get(k)).strip().lower() == str(v).strip().lower() else ("different" if current.get(k) is not None else "unverified")) for k, v in target.items() if v not in (None, "")}, "note": "Subjective reported comparison only — not an objective photorealism score."}
    return {"ok": True, "domain": "GVEI", "engine": engine["engine"], "intent": intent, "gaps": gaps, "scores": scores, "visual_verification": "not_performed", "evidence_status": "reported_observations" if has_output_evidence else "target_only", "limitations": ["Comparison uses supplied observations, not pixel analysis; capture real before/after screenshots with identical camera and settings before claiming visual improvement."], "note": "هر بعد جدا ارزیابی می‌شود؛ امتیاز کلی مصنوعی ساخته نمی‌شود."}


def _action(dim: str, title: str, what: str, engine_hint: list[str], *, cost: str = "low", impact: int = 4, perf_risk: str = "low", reversible: bool = True, requires_approval: bool = False) -> dict[str, Any]:
    return {"dimension": dim, "title": title, "what_to_change": what, "engine_hint": engine_hint, "cost": cost, "visual_impact": impact, "performance_risk": perf_risk, "reversible": reversible, "requires_approval": requires_approval, "evidence_needed": "before/after screenshot from the same camera/time-of-day + frame-time measurement"}


def visual_plan(project: str | Path, request: str, *, current: dict[str, Any] | None = None, target: dict[str, Any] | None = None, references: list[dict[str, Any]] | None = None, engine_change_requested: bool = False) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    engine = detect_engine(project)
    intent = analyze_intent(request, stylized_hint=bool(read_bible(project) and (read_bible(project) or {}).get("realism_scale") is not None and float((read_bible(project) or {}).get("realism_scale") or 0.5) < 0.45))
    gaps = gap_analysis(project, request, current=current, target=target, references=references)
    cap = engine["capabilities"]
    actions: list[dict[str, Any]] = []
    dims = {d["id"] for d in intent["dimensions"]} | {g["dimension"] for g in gaps.get("gaps") or []}
    bible = read_bible(project) or {}
    stylized = bible.get("realism_scale") is not None and float(bible.get("realism_scale") or 0.5) < 0.45
    if "lighting" in dims or "photorealism" in dims or "cinematic" in dims or "naturalism" in dims or not dims:
        actions.append(_action("lighting", "بازبینی نورپردازی: نور کلید/پرکننده/rim و سایه‌های نرم", "جهت و شدت نور کلید، افزودن نور rim/پرکننده ملایم برای جداکردن فرم‌ها، نرم‌کردن سایه‌ها، نور محیطی غیرمستقیم؛ در Unreal چند نور موضعی + bounce؛ در Godot سایه نرم و Environment؛ در Unity نور ترکیبی + probe", cap["lighting_notes"][:2], cost="low", impact=5))
        actions.append(_action("atmosphere", "عمق اتمسفری و رنگ‌بندی ملایم", "مه/عمق ملایم و color grading محدود (کنتراست و دمای رنگ) برای هدایت نگاه؛ از اشباع و افکت‌های تند پرهیز کن", cap["post_notes"][:2], cost="low", impact=4, perf_risk="low-medium"))
    if "naturalism" in dims or "photorealism" in dims or "materials" in {g["dimension"] for g in gaps.get("gaps") or []} or "naturalism" == intent["primary_dimension"]:
        actions.append(_action("materials", "شکستن ظاهر مصنوعی متریال‌ها (بدون افزایش کورکورانه رزولوشن)", "تنوع roughness/normal، ماسک فرسودگی و لکه‌گذاری در درزها، edge wear، شکستن تکرار بافت (macro variation)؛ متریال سنگ/چوب/خاک را با جزئیات در مقیاس واقعی بازبینی کن", cap["material_notes"][:2], cost="medium", impact=5))
        if "environment" in dims or "detail_density" in dims or any(g["dimension"] in {"environment", "vegetation", "architecture"} for g in gaps.get("gaps") or []) or intent["primary_dimension"] == "naturalism":
            actions.append(_action("environment_vegetation", "طبیعی‌کردن چیدمان محیط و پوشش گیاهی (تنوع، نه فقط تعداد بیشتر)", "تنوع اندازه/چرخش/گونه‌ها، توزیع خوشه‌ای نامنظم، شکستن الگوهای تکرارشونده، ترکیب سنگ/خاک/خزه و تناسب مقیاس انسانی؛ MultiMesh/PCG/Foliage با variation", [n for n in cap["material_notes"] if "MultiMesh" in n or "PCG" in n or "Terrain" in n or "Terrain" in n][:1] + ["برای گیاهان از تنوع گونه/مقیاس/چرخش و تراکم نامنظم استفاده کن؛ هزاران درخت یکسان طبیعی نیست."], cost="medium", impact=5))
    if "artistic_stylization" in dims:
        actions.append(_action("art_direction", "تقویت هویت هنری بدون تغییر به فوتورئالیسم", "پالت محدود و هدفمند، شکل‌های شاخص، ترکیب‌بندی جسورانه و انیمیشن‌های شخصیت‌دار؛ سبک فعلی را تقویت کن، جایگزین نکن", ["سبک هنری پروژه را از Visual Bible بخوان و تصمیم‌های تأییدشده را حفظ کن"] + cap["post_notes"][:1], cost="medium", impact=5))
    if "detail_density" in dims:
        actions.append(_action("detail", "تراکم جزئیات در فاصلهٔ مناسب", "جزئیات نزدیک را غنی کن (normal/detail map، micro-detail) و در دوردست با LOD ساده کن؛ از شلوغی بی‌هدف پرهیز کن", cap["performance_notes"][:1], cost="low-medium", impact=4, perf_risk="medium"))
    if "cinematic" in dims:
        actions.append(_action("composition", "ترکیب‌بندی و دوربین سینمایی", "نقطهٔ کانونی روشن، لایه‌بندی پیش/میان/پس‌زمینه، فاصلهٔ کانونی و زاویهٔ هدفمند، عمق میدان محدود و سکون دوربین؛ تغییر زاویه را با اسکرین‌شات قبل/بعد بسنج", ["دوربین و لنز را برای روایت صحنه انتخاب کن؛ از حرکت‌های تند بی‌دلیل پرهیز کن"], cost="low", impact=4))
    if "performance_quality" in dims:
        actions.append(_action("performance", "اندازه‌گیری و رعایت بودجهٔ کارایی", "قبل/بعد، frame time را روی سخت‌افزار هدف اندازه بگیر؛ اگر کیفیت بصری وابسته به افکت سنگین است، جایگزین ارزان‌تر (LOD، کاهش نور پویا، shadow distance، texture streaming) پیشنهاد بده", cap["performance_notes"][:2], cost="low", impact=3, perf_risk="low"))
    if "visual_quality" == intent["primary_dimension"] and not any(a["dimension"] in {"lighting", "composition"} for a in actions):
        actions.append(_action("visual_quality", "پرداخت بصری مرحله‌ای: نور، ترکیب‌بندی، سپس متریال", "ابتدا نورپردازی و ترکیب‌بندی را اصلاح کن، سپس متریال/جزئیات؛ هر تغییر را با اسکرین‌شات قبل/بعد بسنج", cap["lighting_notes"][:1], cost="low", impact=4))
    # approval & engine-change guard
    expensive = []
    for a in actions:
        if a["cost"] == "high" or a["dimension"] == "engine":
            a["requires_approval"] = True
            expensive.append(a["title"])
    baseline_plan = {"target_fps": (bible.get("performance_budget") or {}).get("target_fps") if bible else None, "target_platforms": bible.get("target_platforms") if bible else []}
    engine_upgrade = {"recommended": False, "assumed": False, "why": "درخواست بصری به‌خودی‌خود دلیل ارتقای موتور/رندرر یا تغییر API گرافیکی نیست. ابتدا نورپردازی، متریال، ترکیب‌بندی و چیدمان محیط را بهینه کن.", "only_if": ["شواهد پروفایلینگ نشان دهد محدودیت اصلی موتور/رندرر است", "پروژه به نسخه/قابلیت موتوری نیاز دارد که در نسخهٔ فعلی موجود نیست", "درخواست صریح و تأییدشدهٔ صاحب پروژه برای تغییر موتور یا رندرر"]}
    if engine_change_requested:
        engine_upgrade["recommended"] = True
        engine_upgrade["assumed"] = False
        engine_upgrade["requires_explicit_approval"] = True
        engine_upgrade["why"] = "درخواست صریح تغییر موتور/رندرر ذکر شده؛ پیش از هر اقدام، نسخه پشتیبان Git، ارزیابی هزینه/سازگاری و تأیید صاحب پروژه لازم است."
        engine_upgrade["high_impact_approval_items"] = cap["high_impact_approval"]
        actions.append(_action("engine", "تغییر موتور/رندرر فقط با تأیید صریح و شواهد", "مهاجرت/تغییر رندرر را به‌عنوان یک پروژهٔ مهاجرت جدا با ERE ارزیابی کن؛ هیچ تغییری خودکار اعمال نمی‌شود", cap["high_impact_approval"][:2], cost="high", impact=3, perf_risk="high", reversible=False, requires_approval=True))
    order = {"low": 0, "low-medium": 1, "medium": 2, "high": 3}
    actions.sort(key=lambda a: (order.get(a["cost"], 9), -a["visual_impact"]))
    for i, a in enumerate(actions, start=1):
        a["order"] = i
    return {
        "ok": True, "domain": "GVEI", "engine": engine, "intent": intent, "stylized_project": stylized, "engine_upgrade": engine_upgrade, "gaps": gaps.get("gaps") or [], "planned_actions": actions,
        "performance_constraints": {"target_fps": baseline_plan["target_fps"], "target_platforms": baseline_plan["target_platforms"], "policy": "Measure baseline frame time on target hardware; prefer low-cost changes first; high-cost features need evidence and approval."},
        "cheap_first": [a["title"] for a in actions if a["cost"] in {"low", "low-medium"}],
        "do_not_assume": intent["must_not_assume"],
        "visual_verification": "not_performed", "source_modified": False,
        "validation_loop": ["take/receive current screenshot (same camera/settings)", "apply first low-cost planned change", "capture after screenshot + frame time", "compare per affected dimension with record_validation", "if gap remains, choose next targeted action; never widen to engine upgrade without evidence"],
        "clarification_questions": intent.get("clarification_questions") or [],
        "note": "GVEI produces plans and review checkpoints only; the host AI/developer applies changes in the engine and captures actual output for validation.",
    }


def record_validation(project: str | Path, *, iteration: int = 1, action: str = "", before: str = "", after: str = "", observations: dict[str, Any] | None = None, target: dict[str, Any] | None = None, verdict: str = "unverified", notes: str = "", pixel_evidence: bool = False) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    if not before or not after:
        return {"ok": False, "visual_verification": "not_performed", "verdict": "unverified", "error": "برای اعتبارسنجی بصری، شواهد خروجی واقعی قبل و بعد (اسکرین‌شات/فریم) لازم است؛ بدون آن هیچ بهبودی تأیید نمی‌شود."}
    has_evidence = bool(pixel_evidence or (isinstance(observations, dict) and observations))
    if not has_evidence:
        return {"ok": False, "visual_verification": "not_performed", "verdict": "unverified", "error": "فقط مسیر تصویر کافی نیست؛ یا تحلیل واقعی پیکسل/بازبینی مرورگر لازم است یا مشاهدات ساختاریافتهٔ قبل/بعد."}
    allowed = {"improved", "partial", "not_improved", "worse", "unverified"}
    verdict = verdict if verdict in allowed and verdict != "unverified" else "unverified"
    record = {"iteration": int(iteration), "at": now(), "action": clip(action, 240), "before": str(before)[:500], "after": str(after)[:500], "observations": observations or {}, "target": target or {}, "verdict": verdict, "notes": clip(notes, 500), "evidence": {"before": str(before)[:500], "after": str(after)[:500], "type": "pixel_evidence" if pixel_evidence else "reported_observation"}, "honesty": "Visual improvement is claimed only for dimensions supported by inspected output evidence; code correctness is not visual validation."}
    path = safe_project_state_path(project, "gvei", "validation-log.json")
    store = read_json(path, {"schema": "gvei-validation-log/v1", "entries": []}) or {"schema": "gvei-validation-log/v1", "entries": []}
    store.setdefault("entries", []).append(record)
    write_json(path, store)
    if verdict in {"not_improved", "worse"}:
        rec = "این تلاش را به‌عنوان تجربهٔ ردشده ثبت کن (با دلیل) و گام بعدی را روی علت باقی‌مانده متمرکز کن؛ به تغییرات بزرگ‌تر و پرهزینه نپر."
    elif "کم" in str(notes) or "هنوز" in str(notes):
        rec = "بهبود جزئی است؛ بعد هنوز با هدف فاصله دارد. یک تغییر هدفمند دیگر روی همان بعد انجام بده و دوباره اندازه بگیر."
    else:
        rec = "نتیجه را با تصویر قبل/بعد و frame time ثبت کن؛ اگر همهٔ ابعاد هدف تأیید شدند، تصمیم را در Visual Bible ثبت کن."
    return {"ok": True, "domain": "GVEI", "visual_verification": "performed_reported_observations" if not pixel_evidence else "verified_with_pixel_evidence", "verdict": verdict, "record": record, "log": str(path), "next_step": rec}


def planner_advice(project: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    text = str(request or "").lower()
    project_obj = Path(project).expanduser().resolve()
    engine = detect_engine(project_obj) if project_obj.is_dir() else {"engine": "unknown", "engine_name": "Unknown"}
    game_hint = engine["engine"] != "unknown" or any(k in text for k in ("بازی", "game", "godot", "unreal", "unity", "fps", "level", "محیط بازی", "گرافیک بازی"))
    visual_hint = any(k in text for k in ("گرافیک", "گرافیکی", "نورپردازی", "نور ", "سینمایی", "واقعی", "واقع‌گرای", "طبیعی", "بافت", "متریال", "مدل", "محیط", "انیمیشن", "graphics", "visual", "lighting", "realistic", "cinematic", "material", "texture", "shader", "render", "look", "atmosphere", "reference", "مرجع"))
    non_visual = bool(re.search(r"(?i)((لوژیک|منطق|الگوریتم|باگ|کرش|ذخیره|سیو|دیتابیس|احراز هویت|auth|save system|multiplayer logic).{0,25}(بازی|game)?)", text)) and not visual_hint
    apply = bool(game_hint and visual_hint and not non_visual) or bool(visual_hint and any(k in text for k in ("godot", "unreal", "unity", "shader", "lighting", "fps")))
    if engine["engine"] != "unknown" and not non_visual and any(k in text for k in ("گرافیک", "بازی", "محیط", "نور", "واقعی", "طبیعی", "graphics", "visual", "lighting", "realistic", "natural")):
        apply = True
    hits = [k for k in ("گرافیک", "نورپردازی", "سینمایی", "واقعی", "واقع‌گرای", "طبیعی", "متریال", "بافت", "محیط", "انیمیشن", "graphics", "visual", "lighting", "cinematic", "realistic", "natural", "material", "atmosphere", "reference", "مرجع", "godot", "unreal", "unity") if k in text]
    return {
        "available": True, "domain": "GVEI", "apply": apply, "engine": engine["engine"], "engine_name": engine["engine_name"],
        "triggers": hits, "route_card": "21_game_visual_experience_intelligence/CONTEXT.md", "command": "neuroforge gvei run --project <path> --request <request> --json",
        "rule": "Do not change engine/renderer/rendering pipeline just because the user asked for better graphics. Understand the intended visual dimension (quality, realism, naturalism, cinematic, stylization, detail, performance), inspect engine + references, pick smallest effective reversible changes, and validate against real output screenshots.",
        "when_not": "Gameplay logic, save systems, networking or non-visual code tasks; engine only used as context.",
    }


def run_gvei(project_path: str | Path, request: str = "", *, mode: str = "run", references: list[dict[str, Any]] | None = None, current: dict[str, Any] | None = None, target: dict[str, Any] | None = None, engine_change_requested: bool = False, bible_patch: dict[str, Any] | None = None, approved_by: str = "", validation: dict[str, Any] | None = None, output_dir: str | Path | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    mode = mode if mode in GVEI_MODES else "run"
    if mode == "engines":
        engine = detect_engine(project)
        return {"ok": True, "domain": "GVEI", "mode": mode, **engine}
    if mode == "intent":
        return {**analyze_intent(request), "mode": mode, "engine": detect_engine(project)["engine"]}
    if mode == "reference":
        refs = [r for r in (references or []) if isinstance(r, dict)]
        analyzed = [analyze_reference(str(r.get("role") or "overall"), label=str(r.get("label") or ""), image_path=str(r.get("image_path") or r.get("path") or ""), observations=r.get("observations") if isinstance(r.get("observations"), dict) else None, transfer=list(r.get("transfer") or []), keep_unchanged=list(r.get("keep_unchanged") or []), source=str(r.get("source") or "user_reported")) for r in refs]
        return {"ok": True, "domain": "GVEI", "mode": mode, "references": analyzed, "composed": compose_references(analyzed, target_label=request), "note": "Static runtime has no built-in vision: it structures supplied observations and preserves reference roles; it never fabricates image measurements."}
    if mode == "bible":
        if bible_patch:
            return {**update_bible(project, bible_patch, approved_by=approved_by, reason=request), "mode": mode}
        bible = read_bible(project)
        engine = detect_engine(project)
        return {"ok": True, "domain": "GVEI", "mode": mode, "bible": bible or default_bible(project, engine), "exists": bible is not None, "markdown_path": str(safe_project_state_path(project, "gvei", "GAME_VISUAL_BIBLE.md")), "engine": engine}
    if mode == "gap":
        return {**gap_analysis(project, request, current=current, target=target, references=references), "mode": mode}
    if mode == "plan":
        return {**visual_plan(project, request, current=current, target=target, references=references, engine_change_requested=engine_change_requested), "mode": mode}
    if mode == "validate":
        v = validation or {}
        return {**record_validation(project, iteration=int(v.get("iteration") or 1), action=str(v.get("action") or ""), before=str(v.get("before") or ""), after=str(v.get("after") or ""), observations=v.get("observations") if isinstance(v.get("observations"), dict) else None, target=v.get("target") if isinstance(v.get("target"), dict) else None, verdict=str(v.get("verdict") or "unverified"), notes=str(v.get("notes") or ""), pixel_evidence=bool(v.get("pixel_evidence"))), "mode": mode}
    # full run
    engine = detect_engine(project)
    intent = analyze_intent(request, stylized_hint=bool((read_bible(project) or {}).get("realism_scale") is not None and float((read_bible(project) or {}).get("realism_scale") or 0.5) < 0.45))
    refs = [analyze_reference(str(r.get("role") or "overall"), label=str(r.get("label") or ""), image_path=str(r.get("image_path") or r.get("path") or ""), observations=r.get("observations") if isinstance(r.get("observations"), dict) else None, transfer=list(r.get("transfer") or []), keep_unchanged=list(r.get("keep_unchanged") or [])) for r in (references or []) if isinstance(r, dict)]
    composed = compose_references(refs, target_label=request) if refs else None
    plan = visual_plan(project, request, current=current, target=target, references=refs or None, engine_change_requested=engine_change_requested)
    bible = read_bible(project)
    out_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "gvei")
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "GVEI_REPORT.json", {"engine": engine, "intent": intent, "reference_composition": composed, "plan": plan, "bible_exists": bible is not None})
    lines = ["# GVEI — Game Visual & Experience Intelligence", "", f"- Project: `{project}` · Engine: **{engine['engine_name']}** ({engine['engine']}) {engine.get('version', '')}", f"- Request: {request}", "", "## Visual intent (what you actually mean)", "", f"- Primary: **{intent['primary_label']}** — {intent['understanding_simple']}", "- Dimensions: " + "، ".join(f"{d['label']} {d['hits']}" for d in intent["dimensions"]), "", "## Engine-aware plan (cheap & reversible first — engine upgrade NOT assumed)", "", f"- Engine upgrade recommended: **{plan['engine_upgrade']['recommended']}** — {plan['engine_upgrade']['why']}"]
    lines += ["", "| # | Cost | Impact | Action | What to change | Engine hint |", "|---|---|---|---|---|---|"]
    for a in plan["planned_actions"]:
        lines.append(f"| {a['order']} | {a['cost']} | {a['visual_impact']}/5 | {a['title']} | {a['what_to_change']} | {' ; '.join(a['engine_hint'])[:220]} |")
    lines += ["", "## Gaps (from supplied observations only)", ""] + ([f"- {g['id']} [{g['dimension']}] desired: {g['desired']} · current: {g['current']} · evidence: {g['evidence_status']}" for g in plan["gaps"]] or ["- مشاهدهٔ خروجی فعلی/هدف ثبت نشده؛ برای تحلیل فاصله، اسکرین‌شات فعلی و مرجع را با مشاهدات ساختاریافته بده."])
    if composed:
        lines += ["", "## Reference composition (roles preserved)", ""] + [f"- **{k}**: {v['value']} (from {v['from']} / {v['from_role']})" for k, v in composed["composed"].items()] + ([f"- Conflict on {c['field']} → {c['resolution']}" for c in composed["conflicts"]] or [])
    lines += ["", "## Validation loop", ""] + [f"{i + 1}. {s}" for i, s in enumerate(plan["validation_loop"])] + ["", "**Visual verification: not_performed.** علیرغم اعمال کد، تا وقتی خروجی واقعی موتور (اسکرین‌شات قبل/بعد) بررسی نشود هیچ بهبود بصری تأیید نمی‌شود.", ""]
    safe_neuroforge_path(out_dir / "GVEI_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    return {
        "ok": True, "domain": "GVEI", "mode": "run", "project": str(project), "generated_at": now(), "engine": {k: engine[k] for k in ("engine", "engine_name", "version", "evidence", "confidence", "details")},
        "intent": intent, "references": [{"label": r["label"], "role": r["role"], "status": r["status"]} for r in refs], "reference_composition": composed, "plan": {"engine_upgrade": plan["engine_upgrade"], "planned_actions": plan["planned_actions"], "gaps": plan["gaps"], "cheap_first": plan["cheap_first"], "do_not_assume": plan["do_not_assume"]},
        "visual_verification": "not_performed", "source_modified": False,
        "artifacts": {"directory": str(out_dir), "report_md": str(out_dir / "GVEI_REPORT.md"), "report_json": str(out_dir / "GVEI_REPORT.json")},
        "limitations": ["GVEI plans and checkpoints only; the host AI/engine applies changes and captures real output.", "Reference analysis uses supplied observations (no built-in vision). Validation requires actual before/after output evidence."],
    }


__all__ = ["DIMENSIONS", "ENGINE_CAPABILITIES", "GVEI_MODES", "REFERENCE_FIELDS", "REFERENCE_ROLES", "analyze_intent", "analyze_reference", "compose_references", "detect_engine", "gap_analysis", "planner_advice", "read_bible", "record_validation", "run_gvei", "update_bible", "visual_plan"]
