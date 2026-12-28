"""GPCI · Game Product Completeness Intelligence (NF-23).

Complement to GVEI: understands what a complete, usable, accessible game should
provide for *this* game's genre, platform, audience, dialogue/voice profile and
distribution — without forcing a universal checklist. It discovers product context
from the repository first, builds a genre/platform-aware applicability matrix
(REQUIRED / STRONGLY_RECOMMENDED / OPTIONAL / PLATFORM_DEPENDENT / CONDITIONAL /
NOT_APPLICABLE), checks dependencies before settings, separates static detection
from functional verification (a menu option is never "verified"), and writes a
traceable GAME_PRODUCT_REQUIREMENTS artifact.

No heavy ML runtime, no paid services, no fabricated platform/certification claims.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import gvei
from .nfutil import clip, now, read, read_json, safe_neuroforge_path, safe_project_state_path, walk_files, write_json

GPCI_MODES = ["run", "discover", "features", "requirements", "dependencies", "assess", "verify"]

PLATFORMS = ["pc", "console", "mobile", "web", "handheld"]
GENRES = ["action_adventure", "competitive_multiplayer", "roguelike", "platformer", "narrative", "simulation", "puzzle", "rpg", "strategy", "casual", "unknown"]
GENRE_LABEL = {
    "action_adventure": "Action Adventure", "competitive_multiplayer": "Competitive Multiplayer", "roguelike": "Roguelike",
    "platformer": "Platformer", "narrative": "Narrative", "simulation": "Simulation", "puzzle": "Puzzle", "rpg": "RPG",
    "strategy": "Strategy", "casual": "Casual", "unknown": "Unknown / not specified",
}
PRIORITIES = ["REQUIRED", "STRONGLY_RECOMMENDED", "OPTIONAL", "PLATFORM_DEPENDENT", "CONDITIONAL", "NOT_APPLICABLE"]
STATUSES = ["DISCOVERED", "NOT_IMPLEMENTED", "IMPLEMENTED", "VERIFIED", "PARTIALLY_IMPLEMENTED", "BLOCKED", "NOT_APPLICABLE", "NEEDS_USER_DECISION"]
DIMENSIONS = [
    ("core_functionality", "Core functionality"), ("player_settings", "Player settings"), ("performance_controls", "Performance controls"),
    ("accessibility", "Accessibility"), ("localization", "Localization"), ("save_progression", "Save and progression"),
    ("interface_onboarding", "Interface and onboarding"), ("platform_compatibility", "Platform compatibility"),
    ("error_recovery", "Error recovery"), ("distribution_readiness", "Distribution readiness"),
]
DIM_LABEL = dict(DIMENSIONS)

# Static, honest engine capability notes (native support only; plugins/addons are not assumed)
ENGINE_CAPABILITIES: dict[str, dict[str, str]] = {
    "godot": {
        "upscaling": "limited_native (FSR/FSR2 in recent Godot 4.x through project rendering settings; version dependent)",
        "frame_generation": "unsupported_native (no native frame generation; vendor DLSS/FSR FG requires engine upgrade or addons)",
        "resolution": "supported (DisplayServer / Window API)", "audio_buses": "supported (AudioServer buses + AudioEffect)",
    },
    "unreal": {
        "upscaling": "supported (TSR, DLSS/FSR plugins where configured)", "frame_generation": "conditional (DLSS/FSR frame generation on supported hardware/UE version)",
        "resolution": "supported (GameUserSettings)", "audio_buses": "supported (Sound Classes/Submixes)",
    },
    "unity": {
        "upscaling": "supported (URP/HDRP render scaling, FSR/DLSS where installed)", "frame_generation": "conditional (DLSS/FSR FG plugins on supported pipeline/hardware)",
        "resolution": "supported (Screen.SetResolution / URP asset)", "audio_buses": "supported (AudioMixer)",
    },
    "unknown": {"upscaling": "unknown", "frame_generation": "unknown", "resolution": "unknown", "audio_buses": "unknown"},
}

# ---------------------------------------------------------------------------------------------
# Feature library — declarative applicability + static detection signals
# ---------------------------------------------------------------------------------------------


def _f(fid: str, name: str, category: str, dimension: str, purpose: str, prio: str, *, platforms: list[str] | None = None, genres: list[str] | None = None, exclude_genres: list[str] | None = None, mp: bool | None = None, dialogue: bool | None = None, voice: bool | None = None, deps: list[str] | None = None, ui: str = "", logic: str = "", verify: list[str] | None = None, engine_cap: str | None = None, conditional_on: str = "") -> dict[str, Any]:
    return {
        "id": fid, "name": name, "category": category, "dimension": dimension, "purpose": purpose, "priority": prio,
        "platforms": platforms, "genres": genres, "exclude_genres": exclude_genres or [], "multiplayer": mp, "dialogue": dialogue,
        "voice": voice, "deps": deps or [], "ui": ui, "logic": logic, "verify": verify or [], "engine_capability": engine_cap, "conditional_on": conditional_on,
    }


def _vol_verify(kind: str) -> list[str]:
    return [f"Open Settings → Audio and change the {kind} slider; the actual {kind} audio level changes (not only the displayed value).", f"Verify mute/unmute and that the {kind} level is independent from the other audio categories.", "Restart the game and confirm the chosen level persists; restore defaults and confirm they apply."]


FEATURES: list[dict[str, Any]] = [
    # ---- Display & graphics ----
    _f("resolution_selection", "Resolution selection", "display", "player_settings", "Let players choose the render resolution from display modes the device actually reports.", "REQUIRED", platforms=["pc"], deps=["display_api"], ui=r"resolution|رزولوشن|andaze.*namayesh", logic=r"DisplayServer\.window_set_size|get_window\(\)\.size|Screen\.SetResolution|SetFullScreenMode|r\.SetRes|GameUserSettings.*Resolution|SetResolution", verify=["Open video settings: only display modes reported by the current device/monitor are listed as usable.", "Select a different resolution: the actual rendered image/display mode changes, and the UI remains readable.", "Apply/confirm flow works: an unusable mode reverts safely (confirmation or automatic revert).", "Restart the game: the chosen resolution persists."]),
    _f("window_modes", "Fullscreen / Windowed / Borderless", "display", "player_settings", "Switch between fullscreen, windowed and borderless windowed modes.", "REQUIRED", platforms=["pc"], deps=["display_api"], ui=r"fullscreen|borderless|windowed|تمام\s*صفحه|پنجره", logic=r"window_set_mode|WINDOW_MODE_FULLSCREEN|SetFullScreenMode|FullScreenMode|WindowMode|exclusive_fullscreen|borderless", verify=["Open video settings: Fullscreen, Windowed and Borderless options exist.", "Switch each mode: the real window/display mode changes and the game remains usable.", "Alt-tab / focus loss does not break the selected mode; restart keeps the choice."]),
    _f("refresh_rate", "Refresh rate selection", "display", "performance_controls", "Select a supported display refresh rate when the device exposes more than one.", "CONDITIONAL", platforms=["pc"], deps=["display_api"], ui=r"refresh\s*rate|نرخ\s*نوسازی|hertz|\bhz\b", logic=r"window_set_refresh_rate|refresh_rate|DisplayMode\.refresh_rate|vSyncCount.*refresh|SetRefreshRate", verify=["Available refresh rates come from the actual display/OS API.", "Selecting a rate changes the output rate (or explains why the OS/compositor controls it); unsupported rates are not offered."], conditional_on="only when the device exposes multiple refresh rates"),
    _f("vsync", "V-Sync toggle", "performance_controls", "performance_controls", "Enable/disable vertical sync to trade tearing against latency.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], deps=["display_api"], ui=r"vsync|v-sync|vertical\s*sync|همگام\s*سازی\s*عمودی", logic=r"vsync|window_set_vsync_mode|VSyncCount|vSyncCount|SetVSync|r\.VSync", verify=["Toggle V-Sync and observe the actual frame pacing/tearing behavior change (not just the checkbox).", "Setting persists after restart."]),
    _f("fps_limit", "Frame-rate limit", "performance_controls", "performance_controls", "Cap FPS to reduce heat, fan noise and power use.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], deps=["display_api"], ui=r"fps\s*limit|max\s*fps|frame\s*limit|محدودیت\s*فریم|limit\s*fps", logic=r"max_fps|MaxFPS|targetFrameRate|targetFrameRate|SetFrameRateLimit|frame_rate_limit", verify=["Set a limit (e.g. 30/60) and measure real frame time/fps reflecting the cap.", "Unlimited/removal restores uncapped behavior; setting persists."]),
    _f("graphics_quality_presets", "Graphics quality presets", "display", "performance_controls", "Offer low/medium/high (and custom) presets wired to real rendering settings.", "REQUIRED", platforms=["pc"], deps=["display_api"], ui=r"quality\s*preset|low.*medium.*high|کیفیت\s*گرافیک|graphics?\s*quality", logic=r"apply_quality|QualityPreset|QualitySettings\.SetQualityLevel|set_quality|graphics_preset|Scalability\.Quality", verify=["Switch Low → High: actual shadow/AA/texture/view-distance rendering changes visibly and can be measured.", "A Custom state reflects individual option changes; presets persist across restart."]),
    _f("texture_quality", "Texture quality", "display", "player_settings", "Adjust texture resolution/streaming for memory and visual clarity.", "STRONGLY_RECOMMENDED", platforms=["pc"], deps=["display_api"], ui=r"texture\s*quality|بافت", logic=r"texture_quality|TextureQuality|texture_mipmap|texture_streaming|streaming_mipmaps", verify=["Changing texture quality visibly changes texture detail and/or measured VRAM use; persists."]),
    _f("shadow_quality", "Shadow quality", "display", "player_settings", "Adjust shadow resolution/distance/softness.", "STRONGLY_RECOMMENDED", platforms=["pc"], exclude_genres=["puzzle", "strategy", "casual"], deps=["display_api"], ui=r"shadow\s*quality|سایه", logic=r"shadow_quality|ShadowQuality|shadow_atlas|directional_shadow|shadow_distance|shadow_resolution", verify=["Low vs High visibly changes shadow softness/resolution/distance; measure frame-time impact."]),
    _f("anti_aliasing", "Anti-aliasing", "display", "player_settings", "Reduce aliasing via MSAA/FXAA/TAA/TSR options the renderer supports.", "STRONGLY_RECOMMENDED", platforms=["pc"], exclude_genres=["puzzle", "strategy", "casual"], deps=["display_api"], ui=r"anti[-\s]?aliasing|\bmsaa\b|\bfxaa\b|\btaa\b|بروزدگی\s*لبه", logic=r"msaa|MSAA|anti_aliasing|AntiAliasing|fxaa|FXAA|taa|TAA|tsr", verify=["Only AA modes available in the active renderer are offered.", "Changing AA visibly changes edge smoothing; measured cost matches the selected mode."]),
    _f("view_distance", "View / draw distance", "display", "player_settings", "Adjust how far geometry/foliage/detail is drawn.", "OPTIONAL", platforms=["pc"], genres=["action_adventure", "rpg", "simulation", "competitive_multiplayer", "strategy"], deps=["display_api"], ui=r"view\s*distance|draw\s*distance|فاصله\s*دید", logic=r"view_distance|ViewDistance|draw_distance|lod_change|far_clip|LODBias", verify=["Low vs High visibly changes far-detail distance; measure frame time/GPU load."]),
    _f("motion_blur", "Motion blur toggle", "display", "player_settings", "Optional cinematic motion blur with a clear off switch.", "OPTIONAL", platforms=["pc"], genres=["action_adventure", "rpg", "simulation", "competitive_multiplayer", "narrative"], deps=["display_api"], ui=r"motion\s*blur|موشن\s*بلور|بلور\s*حرکت", logic=r"motion_blur|MotionBlur|motionBlur", verify=["Toggle during camera movement: the blur effect turns on/off; default respects accessibility."]),
    _f("depth_of_field", "Depth of field toggle", "display", "player_settings", "Optional cinematic depth of field, never forced during gameplay-critical views.", "OPTIONAL", platforms=["pc"], genres=["action_adventure", "rpg", "simulation", "narrative"], deps=["display_api"], ui=r"depth\s*of\s*field|\bdof\b|عمق\s*میدان", logic=r"depth_of_field|DepthOfField|dof_blur|dof", verify=["Toggle DoF and confirm the rendered effect changes; gameplay-critical readability is preserved."]),
    _f("brightness_gamma", "Brightness / Gamma", "display", "player_settings", "Calibrate black level and gamma for different displays.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], deps=["display_api"], ui=r"brightness|gamma|روشنایی", logic=r"brightness|gamma|ColorRect.*brightness|tonemap.*exposure|set_brightness", verify=["Slider changes actual output luminance/gamma; a calibration reference is shown and recoverable."]),
    _f("fov", "Field of view", "display", "player_settings", "Adjust camera FOV in suitable 3D camera games only.", "CONDITIONAL", platforms=["pc"], genres=["action_adventure", "rpg", "simulation", "competitive_multiplayer", "narrative"], exclude_genres=[], deps=["display_api"], ui=r"field\s*of\s*view|\bfov\b|میدان\s*دید", logic=r"Camera.*fov|\.fov\s*=|FOV|field_of_view|FieldOfView", verify=["FOV change visibly alters the camera projection; values are clamped to a safe range."], conditional_on="3D camera games only; not applicable to 2D/platformer/puzzle"),
    _f("upscaling", "Upscaling (FSR/DLSS/TSR)", "display", "performance_controls", "Offer engine-supported temporal/spatial upscaling on supported hardware.", "CONDITIONAL", platforms=["pc", "console"], exclude_genres=["puzzle", "casual"], deps=["display_api"], ui=r"upscal|fsr|dlss|\btsr\b|رندر\s*مقیاس", logic=r"fsr|FSR|dlss|DLSS|tsr|TSR|screen_space_aa.*scale|render_scale|renderScale|dynamic_resolution", engine_cap="upscaling", verify=["Only upscalers the engine/version actually supports are shown; unavailable options are hidden/disabled with an explanation.", "Enabling changes internal render resolution and measured performance; visual quality mode is described honestly."], conditional_on="only when engine & hardware support it"),
    _f("frame_generation", "Frame generation", "performance_controls", "performance_controls", "Optional frame-generation only if natively supported by engine/hardware.", "CONDITIONAL", platforms=["pc", "console"], exclude_genres=["puzzle", "casual"], deps=["display_api"], ui=r"frame\s*gen|dlss\s*fg|fsr\s*fg|تولید\s*فریم", logic=r"frame_generation|DLSSG|FrameGeneration|fsr_frame_gen", engine_cap="frame_generation", verify=["Option is offered only when the engine + GPU actually support it; otherwise it is absent.", "Enabling measurably raises presented frame rate and latency trade-off is explained."], conditional_on="only when engine & hardware natively support it; never offered as a fake unsupported option"),
    # ---- Audio ----
    _f("master_volume", "Master volume", "audio", "player_settings", "Control overall output volume.", "REQUIRED", deps=["audio_bus_system"], ui=r"master\s*volume|صدای\s*کل|ولوم\s*کل", logic=r"set_bus_volume_db.*Master|Master.*volume|AudioListener\.volume|master_volume|AudioServer\.set_bus_volume_db\(0|AudioMixer.*Master", verify=_vol_verify("master")),
    _f("music_volume", "Music volume", "audio", "player_settings", "Independent music level.", "REQUIRED", deps=["audio_bus_system"], ui=r"music\s*volume|صدای\s*موسیقی|موسیقی", logic=r"Music.*volume|music_volume|set_bus_volume_db.*Music|\"Music\"|AudioMixer.*Music", verify=_vol_verify("music")),
    _f("sfx_volume", "Sound effects volume", "audio", "player_settings", "Independent sound-effects level.", "REQUIRED", deps=["audio_bus_system"], ui=r"(sfx|sound\s*effects?)\s*volume|صدای\s*افکت|جلوه", logic=r"(SFX|Sfx|Effects?).*volume|sfx_volume|set_bus_volume_db.*SFX|\"SFX\"|AudioMixer.*SFX", verify=_vol_verify("SFX")),
    _f("dialogue_volume", "Dialogue volume", "audio", "player_settings", "Independent dialogue/voice level.", "REQUIRED", dialogue=True, deps=["audio_bus_system"], ui=r"dialogue\s*volume|voice\s*volume|صدای\s*گفتار|صدای\s*دیالوگ", logic=r"dialog(ue)?_volume|Dialogue.*volume|Voice.*volume|set_bus_volume_db.*Voice|\"Voice\"|AudioMixer.*Voice", verify=_vol_verify("dialogue/voice")),
    _f("voice_chat_volume", "Voice chat volume", "audio", "player_settings", "Independent voice-chat level in multiplayer games.", "STRONGLY_RECOMMENDED", platforms=["pc", "console", "mobile"], mp=True, deps=["multiplayer_network"], ui=r"voice\s*chat|چت\s*صوتی", logic=r"voice_chat|VoiceChat|chat_volume|VoiceChatVolume", verify=_vol_verify("voice chat"), conditional_on="multiplayer games with voice chat only"),
    _f("audio_output_device", "Audio output device selection", "audio", "player_settings", "Let players pick an output device when the OS/engine exposes it.", "OPTIONAL", platforms=["pc", "console"], deps=["audio_bus_system"], ui=r"output\s*device|audio\s*device|دستگاه\s*صوتی|خروجی\s*صدا", logic=r"audio_device|output_device|AudioServer.*get_output_device_list|AudioSettings.*output", verify=["Only devices reported by the OS are listed; switching routes real audio output (or explains OS-level limitation)."]),
    _f("mono_audio", "Mono audio", "audio", "accessibility", "Downmix to mono for single-sided hearing or mono speakers.", "STRONGLY_RECOMMENDED", deps=["audio_bus_system"], ui=r"mono\s*audio|صدای\s*مونو|\bmono\b", logic=r"mono_audio|force_mono|AudioEffect.*mono|mono\s*=\s*true|MonoAudio", verify=["Enabling mono mixes left/right channels into both ears; persists."]),
    _f("dynamic_range", "Dynamic range mode", "audio", "player_settings", "Offer compressed/night dynamic range for quiet environments.", "OPTIONAL", platforms=["pc", "console"], deps=["audio_bus_system"], ui=r"dynamic\s*range|محدوده\s*دینامیک", logic=r"dynamic_range|DynamicRange|AudioEffectCompressor.*range|night_mode_audio", verify=["Switching range changes actual loudness contrast (measurable/audible); persists."]),
    _f("mute_control", "Mute / unmute", "audio", "player_settings", "Quickly silence all audio and restore it.", "REQUIRED", deps=["audio_bus_system"], ui=r"\bmute\b|بی\s*صدا|قطع\s*صدا", logic=r"mute|set_bus_mute|AudioListener\.pause|Master.*mute", verify=["Mute silences output immediately, unmute restores previous levels; hotkey (if shown) works."]),
    # ---- Subtitles & language ----
    _f("subtitles_toggle", "Enable/disable subtitles", "subtitles", "accessibility", "Turn dialogue/caption subtitles on or off.", "REQUIRED", dialogue=True, ui=r"subtitle|زیرنویس", logic=r"subtitles?_enabled|show_subtitles?\(|set_subtitles?|SubtitleManager|toggle_subtitles?|subtitles?\s*=\s*(true|false)", verify=["With subtitles on, spoken/cued lines appear; with subtitles off they disappear immediately.", "Choice persists across restart and defaults are sensible (on by default recommended)."]),
    _f("dialogue_subtitles", "Dialogue subtitles", "subtitles", "accessibility", "Show spoken dialogue as readable text synchronized with audio.", "REQUIRED", dialogue=True, deps=["dialogue_or_caption_system"], ui=r"subtitle|زیرنویس", logic=r"dialogue_subtitle|show_subtitle\(|SubtitleLabel|subtitle_label|DialogueUI|display_subtitle", verify=["Every voiced line displays matching subtitle text; timing lines up with audio; long lines wrap and do not overflow.", "UI scaling / large text does not break subtitle layout."]),
    _f("environmental_captions", "Environmental sound captions", "subtitles", "accessibility", "Optional captions for important non-speech audio cues (alerts, directions).", "OPTIONAL", dialogue=True, ui=r"sound\s*caption|environment.*caption|زیرنویس\s*صدا", logic=r"sound_caption|environmental_caption|cue_caption|\[.*sound.*\]", verify=["Important sound cues show a caption when enabled and are actionable (e.g. direction/type); never spam trivial ambience."], conditional_on="when the game relies on important non-speech audio cues"),
    _f("subtitle_size", "Subtitle text size", "subtitles", "accessibility", "Adjust subtitle text size for readability.", "STRONGLY_RECOMMENDED", dialogue=True, ui=r"subtitle\s*size|اندازه\s*زیرنویس", logic=r"subtitle_size|subtitle_font_size|SubtitleFontSize|subtitle.*scale", verify=["Changing size immediately resizes rendered subtitles and persists; large size stays inside safe area."]),
    _f("subtitle_color_background", "Subtitle color & background", "subtitles", "accessibility", "Adjust subtitle colors/background box for contrast.", "OPTIONAL", dialogue=True, ui=r"subtitle\s*(color|background|bg)|رنگ\s*زیرنویس", logic=r"subtitle_color|subtitle_background|subtitle_bg|SubtitleColor", verify=["Changes apply to rendered subtitles; contrast remains readable on bright/dark scenes."]),
    _f("speaker_names", "Speaker identification", "subtitles", "accessibility", "Show who is speaking in subtitles for multi-speaker scenes.", "STRONGLY_RECOMMENDED", dialogue=True, voice=True, ui=r"speaker\s*name|نام\s*گوینده", logic=r"speaker_name|speaker_label|SpeakerLabel|speaker\.name|character_name.*subtitle", verify=["Subtitles identify the speaker (name/color/label) for off-screen or multi-speaker dialogue; ambiguous scenes remain understandable."]),
    _f("ui_language", "UI language selection", "language", "localization", "Let players switch the interface language with proper fonts/layout.", "STRONGLY_RECOMMENDED", deps=["localization_system"], ui=r"ui\s*language|interface\s*language|زبان\s*رابط|زبان\s*بازی", logic=r"TranslationServer\.set_locale|Localization\.SetString|Locale\.SetLocale|set_language\(|change_language|LanguageManager", verify=["Switching UI language updates menus/HUD text from real translation resources (no hard-coded leftovers).", "Layout survives text expansion, line wrapping, mixed-language text; fonts cover every glyph; RTL scripts mirror layout where supported.", "Missing translation falls back gracefully; persists after restart."]),
    _f("audio_language", "Audio language selection", "language", "localization", "Let players choose the spoken-audio language in voiced games.", "STRONGLY_RECOMMENDED", voice=True, deps=["localization_system"], ui=r"audio\s*language|voice\s*language|زبان\s*صدا|زبان\s*گفتار", logic=r"audio_language|voice_language|AudioLanguage|voice_bank.*locale", verify=["Each offered audio language actually swaps voice resources; lip-sync/subtitles stay coherent."], conditional_on="voiced dialogue only; not applicable to unvoiced games"),
    _f("subtitle_language", "Subtitle language selection", "language", "localization", "Let players choose subtitle language independently of audio.", "STRONGLY_RECOMMENDED", dialogue=True, deps=["localization_system"], ui=r"subtitle\s*language|زبان\s*زیرنویس", logic=r"subtitle_language|SubtitleLanguage|subtitle_locale|subtitle_language", verify=["Audio and subtitle languages can differ simultaneously; each subtitle line matches its translation."]),
    _f("rtl_font_support", "RTL & font coverage", "language", "localization", "Correct shaping, bidi layout and font coverage for RTL/CJK/etc. languages.", "REQUIRED", deps=["localization_system"], ui="", logic=r"layout_direction|text_direction|RTL|bidi|arabic_shaping|HarfBuzz|FontVariation|fallback_font|font_fallbacks", verify=["In each offered RTL language, menus/subtitles shape and order characters correctly (no disconnected letters, no reversed punctuation), and all glyphs render with bundled fonts (no tofu)."], conditional_on="required when any offered language is RTL/CJK or uses non-Latin script"),
    # ---- Controls ----
    _f("keyboard_remap", "Keyboard remapping", "controls", "player_settings", "Rebind keyboard keys safely.", "STRONGLY_RECOMMENDED", platforms=["pc"], deps=["input_action_system"], ui=r"key\s*binding|keyboard.*(remap|bind)|تغییر\s*کلید|تنظیم\s*کلید", logic=r"InputMap\.action_erase_events|rebind|remap_key|KeyBinding|InputAction.*Rebind|input_remap", verify=["Rebinding a key changes actual gameplay input; conflicts are detected and explained.", "Reset-to-default works; bindings persist across restart."]),
    _f("controller_remap", "Controller remapping", "controls", "player_settings", "Rebind gamepad buttons when controller input is supported.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], deps=["input_action_system", "controller_support"], ui=r"controller.*(remap|bind)|gamepad.*bind|تغییر\s*دکمه", logic=r"joypad.*remap|controller_remap|rebind_joy|gamepad_binding|InputMap.*joy", verify=["Remapped controller buttons affect real gameplay; conflicts detected; defaults restorable and persisted."]),
    _f("mouse_sensitivity", "Mouse sensitivity", "controls", "player_settings", "Adjust pointer/camera mouse sensitivity in mouse-driven camera games.", "STRONGLY_RECOMMENDED", platforms=["pc"], genres=["action_adventure", "rpg", "competitive_multiplayer", "simulation"], deps=["input_action_system"], ui=r"mouse\s*sensitivity|حساسیت\s*ماوس", logic=r"mouse_sensitivity|MouseSensitivity|sensitivity.*mouse|Input\.get_last_mouse_velocity|relative\s*=\s*true", verify=["Slider measurably changes camera/pointer response to the same mouse motion; persists."]),
    _f("camera_sensitivity", "Camera sensitivity", "controls", "player_settings", "Adjust analog/right-stick camera speed.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], genres=["action_adventure", "rpg", "competitive_multiplayer", "simulation", "roguelike"], deps=["input_action_system"], ui=r"camera\s*sensitivity|حساسیت\s*دوربین", logic=r"camera_sensitivity|CameraSensitivity|look_sensitivity|sensitivity.*camera", verify=["Changing sensitivity scales real camera rotation speed from stick/pointer; separate horizontal/vertical ranges are respected; persists."]),
    _f("invert_y", "Invert Y-axis", "controls", "player_settings", "Invert vertical camera axis.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], genres=["action_adventure", "rpg", "simulation", "competitive_multiplayer", "narrative"], deps=["input_action_system"], ui=r"invert\s*y|معکوس.*محور|وارونه.*y", logic=r"invert_y|InvertY|invertY|invert_y_axis", verify=["Toggling flips real vertical camera response immediately; persists."]),
    _f("deadzone", "Stick dead zone", "controls", "accessibility", "Adjust analog stick dead zone to prevent drift or reduce required travel.", "STRONGLY_RECOMMENDED", platforms=["pc", "console", "mobile"], deps=["input_action_system", "controller_support"], ui=r"dead\s*zone|دد\s*زون|ناحیه\s*مرده", logic=r"deadzone|dead_zone|DeadZone|axis_deadzone", verify=["Per-stick dead-zone change affects when input registers (drift stops at higher values); persists."]),
    _f("vibration", "Controller vibration / haptics", "controls", "player_settings", "Toggle or scale rumble/haptics on supported controllers.", "STRONGLY_RECOMMENDED", platforms=["pc", "console", "mobile"], deps=["controller_support"], ui=r"vibrat|rumble|haptic|لرزش\s*دسته", logic=r"start_joy_vibration|Joypad.*vibrat|rumble|haptic|SetMotorSpeeds|Vibration", verify=["Vibration toggle/strength affects real haptics on a supported controller; default respects accessibility and persists."], conditional_on="only when controllers/haptics are supported"),
    _f("toggle_hold", "Toggle vs Hold options", "controls", "accessibility", "Offer toggle/hold alternatives for sustained actions (aim, sprint, crouch).", "STRONGLY_RECOMMENDED", deps=["input_action_system"], ui=r"toggle.*hold|hold.*toggle|نگه\s*داشتن|کلید\s*تغییر\s*حالت", logic=r"toggle_hold|hold_to|toggle_mode|is_action_pressed.*toggle|ToggleSprint|toggle_crouch", verify=["Each supported sustained action can be switched between hold and toggle and behaves accordingly in gameplay; persists."]),
    _f("control_prompts", "Input prompts & device detection", "controls", "interface_onboarding", "Show correct keyboard/controller/touch prompts and react to the active input device.", "REQUIRED", deps=["input_action_system"], ui=r"prompt|راهنمای\s*کنترل|دکمه‌?ها", logic=r"input_prompt|button_prompt|InputIcon|Glyph|prompt_.*swap|last_input_device|controller_type", verify=["Connecting/switching input device updates on-screen prompts and hints to match real bindings; remapped keys show the new key."]),
    # ---- Accessibility ----
    _f("colorblind_modes", "Colorblind-friendly modes", "accessibility", "accessibility", "Offer colorblind-safe palettes/patterns so color is never the only signal.", "REQUIRED", ui=r"color\s*blind|colorblind|daltoni|کور\s*رنگ", logic=r"colorblind|color_blind|daltoni|deuteranopia|protanopia|tritanopia|color_pattern", verify=["Each colorblind mode changes real game colors/icons so critical signals remain distinguishable without color; non-color cues (shape/icon/text) exist."]),
    _f("adjustable_text_size", "Adjustable text size", "accessibility", "accessibility", "Let players enlarge UI/subtitle text.", "REQUIRED", ui=r"text\s*size|font\s*size|اندازه\s*متن|اندازه\s*فونت", logic=r"text_size|font_size_scale|UiScale|ui_scale|font_size|text_scale", verify=["Increasing text size enlarges real menu/HUD/subtitle text without clipping or overflow (including subtitles and prompts)."]),
    _f("high_contrast", "High contrast UI", "accessibility", "accessibility", "Improve foreground/background contrast and reduce visual noise.", "STRONGLY_RECOMMENDED", ui=r"high\s*contrast|کنتراست\s*بالا", logic=r"high_contrast|HighContrast|contrast_mode", verify=["High-contrast mode measurably increases contrast of UI/HUD elements and remains consistent across menus."]),
    _f("camera_shake_reduction", "Reduce camera shake/motion", "accessibility", "accessibility", "Scale down or disable camera shake, head bob and strong motion.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "rpg", "simulation", "competitive_multiplayer", "narrative", "roguelike"], ui=r"camera\s*shake|head\s*bob|motion\s*reduc|لرزش\s*دوربین|حرکت\s*دوربین", logic=r"camera_shake|CameraShake|head_bob|motion_reduction|shake_scale|trauma\s*=\s*0", verify=["Setting reduces/disables actual camera shake and head bob in gameplay (not just the slider value)."]),
    _f("flash_reduction", "Reduce flashing effects", "accessibility", "accessibility", "Reduce or disable rapid flashing and intense flicker.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "competitive_multiplayer", "platformer", "roguelike", "rpg", "casual"], ui=r"flash\s*reduc|flashing|flicker|کاهش\s*پرش|چشمک", logic=r"flash_reduction|reduce_flash|disable_flash|flicker_reduction|photosensitive", verify=["Setting removes/reduces actual flash effects in VFX/UI transitions."]),
    _f("difficulty_assistance", "Difficulty & assistance options", "accessibility", "accessibility", "Allow adjusted difficulty/assists (damage, aim, timing, hints) without blocking the experience.", "STRONGLY_RECOMMENDED", ui=r"difficulty|assist\s*mode|assist|دشواری|سختی|کمک", logic=r"difficulty|assist_mode|aim_assist|damage_scale|easy_mode|assist_options", verify=["Difficulty/assist choices change actual gameplay parameters (not just labels) and can be changed later; no achievement/ending lock-out surprises unless clearly disclosed."]),
    _f("motor_accessibility", "Motor accessibility options", "accessibility", "accessibility", "Reduce repetitive input and offer alternative control schemes.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "platformer", "competitive_multiplayer", "roguelike", "rpg"], deps=["input_action_system"], ui=r"turbo|hold\s*to\s*toggle|rapid\s*input|accessible\s*control|ساده‌سازی\s*کنترل", logic=r"hold_to_toggle|rapid_fire|auto_hold|input_hold|accessibility.*input|alternate_control", verify=["Alternative schemes reduce required simultaneous/repeated inputs in real gameplay; players can still complete core actions."]),
    _f("hearing_accessibility", "Visual alternatives for audio cues", "accessibility", "accessibility", "Represent important audio cues visually (icons, captions, screen-edge indicators).", "STRONGLY_RECOMMENDED", dialogue=True, ui=r"visual\s*(cue|indicator)|sound\s*indicator|جهت\s*صدا", logic=r"visual_cue|sound_indicator|direction_indicator|audio_cue_icon|caption_indicator", verify=["Important audio-only warnings/cues show a visible counterpart with direction/type; works with subtitles off."]),
    _f("pause_speed_adjust", "Pause / speed flexibility", "accessibility", "accessibility", "Where the design allows, let players pause or slow certain sections (not valid for real-time multiplayer).", "CONDITIONAL", mp=False, ui=r"pause\s*speed|slow\s*mode|game\s*speed|توقف\s*زمان|کندی\s*بازی", logic=r"time_scale|Engine\.time_scale|Time\.timeScale|slow_mode|pause_time", verify=["Pausing/slow-down works in eligible sections without breaking game logic; not offered in competitive multiplayer."], conditional_on="only where game design permits; auto NOT_APPLICABLE for multiplayer"),
    # ---- Core / menus ----
    _f("main_menu", "Main menu", "core", "core_functionality", "New game, Continue, Load, Settings, Credits and Exit (relevant entries only).", "REQUIRED", ui=r"main\s*menu|new\s*game|continue|منوی\s*اصلی|بازی\s*جدید", logic=r"MainMenu|main_menu|NewGame|continue_game|load_game|quit_game|ChangeScene.*Menu", verify=["Main menu opens at startup: Start/Continue/Load/Settings/Credits/Exit behave correctly; Continue is enabled only with a valid save."]),
    _f("pause_menu", "Pause menu", "core", "core_functionality", "Resume, Settings, and appropriate Save/Restart/Exit-to-menu/Exit.", "REQUIRED", ui=r"pause|resume|توقف|ادامه", logic=r"pause_menu|get_tree\(\)\.paused|Time\.timeScale\s*=\s*0|PauseMenu|set_paused|Resume", verify=["Pause actually freezes gameplay (and audio policy is sensible); Resume restores the exact prior state; Settings opens from pause."]),
    _f("settings_menu", "Settings menu", "core", "core_functionality", "Accessible settings UI where every option is wired to real behavior and persisted.", "REQUIRED", ui=r"settings|options|تنظیمات", logic=r"SettingsMenu|settings_menu|OptionsMenu|apply_settings|load_settings|save_settings|SettingsManager", verify=["Settings open from main and pause menus; every control changes real behavior; Apply/Cancel/Back semantics are clear; values persist."]),
    _f("save_load_system", "Save & load system", "save", "save_progression", "Persist progress reliably and load it back.", "REQUIRED", exclude_genres=["roguelike", "competitive_multiplayer", "casual"], deps=["persistent_save_system"], ui=r"save\s*game|load\s*game|ذخیره|بارگذاری", logic=r"save_game|load_game|SaveManager|SaveSystem|FileAccess\.open.*save|PlayerPrefs\.Set|write_save|load_save", verify=["Save → exit → relaunch → Load restores the correct state; corrupted/invalid save files are detected safely without crashing or wiping other saves."]),
    _f("autosave", "Auto-save", "save", "save_progression", "Automatically save at safe checkpoints/intervals.", "STRONGLY_RECOMMENDED", exclude_genres=["puzzle", "casual"], deps=["persistent_save_system"], ui=r"auto[-\s]?save|ذخیره\s*خودکار", logic=r"autosave|auto_save|AutoSave|save_on_checkpoint", verify=["Auto-save triggers at the defined safe points without freezing the game; failure shows a clear message and never corrupts the previous save."]),
    _f("save_slots", "Multiple save slots & management", "save", "save_progression", "Several save slots with metadata/timestamps, overwrite confirmation and recovery.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "rpg", "narrative", "simulation", "platformer"], deps=["persistent_save_system"], ui=r"save\s*slot|slot\s*\d|اسلات|کد\s*ذخیره", logic=r"save_slot|slot_index|slot_select|SaveSlot|save_metadata|overwrite_save|delete_save", verify=["Create/overwrite/delete slots with confirmation; each slot shows timestamp/metadata; a corrupted slot does not break others; timestamps and contents are correct after reload."]),
    _f("checkpoint_system", "Checkpoints", "save", "save_progression", "Safe respawn checkpoints suited to the game's structure.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "platformer", "roguelike", "narrative", "rpg"], deps=["persistent_save_system"], ui=r"checkpoint|چک\s*پوینت|نقطه\s*ذخیره", logic=r"checkpoint|CheckPoint|respawn_point|save_point", verify=["Dying/restarting returns to the last checkpoint with consistent state; checkpoint triggers cannot be missed permanently."]),
    _f("tutorial_onboarding", "Tutorial & onboarding", "core", "interface_onboarding", "Teach controls and core mechanics when they first matter.", "REQUIRED", ui=r"tutorial|onboard|آموزش|راهنما", logic=r"tutorial|Tutorial|onboarding|show_hint|TutorialManager|first_time_hint", verify=["A new player can learn every core action from in-game onboarding/prompts; optional skippable; tutorial state persists."]),
    _f("control_guide", "Control guide / reference", "core", "interface_onboarding", "In-game reference of current controls (including touch/gamepad).", "REQUIRED", ui=r"controls?\s*(screen|guide|list)|راهنمای\s*کنترل|کلیدها", logic=r"control_guide|controls_screen|show_controls|help_controls|ControlGuide", verify=["Control reference shows real, current bindings (not outdated static images); reachable from pause/settings."]),
    _f("tutorial_replay", "Replay tutorial / hints", "core", "interface_onboarding", "Let players replay onboarding and hints later.", "STRONGLY_RECOMMENDED", ui=r"replay\s*tutorial|tutorial.*(again|replay)|تکرار\s*آموزش", logic=r"replay_tutorial|reset_tutorial|tutorial_replay|show_hints_again", verify=["Replaying tutorial/hints works from settings/help without wiping progress; can be turned off again."]),
    _f("hud_ui_controls", "HUD & UI controls", "core", "player_settings", "HUD visibility/scale and interface scaling options where a HUD exists.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "rpg", "simulation", "competitive_multiplayer", "platformer", "roguelike", "strategy"], ui=r"hud|ui\s*scale|interface\s*scale|نمایش\s*HUD|مقیاس\s*رابط", logic=r"hud_visible|toggle_hud|hud_scale|ui_scale|UiScale|show_hud", verify=["Hiding/scaling HUD affects actual in-game HUD; critical info remains reachable (e.g. hold-to-show)."]),
    _f("credits_version", "Credits, version & bug report info", "core", "distribution_readiness", "Credits, version/build info and a clear bug-report path.", "REQUIRED", ui=r"credits|version|bug\s*report|نسخه|عوامل", logic=r"[Cc]redits|APP_VERSION|game_version|version_label|bug_report", verify=["Credits and version/build string are reachable in-game; bug report path (link/email/form) is visible and correct."]),
    _f("difficulty_selection", "Difficulty selection", "core", "player_settings", "Difficulty levels or modes appropriate to the genre.", "STRONGLY_RECOMMENDED", genres=["action_adventure", "platformer", "rpg", "strategy", "simulation"], exclude_genres=["competitive_multiplayer"], ui=r"difficulty|easy|normal|hard|سطح\s*دشواری", logic=r"difficulty|Difficulty|easy_mode|hard_mode|GameDifficulty", verify=["Each difficulty changes real gameplay parameters and is selectable at the right time (new game or anytime); descriptions are accurate."]),
    _f("credits_roll", "Attribution & licenses screen", "core", "distribution_readiness", "Show third-party asset/font/music licenses where required.", "OPTIONAL", ui=r"licenses?|attribution|مجوز|اعتبارات", logic=r"license|attribution|ThirdPartyNotices|credits_licenses", verify=["Bundled third-party assets/fonts with attribution requirements are listed accurately."]),
    # ---- Error handling ----
    _f("error_handling", "Clear error handling & recovery", "core", "error_recovery", "Understandable errors with recovery paths; missing resources and save failures never crash silently.", "REQUIRED", ui=r"error|خطا|مشکل", logic=r"push_error|push_warning|show_error|ErrorDialog|try:|catch\s*\(|error_message|recovery|fallback", verify=["Missing/corrupt resources, save failures and disconnects produce a clear human-readable message and a recovery action; no raw stack traces to players; failures do not corrupt data."]),
    _f("crash_reporting", "Crash reporting / diagnostics", "core", "error_recovery", "Optional crash/error reporting appropriate to platform and privacy rules.", "OPTIONAL", ui=r"crash\s*report|گزارش\s*خطا|ارسال\s*خطا", logic=r"crash_report|CrashReporter|send_crash|error_report|telemetry_opt_in", verify=["Only with user consent and clear privacy notice; never collects personal data silently."], conditional_on="optional; requires privacy notice and opt-in"),
    # ---- Conditional / platform / online ----
    _f("touch_controls", "Touch controls", "platform", "platform_compatibility", "On-screen controls/gestures suited to mobile play.", "REQUIRED", platforms=["mobile"], deps=["input_action_system"], ui=r"touch|virtual\s*joystick|لمسی|جویی\s*مجازی", logic=r"TouchScreenButton|TouchScreen|touch_controls|virtual_joystick|on_screen_stick|InputEventScreenTouch|InputEventScreenDrag", verify=["All core actions are reachable via touch; controls do not block critical view; multi-touch works; layout adapts to screen sizes/notches."]),
    _f("mobile_performance_settings", "Mobile performance / battery settings", "platform", "performance_controls", "Quality/FPS/battery-saver options fitted to mobile devices.", "STRONGLY_RECOMMENDED", platforms=["mobile"], ui=r"battery|power\s*sav|quality|گرافیک|باتری", logic=r"quality_level|frame_rate|battery_saver|low_power|adaptive_quality|render_scale", verify=["Changing quality/FPS/battery mode measurably changes load/heat/frame behavior; defaults are safe for mid-range devices."]),
    _f("orientation_handling", "Orientation / safe-area handling", "platform", "platform_compatibility", "Handle portrait/landscape orientation and notches/safe areas.", "STRONGLY_RECOMMENDED", platforms=["mobile"], ui=r"orientation|safe\s*area|جهت\s*صفحه|نوچ", logic=r"screen_orientation|orientation|safe_area|DisplayServer\.screen_get_usable_rect|SafeArea", verify=["Rotating/resizing device keeps UI usable and unclipped; declared orientation matches the design."]),
    _f("controller_support", "Controller support", "platform", "platform_compatibility", "Full playable controller support with correct prompts.", "STRONGLY_RECOMMENDED", platforms=["pc", "console", "handheld", "mobile"], deps=["input_action_system"], ui=r"controller|gamepad|دسته", logic=r"InputEventJoypad|InputEventGamepad|Joypad|JOY_BUTTON|gamepad|controller_connected|InputDeviceGamepad", verify=["Connect a controller: every core action is playable, prompts switch to controller glyphs, hot-plugging works, disconnects are handled gracefully."], conditional_on="strongly recommended on PC; required on console; optional on mobile"),
    _f("keyboard_mouse_support", "Keyboard & mouse support", "platform", "platform_compatibility", "Complete keyboard/mouse controls with sensible defaults and visible prompts.", "REQUIRED", platforms=["pc"], deps=["input_action_system"], ui=r"keyboard|mouse|کیبورد|ماوس", logic=r"InputEventKey|InputEventMouse|Input\.is_action|key_pressed|mouse_button", verify=["All core actions are playable with keyboard/mouse defaults; prompts match real bindings."]),
    _f("multiplayer_lobby", "Lobby / party flow", "network", "platform_compatibility", "Create/join lobbies or parties for online modes.", "REQUIRED", mp=True, deps=["multiplayer_network"], ui=r"lobby|party|اتاق|لابی", logic=r"lobby|create_room|join_room|party|matchmaking_lobby|LobbyManager", verify=["Host/join, ready state, leaving and host migration (or clear host-left handling) work; no stuck lobby states."]),
    _f("matchmaking", "Matchmaking", "network", "platform_compatibility", "Find suitable opponents/teammates by mode/region/skill.", "STRONGLY_RECOMMENDED", mp=True, genres=["competitive_multiplayer"], deps=["multiplayer_network"], ui=r"matchmak|ranked|searching\s*for\s*(match|game)|مچ‌?میکینگ|پیدا\s*کردن\s*بازی", logic=r"matchmak|find_match|queue|ranked|skill_rating|MMR|mmr", verify=["Queue → match → connect works; cancel works; timeouts show a clear retry path; region/ping is respected."]),
    _f("reconnect_handling", "Reconnect handling", "network", "error_recovery", "Recover from disconnects without losing progress or hanging forever.", "STRONGLY_RECOMMENDED", mp=True, deps=["multiplayer_network"], ui=r"reconnect|reconnecting|اتصال\s*مجدد|قطع\s*شدن", logic=r"reconnect|retry_connection|connection_lost|ReconnectManager|on_disconnect", verify=["Simulated disconnect shows a clear state, attempts reconnect with timeout/back-off, and returns to the match or a safe menu; never freezes."]),
    _f("network_status", "Network status indicators", "network", "platform_compatibility", "Show ping/latency/disconnect status honestly.", "STRONGLY_RECOMMENDED", mp=True, deps=["multiplayer_network"], ui=r"ping|latency|network\s*status|وضعیت\s*اتصال|پینگ", logic=r"ping|latency|get_ping|network_status|connection_state|rtt", verify=["Displayed latency/connection state reflects real network state; disconnect is visible immediately."]),
    _f("account_management", "Account management", "network", "platform_compatibility", "Account linking/login/logout where online services are used.", "OPTIONAL", mp=True, deps=["multiplayer_network"], ui=r"account|login|logout|sign\s*in|حساب\s*کاربری|ورود", logic=r"account|login|logout|sign_in|auth_token|AccountManager", verify=["Sign in/out works, errors are clear, credentials are stored securely (never plaintext), and offline play is not broken."], conditional_on="only when online accounts exist"),
    _f("privacy_settings", "Privacy settings", "network", "platform_compatibility", "Visible privacy controls for telemetry/online visibility/consent.", "STRONGLY_RECOMMENDED", mp=True, ui=r"privacy|telemetry|share\s*data|حریم\s*خصوصی|اطلاعات\s*شخصی", logic=r"privacy|telemetry_opt|analytics_opt|consent|share_data", verify=["Telemetry/analytics is opt-in or clearly disclosed and can be turned off; privacy controls persist."], conditional_on="when online/telemetry/account features exist"),
    _f("parental_controls", "Parental / play-time controls", "network", "platform_compatibility", "Optional parental controls for younger audiences/online features.", "OPTIONAL", mp=True, ui=r"parental|age\s*gate|pin|کنترل\s*والدین", logic=r"parental|age_gate|parent_pin|content_rating_gate", verify=["Optional controls cannot lock players out of legitimate offline play; clear and recoverable."], conditional_on="optional; relevant for online/UGC features"),
    # ---- Conditional product features ----
    _f("achievements", "Achievements", "conditional", "distribution_readiness", "Platform achievements when distributing on platforms that provide them.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], ui=r"achievements?|دستاورد", logic=r"achievement|unlock_achievement|Achievements|steamworks.*achievement", verify=["Achievements unlock on real milestones (no impossible/bugged ones) and sync with the platform service when available."], conditional_on="recommended on Steam/console; optional on mobile/web"),
    _f("leaderboards", "Leaderboards", "conditional", "distribution_readiness", "Ranked boards for score/competitive loops.", "OPTIONAL", genres=["competitive_multiplayer", "roguelike", "platformer", "puzzle", "casual"], ui=r"leaderboard|رتبه‌بندی|جدول\s*امتیاز", logic=r"leaderboard|highscore|high_score|rank_score|LeaderboardManager", verify=["Scores shown match stored values; ties/cheating handling is sane; works offline or explains why not."], conditional_on="only for competitive/score-based loops"),
    _f("cloud_saves", "Cloud saves", "conditional", "save_progression", "Sync saves across devices through the platform when available.", "OPTIONAL", deps=["persistent_save_system"], ui=r"cloud\s*save|ذخیره\s*ابری", logic=r"cloud_save|cloud_sync|CloudSave|remote_save", verify=["Conflict resolution between local/remote saves is clear and non-destructive; offline play still works."], conditional_on="platform service dependent"),
    _f("photo_mode", "Photo mode", "conditional", "player_settings", "Optional free-camera/photo tools for visually rich games.", "OPTIONAL", platforms=["pc", "console"], genres=["action_adventure", "rpg", "simulation", "narrative"], ui=r"photo\s*mode|حالت\s*عکاسی", logic=r"photo_mode|PhotoMode|free_camera", verify=["Photo mode pauses gameplay safely, hides/shows HUD, restores exact state on exit, and cannot break progression."], conditional_on="optional for visually rich 3D games"),
    _f("replay_system", "Replay / run history", "conditional", "core_functionality", "Replays/run history for roguelike, competitive or score-based games.", "OPTIONAL", genres=["competitive_multiplayer", "roguelike", "platformer", "simulation"], ui=r"replay|run\s*history|بازپخش|تاریخچه", logic=r"replay|run_history|match_history|ghost_replay|ReplaySystem", verify=["Recorded replays/run histories reflect real sessions and can be viewed/deleted safely."], conditional_on="optional depending on game design"),
    _f("mod_support", "Mod support", "conditional", "platform_compatibility", "Optional modding hooks on open platforms only.", "OPTIONAL", platforms=["pc"], ui=r"\bmods?\b|مود", logic=r"mod_loader|mod_support|ModManager|workshop|load_mod", verify=["Mod loading is sandboxed/validated, never required for base game, and platform restrictions (console/mobile) are respected."], conditional_on="PC only; never offered on closed console/mobile platforms"),
    _f("anti_cheat", "Anti-cheat / fair play", "conditional", "platform_compatibility", "Fair-play protections for competitive online modes.", "OPTIONAL", mp=True, genres=["competitive_multiplayer"], deps=["multiplayer_network"], ui=r"anti[-\s]?cheat|report\s*player|گزارش\s*تقلب", logic=r"anti_cheat|anticheat|report_player|server_authorit|vote_kick", verify=["Server authority / report flow exists and is testable; no kernel-level anti-cheat is added silently; privacy implications are disclosed."], conditional_on="competitive online modes only; design decision"),
    _f("performance_visibility", "Performance visibility (FPS/ping)", "conditional", "performance_controls", "Show FPS/frame time (and ping in online) as an option.", "STRONGLY_RECOMMENDED", platforms=["pc", "console"], mp=None, ui=r"fps\s*(counter|display)|show\s*fps|نشانگر\s*FPS", logic=r"fps_counter|show_fps|FPSLabel|performance_overlay|Engine\.get_frames_per_second|ping_label", verify=["Overlay reflects real frame time/ping; toggle persists; hidden by default on console if platform rules require."]),
]

FEATURE_BY_ID = {f["id"]: f for f in FEATURES}

GENRE_FEATURE_HINTS: dict[str, list[str]] = {
    "action_adventure": ["difficulty_selection", "checkpoint_system", "camera_sensitivity", "invert_y", "photo_mode"],
    "competitive_multiplayer": ["multiplayer_lobby", "matchmaking", "reconnect_handling", "network_status", "anti_cheat", "invert_y", "camera_sensitivity"],
    "roguelike": ["run_progression", "meta_progression", "run_statistics", "replay_system", "leaderboards"],
    "platformer": ["checkpoint_system", "leaderboards", "replay_system"],
    "narrative": ["dialogue_subtitles", "speaker_names", "save_slots", "photo_mode"],
    "simulation": ["save_slots", "photo_mode", "view_distance"],
    "puzzle": ["leaderboards"],
    "rpg": ["difficulty_selection", "save_slots", "invert_y", "view_distance"],
    "strategy": ["difficulty_selection", "hud_ui_controls"],
    "casual": [],
    "unknown": [],
}
GENRE_DISCOVERY_BLURBS = {
    "action_adventure": "Action Adventure expectations: graphics/display settings, audio categories, subtitle controls, save/checkpoint system, controller support, camera settings, difficulty options where appropriate, tutorial/control guide and accessibility features.",
    "competitive_multiplayer": "Competitive Multiplayer expectations: network configuration, matchmaking, reconnection, input customization, performance visibility, communication/voice chat settings, fair-play and privacy/account controls where online accounts exist.",
    "roguelike": "Roguelike expectations: run progression & meta-progression, save behavior appropriate to run design, clear run statistics, replayability UI, optional leaderboards/replays.",
    "platformer": "Platformer expectations: input remapping, camera settings where relevant, clear movement feedback, checkpoint behavior, difficulty/assist options, optional leaderboards/replays.",
}
# Pseudo features that depend on design rather than settings detection
DESIGN_CONDITIONAL = [
    {"id": "run_progression", "name": "Run progression", "genre": "roguelike", "purpose": "Clear within-run progress (rooms/levels/upgrades) suited to run-based design.", "verify": ["A complete run can be started, progressed and finished/lost with clear state; no soft-locks."]},
    {"id": "meta_progression", "name": "Meta-progression", "genre": "roguelike", "purpose": "Persistent unlocks/progression between runs.", "verify": ["Meta rewards persist after death/relaunch and do not trivialize the game unless intended."]},
    {"id": "run_statistics", "name": "Run statistics", "genre": "roguelike", "purpose": "Readable run summary (time, kills, items, damage, outcome).", "verify": ["End-of-run summary matches the actual run data."]},
]


def _norm_platforms(values: list[str]) -> list[str]:
    out: list[str] = []
    mapping = {"windows": "pc", "linux": "pc", "macos": "pc", "mac": "pc", "pc": "pc", "desktop": "pc", "android": "mobile", "ios": "mobile", "mobile": "mobile", "web": "web", "html5": "web", "playstation": "console", "ps5": "console", "ps4": "console", "xbox": "console", "switch": "console", "nintendo": "console", "console": "console", "handheld": "handheld", "steamdeck": "handheld", "steam deck": "handheld"}
    for v in values:
        key = str(v).strip().lower()
        if key in mapping and mapping[key] not in out:
            out.append(mapping[key])
    return out


def _project_text(project: Path, limit_files: int = 80, per_file: int = 160_000) -> tuple[str, list[str]]:
    texts: list[str] = []
    names: list[str] = []
    for found in walk_files(project, max_files=20_000):
        p = found if found.is_absolute() else (project / found)
        try:
            rel = p.relative_to(project)
        except ValueError:
            rel = p
        low = rel.as_posix().lower()
        if any(part in low for part in (".neuroforge/", ".git/", "node_modules/", ".venv/", "__pycache__/")) or "/dist/" in "/" + low or "/build/" in "/" + low:
            continue
        names.append(low)
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".wav", ".ogg", ".mp3", ".exe", ".dll", ".so", ".dylib", ".ttf", ".otf", ".woff", ".woff2", ".uasset", ".umap", ".flac"}:
            continue
        if p.suffix.lower() in {".gd", ".tscn", ".tres", ".cs", ".cpp", ".h", ".py", ".js", ".ts", ".tsx", ".jsx", ".gdshader", ".shader", ".json", ".cfg", ".godot", ".ini", ".xml", ".yaml", ".yml", ".txt", ".md", ".csv", ".po", ".uxml", ".uss", ".prefab", ".unity", ".asset"}:
            try:
                if p.is_file() and p.stat().st_size <= per_file * 4:
                    texts.append(f"/* FILE: {low} */\n" + read(p, per_file))
            except OSError:
                continue
            if len(texts) >= limit_files:
                break
    return "\n".join(texts), names


def _bool_kw(text: str, patterns: list[str]) -> bool:
    return any(re.search(p, text, re.I) for p in patterns)


def discover_product(project: str | Path, request: str = "") -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    req = str(request or "")
    text, names = _project_text(project)
    evidence: list[str] = []
    assumptions: list[str] = []
    open_questions: list[str] = []

    engine = gvei.detect_engine(project)

    # ---- genre ----
    genre_rules: list[tuple[str, str]] = [
        ("roguelike", r"roguelike|roguelite|hades|slay the spire|dead cells|run[-\s]?based|ران[\s-]*بیس|راگ‌?لایک|راگلایک"),
        ("puzzle", r"\bpuzzle\b|sudoku|tetris|match[-\s]?3|پازل|معمایی"),
        ("platformer", r"platformer|platform[-\s]?game|celeste|hollow knight|ماریو|پلتفرمر|سکوبازی"),
        ("simulation", r"simulation|simulator|farming|city[-\s]?builder|flight sim|شبیه[\s-]*ساز|شبیه‌سازی"),
        ("strategy", r"\bstrategy\b|\brts\b|turn[-\s]?based|tower defense|\bmoba\b|استراتژی|استراتژیک"),
        ("competitive_multiplayer", r"competitive|esports|battle[-\s]?royale|hero shooter|pvp shooter|\bfps\b.*(online|multiplayer|competitive)|رقابتی|شوتر|بتل\s*رویال"),
        ("rpg", r"\brpg\b|role[-\s]?playing|نقش[\s-]*آفرینی|نقش‌آفرینی"),
        ("narrative", r"narrative|walking simulator|visual novel|interactive (story|movie)|داستان[-\s]?محور|روایت[-\s]?محور|رمان\s*بصری"),
        ("action_adventure", r"action[-\s]?adventure|darksiders|zelda|god of war|اکشن\s*ماجراجوی|ماجراجوی|اکشن\s*سوم\s*شخص"),
        ("casual", r"\bcasual\b|hyper[-\s]?casual|party game|تفریحی|کژوال|سرگرم"),
    ]
    genre, genre_source = "unknown", "not_detected"
    # Prefer explicit request signal; then project docs/name signals
    for g, pat in genre_rules:
        if re.search(pat, req, re.I):
            genre, genre_source = g, "request"
            evidence.append(f"genre keyword in request → {g}")
            break
    if genre == "unknown":
        doc_text = (project.name + " " + "\n".join(n for n in names if n.endswith((".md", ".txt"))) + "\n" + text[:200_000]).lower()
        for g, pat in genre_rules:
            if re.search(pat, doc_text, re.I):
                genre, genre_source = g, "project_docs_or_config"
                evidence.append(f"genre keyword in project docs/config → {g}")
                break
    if genre == "unknown":
        assumptions.append("genre_unknown: genre could not be determined from the request or project; genre-dependent features stay NEEDS_USER_DECISION until the owner confirms a genre.")
        open_questions.append("ژانر بازی چیست؟ (اکشن‌ماجراجویی، رقابتی آنلاین، راگ‌لایک، پلتفرمر، معمایی، شبیه‌ساز، استراتژی، نقش‌آفرینی، روایی، کژوال)")

    # ---- platforms ----
    platforms: list[str] = []
    plat_patterns = {
        "pc": r"\bpc\b|ویندوز|windows|لینوکس|linux|مک\b|macos|کامپیوتر|دسکتاپ",
        "console": r"console|کنسول|playstation|\bps[45]\b|xbox|nintendo|سوییچ|نینتندو",
        "mobile": r"mobile|موبایل|اندروید|android|\bios\b|آیفون|iphone|گوشی|تلفن\s*همراه",
        "web": r"\bweb\b|مرورگر|browser|وب\b|html5",
        "handheld": r"handheld|steam\s*deck|دستی",
    }
    req_platform = [p for p, pat in plat_patterns.items() if re.search(pat, req, re.I)]
    # Godot export presets
    export_presets = next((p for p in [project / "export_presets.cfg"] if p.is_file()), None)
    preset_platforms: list[str] = []
    if export_presets is not None:
        et = read(export_presets, 120_000)
        for m in re.finditer(r'(?m)^name="([^"]+)"', et):
            preset_platforms += _norm_platforms([m.group(1)])
            joined = m.group(1).lower()
            if "windows" in joined or "linux" in joined or "mac" in joined:
                preset_platforms.append("pc")
            if "android" in joined or "ios" in joined:
                preset_platforms.append("mobile")
            if "web" in joined:
                preset_platforms.append("web")
        preset_platforms = list(dict.fromkeys(preset_platforms))
        if preset_platforms:
            evidence.append(f"export_presets.cfg → {', '.join(preset_platforms)}")
    if req_platform:
        platforms = req_platform
        evidence.append(f"platform keyword in request → {', '.join(req_platform)}")
    elif preset_platforms:
        platforms = preset_platforms
    else:
        platforms = ["pc"]
        assumptions.append("platform_assumed_pc: no platform was requested or exported; PC was assumed as the default target — confirm actual target platforms.")
    platform_source = "request" if req_platform else ("export_presets" if preset_platforms else "assumed_default_pc")

    # ---- 2D / 3D ----
    is_2d: bool | None = None
    if re.search(r"دو\s*بعدی|\b2d\b|پیکسل\s*آرت|pixel\s*art", req, re.I):
        is_2d = True
    elif re.search(r"سه\s*بعدی|\b3d\b|توم\s*ریدر|third[-\s]?person|first[-\s]?person|اول\s*شخص|سوم\s*شخص", req, re.I):
        is_2d = False
    elif re.search(r"TileMap|TileMapLayer|Node2D|Area2D|CharacterBody2D|Sprite2D", text):
        is_2d = True
        evidence.append("2D nodes detected in project → 2D assumed")
    elif re.search(r"Node3D|CharacterBody3D|Camera3D|StaticBody3D|MeshInstance3D", text):
        is_2d = False
        evidence.append("3D nodes detected in project → 3D assumed")

    # ---- multiplayer ----
    mp_code = _bool_kw(text, [r"MultiplayerAPI|ENetMultiplayerPeer|NetworkManager|Photon\.|PhotonNetwork|Mirror\.Network|Unity\.Netcode|NetworkBehaviour|SteamMultiplayer|LobbyManager|create_server\(|create_client\("])
    single_explicit = _bool_kw(req, [r"single[-\s]?player|تک[\s-]*نفره|offline|آفلاین"])
    mp_explicit = _bool_kw(req, [r"multiplayer|co-?op|online|چند\s*نفره|آنلاین|رقابتی|\bpvp\b|\bmmo\b|matchmaking|lan\b"])
    if single_explicit and not re.search(r"(multiplayer|co-?op|آنلاین|چند\s*نفره|online)", req, re.I):
        multiplayer, mp_source = False, "request_single_player"
    elif mp_explicit or mp_code or genre == "competitive_multiplayer":
        multiplayer = True
        mp_source = "request" if mp_explicit else ("project_code" if mp_code else "genre_competitive_multiplayer")
    else:
        multiplayer, mp_source = False, "default_single_player_assumed"
        assumptions.append("single_player_assumed: no multiplayer/co-op/online signal was found; multiplayer-only features are marked NOT_APPLICABLE. If online play exists, declare it so the matrix updates.")
    if multiplayer:
        evidence.append(f"multiplayer detected ({mp_source})")

    # ---- dialogue / voice ----
    no_dialogue_explicit = _bool_kw(req, [r"(بدون|no|without)\s*(دیالوگ|ديالوگ|گفتگو|مکالمه|dialogue|spoken)"])
    dialogue_code = _bool_kw(text, [r"DialogueManager|dialogue_manager|show_dialogue|DialogueBox|dialogue_box|\.dlg\b|\.yarn\b|cutscene|CutscenePlayer|NPCDialogue|subtitle_label|SubtitleManager"])
    dialogue_req = _bool_kw(req, [r"دیالوگ|گفتگو|مکالمه|dialogue|cutscene|کات\s*سین|صداپیشه|صحبت\s*می\s*کن|حرف\s*می\s*زند"])
    if no_dialogue_explicit:
        has_dialogue, dialogue_source = False, "request_no_dialogue"
    elif dialogue_req or dialogue_code:
        has_dialogue, dialogue_source = True, ("request" if dialogue_req else "project_code")
        evidence.append(f"dialogue detected ({dialogue_source})")
    else:
        has_dialogue, dialogue_source = False, "not_detected"
        assumptions.append("dialogue_not_detected: no dialogue/cutscene system was found in the project or request; dialogue-only features (dialogue subtitles, speaker names, audio language) are NOT_APPLICABLE. If the game has dialogue, they become REQUIRED.")
    voice_req = _bool_kw(req, [r"voice[-\s]?over|voiced|voice\s*acting|صداگذاری|دوبله|صداپیشه"])
    voice_code = _bool_kw(text, [r"voice_?over|voiced|VoiceBank|dialogue_voice|voice_clip|dub_"])
    has_voice = bool((voice_req or voice_code) and has_dialogue) if not no_dialogue_explicit else False
    if voice_req:
        has_voice = True
    if has_voice:
        evidence.append("voiced dialogue detected")

    # ---- audio presence ----
    audio_files = [n for n in names if n.endswith((".wav", ".ogg", ".mp3", ".flac"))]
    has_audio = bool(audio_files) or _bool_kw(text, [r"AudioStreamPlayer|AudioSource|AudioServer|AudioMixer|play_sound|AudioClip"])
    # ---- languages ----
    languages: list[str] = []
    lang_map = [("fa", r"فارسی|persian|farsi"), ("en", r"انگلیسی|english"), ("ar", r"عربی|arabic"), ("zh", r"چینی|chinese|mandarin"), ("ja", r"ژاپنی|japanese"), ("ko", r"کره‌ای|korean"), ("ru", r"روسی|russian"), ("tr", r"ترکی|turkish"), ("de", r"آلمانی|german"), ("fr", r"فرانسوی|french"), ("es", r"اسپانیایی|spanish")]
    for code, pat in lang_map:
        if re.search(pat, req, re.I):
            languages.append(code)
    # translation resources in project
    loc_files = [n for n in names if "/translations/" in n or n.endswith((".po", ".csv")) and ("translat" in n or "locale" in n or "i18n" in n)]
    if loc_files and not languages:
        languages = ["(see translation files)"]
    multi_language = len([x for x in languages if not x.startswith("(")]) > 1 or len(loc_files) > 1
    if loc_files:
        evidence.append(f"localization files detected ({len(loc_files)})")
    rtl_requested = any(code in {"fa", "ar", "he", "ur"} for code in languages) or _bool_kw(req, [r"rtl|راست\s*به\s*چپ|راست‌چین"])
    if not languages and has_dialogue is False and not loc_files:
        pass

    # ---- distribution ----
    steam = _bool_kw(req, [r"steam|استیم"]) or bool([n for n in names if "steam_appid" in n or "steamworks" in n])
    distribution = ["steam"] if steam else []
    if steam:
        evidence.append("Steam distribution mentioned/detected")

    # ---- audience ----
    audience = "general"
    if re.search(r"کودک|children|kids|family", req, re.I):
        audience = "children_family"
    elif re.search(r"بزرگسال|mature|adult|\brated\s*r\b|18\+", req, re.I):
        audience = "mature"

    # ---- existing feature detection ----
    systems = {name: bool(re.search(pat, text, re.I)) for name, pat in {
        "audio_bus_system": r"AudioServer\.|set_bus_volume_db|AudioMixer|create_bus|bus_layout|bus_layout\.tres|AudioEffect|AudioSubmix|SoundClass",
        "dialogue_or_caption_system": r"DialogueManager|dialogue_manager|show_dialogue|DialogueBox|show_subtitle|SubtitleManager|subtitle_label|cutscene|CutscenePlayer|\.dlg\b|\.yarn\b",
        "display_api": r"DisplayServer\.window_set|window_set_mode|window_set_size|get_window\(\)\.size|Screen\.SetResolution|SetFullScreenMode|GameUserSettings|r\.SetRes|window_set_vsync|Engine\.max_fps|vsync",
        "persistent_save_system": r"save_game|load_game|SaveManager|SaveSystem|FileAccess\.open|ConfigFile|PlayerPrefs\.|ResourceSaver\.save|write_save|load_save|SaveFile",
        "input_action_system": r"InputMap|InputEventJoypad|InputEventGamepad|InputEventKey|Input\.is_action|InputActionAsset|InputActions|rebind|KeyBinding|InputMap\.load_from_project_settings",
        "localization_system": r"TranslationServer|tr\(|Localization\.|gettext|\bi18n\b|Locale\.Set|LanguageManager|translations?/",
        "controller_support": r"InputEventJoypad|InputEventGamepad|Joypad|JOY_BUTTON|Gamepad|controller_connected|InputDeviceGamepad",
        "multiplayer_network": r"MultiplayerAPI|ENetMultiplayerPeer|NetworkManager|Photon|Mirror\.Network|Unity\.Netcode|SteamMultiplayer|lobby|matchmaking|create_server\(|create_client\(",
        "settings_framework": r"SettingsMenu|settings_menu|OptionsMenu|apply_settings|save_settings|SettingsManager|GameUserSettings",
    }.items()}

    ctx = {
        "ok": True, "domain": "GPCI", "project": str(project), "project_name": project.name, "request": req,
        "engine": engine["engine"], "engine_name": engine["engine_name"], "engine_version": engine.get("version", ""), "engine_confidence": engine.get("confidence", "unknown"),
        "genre": genre, "genre_label": GENRE_LABEL.get(genre, genre), "genre_source": genre_source,
        "platforms": platforms, "platform_source": platform_source, "is_2d": is_2d, "multiplayer": multiplayer, "multiplayer_source": mp_source,
        "has_dialogue": has_dialogue, "dialogue_source": dialogue_source, "has_voice": has_voice, "has_audio": has_audio,
        "audio_file_count": len(audio_files), "languages": languages, "multi_language": multi_language, "rtl_requested": rtl_requested,
        "localization_file_count": len(loc_files), "distribution": distribution, "audience": audience,
        "systems": systems, "evidence": evidence, "assumptions": assumptions, "open_questions": open_questions,
        "discovery_method": "repository_evidence_first_plus_request_keywords; static only, never invents platform support",
    }
    return ctx


# ---------------------------------------------------------------------------------------------
# Applicability, detection, dependencies
# ---------------------------------------------------------------------------------------------


def _engine_supports(ctx: dict[str, Any], cap: str) -> tuple[bool, str]:
    info = ENGINE_CAPABILITIES.get(ctx.get("engine") or "unknown", ENGINE_CAPABILITIES["unknown"]).get(cap, "unknown")
    if info.startswith("unsupported"):
        return False, info
    if info.startswith("unknown"):
        return False, info
    return True, info


def _applicability(f: dict[str, Any], ctx: dict[str, Any]) -> tuple[str, str]:
    """Return (priority, reason). NOT_APPLICABLE / NEEDS_USER_DECISION handled by caller."""
    fid = f["id"]
    platforms = ctx["platforms"]
    genre = ctx["genre"]

    # platform gating
    if f["platforms"] and not any(p in platforms for p in f["platforms"]):
        return "NOT_APPLICABLE", f"platform not targeted (requires {', '.join(f['platforms'])}; target is {', '.join(platforms)})"
    # multiplayer gating
    if f["multiplayer"] is True and not ctx["multiplayer"]:
        return "NOT_APPLICABLE", "single-player product: multiplayer-only capability is not applicable"
    if fid == "pause_speed_adjust" and ctx["multiplayer"]:
        return "NOT_APPLICABLE", "not appropriate for real-time multiplayer"
    # dialogue / voice gating
    if f["dialogue"] is True and not ctx["has_dialogue"]:
        return "NOT_APPLICABLE", "no dialogue/cutscene system detected or requested — dialogue subtitles are not applicable"
    if f["voice"] is True and not ctx["has_voice"]:
        return "NOT_APPLICABLE", "no voiced dialogue detected/requested — audio-language selection is not applicable"

    # genre gating
    if genre == "unknown":
        # keep universal core/accessibility/display; if feature is genre-limited it needs the owner's genre
        if f["genres"] or f["exclude_genres"] or fid in {"fov", "shadow_quality", "anti_aliasing", "view_distance", "motion_blur", "depth_of_field", "mouse_sensitivity", "invert_y", "camera_shake_reduction", "flash_reduction", "save_lock", "save_slots", "autosave", "checkpoint_system", "difficulty_selection", "difficulty_assistance", "motor_accessibility", "leaderboards", "photo_mode", "replay_system", "anti_cheat"}:
            return "NEEDS_USER_DECISION", "genre is not detected; this feature's applicability depends on the confirmed genre"
    if f["genres"] and genre not in f["genres"]:
        return "NOT_APPLICABLE", f"not relevant to the '{genre}' profile"
    if genre in f["exclude_genres"]:
        return "NOT_APPLICABLE", f"not applicable to '{genre}' profile (2D/casual/non-dialogue design)"
    if fid == "fov" and ctx["is_2d"] is True:
        return "NOT_APPLICABLE", "2D games do not need a camera field-of-view setting"
    if fid in {"shadow_quality", "anti_aliasing", "view_distance", "motion_blur", "depth_of_field", "camera_shake_reduction", "flash_reduction"} and ctx["is_2d"] is True and fid in {"shadow_quality", "view_distance", "motion_blur", "depth_of_field"}:
        return "NOT_APPLICABLE", "3D rendering feature not applicable to a 2D game"
    if fid == "rtl_font_support":
        if ctx["rtl_requested"]:
            return "REQUIRED", "RTL language requested"
        if ctx["multi_language"]:
            return "CONDITIONAL", "only if an RTL/CJK/non-Latin language is offered"
        return "NOT_APPLICABLE", "no RTL/non-Latin language requested"
    if fid == "subtitles_toggle":
        # dialogue handled above; allow audio-cue subtitles for non-dialogue games with audio
        if not ctx["has_dialogue"] and not ctx["has_audio"]:
            return "NOT_APPLICABLE", "no dialogue or meaningful audio cues detected"
        return ("REQUIRED" if ctx["has_dialogue"] else "OPTIONAL"), "dialogue" if ctx["has_dialogue"] else "only for important audio cues"
    if fid == "environmental_captions":
        return ("OPTIONAL" if ctx["has_dialogue"] else "NOT_APPLICABLE"), "optional captions for important non-speech cues"
    if fid == "hearing_accessibility":
        if not (ctx["has_audio"] or ctx["has_dialogue"]):
            return "NOT_APPLICABLE", "no meaningful audio cues detected"
        return "STRONGLY_RECOMMENDED", "game audio carries information"
    if fid == "speaker_names":
        return ("STRONGLY_RECOMMENDED" if ctx["has_voice"] else "OPTIONAL"), "multi-speaker / voiced dialogue"
    if fid in {"subtitle_size"} and not ctx["has_dialogue"]:
        return "NOT_APPLICABLE", "no subtitles"
    if fid == "subtitle_color_background":
        return ("OPTIONAL" if ctx["has_dialogue"] else "NOT_APPLICABLE"), "optional subtitle styling"
    if fid == "ui_language":
        if ctx["multi_language"] or ctx["localization_file_count"] > 1 or ctx["rtl_requested"]:
            return "REQUIRED", "multiple UI languages / localization resources present or requested"
        if genre == "unknown":
            return "NEEDS_USER_DECISION", "language targets are not defined"
        return "CONDITIONAL", "needed if more than one UI language is shipped"
    if fid in {"audio_language", "subtitle_language"}:
        if not ctx["has_dialogue"]:
            return "NOT_APPLICABLE", "no dialogue"
        if fid == "audio_language" and not ctx["has_voice"]:
            return "NOT_APPLICABLE", "no voiced dialogue"
        return ("STRONGLY_RECOMMENDED" if ctx["multi_language"] else "CONDITIONAL"), "only when multiple languages are offered"
    if fid == "dialogue_volume":
        if not ctx["has_voice"]:
            return ("OPTIONAL" if ctx["has_dialogue"] else "NOT_APPLICABLE"), "dialogue exists but is unvoiced" if ctx["has_dialogue"] else "no dialogue"
    if fid == "vibration":
        if not ctx["systems"]["controller_support"] and "console" not in platforms and "mobile" not in platforms:
            return "NOT_APPLICABLE", "no controller/haptic device support detected or requested for this target"
        return ("REQUIRED" if "console" in platforms else "OPTIONAL"), "controller/haptic support"
    if fid == "controller_support":
        if "console" in platforms:
            return "REQUIRED", "console targets require full controller support"
        if "pc" in platforms:
            return "STRONGLY_RECOMMENDED", "controller support strongly recommended on PC where relevant"
        return "OPTIONAL", "optional on mobile/web"
    if fid in {"controller_remap", "deadzone"}:
        if "console" in platforms:
            return ("REQUIRED" if fid == "controller_remap" else "STRONGLY_RECOMMENDED"), "console controller conventions"
        if not (ctx["systems"]["controller_support"] or _applicability(FEATURE_BY_ID["controller_support"], ctx)[0] != "NOT_APPLICABLE"):
            return "NOT_APPLICABLE", "no controller support"
        return "STRONGLY_RECOMMENDED", "controller support"
    if fid == "keyboard_remap":
        return "STRONGLY_RECOMMENDED", "recommended for PC keyboard input"
    if fid in {"mobile_performance_settings", "orientation_handling"}:
        if "mobile" not in platforms:
            return "NOT_APPLICABLE", "mobile-only capability"
        return ("REQUIRED" if fid == "touch_controls" else "STRONGLY_RECOMMENDED"), "mobile target"
    if fid == "touch_controls":
        return "REQUIRED", "mobile target requires touch controls"
    if fid == "keyboard_mouse_support":
        return "REQUIRED", "PC target"
    if fid == "fov":
        return ("STRONGLY_RECOMMENDED" if genre in {"action_adventure", "competitive_multiplayer"} else "OPTIONAL"), "3D camera game"
    if fid == "save_load_system":
        if genre in {"roguelike", "competitive_multiplayer", "casual"}:
            return "NOT_APPLICABLE", f"'{genre}' uses its own progression model; classic save/load is design-dependent (see run/meta progression and save slots)"
        return "REQUIRED", "progress must persist"
    if fid in {"autosave", "save_slots", "checkpoint_system"}:
        return f["priority"], "save-related capability for this profile (design-dependent for roguelike/casual)"
    if fid == "difficulty_assistance" and genre == "competitive_multiplayer":
        return "CONDITIONAL", "only in single-player/offline modes if any; never alter competitive fairness"
    if fid == "leaderboards":
        return ("STRONGLY_RECOMMENDED" if genre == "competitive_multiplayer" else "OPTIONAL"), "score/competitive loop"
    if fid == "achievements":
        if "steam" in ctx["distribution"] or "console" in platforms:
            return "STRONGLY_RECOMMENDED", "platform achievements available on the target store"
        return "OPTIONAL", "platform dependent"
    if fid == "mod_support":
        if "pc" not in platforms:
            return "NOT_APPLICABLE", "mods are not supported on console/mobile/web targets"
        return "OPTIONAL", "PC only optional"
    if fid == "cloud_saves":
        if "pc" in platforms or "console" in platforms:
            return "OPTIONAL", "platform service dependent"
        return "NOT_APPLICABLE", "no cloud-save service on this target"
    if fid == "photo_mode":
        return "OPTIONAL", "optional for visually rich games"
    if fid == "crash_reporting":
        return "OPTIONAL", "optional; requires privacy notice"
    if f["engine_capability"]:
        supported, info = _engine_supports(ctx, f["engine_capability"])
        if not supported:
            return "NOT_APPLICABLE", f"not natively supported by {ctx['engine_name']}: {info}"
        # upscaling/frame generation also need a 3D-oriented profile & pc
        if not any(p in platforms for p in ("pc", "console")):
            return "NOT_APPLICABLE", "not applicable on this platform"
        if ctx["is_2d"] is True:
            return "NOT_APPLICABLE", "not applicable to a 2D game"
        if fid == "frame_generation":
            return "CONDITIONAL", f"conditional on {ctx['engine_name']} version + GPU support ({info})"
        return "CONDITIONAL", f"only when supported ({info})"
    if fid == "pause_speed_adjust":
        return "CONDITIONAL", "only where game design permits"
    if fid == "privacy_settings":
        return "STRONGLY_RECOMMENDED", "online product privacy controls"
    if fid == "account_management":
        return "OPTIONAL", "only when online accounts exist"
    if fid == "parental_controls":
        return "OPTIONAL", "optional for online/UGC"
    if fid == "anti_cheat":
        return "OPTIONAL", "competitive online design decision"
    if fid == "motor_accessibility":
        return ("STRONGLY_RECOMMENDED" if genre in {"action_adventure", "platformer", "competitive_multiplayer", "roguelike"} else "OPTIONAL"), "appropriate to input-heavy genres"
    if fid == "difficulty_assistance":
        return ("OPTIONAL" if genre in {"puzzle", "casual"} else "REQUIRED"), "accessibility expectation"
    if fid in {"flash_reduction", "high_contrast", "colorblind_modes", "adjustable_text_size"}:
        return "REQUIRED", "accessibility baseline"
    if fid == "camera_shake_reduction":
        return "STRONGLY_RECOMMENDED", "first/third-person camera motion"
    if f["priority"]:
        return f["priority"], "profile priority"
    return "OPTIONAL", "optional"


def detect_feature_implementation(f: dict[str, Any], code_text: str, ctx: dict[str, Any]) -> dict[str, Any]:
    logic_hit = bool(f["logic"] and re.search(f["logic"], code_text, re.I))
    ui_hit = bool(f["ui"] and re.search(f["ui"], code_text, re.I))
    if logic_hit:
        return {"implementation_status": "IMPLEMENTED_STATIC_ONLY", "ui_signal": ui_hit, "logic_signal": True, "note": "Static signal detected; NOT functionally verified until real engine/runtime evidence is recorded."}
    if ui_hit:
        return {"implementation_status": "PARTIALLY_IMPLEMENTED", "ui_signal": True, "logic_signal": False, "note": "Menu/UI wording exists but no wired behavior was detected — a menu option alone is NOT implemented."}
    return {"implementation_status": "NOT_IMPLEMENTED", "ui_signal": False, "logic_signal": False, "note": "No static implementation signal found."}


def _verification_path(project: Path) -> Path:
    return safe_project_state_path(project, "gpci", "verification-log.json")


def load_verifications(project: str | Path) -> dict[str, dict[str, Any]]:
    store = read_json(_verification_path(Path(project)), {"schema": "gpci-verification-log/v1", "entries": []}) or {"entries": []}
    latest: dict[str, dict[str, Any]] = {}
    for entry in store.get("entries", []):
        if isinstance(entry, dict) and entry.get("feature_id"):
            latest[entry["feature_id"]] = entry
    return latest


def build_matrix(ctx: dict[str, Any], code_text: str, verifications: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    verifications = verifications or {}
    rows: list[dict[str, Any]] = []
    for idx, f in enumerate(FEATURES, start=1):
        prio, reason = _applicability(f, ctx)
        deps = list(f["deps"])
        missing_deps = [d for d in deps if not ctx["systems"].get(d)]
        det = detect_feature_implementation(f, code_text, ctx)
        impl = det["implementation_status"]
        if prio in {"NOT_APPLICABLE", "NEEDS_USER_DECISION"}:
            impl = "NOT_APPLICABLE" if prio == "NOT_APPLICABLE" else "NOT_IMPLEMENTED"
            deps = []
            missing_deps = []
        verified = verifications.get(f["id"]) if prio not in {"NOT_APPLICABLE", "NEEDS_USER_DECISION"} else None
        if verified and verified.get("verdict") == "verified" and verified.get("passed") is True and verified.get("evidence"):
            product_status = "VERIFIED"
            impl = "VERIFIED"
        elif prio == "NOT_APPLICABLE":
            product_status = "NOT_APPLICABLE"
        elif prio == "NEEDS_USER_DECISION":
            product_status = "NEEDS_USER_DECISION"
        elif impl == "IMPLEMENTED_STATIC_ONLY":
            product_status = "IMPLEMENTED"
        elif impl == "PARTIALLY_IMPLEMENTED":
            product_status = "PARTIALLY_IMPLEMENTED"
        elif verified and verified.get("passed") is False:
            product_status = "PARTIALLY_IMPLEMENTED" if impl != "NOT_IMPLEMENTED" else "NOT_IMPLEMENTED"
        elif missing_deps and prio in {"REQUIRED", "STRONGLY_RECOMMENDED", "PLATFORM_DEPENDENT"}:
            product_status = "BLOCKED"
        else:
            product_status = "DISCOVERED" if prio == "CONDITIONAL" and not missing_deps and impl == "NOT_IMPLEMENTED" and ctx["genre"] == "unknown" else "NOT_IMPLEMENTED"
        if verified and verified.get("verdict") == "failed":
            product_status = "BLOCKED" if impl == "NOT_IMPLEMENTED" else "PARTIALLY_IMPLEMENTED"
        verify_steps = list(f["verify"])
        if not verify_steps:
            verify_steps = [f"Locate the {f['name']} control in the running game and change it.", "Confirm the actual engine/audio/input/UI behavior changes (not just the displayed value).", "Restart and confirm persistence; test the recovery/reset path."]
        rows.append({
            "id": f"GP-{idx:02d}", "feature_id": f["id"], "name": f["name"], "category": f["category"], "dimension": f["dimension"],
            "dimension_label": DIM_LABEL.get(f["dimension"], f["dimension"]), "purpose": f["purpose"], "priority": prio, "priority_reason": reason,
            "partially_implemented": f["id"] == "save_slots" and impl == "PARTIALLY_IMPLEMENTED",
            "implementation_status": impl, "product_status": product_status,
            "ui_signal": det["ui_signal"], "logic_signal": det["logic_signal"], "detection_note": det["note"],
            "menu_only_suspected": det["ui_signal"] and not det["logic_signal"],
            "dependencies": deps, "missing_dependencies": missing_deps, "dependency_gap": bool(missing_deps),
            "verification_criteria": verify_steps,
            "verified_evidence": (verified or {}).get("evidence") if product_status == "VERIFIED" else None,
            "platform_limitations": ctx["platforms"] if f["platforms"] else [],
            "conditional_on": f["conditional_on"] or None,
            "blocked_reason": (f"missing dependency: {', '.join(missing_deps)}" if missing_deps and product_status == "BLOCKED" else None),
        })
    return rows


def _summarize(matrix: list[dict[str, Any]], ctx: dict[str, Any]) -> dict[str, Any]:
    def count(pred: Any) -> int:
        return sum(1 for r in matrix if pred(r))
    dims: dict[str, Any] = {}
    for dim, label in DIMENSIONS:
        rows = [r for r in matrix if r["dimension"] == dim]
        applicable = [r for r in rows if r["priority"] not in {"NOT_APPLICABLE", "NEEDS_USER_DECISION"}]
        dims[dim] = {
            "label": label,
            "applicable": len(applicable),
            "verified": sum(1 for r in applicable if r["product_status"] == "VERIFIED"),
            "implemented_unverified": sum(1 for r in applicable if r["product_status"] == "IMPLEMENTED"),
            "partial": sum(1 for r in applicable if r["product_status"] == "PARTIALLY_IMPLEMENTED"),
            "missing": sum(1 for r in applicable if r["product_status"] in {"NOT_IMPLEMENTED", "DISCOVERED"}),
            "blocked": sum(1 for r in applicable if r["product_status"] == "BLOCKED"),
            "needs_decision": sum(1 for r in rows if r["product_status"] == "NEEDS_USER_DECISION"),
            "not_applicable": sum(1 for r in rows if r["priority"] == "NOT_APPLICABLE"),
            "verified_features": [r["feature_id"] for r in applicable if r["product_status"] == "VERIFIED"],
            "missing_required": [r["feature_id"] for r in applicable if r["priority"] in {"REQUIRED", "STRONGLY_RECOMMENDED"} and r["product_status"] in {"NOT_IMPLEMENTED", "PARTIALLY_IMPLEMENTED", "BLOCKED"}],
        }
    return {
        "dimensions": dims,
        "overall_percentage": None,
        "no_single_score_note": "Completeness is reported per dimension only; NO single arbitrary completeness percentage is produced. Implemented-but-unverified features are never counted as verified.",
        "counts": {
            "total_features": len(matrix),
            "applicable": count(lambda r: r["priority"] not in {"NOT_APPLICABLE", "NEEDS_USER_DECISION"}),
            "required": count(lambda r: r["priority"] == "REQUIRED"),
            "strongly_recommended": count(lambda r: r["priority"] == "STRONGLY_RECOMMENDED"),
            "optional": count(lambda r: r["priority"] == "OPTIONAL"),
            "conditional": count(lambda r: r["priority"] in {"CONDITIONAL", "PLATFORM_DEPENDENT"}),
            "not_applicable": count(lambda r: r["priority"] == "NOT_APPLICABLE"),
            "needs_user_decision": count(lambda r: r["priority"] == "NEEDS_USER_DECISION"),
            "implemented_static": count(lambda r: r["product_status"] == "IMPLEMENTED"),
            "verified": count(lambda r: r["product_status"] == "VERIFIED"),
            "partial_or_menu_only": count(lambda r: r["product_status"] == "PARTIALLY_IMPLEMENTED"),
            "missing": count(lambda r: r["product_status"] in {"NOT_IMPLEMENTED", "DISCOVERED"}),
            "blocked": count(lambda r: r["product_status"] == "BLOCKED"),
        },
        "unverified_assumptions": ctx.get("assumptions", []),
        "functional_verification_status": "not_performed" if not any(r["product_status"] == "VERIFIED" for r in matrix) else "partially_recorded_with_evidence",
    }


def dependency_analysis(matrix: list[dict[str, Any]], ctx: dict[str, Any]) -> dict[str, Any]:
    systems = ctx["systems"]
    needed_by: dict[str, list[str]] = {}
    for r in matrix:
        for d in r.get("dependencies", []):
            needed_by.setdefault(d, []).append(r["feature_id"])
    gaps = []
    labels = {
        "settings_framework": "Settings menu/framework", "audio_bus_system": "Categorized audio buses", "dialogue_or_caption_system": "Dialogue/caption system",
        "display_api": "Display/window API integration", "persistent_save_system": "Persistent save/load system", "input_action_system": "Input action map / bindings",
        "localization_system": "Localization architecture (translation resources + locale switching)", "controller_support": "Controller input support", "multiplayer_network": "Multiplayer networking layer",
    }
    for dep, features in sorted(needed_by.items()):
        if not systems.get(dep):
            gaps.append({
                "subsystem": dep, "label": labels.get(dep, dep), "present": False, "needed_by": features,
                "why": f"{len(features)} feature(s) depend on {labels.get(dep, dep)}; adding a settings/menu option before the subsystem exists would create a fake control.",
                "proposed_sequence": [f"Implement/verify the {labels.get(dep, dep)} first (real behavior + tests).", "Then wire the dependent features to it.", "Finally record functional evidence in `gpci verify` so they move from IMPLEMENTED to VERIFIED."],
            })
    present = sorted(d for d in needed_by if systems.get(d))
    return {
        "ok": True, "domain": "GPCI", "systems": systems, "needed_subsystems": sorted(needed_by), "present_subsystems": present,
        "missing_subsystems": [g["subsystem"] for g in gaps], "dependency_gaps": gaps,
        "rule": "Never generate a superficial settings menu before the underlying subsystem is verified; missing dependencies are reported with an implementation sequence.",
    }


def feature_discovery(ctx: dict[str, Any]) -> dict[str, Any]:
    genre = ctx["genre"]
    expected = GENRE_FEATURE_HINTS.get(genre, [])
    missing_pseudo = [d for d in DESIGN_CONDITIONAL if d["genre"] == genre]
    genre_specific: list[dict[str, Any]] = []
    for fid in expected:
        if fid in FEATURE_BY_ID:
            genre_specific.append({"id": fid, "name": FEATURE_BY_ID[fid]["name"], "purpose": FEATURE_BY_ID[fid]["purpose"], "verify": FEATURE_BY_ID[fid]["verify"]})
        else:
            pseudo = next((d for d in missing_pseudo if d["id"] == fid), None)
            if pseudo:
                genre_specific.append({"id": pseudo["id"], "name": pseudo["name"], "purpose": pseudo["purpose"], "verify": pseudo["verify"], "design_conditional": True})
    return {
        "genre": genre, "genre_label": GENRE_LABEL.get(genre, genre), "genre_source": ctx["genre_source"],
        "discovery_source": "genre + platform + multiplayer + dialogue/voice + distribution profile (not a universal checklist)",
        "profile_summary": GENRE_DISCOVERY_BLURBS.get(genre, "Genre not detected yet: universal core/accessibility expectations are listed; confirm genre for full discovery."),
        "expected_features": genre_specific,
        "request": ctx["request"],
        "note": "Discovery lists conventions/expectations for this product profile; it never turns a popular feature into a mandatory global standard without relevance.",
    }


def validate_against_unknown_genre(ctx: dict[str, Any], matrix: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    if ctx["genre"] == "unknown":
        out.append("Genre unknown: confirm genre so genre-dependent requirements (camera, difficulty, save model, FOV, leaderboards) can be decided instead of guessed.")
    if ctx["platform_source"] == "assumed_default_pc":
        out.append("Platforms were not stated/exported: PC was assumed. Confirm real targets (console/mobile/web change the required matrix).")
    if ctx["multiplayer_source"] == "default_single_player_assumed":
        out.append("Multiplayer was not detected: if the game has online/co-op modes, declare it so network/lobby/reconnect/voice-chat requirements are added.")
    if ctx["dialogue_source"] == "not_detected":
        out.append("No dialogue system detected: dialogue subtitles/speaker names are NOT_APPLICABLE. If dialogue is planned, they become REQUIRED.")
    return out


def _matrix_md(ctx: dict[str, Any], matrix: list[dict[str, Any]], summary: dict[str, Any], deps_info: dict[str, Any]) -> str:
    lines = [
        f"# GAME_PRODUCT_REQUIREMENTS — {ctx['project_name']}", "",
        f"_Generated: {now()} · schema gpci-product-requirements/v1 · GPCI (NF-23) · static analysis + owner-declared context_", "",
        "## 1. Game identity & discovery", "",
        f"- **Engine:** {ctx['engine_name']} {ctx.get('engine_version', '')} (confidence: {ctx['engine_confidence']})",
        f"- **Genre / subgenre:** {ctx['genre_label']} (source: {ctx['genre_source']})",
        f"- **Target platforms:** {', '.join(ctx['platforms'])} (source: {ctx['platform_source']})",
        f"- **Players:** {'multiplayer/online' if ctx['multiplayer'] else 'single-player/offline'} (source: {ctx['multiplayer_source']})",
        f"- **Dialogue system:** {'yes' if ctx['has_dialogue'] else 'no'} ({ctx['dialogue_source']}) · **Voiced dialogue:** {'yes' if ctx['has_voice'] else 'no'}",
        f"- **Languages / localization:** {', '.join(ctx['languages']) if ctx['languages'] else 'not specified'} · multi-language: {ctx['multi_language']} · RTL requested: {ctx['rtl_requested']}",
        f"- **Distribution:** {', '.join(ctx['distribution']) if ctx['distribution'] else 'not specified'} · **Audience:** {ctx['audience']}",
        f"- **2D/3D:** {'2D' if ctx['is_2d'] is True else ('3D' if ctx['is_2d'] is False else 'unknown')}", "",
        "### Product assumptions (unverified)", "",
    ]
    lines += [f"- {a}" for a in (ctx["assumptions"] or ["None — all key context came from the request or repository."])]
    lines += ["", "### Open product decisions", ""] + ([f"- {q}" for q in validate_against_unknown_genre(ctx, matrix)] or ["- None"])
    lines += ["", "## 2. Completeness assessment (per dimension — no single arbitrary percentage)", "", "| Dimension | Applicable | Verified | Implemented (unverified) | Partial/menu-only | Missing | Blocked | Needs decision | N/A |", "|---|---|---|---|---|---|---|---|---|"]
    for info in summary["dimensions"].values():
        lines.append(f"| {info['label']} | {info['applicable']} | {info['verified']} | {info['implemented_unverified']} | {info['partial']} | {info['missing']} | {info['blocked']} | {info['needs_decision']} | {info['not_applicable']} |")
    lines += ["", f"> {summary['no_single_score_note']}", "", "**Inventory status counts:** " + ", ".join(f"{k}={v}" for k, v in summary["counts"].items()), "", "> A menu option alone is NOT implemented. Static code signals are IMPLEMENTED (unverified) until functional evidence is recorded via `neuroforge gpci verify`.", "", "## 3. Feature requirement matrix", "", "| ID | Feature | Dimension | Priority | Status | Deps / gap | Verification criteria |", "|---|---|---|---|---|---|---|"]
    for r in matrix:
        dep_txt = ", ".join(r["dependencies"]) or "—"
        if r["missing_dependencies"]:
            dep_txt += f" (missing: {', '.join(r['missing_dependencies'])})"
        crit = " ".join(r["verification_criteria"])[:260].replace("|", "\\|")
        lines.append(f"| {r['id']} | {r['name']}<br><sub>{r['purpose']}</sub> | {r['dimension_label']} | {r['priority']} | {r['product_status']}{' · menu-only suspected' if r['menu_only_suspected'] else ''} | {dep_txt} | {crit} |")
    lines += ["", "## 4. Excluded / not-applicable features (and why)", ""]
    excluded = [r for r in matrix if r["priority"] == "NOT_APPLICABLE"]
    if excluded:
        for r in excluded:
            lines.append(f"- **{r['name']}** ({r['feature_id']}): {r['priority_reason']}")
    else:
        lines.append("- None")
    lines += ["", "## 5. Excluded/not-applicable features do NOT reduce readiness. Required items with missing dependencies are BLOCKED, not silently skipped.", "", "## 6. Feature dependency plan", ""]
    if deps_info["dependency_gaps"]:
        for g in deps_info["dependency_gaps"]:
            lines.append(f"- **{g['label']}** (`{g['subsystem']}`) — needed by: {', '.join(g['needed_by'])}. {g['why']} Sequence: " + " → ".join(g["proposed_sequence"]))
    else:
        lines.append("- All required subsystems detected statically. (Still verify functionally.)")
    lines += ["", "## 7. Verification protocol (implemented ≠ verified)", "",
        "- `neuroforge gpci verify --feature <id> --evidence \"<what was actually run/observed>\" --method engine_run|integration_test|manual_evidence|screenshot --passed` records functional evidence.",
        "- Evidence must describe real engine/runtime behavior (e.g. resolution actually changed, subtitles disappeared, volume affected real bus).",
        "- Without evidence, static detection stays IMPLEMENTED (unverified); a menu label alone stays PARTIALLY_IMPLEMENTED / menu-only suspected.",
        "- Platform store requirements and accessibility guidance are referenced as expectations, never as fabricated certification/legal compliance.", ""]
    return "\n".join(lines)


def run_gpci(project_path: str | Path, request: str = "", *, mode: str = "run", genre: str | None = None, platforms: list[str] | None = None, multiplayer: bool | None = None, has_dialogue: bool | None = None, has_voice: bool | None = None, languages: list[str] | None = None, distribution: list[str] | None = None, is_2d: bool | None = None, feature: str = "", evidence: str = "", method: str = "manual_evidence", passed: bool = False, notes: str = "", output_dir: str | Path | None = None, auto_verify_from_static: bool = False) -> dict[str, Any]:
    project = Path(project_path).expanduser().resolve()
    if not project.is_dir():
        raise FileNotFoundError(f"Project directory not found: {project}")
    mode = mode if mode in GPCI_MODES else "run"
    if auto_verify_from_static:
        return {"ok": False, "domain": "GPCI", "error": "Static code signals can never be auto-verified; functional evidence is required."}
    if mode == "verify":
        return {**record_verification(project, feature, evidence=evidence, method=method, passed=passed, notes=notes), "mode": "verify"}

    ctx = discover_product(project, request)
    # explicit owner overrides (recorded as overrides, never hidden)
    overrides: list[str] = []
    if genre:
        g = genre.strip().lower()
        if g in GENRE_LABEL:
            ctx["genre"], ctx["genre_source"] = g, "owner_override"
            ctx["genre_label"] = GENRE_LABEL[g]
            ctx["assumptions"] = [a for a in ctx["assumptions"] if not a.startswith("genre_unknown")]
            if g == "competitive_multiplayer":
                ctx["multiplayer"] = True
            overrides.append(f"genre={g}")
    if platforms:
        ctx["platforms"] = _norm_platforms(platforms) or ctx["platforms"]
        ctx["platform_source"] = "owner_override"
        ctx["assumptions"] = [a for a in ctx["assumptions"] if not a.startswith("platform_assumed_pc")]
        overrides.append(f"platforms={','.join(ctx['platforms'])}")
    if multiplayer is not None:
        ctx["multiplayer"], ctx["multiplayer_source"] = bool(multiplayer), "owner_override"
        ctx["assumptions"] = [a for a in ctx["assumptions"] if not a.startswith("single_player_assumed")]
        overrides.append(f"multiplayer={bool(multiplayer)}")
    if has_dialogue is not None:
        ctx["has_dialogue"], ctx["dialogue_source"] = bool(has_dialogue), "owner_override"
        if not has_dialogue:
            ctx["has_voice"] = False
        ctx["assumptions"] = [a for a in ctx["assumptions"] if not a.startswith("dialogue_not_detected")]
        overrides.append(f"has_dialogue={bool(has_dialogue)}")
    if has_voice is not None:
        ctx["has_voice"], overrides = bool(has_voice), overrides + [f"has_voice={bool(has_voice)}"]
        if has_voice:
            ctx["has_dialogue"] = True
    if languages is not None:
        ctx["languages"] = list(languages)
        ctx["multi_language"] = len(languages) > 1
        ctx["rtl_requested"] = any(c in {"fa", "ar", "he", "ur"} for c in languages)
        overrides.append(f"languages={','.join(languages)}")
    if distribution is not None:
        ctx["distribution"] = list(distribution)
        overrides.append(f"distribution={','.join(distribution)}")
    if is_2d is not None:
        ctx["is_2d"] = bool(is_2d)
        overrides.append(f"is_2d={bool(is_2d)}")
    ctx["overrides"] = overrides

    if mode == "discover":
        return {**ctx, "mode": mode}
    if mode == "features":
        return {"ok": True, "domain": "GPCI", "mode": mode, "context": {k: ctx[k] for k in ("genre", "genre_label", "platforms", "multiplayer", "has_dialogue", "has_voice", "languages")}, **feature_discovery(ctx), "feature_profiles": [{"id": f["id"], "name": f["name"], "category": f["category"], "dimension": f["dimension"], "default_priority": f["priority"]} for f in FEATURES]}

    code_text, _names = _project_text(project)
    verifications = load_verifications(project)
    matrix = build_matrix(ctx, code_text, verifications)
    if mode == "dependencies":
        return {"ok": True, "domain": "GPCI", "mode": mode, **dependency_analysis(matrix, ctx), "missing_dependency_features": [r["feature_id"] for r in matrix if r["missing_dependencies"]]}

    summary = _summarize(matrix, ctx)
    deps_info = dependency_analysis(matrix, ctx)
    discovery = feature_discovery(ctx)
    out_dir = Path(output_dir).expanduser().resolve() if output_dir else safe_project_state_path(project, "gpci")
    out_dir.mkdir(parents=True, exist_ok=True)
    md = _matrix_md(ctx, matrix, summary, deps_info)
    safe_neuroforge_path(out_dir / "GAME_PRODUCT_REQUIREMENTS.md").write_text(md + "\n", encoding="utf-8")
    payload = {
        "ok": True, "domain": "GPCI", "mode": mode, "project": str(project), "project_name": ctx["project_name"], "generated_at": now(),
        "context": {k: ctx[k] for k in ("engine", "engine_name", "engine_version", "engine_confidence", "genre", "genre_label", "genre_source", "platforms", "platform_source", "multiplayer", "multiplayer_source", "has_dialogue", "dialogue_source", "has_voice", "has_audio", "languages", "multi_language", "rtl_requested", "distribution", "audience", "is_2d", "systems", "assumptions", "open_questions", "evidence", "overrides", "discovery_method")},
        "assumptions": ctx["assumptions"], "open_questions": validate_against_unknown_genre(ctx, matrix),
        "feature_discovery": discovery, "matrix": matrix, "assessment": summary, "dependencies": deps_info,
        "functional_verification": summary["functional_verification_status"],
        "source_modified": False,
        "artifacts": {"directory": str(out_dir), "requirements_md": str(out_dir / "GAME_PRODUCT_REQUIREMENTS.md"), "requirements_json": str(out_dir / "GAME_PRODUCT_REQUIREMENTS.json")},
        "limitations": [
            "Static detection is heuristic: implemented signals are unverified until functional evidence is recorded.",
            "Platform/store/certification requirements are product expectations here, not a legal compliance claim or a substitute for official storefront certifications.",
            "No built-in game-engine execution: functional verification evidence is supplied by the host AI/owner running the game.",
        ],
        "note": "GPCI complements GVEI (game visuals) and PXI/CEI/DSR; it owns product completeness, standard player-facing features, accessibility, settings and release-readiness evidence. It never silently adds online/account/monetization features or changes game design.",
    }
    write_json(out_dir / "GAME_PRODUCT_REQUIREMENTS.json", payload)
    if mode == "assess":
        return {"ok": True, "domain": "GPCI", "mode": mode, "assessment": summary, "dependencies": deps_info, "artifacts": payload["artifacts"], "functional_verification": payload["functional_verification"], "limitations": payload["limitations"], "note": payload["note"]}
    if mode == "requirements":
        return {**payload, "mode": mode}
    return payload


def record_verification(project: str | Path, feature: str, *, evidence: str, method: str = "manual_evidence", passed: bool = False, notes: str = "") -> dict[str, Any]:
    project = Path(project).expanduser().resolve()
    fid = str(feature or "").strip()
    if fid not in FEATURE_BY_ID:
        return {"ok": False, "domain": "GPCI", "error": f"Unknown feature '{fid}'. Use a feature_id from the requirement matrix."}
    ev = str(evidence or "").strip()
    methods = {"engine_run", "integration_test", "manual_evidence", "screenshot", "test"}
    method = method if method in methods else "manual_evidence"
    if not ev:
        return {"ok": False, "domain": "GPCI", "functional_verification": "not_performed", "error": "Functional evidence is required (what was actually run/observed). A feature is never marked VERIFIED without evidence."}
    entry = {"feature_id": fid, "feature_name": FEATURE_BY_ID[fid]["name"], "verdict": "verified" if passed else "failed", "passed": bool(passed), "evidence": clip(ev, 800), "method": method, "notes": clip(str(notes or ""), 400), "at": now(), "honesty": "Only actual runtime/engine/integration/manual evidence counts; static code presence is never verification."}
    path = _verification_path(project)
    store = read_json(path, {"schema": "gpci-verification-log/v1", "entries": []}) or {"schema": "gpci-verification-log/v1", "entries": []}
    store.setdefault("entries", []).append(entry)
    write_json(path, store)
    return {"ok": True, "domain": "GPCI", "feature_id": fid, "functional_verification": "verified" if passed else "failed", "entry": entry, "log": str(path), "next_step": ("Feature moved to VERIFIED; re-run `gpci assess` so the dimension counts update." if passed else "Keep as PARTIALLY_IMPLEMENTED/BLOCKED and fix the failure; record new evidence after the fix.")}


def planner_advice(project: str | Path, request: str, *, scanned: dict[str, Any] | None = None) -> dict[str, Any]:
    text = str(request or "").lower()
    project_obj = Path(project).expanduser().resolve()
    engine = gvei.detect_engine(project_obj) if project_obj.is_dir() else {"engine": "unknown", "engine_name": "Unknown"}
    game_hint = engine["engine"] != "unknown" or any(k in text for k in ("بازی", "game", "godot", "unreal", "unity", "steam", "پلتفرمر", "راگ‌لایک", "پازل", "fps"))
    product_hint = any(k in text for k in ("تنظیمات", "settings", "زیرنویس", "subtitle", "دسترسی", "accessib", "رزولوشن", "resolution", "کنترلر", "controller", "کیبورد", "remap", "ذخیره", "save", "پخش", "release", "استیم", "steam", "کامل", "complete", "استاندارد", "منو", "menu", "صدا", "volume", "زبان", "language", "ریمپ", "دکمه", "pause", "توقف"))
    non_game = bool(re.search(r"(?i)((لوژیک|منطق|الگوریتم|باگ|کرش|دیتابیس|احراز هویت|auth|save system code|multiplayer logic).{0,25}(بازی|game)?)", text)) and not product_hint
    code_fix = bool(re.search(r"(?i)(باگ|bug|debug|رفع\s*خطا|درست\s*کن).{0,30}(کد|code|gdscript|script|تابع|function|منطق|logic)|(کد|code|gdscript|script).{0,20}(باگ|bug)", text))
    apply = bool(game_hint and product_hint and not non_game and not code_fix)
    if not code_fix and not product_hint and engine["engine"] != "unknown" and any(k in text for k in ("بازی بساز", "بازی جدید", "بازی در سبک", "make a game", "build a game", "بازی موبایل", "بازی رومیزی")):
        apply = True
    hits = [k for k in ("تنظیمات", "زیرنویس", "subtitle", "دسترسی", "accessib", "رزولوشن", "resolution", "کنترلر", "controller", "remap", "ذخیره", "save", "steam", "استیم", "کامل", "complete", "استاندارد", "منو", "menu", "صدا", "volume", "زبان", "language", "pause", "توقف", "game", "بازی", "pc", "موبایل", "mobile", "console", "کنسول") if k in text]
    return {
        "available": True, "domain": "GPCI", "apply": apply, "engine": engine["engine"], "engine_name": engine["engine_name"],
        "triggers": hits[:12], "route_card": "22_game_product_completeness_intelligence/CONTEXT.md",
        "command": "neuroforge gpci run --project <path> --request <request> --json",
        "rule": "Do not build a universal checklist or a fake settings menu: discover genre/platform/audience/dialogue/multiplayer context, mark irrelevant features NOT_APPLICABLE, check subsystem dependencies first, and never call a feature verified because a menu label exists.",
        "when_not": "Pure gameplay-logic debugging, save-system code fixes or GVEI visual-quality tasks (use GVEI for graphics/reference/lighting/materials).",
    }


def acceptance_criteria() -> list[str]:
    return [
        "GPCI discovers game identity (genre, platforms, multiplayer, dialogue/voice, languages, distribution) from the request and repository first, and records assumptions instead of inventing facts.",
        "Feature applicability is genre/platform/context aware: single-player games do not receive multiplayer requirements; mobile games do not receive PC resolution settings; no-dialogue games do not require dialogue subtitles; voice-less games do not get audio-language selection; NOT_APPLICABLE features do not reduce readiness and are listed with reasons.",
        "A menu option alone is never implemented: UI-only signals are PARTIALLY_IMPLEMENTED (menu-only suspected), static logic is IMPLEMENTED (unverified), and VERIFIED requires recorded functional evidence.",
        "Dependencies are checked before settings; missing subsystems are BLOCKED with an implementation sequence.",
        "Engine-unsupported capabilities (e.g. native frame generation in Godot) are NOT_APPLICABLE rather than offered as available.",
        "GAME_PRODUCT_REQUIREMENTS.md/json is generated/updated and assessments are multi-dimensional with no single arbitrary percentage.",
        "GPCI integrates with GVEI/PXI/CEI/DSI/PESM/AEAF/ERE via planner advice and NF-23 route, never duplicating GVEI visual work or silently adding online/account/monetization features.",
    ]


__all__ = ["DIMENSIONS", "FEATURES", "FEATURE_BY_ID", "GENRES", "GPCI_MODES", "PLATFORMS", "acceptance_criteria", "build_matrix", "dependency_analysis", "detect_feature_implementation", "discover_product", "feature_discovery", "load_verifications", "planner_advice", "record_verification", "run_gpci"]
