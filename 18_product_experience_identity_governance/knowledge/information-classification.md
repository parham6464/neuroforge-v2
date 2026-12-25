# Information Classification & Exposure Control
Classify every piece of information before rendering or returning it.
- PUBLIC: product features, public docs/help, public contact, appropriate app metadata, user-facing status of the user's own action.
- AUTHENTICATED: personal dashboards, account data, private history, restricted resources after real authn/authz.
- OPERATIONAL: admin routes/dashboards, deployment/processing internals, diagnostics and logs for authorized operators.
- SENSITIVE: API keys/tokens/passwords/private keys, DB credentials, private personal data, raw stack traces, unredacted internals.
Rules:
- Never put OPERATIONAL admin URLs/links in public navigation or public page descriptions; an admin interface may legitimately exist at /admin/, but it must not be advertised on public pages without an explicit owner decision.
- Hiding a route/link is NOT access control. Verify backend authentication and authorization; report unverified authorization separately from "no link found".
- Debug output, stack traces, SQL and internal exception strings never reach public responses or bundles; use a correlation id and server-side logs.
- sitemap.xml, robots.txt, canonical URLs and intentional API documentation are legitimate infrastructure; do not remove them merely because a keyword appears.
- Frontend bundles/JS are public: no server secrets in VITE_/NEXT_PUBLIC_/client code or source maps.
- Scan sources: templates/HTML, JSX/TSX/Vue/Svelte/Dart, API responses and error handlers, metadata, README, package manifests, mobile resources.
