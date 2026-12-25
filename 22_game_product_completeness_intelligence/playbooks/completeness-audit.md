# Playbook: Game Completeness Audit
1. `neuroforge gpci discover --project <path> --request "<request>" --json` — confirm genre, platforms, multiplayer, dialogue/voice, languages, distribution; correct wrong assumptions with owner overrides.
2. `neuroforge gpci features` — review genre expectations and design-conditional items (e.g. roguelike run/meta progression).
3. `neuroforge gpci requirements` — read `.neuroforge/gpci/GAME_PRODUCT_REQUIREMENTS.md`: priorities, NOT_APPLICABLE reasons, missing required/strongly-recommended features, dependencies.
4. Fix dependency gaps first (audio buses, dialogue system, input actions, localization, save system) — never ship fake toggles.
5. Implement highest-priority missing features in small reversible steps; mark implemented only when wired to real behavior.
6. Run the game/engine and record evidence for each feature with `gpci verify`. Re-run `gpci assess`.
7. Report remaining partial/blocked/unverified items honestly.
