# Playbook: Integration Configuration (Payments / SMS / SMTP / Maps)
1. Support only providers with a real adapter test + config validation; a new provider type is structural work.
2. Define fields with secret flags (API keys, SMTP password, webhook secret) and a server-side test action.
3. Store secrets in the existing encrypted vault; API responses return only `has_secret`, masked preview and timestamps. Never log request bodies on secret routes.
4. Lifecycle: select → validate → test → version → activate (owner/finance approval for payment) → health monitoring → rollback to last good snapshot.
5. Add templates (OTP/order SMS, email sender), enable-only-after-test, disable keeps snapshot, rate-limit test connection.
6. Test failure paths: wrong credential message must be safe (no stack trace/secret echo), network failure and rollback.
