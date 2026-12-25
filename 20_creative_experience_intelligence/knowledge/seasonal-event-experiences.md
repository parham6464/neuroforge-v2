# Seasonal & Event Experience Intelligence
Products can feel alive by adapting presentation to seasons, occasions, campaigns and events — deliberately and reversibly.
Categories: seasonal (spring/summer/autumn/winter), cultural/regional (Nowruz, Yalda, Ramadan/Eid, Christmas, Lunar New Year, local holidays), commercial (Black Friday, product launches, anniversaries, new collections), custom owner-created events.
Event definition: id, name, description, start/end (ISO local datetime), IANA timezone, target pages/sections, theme, visual assets, content changes, promotional elements, interactive components (countdown/ribbon), priority, status, recurrence, date_mode, requires_owner_approval.
Rules:
- Never assume a holiday is relevant to every product/audience; region-aware defaults keep non-selected events disabled.
- Cultural/religious events require owner opt-in; lunar and solar-Hijri dates require annual confirmation (date windows are placeholders until confirmed).
- Overlap: deterministic winner (highest priority → later start → id) with conflicts reported; no random flicker.
- Fallback: if no valid enabled event is active or an event expires/is invalid, return to brand default theme — an expired event must never leave inconsistent styles.
- Time-limited promotions must use real configured end times; no fabricated countdowns or scarcity.
- Lifecycle with CSAE: draft → preview → approval → schedule → active → monitor → expire/deactivate → archive → restore.
