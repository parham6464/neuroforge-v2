# Playbook: Pre-Release Product Check
1. Confirm target platforms and distribution (Steam/console/mobile/web) in discover; confirm genre and dialogue/voice.
2. Check Required + Strongly Recommended features are IMPLEMENTED/VERIFIED; BLOCKED items have dependency plans; PARTIALLY_IMPLEMENTED (menu-only) items are treated as missing.
3. Verify first-run experience: main menu, onboarding, pause, settings persistence, save/recovery, clear errors.
4. Verify accessibility baseline: text size, contrast, colorblind cues, subtitles (if dialogue), camera shake/flash reduction, remapping, difficulty/assist where appropriate.
5. Verify platform-specific: PC resolution/window/quality/input; mobile touch + orientation + perf/battery; console controller conventions and certification expectations (official checklists remain the source of truth).
6. Confirm no excluded feature silently reduces readiness and no unverified assumption (genre/platform/multiplayer/dialogue) remains unconfirmed for release.
7. Record verification evidence; any feature without real runtime evidence is reported as unverified, not done.
