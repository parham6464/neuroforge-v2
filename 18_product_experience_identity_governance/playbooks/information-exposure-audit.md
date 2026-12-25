# Playbook: Information Exposure Audit
1. Run `neuroforge peig audit --project <path> --json`; inspect information_exposure_control and error_handling_quality findings.
2. Secrets/credentials in code, bundles or public files: treat as CRITICAL; remove, rotate, load from environment/vault. Never echo secret values in reports or chat.
3. Admin links/URLs/descriptions in public pages: remove unless owner-approved; then verify backend authn/authz with real requests (401/403 without session; role checks).
4. Debug mode, stack traces, raw exception responses: fail gate; replace with friendly product errors and server-side logging with correlation id.
5. Check static bundles/public/ for source maps, test accounts, internal endpoints and dev hostnames.
6. Record what static analysis cannot verify (authorization enforcement, headers/CORS) as UNVERIFIED until tested against the running app.
