# Error Communication & Handling Quality
Errors are part of the product experience and a security boundary.
Public response:
- Friendly, concise, actionable message in the product language: "Something went wrong. Please try again." plus a correlation id when support needs it.
- No raw exception strings, SQL, stack traces, file paths, dependency versions or framework debug pages.
- Correct HTTP semantics; never a 200 with a hidden failure or a fake success message.
Server side:
- Log the exception with context and correlation id; alert on recurring failures.
- Validate inputs and return specific field errors for user-fixable problems; generic safe message for internal failures.
- Swallow no exceptions silently (`except: pass`); handle cleanup/rollback deliberately.
- Debug mode (Django DEBUG=True, APP_DEBUG=true) is off by default in production and read from environment.
- Client-side boundaries catch render failures and show a branded fallback; do not expose component stacks.
PEIG gate: exposed secrets, stack traces, raw exception responses and hard-coded debug mode fail the release gate.
