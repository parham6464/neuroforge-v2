# Integration Configuration (Payments, SMS, SMTP, Maps, Analytics)
Let customers switch supported providers and enter their own credentials without code edits; if a new provider type is needed, that is structural/developer work.
- For each provider define required/optional fields, validation, environment/test mode, callback/webhook URLs, and a server-side `test connection` action that never reveals stored secrets.
- Lifecycle: select supported provider → enter fields → validate → server-side test → save new version → activate/enable (owner/finance approval for payment) → monitor health → rollback to last good config on failure.
- Secret handling is mandatory: encrypted at rest using the existing vault/KMS (do not create a second secret store), write-only API, masked preview (`••••`) and `has_secret` only in frontend state, excluded from logs/errors/exports/AI context, never sent back to the browser, rotatable and revocable.
- Enable only after a successful connection test; disabling keeps the last good snapshot; show last success/last failure time and a safe, actionable error (no raw credentials/stack traces).
- Provide templates for OTP/order SMS, sender number, SMTP sender identity; test with sandbox credentials where available.
- SSRF/safety: customer-provided URLs limited to allowlists/HTTPS, no arbitrary command execution, timeouts on connection tests.
