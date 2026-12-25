# Functional Verification (Implemented ≠ Verified)
Existence of a menu option is never implementation. Statuses: DISCOVERED → NOT_IMPLEMENTED → IMPLEMENTED (static signal, unverified) → VERIFIED (recorded functional evidence); PARTIALLY_IMPLEMENTED (UI-only/menu-only suspected or partial); BLOCKED (missing dependency or failed verification); NOT_APPLICABLE; NEEDS_USER_DECISION.
Functional evidence examples:
- Resolution: only device-reported modes listed; selecting a mode changes actual rendering/display; unusable modes revert safely; persists after restart; works on target platforms.
- Subtitles: appear when enabled, disappear when disabled, language/size/color apply, speaker identification works when supported, timing/wrapping OK, UI scaling doesn't break layout.
- Audio: sliders affect actual buses independently; mute/unmute; persists; device loss recovered.
- Input: remapped inputs affect real gameplay, conflicts handled, controller recognized, settings persist, defaults restorable.
- Save: save/load/autosave behavior, existing saves preserved, corrupt data handled safely, overwrite confirmation.
Record via `gpci verify --feature <id> --evidence "<what was run/observed>" --method engine_run|integration_test|manual_evidence|screenshot --passed`. Without evidence → never verified. If the engine can't be executed here, say so explicitly as a limitation; do not replace real validation with mocked claims. Static tests cannot prove a visual/audio/input behavior.
