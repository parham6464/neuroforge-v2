"""CEI · Creative Experience Intelligence (NF-21).

Makes products beautiful, expressive, engaging, distinctive and delightful *in context*:
creative opportunity discovery, seasonal/event/campaign experience definitions, safe
theme-token engineering, interactive component & asset blueprints, static aesthetic
quality auditing, evidence-based trend evaluation and a CSAE-ready Creative Studio plan.

Boundaries: CEI ideates and engineers creative experience requirements; CSAE owns customer
administration/configuration; PXI owns usability evaluation; ERE owns release/rollback.
CEI never generates arbitrary CSS/JS, never fabricates trend popularity, never claims
visual verification without actual browser inspection, and never uses deceptive patterns.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import csae
from .analyzer import scan_project
from .nfutil import clip, now, read, safe_neuroforge_path, safe_project_state_path, write_json

CEI_MODES = ["run", "opportunities", "themes", "events", "schedule", "aesthetic", "studio", "assets", "trends", "directions"]
VALUE_CLASSES = ["HIGH_VALUE", "CONTEXTUALLY_USEFUL", "EXPERIMENTAL", "LOW_VALUE", "NOT_RECOMMENDED"]

SAFE_TOKEN_PATTERNS = {
    "color": re.compile(r"^#[0-9a-fA-F]{3,8}$|^rgba?\([0-9., %]+\)$|^transparent$"),
    "font": re.compile(r"^[A-Za-z0-9 \-_\u0600-\u06FF,\"']{1,120}$"),
    "size": re.compile(r"^[0-9]{1,3}(?:px|rem|em)$"),
    "ms": re.compile(r"^[0-9]{2,5}ms$"),
    "weight": re.compile(r"^[1-9]00$"),
    "enum": re.compile(r"^[a-z_]{2,30}$"),
}

THEME_PRESETS: dict[str, dict[str, Any]] = {
    "brand_default": {"title": "برند پیش‌فرض", "category": "brand", "season": "", "mood": "professional", "tokens": {"colors": {"bg": "#f7f8fc", "surface": "#ffffff", "text": "#101828", "muted": "#5b6475", "primary": "#2456e6", "on_primary": "#ffffff", "accent": "#0e9f8e", "border": "#dce2ee"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.25"}, "shape": {"radius": "14px", "spacing": "8px", "shadow": "0 12px 32px rgba(16,24,40,.10)"}, "motion": {"intensity": "subtle", "duration": "160ms", "decorative": "none"}, "assets": {"motif": "none"}}},
    "spring_nowruz": {"title": "بهار و نوروز", "category": "seasonal", "season": "spring", "mood": "fresh, festive, welcoming", "tokens": {"colors": {"bg": "#fffaf1", "surface": "#ffffff", "text": "#173329", "muted": "#536b61", "primary": "#0f7a57", "on_primary": "#ffffff", "accent": "#e24a5b", "border": "#e8d9bd"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.26"}, "shape": {"radius": "18px", "spacing": "8px", "shadow": "0 14px 34px rgba(80,60,20,.12)"}, "motion": {"intensity": "subtle", "duration": "220ms", "decorative": "petal_drift"}}, "assets": {"motif": "sabzeh_and_blossom", "banner": "nowruz_hero_webp", "illustration": "haftseen_line_art"}},
    "yalda_night": {"title": "شب یلدا", "category": "cultural", "season": "winter", "mood": "warm, intimate, poetic", "tokens": {"colors": {"bg": "#140b1d", "surface": "#22122f", "text": "#fbeff4", "muted": "#c6b0cf", "primary": "#b83a5c", "on_primary": "#ffffff", "accent": "#f7b267", "border": "#3a2449"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.26"}, "shape": {"radius": "18px", "spacing": "8px", "shadow": "0 16px 40px rgba(0,0,0,.4)"}, "motion": {"intensity": "subtle", "duration": "240ms", "decorative": "lantern_glow"}}, "assets": {"motif": "pomegranate_lantern", "banner": "yalda_hero_webp", "illustration": "poem_divider"}},
    "summer_breeze": {"title": "تابستان", "category": "seasonal", "season": "summer", "mood": "light, sunny, energetic", "tokens": {"colors": {"bg": "#f2fbff", "surface": "#ffffff", "text": "#0f2a3d", "muted": "#547082", "primary": "#0369a1", "on_primary": "#ffffff", "accent": "#b45309", "border": "#cfe8f5"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.25"}, "shape": {"radius": "20px", "spacing": "8px", "shadow": "0 12px 28px rgba(2,132,199,.14)"}, "motion": {"intensity": "subtle", "duration": "200ms", "decorative": "wave_float"}}, "assets": {"motif": "wave_sun", "banner": "summer_hero_webp", "illustration": "sea_breeze_shapes"}},
    "autumn_harvest": {"title": "پاییز", "category": "seasonal", "season": "autumn", "mood": "warm, grounded, editorial", "tokens": {"colors": {"bg": "#fdf7f0", "surface": "#ffffff", "text": "#2c1a10", "muted": "#795a44", "primary": "#b45309", "on_primary": "#ffffff", "accent": "#9a3412", "border": "#eddccb"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.25"}, "shape": {"radius": "12px", "spacing": "8px", "shadow": "0 12px 30px rgba(120,70,20,.12)"}, "motion": {"intensity": "subtle", "duration": "200ms", "decorative": "leaf_fall"}}, "assets": {"motif": "autumn_leaves", "banner": "autumn_hero_webp", "illustration": "harvest_pattern"}},
    "black_friday": {"title": "بلک فرایدی", "category": "commercial", "season": "autumn", "mood": "bold, urgent, high-contrast", "tokens": {"colors": {"bg": "#0b0b0e", "surface": "#17171d", "text": "#fafafa", "muted": "#b9bac4", "primary": "#ffd60a", "on_primary": "#111111", "accent": "#ff4d4d", "border": "#2c2c37"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "900", "body_weight": "400", "scale": "1.28"}, "shape": {"radius": "10px", "spacing": "8px", "shadow": "0 14px 36px rgba(0,0,0,.5)"}, "motion": {"intensity": "expressive", "duration": "180ms", "decorative": "none"}}, "assets": {"motif": "ticket_ribbon", "banner": "bf_hero_webp", "illustration": "deal_badge"}},
    "ramadan_night": {"title": "ماه رمضان", "category": "cultural", "season": "spring", "mood": "calm, serene, respectful", "tokens": {"colors": {"bg": "#f6f9f8", "surface": "#ffffff", "text": "#0f2b2a", "muted": "#4c6a68", "primary": "#0f766e", "on_primary": "#ffffff", "accent": "#ca8a04", "border": "#d5e5e2"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.24"}, "shape": {"radius": "16px", "spacing": "8px", "shadow": "0 12px 30px rgba(15,118,110,.12)"}, "motion": {"intensity": "minimal", "duration": "200ms", "decorative": "crescent_glow"}}, "assets": {"motif": "crescent_lantern", "banner": "ramadan_hero_webp", "illustration": "arabesque_line"}},
    "christmas_winter": {"title": "کریسمس و زمستان", "category": "cultural", "season": "winter", "mood": "cozy, joyful, classic", "tokens": {"colors": {"bg": "#f7fcf9", "surface": "#ffffff", "text": "#0f2a22", "muted": "#527065", "primary": "#166534", "on_primary": "#ffffff", "accent": "#b91c1c", "border": "#d6e6de"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "800", "body_weight": "400", "scale": "1.25"}, "shape": {"radius": "16px", "spacing": "8px", "shadow": "0 12px 30px rgba(22,101,52,.14)"}, "motion": {"intensity": "subtle", "duration": "220ms", "decorative": "snow_fall"}}, "assets": {"motif": "pine_snow", "banner": "winter_hero_webp", "illustration": "gift_divider"}},
    "premium_editorial": {"title": "مینیمال پرمیوم / ادیتوریال", "category": "brand", "season": "", "mood": "elegant, restrained, confident", "tokens": {"colors": {"bg": "#f6f4ef", "surface": "#ffffff", "text": "#1a1917", "muted": "#6a655d", "primary": "#1f2937", "on_primary": "#ffffff", "accent": "#b08d57", "border": "#e3ded4"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "700", "body_weight": "400", "scale": "1.3"}, "shape": {"radius": "6px", "spacing": "8px", "shadow": "0 10px 28px rgba(26,25,23,.08)"}, "motion": {"intensity": "minimal", "duration": "180ms", "decorative": "none"}}, "assets": {"motif": "hairline_frame", "banner": "editorial_hero_webp", "illustration": "product_photo_grid"}},
    "playful_fresh": {"title": "شاد و جوان‌پسند", "category": "brand", "season": "spring", "mood": "playful, friendly, energetic", "tokens": {"colors": {"bg": "#fff9f2", "surface": "#ffffff", "text": "#231942", "muted": "#665a85", "primary": "#7c3aed", "on_primary": "#ffffff", "accent": "#ff7a59", "border": "#eadffb"}, "typography": {"font_family": "Vazirmatn, system-ui, sans-serif", "heading_weight": "900", "body_weight": "400", "scale": "1.28"}, "shape": {"radius": "24px", "spacing": "8px", "shadow": "0 14px 34px rgba(124,58,237,.16)"}, "motion": {"intensity": "expressive", "duration": "200ms", "decorative": "confetti_pop"}}, "assets": {"motif": "confetti_shapes", "banner": "playful_hero_webp", "illustration": "sticker_doodles"}},
}

REQUIRED_COLOR_KEYS = ["bg", "surface", "text", "muted", "primary", "on_primary", "accent", "border"]

# Windows Python often has no system IANA tz database and the runtime is stdlib-only.
# Known zones fall back to a fixed UTC offset (documented in outputs) instead of failing;
# local-time windows are still compared correctly for the listed zones.
FALLBACK_TZ_OFFSETS: dict[str, float] = {
    "UTC": 0.0, "Etc/UTC": 0.0, "GMT": 0.0,
    "Asia/Tehran": 3.5, "Asia/Baghdad": 3.0, "Asia/Riyadh": 3.0, "Asia/Dubai": 4.0, "Asia/Kabul": 4.5, "Asia/Karachi": 5.0,
    "Asia/Kolkata": 5.5, "Asia/Dhaka": 6.0, "Asia/Bangkok": 7.0, "Asia/Shanghai": 8.0, "Asia/Singapore": 8.0,
    "Asia/Tokyo": 9.0, "Australia/Sydney": 10.0, "Europe/Istanbul": 3.0, "Europe/Moscow": 3.0, "Europe/London": 0.0,
    "Europe/Berlin": 1.0, "Europe/Paris": 1.0, "America/New_York": -5.0, "America/Chicago": -6.0, "America/Denver": -7.0,
    "America/Los_Angeles": -8.0, "America/Sao_Paulo": -3.0,
}


def resolve_tz(name: str) -> tuple[tzinfo, str]:
    """Return (tzinfo, mode). Uses system tzdata when available, else a documented fixed-offset fallback."""
    key = str(name or "UTC").strip() or "UTC"
    try:
        return ZoneInfo(key), "zoneinfo"
    except (ZoneInfoNotFoundError, ValueError):
        if key in FALLBACK_TZ_OFFSETS:
            return timezone(timedelta(hours=FALLBACK_TZ_OFFSETS[key]), key), "fixed_offset_fallback"
        raise ValueError(f"invalid timezone: {key}") from None


def _hex_to_rgb(value: str) -> tuple[int, int, int] | None:
    s = str(value or "").strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", s)
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def contrast_ratio(fg: str, bg: str) -> float | None:
    a, b = _hex_to_rgb(fg), _hex_to_rgb(bg)
    if not a or not b:
        return None

    def lum(rgb: tuple[int, int, int]) -> float:
        vals = []
        for c in rgb:
            x = c / 255.0
            vals.append(x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def validate_theme(theme: dict[str, Any]) -> dict[str, Any]:
    tokens = theme.get("tokens") if isinstance(theme.get("tokens"), dict) else {}
    colors = tokens.get("colors") if isinstance(tokens.get("colors"), dict) else {}
    issues: list[str] = []
    warnings: list[str] = []
    for key in REQUIRED_COLOR_KEYS:
        if key not in colors:
            issues.append(f"missing color token: colors.{key}")
        elif not SAFE_TOKEN_PATTERNS["color"].match(str(colors[key])):
            issues.append(f"invalid color token colors.{key}: only hex/rgb(a)/transparent are allowed (no arbitrary CSS)")
    checks: list[dict[str, Any]] = []
    pairs = [("text", "bg", 4.5), ("text", "surface", 4.5), ("muted", "bg", 4.5), ("muted", "surface", 4.5), ("on_primary", "primary", 4.5)]
    for fg, bg, min_ratio in pairs:
        ratio = contrast_ratio(str(colors.get(fg, "")), str(colors.get(bg, "")))
        if ratio is None:
            continue
        ok = ratio >= min_ratio
        checks.append({"pair": f"{fg} on {bg}", "ratio": ratio, "wcag_aa_text": ok})
        if not ok:
            issues.append(f"contrast {fg} on {bg} is {ratio}:1 (needs >= {min_ratio}:1 for WCAG AA body text)")
    motion = tokens.get("motion") if isinstance(tokens.get("motion"), dict) else {}
    if str(motion.get("decorative", "none")) != "none":
        warnings.append("decorative motion enabled: implementation MUST honor prefers-reduced-motion and pause off-screen")
    if str(motion.get("intensity")) == "expressive":
        warnings.append("expressive motion: keep durations short (<= 250ms for interaction feedback) and verify low-end mobile")
    required_tokens = (
        ("duration", "motion", "ms"),
        ("radius", "shape", "size"),
        ("spacing", "shape", "size"),
        ("shadow", "shape", None),
        ("heading_weight", "typography", "weight"),
        ("body_weight", "typography", "weight"),
    )
    for key, section, pattern_key in required_tokens:
        sec = tokens.get(section) if isinstance(tokens.get(section), dict) else {}
        val = str(sec.get(key, ""))
        if not val:
            issues.append(f"missing token: {section}.{key}")
        elif pattern_key and not SAFE_TOKEN_PATTERNS[pattern_key].match(val):
            issues.append(f"token {section}.{key} has unsupported value; use a safe typed token")
    typo = tokens.get("typography") if isinstance(tokens.get("typography"), dict) else {}
    if not typo.get("font_family"):
        issues.append("missing token: typography.font_family")
    elif not SAFE_TOKEN_PATTERNS["font"].match(str(typo["font_family"])):
        issues.append("typography.font_family contains unsupported characters; use a font stack from the project's allowed list")
    return {
        "ok": not issues, "theme_id": theme.get("id", ""), "issues": issues, "warnings": warnings, "contrast_checks": checks,
        "motion": motion, "reduced_motion_required": str(motion.get("decorative", "none")) != "none" or str(motion.get("intensity", "")) != "none",
        "mechanism": "typed design tokens only: no arbitrary CSS, JavaScript or executable templates are accepted",
    }


def theme_css(theme_id: str, theme: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(theme, dict):
        theme = THEME_PRESETS.get(theme_id)
    if not isinstance(theme, dict):
        return {"ok": False, "error": f"unknown theme: {theme_id}"}
    validation = validate_theme({**theme, "id": theme.get("id", theme_id)})
    if not validation["ok"]:
        return {
            "ok": False,
            "theme_id": theme_id,
            "validation": validation,
            "css_variables": "",
            "safe_to_apply": False,
            "error": "Theme failed validation: " + "; ".join(validation["issues"]),
        }
    tokens = theme.get("tokens") if isinstance(theme.get("tokens"), dict) else {}
    colors = tokens.get("colors") if isinstance(tokens.get("colors"), dict) else {}
    typography = tokens.get("typography") if isinstance(tokens.get("typography"), dict) else {}
    shape = tokens.get("shape") if isinstance(tokens.get("shape"), dict) else {}
    motion = tokens.get("motion") if isinstance(tokens.get("motion"), dict) else {}
    mapping = {
        "--cei-bg": colors.get("bg", ""),
        "--cei-surface": colors.get("surface", ""),
        "--cei-text": colors.get("text", ""),
        "--cei-muted": colors.get("muted", ""),
        "--cei-primary": colors.get("primary", ""),
        "--cei-on-primary": colors.get("on_primary", ""),
        "--cei-accent": colors.get("accent", ""),
        "--cei-border": colors.get("border", ""),
        "--cei-font": typography.get("font_family", ""),
        "--cei-radius": shape.get("radius", ""),
        "--cei-spacing": shape.get("spacing", ""),
        "--cei-shadow": shape.get("shadow", ""),
        "--cei-motion-duration": motion.get("duration", ""),
    }
    css = ":root[data-cei-theme=\"" + re.sub(r"[^a-z0-9_-]", "", str(theme_id)) + "\"] {\n" + "\n".join(f"  {k}: {v};" for k, v in mapping.items()) + "\n}\n@media (prefers-reduced-motion: reduce) {\n  :root[data-cei-theme] * { animation-duration: 1ms !important; transition-duration: 1ms !important; }\n}"
    return {"ok": validation["ok"], "theme_id": theme_id, "validation": validation, "css_variables": css, "safe_to_apply": validation["ok"]}


def profile_product(project: Path, request: str = "") -> dict[str, Any]:
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    cat = csae.detect_category(request, files, scanned)
    category = cat["category"]
    hint_text = (str(request or "") + " " + " ".join(files[:200])).lower()
    persian = bool(re.search(r"[\u0600-\u06FF]", str(request or "")))
    readme = ""
    for name in ("README.md", "readme.md"):
        if (project / name).is_file():
            readme = read(project / name, 20_000)
            break
    persian = persian or bool(re.search(r"[\u0600-\u06FF]", readme[:3000]))
    if any(k in hint_text for k in ("luxury", "premium", "لوکس", "پرمیوم", "boutique")):
        direction = "premium_editorial"
    elif any(k in hint_text for k in ("kids", "playful", "fun", "بازی", "کودک", "شاد")):
        direction = "playful_fresh"
    elif category in {"restaurant", "corporate_site"}:
        direction = "premium_editorial"
    else:
        direction = "brand_default"
    audience = {"ecommerce": "shoppers seeking trust, clear products and seasonal offers", "restaurant": "diners choosing food and reserving/ordering quickly, often on mobile", "corporate_site": "clients, partners and talent evaluating credibility", "saas": "professionals who value clarity, speed and low-friction workflows", "education": "learners and instructors", "service_app": "customers booking services + field operators", "fintech": "cautious users who prioritize trust and clarity", "generic_business": "customers and operators"}.get(category, "customers and operators")
    region_hints: list[str] = []
    if persian or any(k in (str(request or "") + readme).lower() for k in ("ایران", "iran", "تهران", "nowruz", "نوروز", "یلدا", "yalda")):
        region_hints.append("iran_persian_context")
    return {
        "product_category": category, "category_confidence": cat["confidence"], "domain_label": csae.build_admin_capability_map(project, request)["domain_label"],
        "primary_language": "fa" if persian else "en", "direction": "rtl" if persian else "ltr", "timezone": "Asia/Tehran" if "iran_persian_context" in region_hints else "UTC",
        "audience": audience, "region_hints": region_hints, "recommended_theme_direction": direction,
        "brand_signals": {"has_readme": bool(readme), "existing_ui_files": len([f for f in files if Path(f).suffix.lower() in {".tsx", ".jsx", ".vue", ".svelte", ".css", ".html"}]), "note": "Brand identity inferred statically; confirm with owner before rebranding."},
    }


def _opportunity(oid: str, title: str, category: str, value_class: str, rationale: str, *, business: int, delight: int, brand: int, effort: int, component: str, assets: list[str], triggers: list[str], controls: list[str], a11y: str, perf: str, safety: str = "", categories: list[str] | None = None) -> dict[str, Any]:
    score = round((business * 0.35 + delight * 0.35 + brand * 0.30) / max(1, effort), 2)
    return {"id": oid, "title": title, "category": category, "value_class": value_class, "rationale": rationale, "score": score, "factors": {"business_value": business, "user_delight": delight, "brand_fit": brand, "effort": effort}, "reusable_component": component, "assets_required": assets, "contextual_triggers": triggers, "panel_controls_for_csae": controls, "accessibility": a11y, "performance": perf, "safety_notes": safety, "status": "proposed"}


def discover_opportunities(project: Path, request: str = "", profile: dict[str, Any] | None = None) -> dict[str, Any]:
    profile = profile or profile_product(project, request)
    cat = profile["product_category"]
    fa = profile["primary_language"] == "fa"
    ops: list[dict[str, Any]] = []
    if cat == "ecommerce":
        ops += [
            _opportunity("CEI-OPP-01", "ویترین فصلی فروشگاه (نوروز/یلدا/بلک‌فرایدی) با پرچم و بنر مناسبتی" if fa else "Seasonal storefront themes with festive hero and ribbon", "seasonal_theme", "HIGH_VALUE", "Seasonal presentation increases campaign relevance without changing product architecture.", business=5, delight=4, brand=4, effort=2, component="SeasonalHero + PromoRibbon + ThemeProvider", assets=["hero image per season (webp/avif)", "motif SVG pattern"], triggers=["nowruz", "yalda", "black_friday", "summer"], controls=["theme_preset", "schedule start/end", "banner image", "promo ribbon text"], a11y="text contrast ≥4.5:1, reduced-motion, no autoplay video", perf="lazy-load below-fold images, explicit width/height, preload only LCP hero"),
            _opportunity("CEI-OPP-02", "روایت محصول با گالری تعاملی و کارت‌های محصول جذاب" if fa else "Product storytelling with interactive gallery and rich product cards", "storytelling", "HIGH_VALUE", "Helps shoppers understand products and increases confidence before purchase.", business=5, delight=4, brand=4, effort=3, component="InteractiveGallery + ProductShowcase + QuickView", assets=["product photos (optimized)", "detail shots"], triggers=["product_detail", "collection"], controls=["select gallery images", "featured product", "badge/ribbon"], a11y="keyboard-operable gallery, focus trap in quick view, descriptive alt text", perf="lazy-load gallery, responsive srcset, avoid layout shift"),
            _opportunity("CEI-OPP-03", "شمارش معکوس پیشنهاد ویژه (فقط بر اساس قوانین واقعی فروش)" if fa else "Limited-time offer countdown backed by real campaign rules", "campaign", "CONTEXTUALLY_USEFUL", "Useful for genuine time-boxed offers; must reflect real configured end time.", business=4, delight=3, brand=3, effort=2, component="CountdownBanner", assets=[], triggers=["campaign_active", "black_friday"], controls=["campaign name", "start/end timestamp (timezone)", "offer copy"], a11y="aria-live polite, not sole indicator of deadline", perf="server-provided end time; no per-second layout shift", safety="Never fabricate scarcity or reset timers; countdown only from real business rules — deceptive patterns are NOT_RECOMMENDED."),
            _opportunity("CEI-OPP-04", "چرخ شانس / کمپین گیمیفای برای محصولات پرفروش" if fa else "Spin-wheel gamification for flagship campaigns", "gamification", "EXPERIMENTAL", "High engagement potential but only if rewards are real and aligned with margin; test first.", business=3, delight=5, brand=2, effort=4, component="RewardWheelCampaign", assets=["wheel illustration", "confetti animation"], triggers=["anniversary", "campaign"], controls=["enable", "real prize inventory", "max spins per user", "terms link"], a11y="provide non-motion equivalent, keyboard/button play, respect reduced motion", perf="load only when campaign active and user opts in", safety="Real prizes and transparent terms required; no manipulative losses/stakes."),
        ]
    elif cat == "restaurant":
        ops += [
            _opportunity("CEI-OPP-01", "ظاهر منوی فصلی و مناسبتی (نوروز/یلدا/رمضان)" if fa else "Seasonal & occasion menu appearance", "seasonal_theme", "HIGH_VALUE", "Diners feel the occasion; the same menu structure can adopt a seasonal theme without rebuilding pages.", business=4, delight=5, brand=4, effort=2, component="SeasonalMenuTheme + TodaysSpecial", assets=["seasonal food photo", "pattern motif"], triggers=["nowruz", "yalda", "ramadan"], controls=["theme preset", "schedule dates", "featured seasonal items", "banner text"], a11y="contrast on food cards, readable Persian typography", perf="optimize food images heavily (webp, lazy-load)"),
            _opportunity("CEI-OPP-02", "ارائهٔ تعاملی غذاها با تصویر، مواد اولیه و برچسب‌ها" if fa else "Interactive dish showcase with ingredients and dietary tags", "storytelling", "HIGH_VALUE", "Reduces ordering friction and highlights signature dishes.", business=5, delight=4, brand=4, effort=3, component="DishCard + DishDetailSheet", assets=["dish photos", "tag icons"], triggers=["menu_browsing"], controls=["featured dishes", "available tags", "image replacement"], a11y="focusable sheet, alt text, Escape closes", perf="lazy images below fold"),
            _opportunity("CEI-OPP-03", "رویداد شب‌های خاص (مثلاً شب شعر یلدا) با صفحه و منوی اختصاصی" if fa else "Special event night landing with dedicated menu", "event_experience", "CONTEXTUALLY_USEFUL", "Creates a memorable occasion and reservation driver without changing core architecture.", business=4, delight=4, brand=4, effort=3, component="EventLanding + ReservationCTA", assets=["event hero", "event menu data"], triggers=["cultural_event", "custom_event"], controls=["event name/start/end", "menu items", "reservation link"], a11y="readable event typography, reduced-motion", perf="static event hero"),
        ]
    elif cat == "corporate_site":
        ops += [
            _opportunity("CEI-OPP-01", "روایت برند با بخش‌های ادیتوریال و انیمیشن ملایم اسکرول" if fa else "Brand storytelling with editorial sections and subtle scroll motion", "storytelling", "HIGH_VALUE", "Builds credibility and makes a corporate site feel designed rather than templated.", business=4, delight=4, brand=5, effort=3, component="EditorialSection + RevealOnScroll", assets=["company photos", "line illustrations"], triggers=["landing", "about"], controls=["reorder/enable sections", "choose editorial layout variant"], a11y="content visible without animation, reduced-motion respected", perf="CSS-only reveals, IntersectionObserver, no heavy scroll libs"),
            _opportunity("CEI-OPP-02", "لندینگ کمپین برای معرفی محصول/رویداد شرکت" if fa else "Campaign landing page for a company launch or event", "campaign", "HIGH_VALUE", "Focused page for launches and lead generation using existing sections.", business=5, delight=3, brand=4, effort=2, component="CampaignLanding + LeadForm", assets=["launch hero", "OG image"], triggers=["product_launch", "anniversary"], controls=["campaign copy", "start/end", "call to action", "form target"], a11y="form labels, visible focus", perf="optimize hero image, preload LCP"),
            _opportunity("CEI-OPP-03", "تم مناسبتی برای بخش اخبار/رویدادهای شرکت" if fa else "Seasonal greeting theme for events/news", "seasonal_theme", "CONTEXTUALLY_USEFUL", "A light touch greeting for clients during Nowruz/Yalda; keep brand consistent.", business=2, delight=4, brand=3, effort=1, component="SeasonalBanner + MotifDivider", assets=["greeting illustration"], triggers=["nowruz", "yalda", "christmas"], controls=["theme preset", "greeting text", "start/end"], a11y="decorative images alt=\"\"", perf="SVG motif only"),
        ]
    elif cat == "saas":
        ops += [
            _opportunity("CEI-OPP-01", "آنبوردینگ تعاملی و هدفمند با پیشرفت مرحله‌ای" if fa else "Guided interactive onboarding with progress steps", "onboarding", "HIGH_VALUE", "Shortens time-to-value; delight comes from clarity and momentum, not decoration.", business=5, delight=4, brand=4, effort=3, component="OnboardingChecklist + ProgressSteps", assets=["small step illustrations"], triggers=["new_user", "empty_state"], controls=["enable checklist", "manage step copy"],
                         a11y="semantic list, aria-current step, keyboard accessible", perf="tiny inline SVG, no heavy tour libs"),
            _opportunity("CEI-OPP-02", "داشبوردهای ظریف با داده‌های زنده و میکروتعامل‌های معنادار" if fa else "Polished dashboard with live data and meaningful micro-interactions", "micro_interaction", "HIGH_VALUE", "Makes frequent workflows feel responsive and reduces cognitive friction.", business=4, delight=4, brand=4, effort=3, component="StatCard + Sparkline + ToastFeedback", assets=[], triggers=["dashboard", "reporting"], controls=["choose dashboard density", "enable subtle motion"], a11y="focus states, not color-only status indicators", perf="CSS transitions only, avoid chart re-render loops"),
            _opportunity("CEI-OPP-03", "تم حال‌وهوا برای صفحهٔ ورود/وضعیت سرویس (اختیاری)" if fa else "Optional seasonal accent for login/status pages", "seasonal_theme", "LOW_VALUE", "Low business value for productivity tools; add only if the brand wants warmth.", business=1, delight=2, brand=3, effort=1, component="SeasonalAccent", assets=["SVG motif"], triggers=["nowruz", "winter"], controls=["theme accent"], a11y="contrast preserved", perf="SVG only"),
            _opportunity("CEI-OPP-04", "گیمیفای کامل تمام صفحات با امتیاز و نشان" if fa else "Full-product gamification of every workflow", "gamification", "NOT_RECOMMENDED", "Would distract from core productivity goals and add manipulation risk.", business=1, delight=2, brand=1, effort=5, component="—", assets=[], triggers=[], controls=[], a11y="—", perf="—", safety="Not aligned with SaaS objectives; only use deliberate game mechanics if the product is itself a game."),
        ]
    else:
        ops += [
            _opportunity("CEI-OPP-01", "تم فصلی/مناسبتی برای صفحات اصلی (قابل زمان‌بندی)" if fa else "Seasonal theme for main pages with scheduling", "seasonal_theme", "HIGH_VALUE", "Seasonal relevance with zero structural change.", business=3, delight=4, brand=4, effort=2, component="ThemeProvider + SeasonalHero", assets=["seasonal hero image/motif"], triggers=["spring", "nowruz", "yalda", "summer", "autumn", "winter"], controls=["theme preset", "start/end dates", "banner text"], a11y="contrast + reduced motion", perf="optimized image, lazy loading"),
            _opportunity("CEI-OPP-02", "کمپین رویداد با تاریخ شروع/پایان و پیش‌نمایش" if fa else "Event campaign with start/end dates and preview", "campaign", "CONTEXTUALLY_USEFUL", "Useful for launches, anniversaries and seasonal offers.", business=4, delight=3, brand=4, effort=2, component="CampaignBanner + Countdown", assets=["banner image"], triggers=["custom_event"], controls=["event name", "start/end", "theme preset", "pages"], a11y="not color-only, readable countdown", perf="static assets"),
        ]
    ops.append(_opportunity("CEI-OPP-90", "افکت‌های اضافی/انیمیشن‌های سنگین فقط با تأیید و تست" if fa else "Extra decorative effects", "visual_effect", "EXPERIMENTAL", "Only if it serves a clear purpose and passes performance/accessibility checks.", business=1, delight=3, brand=2, effort=4, component="—", assets=[], triggers=[], controls=["enable effect (owner approval)"], a11y="reduced-motion mandatory", perf="budget ≤ 30KB & no blocked interactions", safety="Must pass PXI/aesthetic audit; never distract from core tasks."))
    # rank only after category fit; NOT_RECOMMENDED stays visible with explanation
    order = {name: idx for idx, name in enumerate(VALUE_CLASSES)}
    ops.sort(key=lambda o: (order.get(o["value_class"], 9), -o["score"], o["id"]))
    return {
        "ok": True, "domain": "CEI", "project_category": cat, "profile": profile,
        "opportunities": ops, "recommended": [o["id"] for o in ops if o["value_class"] in {"HIGH_VALUE", "CONTEXTUALLY_USEFUL"}],
        "not_recommended": [{"id": o["id"], "title": o["title"], "reason": o["rationale"]} for o in ops if o["value_class"] == "NOT_RECOMMENDED"],
        "note": "Opportunities are context-aware engineering proposals derived from the product category and request; they are not implemented capabilities. Implement only authorized, valuable scope.",
    }


# ---------------------------------------------------------------------------------------------
# Design Diversity Engine — distinct, product-appropriate visual directions (not one generic template)
# ---------------------------------------------------------------------------------------------
DESIGN_DIRECTION_LIBRARY: dict[str, dict[str, Any]] = {
    "editorial_luxury": {
        "title": "ادیتوریال لوکس", "title_en": "Editorial Luxury",
        "best_for": ["ecommerce", "restaurant", "corporate_site"], "palette_family": "warm neutral + ink + muted gold",
        "theme_id": "premium_editorial", "layout_archetype": "asymmetric editorial split + full-bleed photography + generous whitespace",
        "typography": "serif display (or high-contrast Persian display) paired with a clean neutral sans; large scale contrast (1.33 ratio)",
        "image_treatment": "large art-directed photography, hairline frames, slow fade-in, no glossy 3D blobs",
        "shape_motion": "small radius (6px), hairline borders, minimal motion (180ms) reserved for image reveals",
        "signature_components": ["editorial-hero", "numbered-story-chapters", "lookbook-grid", "quiet-quote-block", "hairline-divider"],
        "guardrails": ["do not reuse on dashboards or data-heavy screens", "never fill space with random gradient cards", "keep product photos dominant, not UI chrome"],
        "best_for_reason": "Luxury & crafted products sell through restraint, whitespace and photography rather than badges and bright buttons.",
        "keywords": ["luxury", "premium", "boutique", "fashion", "fine dining", "لوکس", "پرمیوم", "بوتیک", "فشن"],
    },
    "minimal_architectural": {
        "title": "مینیمال معمارانه", "title_en": "Minimal Architectural",
        "best_for": ["saas", "corporate_site", "service_app", "fintech"], "palette_family": "paper + ink + single warm accent",
        "theme_id": "brand_default", "layout_archetype": "structured 12-column grid with strong alignment, bento only when content demands it, calm surfaces",
        "typography": "one sans family with 3 weights; tabular numerals for data; crisp section eyebrows",
        "image_treatment": "selective illustration or product UI screenshots; no stock-photo collages",
        "shape_motion": "8–12px radius, 1px borders, subtle 160ms feedback only",
        "signature_components": ["section-eyebrow", "metric-strip", "feature-matrix", "quiet-footer", "sticky-subnav"],
        "guardrails": ["avoid floating decorative orbs and purple glow", "do not hide important information behind animation", "no rounded-card mosaic everywhere"],
        "best_for_reason": "Clarity and trust; the visual identity comes from disciplined spacing and typography, not decoration.",
        "keywords": ["minimal", "clean", "ساده", "مینیمال", "شرکتی", "corporate", "saas"],
    },
    "immersive_storytelling": {
        "title": "روایت بصری غوطه‌ور", "title_en": "Immersive Storytelling",
        "best_for": ["restaurant", "ecommerce", "corporate_site", "education"], "palette_family": "rich atmospheric dark with warm food/product accents",
        "theme_id": "yalda_night", "layout_archetype": "full-bleed visual chapters, layered imagery, scroll-linked scenes with static fallbacks",
        "typography": "expressive display headings + readable body; short lines; strong chapter numbers",
        "image_treatment": "cinematic photography, textured backgrounds, optional short muted ambient video",
        "shape_motion": "soft radius on floating elements; subtle scroll reveals; prefers-reduced-motion shows static chapters",
        "signature_components": ["story-hero", "chapter-section", "dish-or-product-spotlight", "ambient-video-block", "gallery-strip"],
        "guardrails": ["content must remain readable with animations disabled", "never hide pricing/ordering behind long scroll-only narratives", "avoid heavy parallax libraries"],
        "best_for_reason": "Creates memory and emotional connection around sensory products and brand stories.",
        "keywords": ["story", "storytelling", "immersive", "festive", "روایت", "غوطه", "داستان", "مناسبتی"],
    },
    "playful_energetic": {
        "title": "شاد و پرانرژی", "title_en": "Playful Energetic",
        "best_for": ["restaurant", "education", "service_app", "ecommerce"], "palette_family": "violet + coral + cream (saturated accents)",
        "theme_id": "playful_fresh", "layout_archetype": "sticker-like blocks, oversized rounded shapes, off-grid collage energy, friendly density",
        "typography": "rounded/geometric bold display + friendly sans; generous line-height",
        "image_treatment": "cut-out photos, illustrated doodles, flat stickers; avoid glossy AI-style 3D icons unless brand-appropriate",
        "shape_motion": "20–28px radius, springy 200ms feedback, small confetti/celebration moments with reduced-motion fallback",
        "signature_components": ["hero-sticker-stack", "category-pill-bar", "celebratory-success-state", "fun-empty-state", "big-tap-targets"],
        "guardrails": ["not for fintech/enterprise dashboards unless brand is explicitly youthful", "keep contrast ≥4.5:1 even with bright colors", "no manipulative gamification"],
        "best_for_reason": "Welcoming and memorable for casual, youth-oriented and food brands; makes actions feel rewarding.",
        "keywords": ["fun", "playful", "kids", "youth", "شاد", "جوان", "کودک", "بازیگونه"],
    },
    "data_precision": {
        "title": "دقت داده‌محور", "title_en": "Data-Dense Precision",
        "best_for": ["fintech", "saas", "service_app"], "palette_family": "deep slate + cyan/teal accent + semantic green/amber/red",
        "theme_id": "summer_breeze", "layout_archetype": "dense information architecture, split panes, tabular numerals, compact toolbars, command palette",
        "typography": "one neutral sans + monospace for numbers/codes; hierarchy through weight/size not color alone",
        "image_treatment": "minimal imagery; data visualizations, sparklines and status chips as visual language",
        "shape_motion": "6–10px radius, crisp separators, minimal motion except state feedback and chart transitions",
        "signature_components": ["command-palette", "stat-card-sparkline", "dense-data-table", "filter-toolbar", "status-timeline"],
        "guardrails": ["avoid playful rounded blobs", "ensure color-blind safe semantics and non-color status cues", "never trade information density for oversized hero sections"],
        "best_for_reason": "Trust, speed and legibility; the beauty comes from precision and rhythm in dense data.",
        "keywords": ["fintech", "finance", "dashboard", "analytics", "admin", "data", "مالی", "داشبورد", "داده", "گزارش"],
    },
    "warm_craft": {
        "title": "گرم و دست‌ساز", "title_en": "Warm Craft",
        "best_for": ["restaurant", "corporate_site", "education"], "palette_family": "earthy terracotta/olive + cream paper + deep brown ink",
        "theme_id": "autumn_harvest", "layout_archetype": "organic textures, hand-crafted details, photo-forward menu/story blocks with relaxed rhythm",
        "typography": "warm humanist sans + occasional handwritten/serif accent for short labels only",
        "image_treatment": "natural-light food/materials photography, paper textures, illustrated dividers",
        "shape_motion": "arch/organic frames, 12–18px radius, gentle 220ms hover/reveal",
        "signature_components": ["organic-hero-mask", "menu-craft-list", "story-divider", "ingredient-callouts", "reservation-strip"],
        "guardrails": ["keep menu/prices instantly scannable", "avoid rustic clichés if brand is modern", "optimize large photos aggressively"],
        "best_for_reason": "Artisanal restaurants, cafés and heritage brands gain warmth and authenticity without looking templated.",
        "keywords": ["restaurant", "cafe", "bakery", "artisan", "craft", "رستوران", "کافه", "سنتی", "غذا"],
    },
}
CATEGORY_DIRECTION_FIT = {
    "ecommerce": {"editorial_luxury": 5, "immersive_storytelling": 4, "minimal_architectural": 4, "playful_energetic": 3, "data_precision": 1, "warm_craft": 3},
    "restaurant": {"warm_craft": 5, "immersive_storytelling": 5, "editorial_luxury": 4, "playful_energetic": 4, "minimal_architectural": 2, "data_precision": 1},
    "corporate_site": {"minimal_architectural": 5, "editorial_luxury": 4, "immersive_storytelling": 4, "warm_craft": 3, "playful_energetic": 2, "data_precision": 2},
    "saas": {"data_precision": 5, "minimal_architectural": 5, "editorial_luxury": 2, "playful_energetic": 2, "immersive_storytelling": 2, "warm_craft": 1},
    "education": {"playful_energetic": 5, "immersive_storytelling": 4, "minimal_architectural": 4, "warm_craft": 3, "editorial_luxury": 2, "data_precision": 2},
    "service_app": {"minimal_architectural": 5, "data_precision": 4, "playful_energetic": 3, "warm_craft": 3, "editorial_luxury": 2, "immersive_storytelling": 2},
    "fintech": {"data_precision": 5, "minimal_architectural": 4, "editorial_luxury": 2, "immersive_storytelling": 1, "playful_energetic": 1, "warm_craft": 1},
    "generic_business": {"minimal_architectural": 4, "editorial_luxury": 4, "immersive_storytelling": 3, "warm_craft": 3, "playful_energetic": 3, "data_precision": 2},
}
GENERIC_AI_PATTERNS = [
    "default purple→indigo gradient on hero/buttons for every product",
    "uniform rounded-2xl cards repeated in a 3-column grid for every section",
    "same centered hero (badge + big headline + two buttons + screenshot) reused across unrelated industries",
    "generic 3D blobs/icons that have no relationship to the business",
    "identical font + palette + spacing on every generated project",
    "decorative animation without purpose or reduced-motion fallback",
]


def design_directions(project: str | Path, request: str = "", *, count: int = 3) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    profile = profile_product(project, request)
    category = profile["product_category"]
    text = str(request or "").lower()
    fit = CATEGORY_DIRECTION_FIT.get(category, CATEGORY_DIRECTION_FIT["generic_business"])
    scored: list[tuple[float, str]] = []
    for did, info in DESIGN_DIRECTION_LIBRARY.items():
        base = float(fit.get(did, 2))
        kw = sum(1 for k in info["keywords"] if k.lower() in text)
        score = base + min(3, kw * 1.5)
        if profile.get("recommended_theme_direction") == "premium_editorial" and did == "editorial_luxury":
            score += 1.5
        if profile.get("recommended_theme_direction") == "playful_fresh" and did == "playful_energetic":
            score += 1.5
        scored.append((score, did))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen = [did for _s, did in scored[: max(2, min(int(count or 3), 3))]]
    directions: list[dict[str, Any]] = []
    for rank, did in enumerate(chosen, start=1):
        info = DESIGN_DIRECTION_LIBRARY[did]
        theme = THEME_PRESETS[info["theme_id"]]
        colors = theme["tokens"]["colors"]
        directions.append({
            "rank": rank, "id": did, "title": info["title"], "title_en": info["title_en"], "fit_score": round(next(s for s, d in scored if d == did), 2),
            "fit_reason": info["best_for_reason"], "best_for": info["best_for"], "theme_id": info["theme_id"],
            "palette_family": info["palette_family"], "palette": {k: colors[k] for k in ("bg", "surface", "text", "muted", "primary", "accent", "border")},
            "typography": info["typography"], "layout_archetype": info["layout_archetype"], "image_treatment": info["image_treatment"],
            "shape_motion": info["shape_motion"], "signature_components": info["signature_components"],
            "anti_generic_guardrails": info["guardrails"], "do_not_reuse_when": info["guardrails"][:1],
            "distinctiveness_attributes": {"layout": info["layout_archetype"], "palette_family": info["palette_family"], "typography": info["typography"], "image_treatment": info["image_treatment"], "shape_motion": info["shape_motion"]},
            "theme_validation": validate_theme({"id": info["theme_id"], **theme})["ok"],
            "status": "proposed_direction",
        })
    # pairwise diversity check: chosen directions must differ in layout + palette family
    pairwise: list[dict[str, Any]] = []
    for i in range(len(directions)):
        for j in range(i + 1, len(directions)):
            a, b = directions[i], directions[j]
            pairwise.append({"a": a["id"], "b": b["id"], "different_layout": a["layout_archetype"] != b["layout_archetype"], "different_palette": a["palette_family"] != b["palette_family"]})
    diverse = all(p["different_layout"] and p["different_palette"] for p in pairwise)
    return {
        "ok": True, "domain": "CEI", "project_category": category, "request": request, "directions": directions,
        "selected_direction": {"id": directions[0]["id"], "title": directions[0]["title"], "fit_score": directions[0]["fit_score"], "why": directions[0]["fit_reason"]},
        "pairwise_diversity": pairwise, "directions_are_distinct": diverse,
        "generic_ai_patterns_to_avoid": GENERIC_AI_PATTERNS,
        "selection_rule": "Directions are ranked by product-category fit + request keywords; the top direction is a recommendation for the owner to confirm, not an automatic redesign.",
        "visual_verification": "not_performed",
        "limitations": ["Directions are art-direction blueprints; actual browser rendering, brand fit and real visual distinctiveness require screenshots and owner review.", "Diversity is not forced: if a simple conventional design best serves the product, that is a valid choice."],
    }


def _rgb_to_hsl_family(hex_color: str) -> str:
    rgb = _hex_to_rgb(hex_color)
    if not rgb:
        return "unknown"
    r, g, b = [c / 255.0 for c in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    lightness = (mx + mn) / 2
    if mx - mn < 0.08 or lightness < 0.14 or lightness > 0.92:
        return "neutral"
    d = mx - mn
    if mx == r:
        hue = ((g - b) / d) % 6
    elif mx == g:
        hue = (b - r) / d + 2
    else:
        hue = (r - g) / d + 4
    hue *= 60
    if 230 <= hue <= 300:
        return "purple_indigo"
    if 190 <= hue < 230:
        return "blue"
    if 150 <= hue < 190:
        return "teal_green"
    if 70 <= hue < 150:
        return "green_olive"
    if 35 <= hue < 70:
        return "gold_amber"
    if hue < 35 or hue >= 340:
        return "warm_red_terracotta"
    return "pink_rose"


def design_diversity_audit(project: str | Path, request: str = "", *, history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    css_files = [f for f in files if Path(f).suffix.lower() in {".css", ".scss", ".sass", ".less"}]
    ui_files = [f for f in files if Path(f).suffix.lower() in {".tsx", ".jsx", ".vue", ".svelte", ".html"}]
    css_text = "\n".join(read(project / f, 200_000) for f in css_files[:30])
    ui_text = "\n".join(read(project / f, 120_000) for f in ui_files[:40])
    hexes = sorted({h.lower() for h in re.findall(r"#[0-9a-fA-F]{3,8}\b", css_text + "\n" + ui_text)})
    color_families = sorted({_rgb_to_hsl_family(h) for h in hexes if len(h) in {4, 7}})
    families = [f for f in color_families if f != "unknown"]
    # layout signals from CSS + utility classes
    layout_signals = {
        "uses_grid": bool(re.search(r"display\s*:\s*grid|grid-template|grid-cols-", css_text + ui_text, re.I)),
        "uses_flex": bool(re.search(r"display\s*:\s*flex|flex-col|flex-row|flex\b", css_text + ui_text, re.I)),
        "centered_hero": bool(re.search(r"text-align\s*:\s*center|items-center|justify-center|text-center", css_text + ui_text, re.I)) and len(ui_files) > 0,
        "rounded_cards": len(re.findall(r"rounded-(?:xl|2xl|3xl|lg)|border-radius", css_text + ui_text, re.I)),
        "gradients": len(re.findall(r"gradient\s*\(|bg-gradient", css_text + ui_text, re.I)),
        "three_col_grids": len(re.findall(r"grid-cols-3|md:grid-cols-3|lg:grid-cols-3", ui_text)),
        "serif_display": bool(re.search(r"(?<!sans-)serif\b|playfair|noto naskh|lalezar|georgia|garamond|times new roman", css_text + ui_text, re.I)),
        "asymmetric_layout": bool(re.search(r"grid-cols-\[|col-span-(?:7|8|9)\b|asymmetric|split-hero|editorial|grid-template-columns\s*:\s*\d+(?:\.\d+)?fr\s+\d+(?:\.\d+)?fr", css_text + ui_text, re.I)),
    }
    tells: list[str] = []
    if "purple_indigo" in families and layout_signals["gradients"] >= 2:
        tells.append("purple/indigo palette combined with multiple gradients — the most common generic AI landing pattern")
    if layout_signals["rounded_cards"] >= 8 and layout_signals["three_col_grids"] >= 2:
        tells.append("many uniformly rounded cards inside repeated three-column grids")
    if layout_signals["centered_hero"] and not layout_signals["asymmetric_layout"]:
        tells.append("centered hero with no asymmetric/editorial layout variation")
    if layout_signals["gradients"] >= 8:
        tells.append("frequent gradient usage across the UI")
    primary_family = "neutral"
    for fam in ("purple_indigo", "blue", "teal_green", "warm_red_terracotta", "gold_amber", "green_olive", "pink_rose"):
        if fam in families:
            primary_family = fam
            break
    fingerprint = {
        "schema": "cei-design-fingerprint/v1", "project": project.name, "dominant_palette_family": primary_family, "palette_families": families,
        "layout_style": ("editorial_asymmetric" if layout_signals["asymmetric_layout"] else ("centered_hero" if layout_signals["centered_hero"] else "structured_grid" if layout_signals["uses_grid"] else "stacked")),
        "typography_style": "serif_display" if layout_signals["serif_display"] else "sans_only", "gradient_heavy": layout_signals["gradients"] >= 6,
        "card_density": "heavy_rounded_cards" if layout_signals["rounded_cards"] >= 8 else "restrained", "signals": layout_signals,
    }
    overlaps: list[dict[str, Any]] = []
    for item in history or []:
        prev = item.get("design_fingerprint") if isinstance(item.get("design_fingerprint"), dict) else item
        if not isinstance(prev, dict):
            continue
        same_palette = prev.get("dominant_palette_family") == fingerprint["dominant_palette_family"]
        same_layout = prev.get("layout_style") == fingerprint["layout_style"]
        same_type = prev.get("typography_style") == fingerprint["typography_style"]
        sim = round((int(same_palette) + int(same_layout) + int(same_type)) / 3.0, 2)
        overlaps.append({"project": (item.get("project") if isinstance(item, dict) else None) or prev.get("project", "?"), "similarity": sim, "same_palette": same_palette, "same_layout": same_layout, "same_typography": same_type})
    top_overlap = max((o["similarity"] for o in overlaps), default=0.0)
    overlap_risk = "high" if top_overlap >= 0.99 else ("medium" if top_overlap >= 0.66 else "low")
    static_score = 1.0
    static_score -= min(0.4, 0.15 * len(tells))
    if fingerprint["gradient_heavy"]:
        static_score -= 0.1
    if top_overlap := top_overlap:
        static_score -= 0.3 * top_overlap
    distinctiveness = round(max(0.0, min(1.0, static_score)), 2)
    recommendations: list[str] = []
    if tells:
        recommendations.append("Break the generic pattern: choose one explicit design direction from `cei directions` (e.g. editorial asymmetric hero, warm craft menu, or data-dense precision) instead of defaulting to purple gradients + uniform rounded cards.")
    if overlap_risk in {"medium", "high"}:
        recommendations.append("This design fingerprint closely matches a previously delivered project; pick a different direction/layout archetype or document why a shared brand system is intentional.")
    if not layout_signals["asymmetric_layout"] and not layout_signals["serif_display"]:
        recommendations.append("Add at least one distinctive compositional choice (asymmetric split, editorial typography scale, or strong image treatment) that fits the brand.")
    recommendations.append("Verify real distinctiveness in a browser on desktop & mobile with screenshots; static fingerprints are only a warning signal, not a visual verdict.")
    return {
        "ok": True, "domain": "CEI", "project": str(project), "design_fingerprint": fingerprint,
        "generic_ai_tells": tells, "distinctiveness": {"static_score": distinctiveness, "scale": "0..1 heuristic", "note": "Static heuristic only based on stylesheet/utility signals and optional history overlap; NOT a visual quality judgment."},
        "overlap_risk_vs_history": overlap_risk, "overlaps": sorted(overlaps, key=lambda o: -o["similarity"])[:10],
        "recommendations": recommendations, "history_compared": len(history or []),
        "visual_verification": "not_performed", "limitations": ["Cannot judge actual beauty, brand fit or real browser output; requires screenshots + PXI + owner review."],
    }


def default_events(profile: dict[str, Any], *, year: int = 2026) -> list[dict[str, Any]]:
    fa = profile.get("primary_language") == "fa"
    tz = profile.get("timezone") or "UTC"
    def ev(eid: str, name: str, kind: str, start: str, end: str, theme: str, priority: int, approval: bool, note: str = "", repeat: str = "yearly", date_mode: str = "fixed_gregorian") -> dict[str, Any]:
        return {"id": eid, "name": name if not fa else name_fa(name), "kind": kind, "start": start, "end": end, "timezone": tz, "priority": priority, "theme_id": theme, "pages": ["home"], "sections": ["hero", "promo_ribbon"] if kind in {"commercial", "campaign"} else ["hero"], "elements": ["theme_tokens", "decorative_motif"], "enabled": True, "status": "draft", "requires_owner_approval": approval, "recurrence": repeat, "date_mode": date_mode, "description": note or "", "visual_assets": [], "content_changes": []}
    def name_fa(n: str) -> str:
        return {"Spring": "بهار", "Summer": "تابستان", "Autumn": "پاییز", "Winter": "زمستان", "Nowruz": "نوروز", "Yalda Night": "شب یلدا", "Christmas": "کریسمس", "Black Friday": "بلک فرایدی", "Ramadan": "ماه رمضان", "Summer Campaign": "کمپین تابستان"}.get(n, n)
    events = [
        ev("spring_season", "Spring", "seasonal", f"{year}-03-01T00:00:00", f"{year}-05-31T23:59:59", "spring_nowruz", 20, False),
        ev("nowruz", "Nowruz", "cultural", f"{year}-03-18T00:00:00", f"{year}-04-03T23:59:59", "spring_nowruz", 60, True, date_mode="solar_hijri_confirm_annually"),
        ev("summer_campaign", "Summer Campaign", "seasonal", f"{year}-06-01T00:00:00", f"{year}-08-31T23:59:59", "summer_breeze", 20, False),
        ev("autumn_season", "Autumn", "seasonal", f"{year}-09-01T00:00:00", f"{year}-11-30T23:59:59", "autumn_harvest", 20, False),
        ev("yalda", "Yalda Night", "cultural", f"{year}-12-19T00:00:00", f"{year}-12-22T23:59:59", "yalda_night", 60, True, date_mode="solar_hijri_confirm_annually"),
        ev("black_friday", "Black Friday", "commercial", f"{year}-11-23T00:00:00", f"{year}-11-30T23:59:59", "black_friday", 80, True, date_mode="retail_calendar_confirm_annually"),
        ev("winter_season", "Winter", "seasonal", f"{year}-12-01T00:00:00", f"{year}-12-31T23:59:59", "christmas_winter", 10, False),
        ev("christmas", "Christmas", "cultural", f"{year}-12-20T00:00:00", f"{year}-12-27T23:59:59", "christmas_winter", 50, True),
        ev("ramadan", "Ramadan", "cultural", f"{year}-02-15T00:00:00", f"{year}-03-20T23:59:59", "ramadan_night", 55, True, date_mode="lunar_confirm_annually", note="Lunar dates shift each year; owner must confirm exact dates."),
    ]
    # region-aware defaults: only mark relevant events enabled; others stay drafted/disabled
    relevant = {"nowruz", "yalda"} if "iran_persian_context" in (profile.get("region_hints") or []) else {"christmas"}
    commercial_relevant = profile.get("product_category") in {"ecommerce", "restaurant"}
    out = []
    for e in events:
        if e["id"] in {"spring_season", "summer_campaign", "autumn_season", "winter_season"}:
            e["enabled"] = True
        elif e["id"] in relevant or (e["id"] == "black_friday" and commercial_relevant):
            e["enabled"] = True
        else:
            e["enabled"] = False
            e["status"] = "draft_region_not_selected"
        if e["id"] == "summer_campaign" and profile.get("product_category") not in {"ecommerce", "restaurant"}:
            e["enabled"] = False
            e["status"] = "draft_region_not_selected"
        out.append(e)
    return out


def validate_event(event: dict[str, Any], *, known_themes: set[str] | None = None) -> dict[str, Any]:
    themes = known_themes or set(THEME_PRESETS)
    issues: list[str] = []
    warnings: list[str] = []
    if not str(event.get("id") or "").strip():
        issues.append("event id is required")
    if not str(event.get("name") or "").strip():
        issues.append("event name is required")
    if str(event.get("theme_id") or "") not in themes:
        issues.append(f"unknown theme_id: {event.get('theme_id')}")
    start, end = str(event.get("start") or ""), str(event.get("end") or "")
    try:
        sdt, edt = datetime.fromisoformat(start), datetime.fromisoformat(end)
        if (sdt.tzinfo is None) != (edt.tzinfo is None):
            issues.append("start/end must both be local naive datetimes or both include a timezone offset")
        elif edt <= sdt:
            issues.append("end must be after start")
    except (ValueError, TypeError):
        sdt = edt = None
        issues.append("start/end must be ISO local datetimes")
    tzname = str(event.get("timezone") or "UTC")
    try:
        resolve_tz(tzname)
    except ValueError:
        issues.append(f"invalid timezone: {tzname}")
    if not isinstance(event.get("priority"), int) or isinstance(event.get("priority"), bool):
        issues.append("priority must be an integer")
    if not isinstance(event.get("pages"), list) or not event.get("pages"):
        issues.append("pages must be a non-empty list")
    if not isinstance(event.get("elements"), list):
        issues.append("elements must be a list")
    forbidden = {"custom_css", "css", "script", "javascript", "html", "template", "raw_template", "eval", "code", "custom_html"}
    all_keys = set(event.keys()) | {str(k) for k in (event.get("elements") or []) if isinstance(k, str)}
    bad = sorted(k for k in all_keys if k.lower() in forbidden)
    if bad:
        issues.append("unsafe customization keys are forbidden: " + ", ".join(bad) + " (typed tokens/components only)")
    if event.get("requires_owner_approval") and event.get("status") == "active":
        warnings.append("owner approval is required before activating cultural/commercial experiences")
    if event.get("date_mode", "").startswith(("lunar", "solar_hijri", "retail_calendar")):
        warnings.append(f"date_mode={event.get('date_mode')}: confirm exact dates for the current year")
    return {"ok": not issues, "event_id": event.get("id", ""), "issues": issues, "warnings": warnings, "safe_configuration": not bad}


def resolve_active_event(events: list[dict[str, Any]], now_iso: str, *, default_theme: str = "brand_default") -> dict[str, Any]:
    """Deterministic scheduling/conflict resolver. Never activates unconfirmed or disabled events."""
    try:
        now_dt = datetime.fromisoformat(now_iso)
    except ValueError as exc:
        return {"ok": False, "error": f"now must be ISO datetime: {exc}"}
    active: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for e in events:
        v = validate_event(e)
        if not v["ok"]:
            skipped.append({"id": e.get("id"), "reason": "invalid: " + "; ".join(v["issues"])})
            continue
        if not e.get("enabled", True):
            skipped.append({"id": e.get("id"), "reason": "disabled"})
            continue
        if e.get("status") not in {"scheduled", "active", "approved"}:
            skipped.append({"id": e.get("id"), "reason": f"status '{e.get('status')}' is not publishable (needs scheduling/approval)"})
            continue
        try:
            tz, tz_mode = resolve_tz(str(e.get("timezone") or "UTC"))
            start_dt = datetime.fromisoformat(str(e["start"]))
            end_dt = datetime.fromisoformat(str(e["end"]))
            start = start_dt.replace(tzinfo=tz) if start_dt.tzinfo is None else start_dt.astimezone(tz)
            end = end_dt.replace(tzinfo=tz) if end_dt.tzinfo is None else end_dt.astimezone(tz)
        except Exception:
            skipped.append({"id": e.get("id"), "reason": "invalid start/end/timezone"})
            continue
        local_now = now_dt.astimezone(tz) if now_dt.tzinfo else now_dt.replace(tzinfo=tz)
        if start <= local_now <= end:
            active.append({**e, "_start_utc": start.astimezone(UTC).isoformat(), "_tz_mode": tz_mode})
        else:
            skipped.append({"id": e.get("id"), "reason": "outside window"})
    conflicts: list[dict[str, Any]] = []
    for i, a in enumerate(active):
        for b in active[i + 1:]:
            conflicts.append({"a": a["id"], "b": b["id"], "same_priority": a.get("priority") == b.get("priority"), "resolution": "higher priority wins; tie → latest start; then id"})
    # Deterministic precedence: highest priority, then latest start, then ascending id.
    active_sorted = sorted(active, key=lambda e: str(e.get("id", "")))
    active_sorted = sorted(active_sorted, key=lambda e: str(e.get("start", "")), reverse=True)
    active_sorted = sorted(active_sorted, key=lambda e: int(e.get("priority", 0)), reverse=True)
    winner = active_sorted[0] if active_sorted else None
    theme = winner.get("theme_id") if winner else default_theme
    return {
        "ok": True, "now": now_dt.isoformat(), "active_events": [{"id": e["id"], "name": e["name"], "priority": e["priority"], "theme_id": e["theme_id"]} for e in active_sorted],
        "conflicts": conflicts, "resolution_rule": "highest priority wins; tie → later start date; then alphabetical id. Deterministic and auditable.",
        "active_event": {"id": winner["id"], "name": winner["name"], "theme_id": winner["theme_id"], "priority": winner["priority"]} if winner else None,
        "resolved_theme_id": theme, "fallback_theme_id": default_theme, "using_fallback": not bool(winner), "expired_or_inactive": skipped[:20],
        "consistency_guarantee": "When no valid active event remains (expired/disabled/invalid), the product falls back to the brand default theme (fallback); an expired event can never leave the product in a partial theme state.",
        "timezone_mode": "zoneinfo_or_documented_fixed_offset_fallback",
    }


def creative_studio_plan(profile: dict[str, Any], opportunities: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    fa = profile.get("primary_language") == "fa"
    return {
        "ok": True, "domain": "CEI", "studio": "Creative Studio (admin experience owned by CSAE)",
        "integration_boundary": "CEI defines what can be customized and safe limits; CSAE provides permissions, lifecycle, audit, versioning and persistence. No second admin system is created here.",
        "menu": [
            {"id": "themes", "title": "تم‌ها و ظاهر" if fa else "Themes & appearance", "items": ["browse preset themes", "live preview (desktop/tablet/mobile)", "activate now", "schedule start/end", "customize safe design tokens", "restore previous theme"], "permission": "content_manager/owner", "allowed_controls": ["theme_preset_id", "colors from approved palette validator", "font from allowlist", "banner image from media library", "decorative motif toggle", "animation intensity: minimal|subtle|expressive (capped)"]},
            {"id": "events", "title": "ایونت‌ها و مناسبت‌ها" if fa else "Events & occasions", "items": ["create/edit event", "choose theme", "select pages/sections", "set timezone + start/end", "preview", "publish/schedule", "pause/terminate", "duplicate for next year"], "permission": "content_manager/owner", "allowed_controls": ["name", "description", "start", "end", "timezone", "priority", "theme_id", "pages", "sections", "banner copy", "countdown (real end time only)", "approval flag"]},
            {"id": "campaigns", "title": "کمپین‌ها" if fa else "Campaigns", "items": ["promo ribbon", "hero banner", "occasion landing content", "real-rule countdown", "target pages"], "permission": "content_manager (publish requires approval)", "allowed_controls": ["campaign copy", "banner", "start/end", "target pages", "coupon/offer link"]},
            {"id": "preview", "title": "پیش‌نمایش" if fa else "Preview", "items": ["desktop / tablet / mobile viewport", "draft theme", "scheduled date/time simulation", "conflict/fallback explanation"], "permission": "content_manager/owner"},
            {"id": "history", "title": "تاریخچه و بازگردانی" if fa else "History & rollback", "items": ["version snapshots", "who changed what (audit log)", "restore previous theme/event version", "CSAE lifecycle reuse"], "permission": "owner/content_manager (rollback owner-approved where critical)"},
        ],
        "forbidden_controls": ["arbitrary CSS/JS injection", "executable templates", "raw HTML snippets from customers", "fake countdown/scarcity timers", "auto-playing video with sound", "auto-activating cultural/religious events without owner opt-in", "personalization using sensitive personal attributes"],
        "csae_configuration_fields": [
            {"key": "creative.theme.active", "label": "تم فعال", "group": "creative", "type": "select", "change_class": "content", "options": sorted(THEME_PRESETS), "approval": False, "lifecycle": "draft_preview_publish_versioned_rollback", "safe_tokens_only": True},
            {"key": "creative.events", "label": "ایونت‌ها و مناسبت‌ها", "group": "creative", "type": "json", "change_class": "content", "approval": False, "lifecycle": "draft_preview_approve_schedule_active_expire_archive", "timezone_required": True, "priority": "integer 0..100"},
            {"key": "creative.motion.intensity", "label": "شدت انیمیشن", "group": "creative", "type": "select", "change_class": "content", "options": ["minimal", "subtle", "expressive"], "approval": False},
            {"key": "creative.preview_devices", "label": "پیش‌نمایش ریسپانسیو", "group": "creative", "type": "multi_select", "options": ["desktop", "tablet", "mobile"], "change_class": "content"},
        ],
        "lifecycle": ["idea", "draft", "preview", "approval (if cultural/commercial or risky)", "schedule", "active", "monitor", "expire/deactivate", "archive", "restore"],
        "fallback": "brand_default theme when no event is active",
        "versioning_and_rollback": "Provided by CSAE configuration lifecycle + ERE release rules; CEI supplies typed token/event snapshots.",
        "audit": "Log theme/event changes with actor, time, before/after version id; sensitive bulk/brand changes owner-approved.",
    }


def aesthetic_audit(project: Path, request: str = "") -> dict[str, Any]:
    scanned = scan_project(project)
    files = [str(f).replace("\\", "/") for f in scanned["files"]]
    css_files = [f for f in files if Path(f).suffix.lower() in {".css", ".scss", ".sass", ".less"}]
    ui_files = [f for f in files if Path(f).suffix.lower() in {".tsx", ".jsx", ".vue", ".svelte", ".html"}]
    css_text = "\n".join(read(project / f, 250_000) for f in css_files[:40])
    hardcoded_hex = re.findall(r"#[0-9a-fA-F]{3,8}\b", css_text)
    token_defs = re.findall(r"(--[a-zA-Z0-9_-]+)\s*:\s*([^;]+);", css_text)
    token_values = {k: v.strip() for k, v in token_defs}
    palette = sorted({h.lower() for h in hardcoded_hex})
    fonts = sorted({m.strip().strip("\"'") for m in re.findall(r"font-family\s*:\s*([^;!}]+)", css_text, re.I) for m in [m]})
    radii = sorted({m.strip() for m in re.findall(r"border-radius\s*:\s*([^;!}]+)", css_text, re.I)})
    shadows = re.findall(r"box-shadow\s*:\s*([^;!}]+)", css_text, re.I)
    gradients = re.findall(r"(?:linear|radial|conic)-gradient\s*\(", css_text, re.I)
    anim_count = len(re.findall(r"@keyframes\b", css_text)) + len(re.findall(r"animation\s*:", css_text))
    transition_count = len(re.findall(r"transition\s*:", css_text))
    has_reduced = bool(re.search(r"prefers-reduced-motion", "\n".join(read(project / f, 120_000) for f in files if Path(f).suffix.lower() in {".css", ".scss", ".tsx", ".ts", ".js", ".jsx", ".vue", ".svelte", ".html"})))
    has_media = bool(re.search(r"@media\b", css_text)) or any("tailwind" in read(project / f, 5000).lower() or "sm:" in read(project / f, 5000) for f in ui_files[:30])
    glass = len(re.findall(r"backdrop-filter\s*:\s*[^;]*blur", css_text, re.I))
    has_ui = bool(css_files or ui_files)
    findings: list[dict[str, Any]] = []
    dims: dict[str, Any] = {}

    def f(id_: str, dim: str, severity: str, evidence: str, why: str, fix: str) -> None:
        findings.append({"id": f"CEI-AES-{len(findings) + 1:02d}", "dimension": dim, "severity": severity, "evidence": clip(evidence, 180), "why_it_matters": why, "recommendation": fix})

    def set_dim(name: str, status: str, note: str, *, measured: bool = True) -> None:
        dims[name] = {"status": status, "measured": measured, "note": note}

    if not has_ui and not css_files:
        return {"ok": True, "domain": "CEI", "has_ui": False, "dimensions": {k: {"status": "NOT_APPLICABLE", "measured": False, "note": "No stylesheet or UI files detected."} for k in ["color_harmony", "typography", "spacing_consistency", "component_consistency", "motion_quality", "accessibility_baseline", "brand_consistency", "responsiveness_evidence", "information_density"]}, "findings": [], "visual_verification": "not_performed", "limitations": ["No UI/CSS files detected; aesthetic audit not applicable."]}
    # color palette size / tokenization
    if len(palette) > 28:
        f("palette", "color_harmony", "medium", f"{len(palette)} distinct hex colors hardcoded across stylesheets", "Large ad-hoc palettes cause visual inconsistency and weaken brand recognition.", "Consolidate to semantic color tokens (--bg, --surface, --text, --primary, --accent) in the theme layer; cap raw hex use in components.")
        set_dim("color_harmony", "WARNING", f"{len(palette)} distinct hex colors; consolidate to tokens")
    elif not palette and token_defs:
        set_dim("color_harmony", "UNVERIFIED", "colors exist only via variables; inspect rendered pages", measured=True)
    else:
        set_dim("color_harmony", "PASS", f"{len(palette)} distinct hex colors; within guideline (<=28)")
    # contrast of common token pairs if resolvable
    contrast_findings = 0
    var_hex = {k: (v if re.fullmatch(r"#[0-9a-fA-F]{3,6}", v) else "") for k, v in token_values.items()}
    pairs = [("--text", "--bg"), ("--text", "--surface"), ("--foreground", "--background"), ("--muted", "--bg"), ("--muted-foreground", "--background")]
    for fg, bg in pairs:
        fgval = next((v for k, v in var_hex.items() if k == fg or k.endswith(fg)), "")
        bgval = next((v for k, v in var_hex.items() if k == bg or k.endswith(bg)), "")
        ratio = contrast_ratio(fgval, bgval) if fgval and bgval else None
        if ratio is not None and ratio < 4.5:
            f("contrast", "accessibility_baseline", "high", f"{fg} on {bg} contrast {ratio}:1", "Low contrast makes text hard to read (WCAG AA needs ≥4.5:1 for body text).", "Adjust tokens to reach ≥4.5:1 while keeping the palette's intended mood.")
            contrast_findings += 1
    # typography families
    if len(fonts) > 3:
        f("fonts", "typography", "medium", f"{len(fonts)} distinct font-family declarations: {', '.join(fonts[:5])}", "Too many typefaces dilute hierarchy and add loading weight.", "Limit to 1–2 families (display + body) via tokens; use weights/sizes for hierarchy.")
        set_dim("typography", "WARNING", f"{len(fonts)} font families (>3)")
    elif fonts:
        set_dim("typography", "PASS", f"{len(fonts)} font families declared")
    else:
        set_dim("typography", "UNVERIFIED", "No explicit font-family declarations in stylesheets (may come from framework/theme)")
    # radii consistency
    if len(radii) > 5:
        f("radii", "component_consistency", "low", f"{len(radii)} distinct border-radius values", "Random radii make components feel unrelated.", "Use radius tokens (sm/md/lg/full) and a consistent scale.")
        set_dim("component_consistency", "WARNING", f"{len(radii)} radius values; tokenize radius scale")
    else:
        set_dim("component_consistency", "PASS", f"{len(radii)} radius values; within guideline" if radii else "No custom radii; component system may be external")
    # gradients / glass excess
    if len(gradients) > 8:
        f("gradients", "color_harmony", "low", f"{len(gradients)} gradient usages", "Excessive gradients are a common generic-template anti-pattern and increase visual noise.", "Reserve gradients for one focal area (e.g. hero) and rely on solid tokens elsewhere.")
        if dims["color_harmony"]["status"] == "PASS":
            set_dim("color_harmony", "WARNING", f"{len(gradients)} gradient usages (>8)")
    if glass > 3:
        f("glass", "component_consistency", "low", f"{glass} backdrop-filter blur usages", "Glassmorphism everywhere reduces readability and GPU performance on low-end mobiles.", "Use blur sparingly (<=2 focal surfaces) with solid readable fallbacks.")
    # shadows count
    if len(shadows) > 8:
        f("shadows", "component_consistency", "low", f"{len(shadows)} box-shadow declarations", "Inconsistent shadows break elevation hierarchy.", "Define elevation tokens (sm/md/lg) and reuse them.")
    # motion
    if (anim_count or transition_count) and not has_reduced:
        f("reduced_motion", "accessibility_baseline", "high", f"{anim_count} animation and {transition_count} transition declarations but no prefers-reduced-motion rule", "Motion-sensitive users need reduced-motion; it is also required by CEI theme validation.", "Add @media (prefers-reduced-motion: reduce) disabling/shortening animations and transitions.")
        f("motion", "motion_quality", "medium", "Animations/transitions exist without a reduced-motion policy", "Motion without a11y guardrails is a quality and compliance risk.", "Add reduced-motion CSS, keep interaction feedback <= 250ms and animate transform/opacity only.")
        set_dim("motion_quality", "WARNING", f"{anim_count} animations / {transition_count} transitions; no reduced-motion guard")
        set_dim("accessibility_baseline", "FAIL" if contrast_findings == 0 else "FAIL", "missing prefers-reduced-motion" + (f" and {contrast_findings} contrast issue(s)" if contrast_findings else ""))
    elif anim_count or transition_count:
        set_dim("motion_quality", "PASS", f"{anim_count} animations / {transition_count} transitions with prefers-reduced-motion")
        set_dim("accessibility_baseline", "FAIL" if contrast_findings else "PASS", f"reduced-motion present; contrast issues: {contrast_findings}")
    else:
        set_dim("motion_quality", "PASS", "No animations/transitions declared in inspected stylesheets (static UI)")
        set_dim("accessibility_baseline", "FAIL" if contrast_findings else "UNVERIFIED", f"contrast issues: {contrast_findings}; focus/keyboard/touch checks require browser")
    # responsiveness evidence
    set_dim("responsiveness_evidence", "PASS" if has_media else "UNVERIFIED", "responsive media queries/framework utility classes detected" if has_media else "No responsive rules detected in inspected CSS; framework classes may still provide responsiveness — verify in browser")
    # spacing consistency
    paddings = re.findall(r"(?:padding|margin|gap)(?:-[a-z]+)?\s*:\s*([^;!}]+)", css_text, re.I)
    px_vals = sorted({int(v) for m in paddings for v in re.findall(r"\b(\d{1,3})px\b", m)})
    if len(px_vals) > 14:
        f("spacing", "spacing_consistency", "low", f"{len(px_vals)} distinct spacing pixel values", "Ad-hoc spacing weakens rhythm and alignment.", "Use a spacing scale (4/8px grid tokens) for margins, padding and gaps.")
        set_dim("spacing_consistency", "WARNING", f"{len(px_vals)} distinct spacing values; adopt spacing tokens")
    else:
        set_dim("spacing_consistency", "PASS", f"{len(px_vals)} spacing values" if px_vals else "No explicit spacing values in inspected CSS")
    set_dim("brand_consistency", "UNVERIFIED", "Brand palette/logo usage vs guidelines requires design system or browser evidence", measured=False)
    set_dim("information_density", "UNVERIFIED", "Visual density/hierarchy requires rendered screenshots", measured=False)
    set_dim("visual_hierarchy", "UNVERIFIED", "Composition/hierarchy cannot be measured from CSS text alone", measured=False)
    return {
        "ok": True, "domain": "CEI", "has_ui": True, "files_inspected": {"css": css_files[:20], "ui": ui_files[:20]},
        "metrics": {"css_files": len(css_files), "ui_files": len(ui_files), "distinct_hex_colors": len(palette), "font_families": len(fonts), "radius_values": len(radii), "shadow_declarations": len(shadows), "gradient_usages": len(gradients), "animations": anim_count, "transitions": transition_count, "has_prefers_reduced_motion": has_reduced, "has_responsive_media_rules": has_media, "glass_usages": glass, "design_token_defs": len(token_defs)},
        "dimensions": dims, "findings": findings,
        "counts": {"total": len(findings), "high": sum(1 for x in findings if x["severity"] == "high"), "medium": sum(1 for x in findings if x["severity"] == "medium"), "low": sum(1 for x in findings if x["severity"] == "low")},
        "visual_verification": "not_performed",
        "limitations": ["Static stylesheet heuristics only: color harmony, composition, hierarchy, spacing rhythm and actual beauty cannot be judged from code statistics.", "Runtime rendering, responsive screenshots, contrast in composed backgrounds, interaction walkthroughs and visual regression require a real browser (use PXI/browser verification).", "No claim of visual verification is made by this report."],
        "status": "issues_detected" if findings else "no_static_issues_detected",
    }


def evaluate_trends(trends: list[dict[str, Any]], profile: dict[str, Any]) -> dict[str, Any]:
    category = profile.get("product_category", "generic_business")
    results: list[dict[str, Any]] = []
    for i, trend in enumerate(trends or [], start=1):
        name = str(trend.get("name") or f"trend-{i}")
        desc = str(trend.get("description") or "")
        maturity = str(trend.get("maturity") or "unverified")
        has_evidence = bool(str(trend.get("source_url") or trend.get("evidence") or "").strip())
        text = (name + " " + desc).lower()
        business = int(trend.get("business_value") or (4 if any(k in text for k in ("checkout", "onboarding", "conversion", "accessib", "speed", "search", "navigation")) else 3))
        accessibility = int(trend.get("accessibility") or (3 if any(k in text for k in ("accessible", "keyboard", "contrast", "focus", "reduced motion")) else 2))
        performance = int(trend.get("performance") or (2 if any(k in text for k in ("heavy", "3d", "video", "particle", "scroll hijack", "webgl")) else 4))
        cost = int(trend.get("implementation_cost") or (2 if any(k in text for k in ("css", "token", "micro", "simple")) else 4))
        brand_fit = int(trend.get("brand_fit") or 3)
        audience = int(trend.get("audience_fit") or 3)
        risk_flags: list[str] = []
        if any(k in text for k in ("scroll hijack", "auto-play", "autoplay", "cursor effect", "heavy 3d", "webgl everywhere")):
            risk_flags.append("usability/performance risk: may block users or harm low-end devices")
        if any(k in text for k in ("fake", "countdown urgency", "scarcity", "dark pattern")):
            risk_flags.append("deceptive pattern — must not be used")
        if performance <= 2 and cost >= 4:
            risk_flags.append("high performance cost / maintenance for uncertain value")
        score = round((business * 0.3 + audience * 0.2 + brand_fit * 0.2 + accessibility * 0.15 + performance * 0.15) / max(1, cost), 2)
        if risk_flags and any("deceptive" in r for r in risk_flags):
            verdict = "avoid"
        elif not has_evidence:
            verdict = "monitor"
        elif risk_flags or score < 1.2 or cost >= 4:
            verdict = "monitor"
        elif score >= 2.0:
            verdict = "adopt_or_pilot"
        elif score >= 1.4:
            verdict = "pilot"
        else:
            verdict = "monitor"
        results.append({
            "name": name, "maturity": maturity, "verdict": verdict, "score_heuristic": score,
            "evidence_status": "provided" if has_evidence else "missing_source_evidence",
            "source_url": str(trend.get("source_url") or ""), "risk_flags": risk_flags,
            "factors": {"business_value": business, "audience_fit": audience, "brand_fit": brand_fit, "accessibility": accessibility, "performance": performance, "implementation_cost": cost},
            "next_step": "Pilot behind a feature flag in one page, measure conversion/usability/Core Web Vitals, then decide." if verdict in {"adopt_or_pilot", "pilot"} else ("Record source evidence and re-evaluate; never cite popularity without a source." if not has_evidence else "Do not implement: cost/risk outweighs likely value for this product."),
        })
    results.sort(key=lambda r: (-r["score_heuristic"], r["name"]))
    return {
        "ok": True, "domain": "CEI", "product_category": category, "trend_count": len(results), "trends": results,
        "curated_candidates": [
            {"name": "CSS design tokens + class-based theming", "maturity": "established", "hypothesis": "Safe, framework-agnostic way to deliver seasonal/event themes without touching components."},
            {"name": "View Transitions API / CSS view transitions with graceful fallback", "maturity": "emerging", "hypothesis": "Lightweight page/state transitions when supported; must respect reduced motion."},
            {"name": "Purposeful micro-interactions on key actions", "maturity": "established", "hypothesis": "Improves feedback for cart/order/save; cheap to build and easy to remove."},
            {"name": "Editorial scroll storytelling with CSS-only reveals", "maturity": "established", "hypothesis": "Strong for corporate/restaurant brand pages; must not hide content without JS."},
        ],
        "note": "Trend evaluation is deterministic and evidence-aware. CEI never invents trend research or popularity: trends without a source are marked missing_source_evidence and at most 'monitor'. Curated candidates are hypotheses to validate with `neuroforge knowledge` citations, not claims of popularity.",
    }


def asset_plan(profile: dict[str, Any], theme_id: str = "brand_default") -> dict[str, Any]:
    theme = THEME_PRESETS.get(theme_id) or THEME_PRESETS["brand_default"]
    fa = profile.get("primary_language") == "fa"
    assets = theme.get("assets", {})
    items = [
        {"role": "hero_banner", "source_name": assets.get("banner", "hero_webp"), "type": "image", "formats": ["AVIF", "WebP fallback JPEG"], "max_width_px": 1920, "variants": [640, 1024, 1600], "size_budget_kb": 180, "lazy_load": False, "alt_text_required": True, "notes": "Preload only the LCP hero; set width/height to avoid CLS."},
        {"role": "section_images", "type": "image", "formats": ["WebP/AVIF"], "max_width_px": 1280, "variants": [480, 960], "size_budget_kb": 120, "lazy_load": True, "alt_text_required": True, "notes": "Below the fold: loading=lazy + decoding=async."},
        {"role": "decorative_motif", "source_name": assets.get("motif", "none"), "type": "illustration/pattern", "formats": ["SVG (preferred)", "WebP"], "size_budget_kb": 30, "lazy_load": True, "alt_text_required": False, "notes": "Decorative only: alt=\"\" aria-hidden; CSS background/off-screen animation should respect prefers-reduced-motion."},
        {"role": "icon_set", "type": "icon", "formats": ["inline SVG sprite"], "size_budget_kb": 25, "lazy_load": False, "alt_text_required": True, "notes": "One consistent icon family; icon-only buttons need aria-label."},
        {"role": "short_ambient_video", "type": "video", "formats": ["WebM/VP9 + MP4 fallback"], "max_width_px": 1280, "size_budget_kb": 900, "lazy_load": True, "alt_text_required": False, "notes": "Optional, muted, loop, playsinline, poster image, never autoplay with sound; pause off-screen; respect reduced motion."},
    ]
    return {
        "ok": True, "domain": "CEI", "theme_id": theme_id, "assets": items,
        "licensing_policy": {"required_record": ["source", "license", "attribution_text", "license_evidence_url_or_file", "expiry_if_any"], "allowed_sources": ["existing project assets (verify license)", "customer-uploaded assets (owner confirms rights)", "licensed external assets with recorded license/attribution", "open-source assets under compatible license with attribution", "generated assets reviewed for usage rights and brand safety"], "rule": "Public accessibility does not imply a license to use. Assets without recorded license evidence must be flagged 'license_unverified' and not published until confirmed.", "attribution": "Preserve required attribution in THIRD_PARTY_NOTICES / credits; never strip license metadata."},
        "image_policy": ["explicit width/height or aspect-ratio to avoid layout shift", "responsive srcset/sizes where source supports", "compress and convert to modern formats at build/upload time", "alt text from the media library for informative images; alt=\"\" for decorative", "do not use unoptimized multi-MB banners, especially on mobile"],
        "performance_budget": {"hero_image_kb": 180, "section_image_kb": 120, "decorative_motif_kb": 30, "video_kb": 900, "notes": "Budgets are guardrails; verify with real browser/Lighthouse measurements before claiming performance."},
        "note": ("متن جایگزین و توضیح تصاویر باید از کتابخانهٔ رسانهٔ پنل مدیریت شود." if fa else "Alt text and captions are managed from the CSAE media library; replacements must go through the same validation/optimization pipeline."),
    }


def planner_advice(project_path: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    text = str(request or "").lower()
    keywords = ["theme", "seasonal", "season", "event", "campaign", "festival", "nowruz", "yalda", "christmas", "halloween", "black friday", "ramadan", "animation", "motion", "delight", "beautiful", "beauty", "aesthetic", "creative", "redesign", "look and feel", "visual", "storytelling", "engaging", "interactive", "landing", "brand", "تم", "فصل", "مناسبتی", "ایونت", "رویداد", "کمپین", "نوروز", "یلدا", "کریسمس", "انیمیشن", "زیبا", "جلوه", "خلاق", "بازطراحی", "جذاب", "تعاملی", "برند", "ظاهر"]
    hits = [k for k in keywords if k in text]
    design_surface = bool(re.search(r"(?i)(website|web app|store|shop|restaurant|saas|platform|landing|page|frontend|ui|ux|dashboard|app|product|portal|سایت|فروشگاه|رستوران|اپلیکیشن|محصول|صفحه|رابط کاربری|داشبورد|پنل)", text))
    internal_only = bool(re.search(r"(?i)(internal algorithm|refactor internal|unit test only|library only|backend only|api endpoint only|query optimization|میکروسرویس|الگوریتم داخلی)", text)) and not hits
    apply = bool(hits) or (design_surface and not internal_only)
    if internal_only:
        apply = False
        hits = []
    depth = "light"
    if apply and (design_surface or any(k in text for k in ("seasonal", "event", "campaign", "theme", "redesign", "نوروز", "یلدا", "ایونت", "تم"))):
        depth = "deep"
    return {
        "available": True, "domain": "CEI", "apply": apply, "depth": depth if apply else "not_needed", "triggers": hits or (["design_surface"] if apply else []),
        "principle": "Make it beautiful, expressive and delightful in context — without sacrificing usability, accessibility, performance, security, readability or brand consistency.",
        "route_card": "20_creative_experience_intelligence/CONTEXT.md",
        "command": "neuroforge cei run --project <path> --request <request> --json",
        "boundaries": {"CEI": "creative opportunities, seasonal/event experiences, safe theme tokens, assets, aesthetic & trend intelligence", "CSAE": "customer-facing Creative Studio controls, permissions, lifecycle, audit and persistence", "PXI": "usability/experience quality", "ERE": "release, compatibility, rollback"},
        "policy": "Design/audit/planning only: never auto-applies themes, never allows arbitrary CSS/JS, never fabricates trend popularity, never claims visual verification without real browser evidence.",
    }


def run_cei(project_path: str | Path, request: str = "", *, mode: str = "run", now_iso: str = "", events: list[dict[str, Any]] | None = None, trends: list[dict[str, Any]] | None = None, theme_id: str = "", output_dir: str | Path | None = None) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    mode = mode if mode in CEI_MODES else "run"
    profile = profile_product(project, request)
    out_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "cei")
    if mode == "opportunities":
        return {**discover_opportunities(project, request, profile), "mode": mode, "profile": profile}
    if mode == "themes":
        presets = []
        for pid, theme in THEME_PRESETS.items():
            css = theme_css(pid, {**theme, "id": pid})
            presets.append({"id": pid, "title": theme["title"], "category": theme["category"], "season": theme["season"], "mood": theme["mood"], "tokens": theme["tokens"], "validation": css["validation"], "css_variables": css["css_variables"]})
        return {"ok": True, "domain": "CEI", "mode": mode, "profile": profile, "themes": presets, "note": "Presets are safe typed design-token themes; adapt palette/fonts to the owner-approved brand before activation."}
    events_default = events if events is not None else default_events(profile)
    if mode == "events":
        validations = [validate_event(e) for e in events_default]
        return {"ok": True, "domain": "CEI", "mode": mode, "profile": profile, "events": events_default, "validations": validations, "note": "Cultural/religious events are never auto-activated without owner opt-in; lunar dates require annual confirmation."}
    if mode == "schedule":
        resolved = resolve_active_event(events_default, now_iso or now())
        return {"ok": True, "domain": "CEI", "mode": mode, "profile": profile, "events_considered": len(events_default), **resolved}
    if mode == "aesthetic":
        return {**aesthetic_audit(project, request), "mode": mode, "profile": profile}
    studio = creative_studio_plan(profile)
    if mode == "studio":
        return {**studio, "mode": mode, "profile": profile}
    if mode == "assets":
        chosen = theme_id or profile.get("recommended_theme_direction", "brand_default")
        return {**asset_plan(profile, chosen), "mode": mode}
    if mode == "trends":
        return {**evaluate_trends(trends or [], profile), "mode": mode}
    if mode == "directions":
        dirs = design_directions(project, request)
        return {**dirs, "mode": mode, "design_diversity": design_diversity_audit(project, request)}
    # full run
    opportunities = discover_opportunities(project, request, profile)
    themes = []
    for pid, theme in THEME_PRESETS.items():
        css = theme_css(pid, {**theme, "id": pid})
        themes.append({"id": pid, "title": theme["title"], "category": theme["category"], "season": theme["season"], "mood": theme["mood"], "tokens": theme["tokens"], "validation": css["validation"], "css_variables": css["css_variables"]})
    validations = [validate_event(e) for e in events_default]
    schedule = resolve_active_event(events_default, now_iso or now())
    aesthetic = aesthetic_audit(project, request)
    assets = asset_plan(profile, profile.get("recommended_theme_direction", "brand_default"))
    trend_eval = evaluate_trends(trends or [], profile)
    directions = design_directions(project, request)
    diversity = design_diversity_audit(project, request)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "CREATIVE_BRIEF.json", {"profile": profile, "opportunities": opportunities})
    write_json(out_dir / "THEME_PACK.json", {"themes": themes, "validation_policy": "typed tokens only; contrast >=4.5:1; reduced-motion required when motion/decorative effect present; no arbitrary CSS/JS"})
    write_json(out_dir / "EVENT_CALENDAR.json", {"events": events_default, "validations": validations, "resolved_now": schedule})
    write_json(out_dir / "CREATIVE_STUDIO_PLAN.json", studio)
    write_json(out_dir / "AESTHETIC_QUALITY_REPORT.json", aesthetic)
    write_json(out_dir / "ASSET_PLAN.json", assets)
    write_json(out_dir / "TREND_EVALUATION.json", trend_eval)
    write_json(out_dir / "DESIGN_DIRECTIONS.json", {"directions": directions, "diversity": diversity, "history": []})
    dir_md = ["# Design Directions & Diversity Report (CEI)", "", f"- Project: `{project}` · category: **{profile['product_category']}**", f"- Selected recommendation (owner must confirm): **{directions['selected_direction']['title']}** (`{directions['selected_direction']['id']}`) — {directions['selected_direction']['why']}", "", "## Distinct directions to explore (not one generic template)", ""]
    for d in directions["directions"]:
        dir_md += [f"### {d['rank']}. {d['title']} ({d['title_en']}) — fit {d['fit_score']}", f"- Layout: {d['layout_archetype']}", f"- Palette family: {d['palette_family']} · theme `{d['theme_id']}`", f"- Typography: {d['typography']}", f"- Imagery: {d['image_treatment']}", f"- Shape/motion: {d['shape_motion']}", f"- Signature components: {', '.join(d['signature_components'])}", f"- Guardrails: {'; '.join(d['anti_generic_guardrails'])}", ""]
    dir_md += ["## Generic AI patterns to avoid", ""] + [f"- {x}" for x in directions["generic_ai_patterns_to_avoid"]]
    dir_md += ["", "## Current design fingerprint (static)", "", f"- Palette families: {', '.join(diversity['design_fingerprint']['palette_families']) or 'unknown'} · layout: {diversity['design_fingerprint']['layout_style']} · typography: {diversity['design_fingerprint']['typography_style']}", f"- Static distinctiveness heuristic: {diversity['distinctiveness']['static_score']} · overlap risk vs history: {diversity['overlap_risk_vs_history']}", f"- Generic tells detected: {len(diversity['generic_ai_tells'])}", ""] + ([f"- {x}" for x in diversity["generic_ai_tells"]] or ["- None detected statically."])
    dir_md += ["", "## Recommendations", ""] + [f"- {x}" for x in diversity["recommendations"]] + ["", "**Visual verification: not_performed.** " + diversity["limitations"][0], ""]
    safe_neuroforge_path(out_dir / "DESIGN_DIRECTIONS.md").write_text("\n".join(dir_md), encoding="utf-8")
    brief = ["# Creative Brief & Experience Plan (CEI)", "", f"- Project: `{project}`", f"- Category: **{profile['product_category']}** ({profile['domain_label']}) · language: {profile['primary_language']} ({profile['direction']}) · timezone: {profile['timezone']}", f"- Audience: {profile['audience']}", f"- Recommended theme direction: `{profile['recommended_theme_direction']}`", "", "> Make every product not only functional and usable, but also beautiful, expressive, engaging, distinctive and delightful — in context. Creativity must never compromise usability, accessibility, performance, security or brand identity.", "", "## Creative opportunities (context-aware, ranked)", ""]
    for o in opportunities["opportunities"]:
        brief += [f"### {o['id']} · {o['title']} — **{o['value_class']}** (score {o['score']})", f"- Why: {o['rationale']}", f"- Component: `{o['reusable_component']}` · assets: {', '.join(o['assets_required']) or 'none'}", f"- CSAE controls: {', '.join(o['panel_controls_for_csae']) or 'none'}", f"- Accessibility: {o['accessibility']}", f"- Performance: {o['performance']}" + (f"\n- Safety: {o['safety_notes']}" if o["safety_notes"] else ""), ""]
    brief += ["## Safe theme engineering", "", "| Theme | Category | Season | Validation | Notes |", "|---|---|---|---|---|"]
    for t in themes:
        brief.append(f"| {t['title']} (`{t['id']}`) | {t['category']} | {t['season'] or '—'} | {'PASS' if t['validation']['ok'] else 'FAIL: ' + '; '.join(t['validation']['issues'][:2])} | {t['mood']} |")
    brief += ["", "## Design directions & diversity (avoid generic AI templates)", "", f"- Recommended direction (owner confirms): **{directions['selected_direction']['title']}** — {directions['selected_direction']['why']}", "- Directions explored: " + " · ".join(f"{d['rank']}. {d['title']} ({d['layout_archetype'].split('+')[0].strip()})" for d in directions["directions"]), "- Generic AI patterns avoided: " + "; ".join(directions["generic_ai_patterns_to_avoid"][:3]), f"- Current static design fingerprint: layout={diversity['design_fingerprint']['layout_style']}, palette={diversity['design_fingerprint']['dominant_palette_family']}, typography={diversity['design_fingerprint']['typography_style']} · distinctiveness heuristic={diversity['distinctiveness']['static_score']} (visual verification not performed)", "", "Theme mechanism: **typed design tokens only** (colors validated for ≥4.5:1 contrast, font allowlist, radius/spacing/motion tokens, no arbitrary CSS/JS/templates). CSS variables are generated per `data-cei-theme` and include a `prefers-reduced-motion` guard.", "", "## Seasonal & event experiences", "", "| Event | Kind | Window | Timezone | Priority | Theme | Owner approval | Date mode |", "|---|---|---|---|---|---|---|---|"]
    for e in events_default:
        brief.append(f"| {e['name']} (`{e['id']}`) | {e['kind']} | {e['start']} → {e['end']} | {e['timezone']} | {e['priority']} | {e['theme_id']} | {'required' if e['requires_owner_approval'] else 'no'} | {e['date_mode']} |")
    brief += ["", f"Current resolution at `{schedule['now']}`: **{schedule['active_event']['id'] if schedule['active_event'] else 'no active event'}** → theme `{schedule['resolved_theme_id']}`" + (f" (fallback: {schedule['using_fallback']})" if schedule["using_fallback"] else ""), f"Conflict rule: {schedule['resolution_rule']}", f"Expired/disabled/invalid are ignored; {schedule['consistency_guarantee']}", "", "## Aesthetic quality (static baseline)", "", f"- Status: **{aesthetic['status']}** · findings: {aesthetic['counts']['total']} (high {aesthetic['counts']['high']}, medium {aesthetic['counts']['medium']}, low {aesthetic['counts']['low']}) · visual verification: **not_performed**"]
    brief += [f"- {f['id']} [{f['severity']}] {f['dimension']}: {f['evidence']} → {f['recommendation']}" for f in aesthetic["findings"][:15]] or ["- No static aesthetic issues detected in inspected stylesheets."]
    brief += ["", "## Creative Studio (implemented through CSAE — no second admin system)", ""] + [f"- **{m['title']}**: {', '.join(m['items'])} (permission: {m['permission']})" for m in studio["menu"]]
    brief += ["- Forbidden controls: " + "; ".join(studio["forbidden_controls"]), "- Lifecycle: " + " → ".join(studio["lifecycle"]), "", "## Asset requirements & licensing", ""] + [f"- `{a['role']}`: {', '.join(a.get('formats', []))}; budget {a.get('size_budget_kb', '—')} KB; lazy={a.get('lazy_load')}; alt required={a.get('alt_text_required', False)}" for a in assets["assets"]] + [f"- Licensing rule: {assets['licensing_policy']['rule']}", "", "## Trend evaluation", "", f"- Trends evaluated: {trend_eval['trend_count']} (unverified entries are never claimed as popular). Evaluate candidates with `neuroforge knowledge` citations before implementation.", "", "## Limitations", ""] + [f"- {x}" for x in aesthetic["limitations"]] + ["- Opportunities/themes/events are engineering proposals, not implemented features; activation requires owner approval and real browser/accessibility verification."]
    safe_neuroforge_path(out_dir / "CREATIVE_BRIEF.md").write_text("\n".join(brief) + "\n", encoding="utf-8")
    safe_neuroforge_path(out_dir / "AESTHETIC_QUALITY_REPORT.md").write_text("# Aesthetic Quality Report (static baseline)\n\n" + "\n".join(f"- **{k}**: {v['status']} — {v['note']}" for k, v in aesthetic["dimensions"].items()) + "\n\n## Findings\n\n" + ("\n".join(f"- {f['id']} [{f['severity']}] {f['dimension']}: {f['evidence']} → {f['recommendation']}" for f in aesthetic["findings"]) or "- None detected statically.") + "\n\n**Visual verification: not_performed.** " + " ".join(aesthetic["limitations"]) + "\n", encoding="utf-8")
    safe_neuroforge_path(out_dir / "ASSET_PLAN.md").write_text("# Creative Asset Plan\n\n" + "\n".join(f"- **{a['role']}** ({a['type']}): formats {', '.join(a.get('formats', []))}; budget {a.get('size_budget_kb', '—')} KB; lazy={a.get('lazy_load')}; alt required={a.get('alt_text_required', False)}; {a.get('notes', '')}" for a in assets["assets"]) + "\n\n## Licensing\n\n" + assets["licensing_policy"]["rule"] + "\n", encoding="utf-8")
    artifacts = {"directory": str(out_dir), "brief_md": str(out_dir / "CREATIVE_BRIEF.md"), "brief_json": str(out_dir / "CREATIVE_BRIEF.json"), "theme_pack": str(out_dir / "THEME_PACK.json"), "event_calendar": str(out_dir / "EVENT_CALENDAR.json"), "studio_plan": str(out_dir / "CREATIVE_STUDIO_PLAN.json"), "aesthetic_md": str(out_dir / "AESTHETIC_QUALITY_REPORT.md"), "aesthetic_json": str(out_dir / "AESTHETIC_QUALITY_REPORT.json"), "asset_plan": str(out_dir / "ASSET_PLAN.json"), "trend_eval": str(out_dir / "TREND_EVALUATION.json"), "design_directions_md": str(out_dir / "DESIGN_DIRECTIONS.md"), "design_directions_json": str(out_dir / "DESIGN_DIRECTIONS.json")}
    return {
        "ok": True, "domain": "CEI", "mode": "run", "project": str(project), "generated_at": now(), "profile": profile,
        "opportunity_counts": {vc: sum(1 for o in opportunities["opportunities"] if o["value_class"] == vc) for vc in VALUE_CLASSES},
        "recommended_opportunities": opportunities["recommended"],
        "not_recommended": opportunities["not_recommended"],
        "theme_presets": [t["id"] for t in themes], "invalid_themes": [t["id"] for t in themes if not t["validation"]["ok"]],
        "events": len(events_default), "event_validations_failed": [v["event_id"] for v in validations if not v["ok"]],
        "schedule_now": {"active_event": schedule["active_event"], "resolved_theme_id": schedule["resolved_theme_id"], "using_fallback": schedule["using_fallback"], "conflicts": schedule["conflicts"]},
        "aesthetic": {"status": aesthetic["status"], "counts": aesthetic["counts"], "visual_verification": aesthetic["visual_verification"]},
        "studio_menu": [m["id"] for m in studio["menu"]], "asset_roles": [a["role"] for a in assets["assets"]],
        "trend_count": trend_eval["trend_count"], "artifacts": artifacts,
        "selected_design_direction": directions["selected_direction"], "design_direction_ids": [d["id"] for d in directions["directions"]],
        "design_diversity": {"design_fingerprint": diversity["design_fingerprint"], "distinctiveness": diversity["distinctiveness"], "generic_ai_tells": diversity["generic_ai_tells"], "overlap_risk_vs_history": diversity["overlap_risk_vs_history"]},
        "source_modified": False,
        "limitations": ["CEI outputs are plans/blueprints and static heuristics; theme/event activation and visual verification require implementation + real browser evidence.", "Trend evaluation only evaluates caller-supplied or curated hypothesis items; no live trend popularity research is performed."],
    }


__all__ = ["CEI_MODES", "DESIGN_DIRECTION_LIBRARY", "GENERIC_AI_PATTERNS", "THEME_PRESETS", "VALUE_CLASSES", "aesthetic_audit", "asset_plan", "contrast_ratio", "creative_studio_plan", "default_events", "design_directions", "design_diversity_audit", "discover_opportunities", "evaluate_trends", "planner_advice", "profile_product", "resolve_active_event", "run_cei", "theme_css", "validate_event", "validate_theme"]
