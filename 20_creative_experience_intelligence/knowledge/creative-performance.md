# Creative Performance Engineering
Visual richness must not make the product unusable.
Image optimization: modern formats, responsive sizes, compression, width/height attributes/aspect ratio, preload only the LCP hero, lazy-load below the fold.
Video: short ambient loop if valuable, muted + playsinline + poster, no autoplay sound, pause off-screen, budget ≤ ~900KB for optional ambient clips, provide static fallback.
Animation efficiency: animate transform/opacity, CSS transitions for micro-feedback, pause off-screen ambient motion, respect prefers-reduced-motion, no heavy scroll/3D libraries for simple reveal effects.
Rendering: avoid layout thrash/CLS from theme switching (tokens are CSS variables), avoid large JS bundles; theme presets are tiny token maps.
Assets/caching: content-hash/immutable caching, CDN/edge where available, responsive variants.
Measure before claiming: Core Web Vitals, Lighthouse, low-end mobile/battery tests; static budgets are guardrails, not verification. Creative quality and technical quality are evaluated together.
