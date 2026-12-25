# Accessibility & Localization
- Set `<html lang>` and `dir`; localize dates, numbers, currency and pluralization (Intl/ICU).
- For Persian/Arabic products use proper RTL layout, logical CSS properties (margin-inline-start) and localized fonts; avoid mixed-direction raw values without dir="ltr" wrappers.
- Every image has meaningful alt or alt="" when decorative; icon-only buttons have aria-label.
- Inputs have labels; errors are announced (aria-live) and linked to fields.
- Keyboard: all interactive elements focusable, visible focus styles, logical order, Escape closes dialogs, focus trap in modals.
- Touch targets large enough on mobile; respect prefers-reduced-motion for animations; color contrast meets WCAG AA.
- Copy is in the user's language; do not leak developer English into localized flows.
- Static audit can flag missing lang/alt; full compliance requires real browser and assistive-technology verification.
