# Design Diversity & Distinctiveness (No Generic AI Templates)
NeuroForge must not produce the same purple-gradient/rounded-card/centered-hero front-end for every business. CEI includes a Design Diversity Engine that explores multiple distinct art directions before implementation.

## Library of directions (adapt, don't copy-paste)
- Editorial Luxury — asymmetric editorial split, large photography, serif display + clean sans, small radius, minimal motion (luxury ecommerce, fine dining, premium corporate).
- Minimal Architectural — 12-column discipline, paper+ink+one warm accent, typography-led hierarchy, calm surfaces (SaaS, corporate, fintech).
- Immersive Storytelling — full-bleed visual chapters, layered imagery, muted ambient video, static fallbacks under reduced-motion (restaurant, ecommerce, brand stories).
- Playful Energetic — sticker-like blocks, bold rounded display, celebratory micro-moments, high contrast (education, casual food, youth brands).
- Data-Dense Precision — compact toolbars, tabular numerals, split panes, sparklines, monospace accents, non-color-only status cues (fintech, SaaS, ops tools).
- Warm Craft — earthy palette, art-directed food/material photography, organic frames, humanist sans + short accents (cafes, artisanal restaurants, heritage brands).

## Process
1. `neuroforge cei directions --project P --request "..." --json` profiles the product category/audience/brand, scores directions by category fit + request keywords, returns the top distinct directions (different layout + palette families) and a recommended direction for the owner to confirm.
2. Pick one direction explicitly; document why. Diversity is not forced: a simple conventional design can be the right answer when it genuinely fits.
3. Implement with that direction's tokens, layout archetype, typography, imagery and signature components. Do not mix unrelated directions in one product.
4. `design_diversity_audit` computes a static design fingerprint (palette families via HSL, layout style, typography style, gradient/card density) and generic AI tells (purple/indigo + gradients, uniform rounded cards + repeated 3-col grids, centered hero without asymmetry, gradient overuse). It compares against previously delivered fingerprints (history) and flags overlap risk.
5. Always mark visual verification as `not_performed` in static reports: true distinctiveness and beauty require real browser screenshots on desktop/mobile, PXI usability review and owner/brand judgment.

## Anti-generic guardrails
Avoid reusing the same hero layout, palette family, font pairing, card shape and motion level across unrelated projects. Avoid decorative 3D blobs unrelated to the business. Never sacrifice accessibility, readability, performance or brand consistency for novelty. Keep evidence honest: a static fingerprint is a warning signal, not a visual verdict.
