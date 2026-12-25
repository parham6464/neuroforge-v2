# Playbook: Creative Studio through CSAE
1. Run `neuroforge csae map` and `neuroforge cei studio`; merge `creative.*` fields into the CSAE configuration schema (change_class=content, lifecycle draft/preview/publish/version/rollback).
2. CSAE owns permissions (content_manager/owner for themes/events/campaigns), audit log, versioning and persistence. CEI only defines safe creative controls and limits.
3. Expose preview modes: desktop/tablet/mobile, draft theme, simulated scheduled time, conflict/fallback explanation.
4. Enforce forbidden controls: no arbitrary CSS/JS/HTML/templates, no fake timers, no autoplay sound, no auto-activation of cultural/religious occasions.
5. Verify with admin E2E: role restrictions, schedule/expiry fallback, rollback, audit entries, reduced-motion behavior.
