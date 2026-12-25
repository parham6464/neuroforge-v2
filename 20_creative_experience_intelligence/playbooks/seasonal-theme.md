# Playbook: Seasonal Theme Delivery
1. Choose/extend a preset with `neuroforge cei themes --json`; never create arbitrary CSS from customers.
2. Validate contrast (≥4.5:1), safe token formats, font allowlist and reduced-motion guard.
3. Implement theme switching via `data-cei-theme` CSS custom properties; components consume semantic tokens only.
4. Create an event definition with start/end, timezone, priority, pages/sections, theme id; set status draft and requires_owner_approval for cultural occasions.
5. Test schedule resolution with `neuroforge cei schedule --now <ISO> --events <json>`: overlaps, priorities, expiry and fallback to brand_default.
6. Confirm owner opt-in and exact dates (Nowruz/Yalda/Ramadan); preview desktop/mobile; publish/schedule via CSAE lifecycle; verify in browser.
