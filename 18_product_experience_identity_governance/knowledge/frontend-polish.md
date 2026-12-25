# Frontend & Interface Polish
Detect and remediate unfinished artifacts systematically, without redesigning a functioning interface just to demonstrate a tool.
- Framework boilerplate, starter logos, default counters, "edit src/App" instructions.
- Placeholder text, empty links (href="#"), native alert() dialogs where a designed toast/inline message fits.
- Lists rendered without a designed empty state; forms with no submit wiring; controls that look active but do nothing.
- Debug console logs, localhost URLs, hard-coded dev banners, TODO/FIXME in public bundles.
- Broken links/unimplemented routes; missing loading/error/retry states; inconsistent spacing/typography/color tokens.
- Missing image alt text, missing form labels, poor contrast, missing focus indicators, wrong lang/dir attributes.
- Responsive/mobile layout gaps: horizontal overflow, hidden primary actions, tiny touch targets.
- Accessibility baseline: semantic headings/landmarks, labels, keyboard operation, reduced-motion respect.
Respect the existing design system; do not add gratuitous gradients/cards/dashboards. Runtime visual/behavior claims require real browser verification, not static inference.
