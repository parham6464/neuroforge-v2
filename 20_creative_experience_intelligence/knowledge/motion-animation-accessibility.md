# Motion, Animation & Accessibility
Motion is intentional feedback and hierarchy — not decoration by default.
Purposes: entrance/reveal, state transition, interaction feedback, loading indicator, success celebration, subtle ambient/decorative motion for seasonal experiences.
Guidelines: interactive feedback ≤ ~200–250ms; avoid blocking content on JS animations (content visible without animation); prefer `transform`/`opacity`; avoid animating layout (width/height/top/left) to prevent reflow/CLS; motion hierarchy (one focal motion at a time); no scroll-jacking.
Mandatory accessibility: honor `prefers-reduced-motion: reduce` by disabling/shortening decorative animations and transitions; pause off-screen/ambient loops; no flashing >3 times/sec; no autoplay video with sound; keyboard users can complete every interaction without animation; focus visible; color is not the sole status indicator.
Performance: lightweight CSS transitions/keyframes; avoid heavy animation libraries/WebGL for simple effects; test low-end mobile, battery/memory; lazy-init heavy effects only when visible/opted in.
Theme validation warns when decorative/expressive motion is enabled and requires the reduced-motion guard in generated CSS.
