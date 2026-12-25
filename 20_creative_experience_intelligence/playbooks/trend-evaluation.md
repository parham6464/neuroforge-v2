# Playbook: Trend Evaluation
1. Collect candidate trends with sources (official docs/design systems/release notes/research). Record them in `neuroforge knowledge` with URL, date, version, limitations.
2. Run `neuroforge cei trends --trends <json> --json`; items without source evidence are `missing_source_evidence` (at most monitor), never adopted as facts.
3. Review factors (business value, audience, brand fit, accessibility, performance, cost) and risk flags (scroll-jacking, autoplay, heavy 3D, dark patterns).
4. Pilot promising trends behind a flag in one page; measure task success, Core Web Vitals and accessibility before expanding.
5. Document rejected trends and reasons; revisit when evidence changes.
