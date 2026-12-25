# Playbook: Frontend Professionalism Audit
1. Run `neuroforge peig audit --project <path> --json` and open `PRODUCT_READINESS_REPORT.md`.
2. Triage findings in user_facing_content_quality, product_native_behavior, frontend_polish, accessibility_localization and metadata_quality.
3. Confirm each hit in its file context; exclude legal/attribution lines and legitimate product features.
4. Apply context-appropriate fixes in small batches; keep copy in the product language; never blind-replace.
5. Verify in a real browser at desktop and mobile widths (console errors, overflow, empty/loading/error states, focus).
6. Re-run the audit and tests; report remaining warnings honestly.
