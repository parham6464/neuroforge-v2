# Product-Native Behavior
A finished product behaves intentionally in every state, not only the happy path.
- Loading states: skeletons/progress tied to real async work; never a frozen screen or fake instant success.
- Empty states: explain what is missing and the next meaningful action ("No orders yet - create your first order"), never raw DB/API terms.
- Error states: friendly product message, retry when safe, correlation id for support; technical details go to server logs only.
- Success states: describe the actual outcome confirmed by the backend; never claim review/approval/processing that did not happen.
- Validation: inline, specific, localized, announced to assistive tech; disable submit only while a real request is in flight.
- Disabled/hover/focus states: visible focus rings, cursor and semantics for disabled controls; no decorative button that does nothing.
- Navigation: every link/button leads somewhere real; no href="#" or alert() placeholders in shipped UI.
- Forms: wired to real submit logic with loading/error/success; no "looks functional but does nothing" forms.
- Responsive/mobile: touch targets, overflow handling, direction/RTL support when the product language requires it.
- Network failure/retry/session expiration: honest messages and a path back; no infinite spinner.
NEVER: fake success to hide a failure, default framework demo interactions, dead controls, placeholder copy in critical journeys.
