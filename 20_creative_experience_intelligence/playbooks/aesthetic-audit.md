# Playbook: Aesthetic Quality Audit
1. Run `neuroforge cei aesthetic --project <path> --json`; read static findings (palette size, fonts, radii, gradients/glass, spacing, reduced-motion, contrast tokens).
2. Treat static results as baseline only: `visual_verification: not_performed` until browser screenshots/inspection exist.
3. In a real browser inspect desktop + mobile: hierarchy, composition, density, typography, brand fit, interaction feedback, empty/error states, motion feel, accessibility.
4. PXI covers usability/experience quality; CEI covers expression/distinction/delight. Combine findings rather than duplicating checks.
5. Fix issues, capture before/after evidence, re-run static audit and record residual unverified items honestly.
