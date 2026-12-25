# Playbook: Production Artifact Cleanup
1. Run `neuroforge peig audit` and `neuroforge security` before release; treat exposed secrets as incidents (rotate first).
2. Remove debug banners, console logging, localhost URLs, test accounts and placeholder assets from shipped bundles.
3. Ensure dev-only routes/tools are not linked publicly; protect them with backend auth or disable them in production build.
4. Confirm source maps/bundles do not include server secrets or internal admin docs unless intentional.
5. Clean README/public docs of internal admin URLs and unsolicited AI signatures; preserve legal and third-party attribution.
6. Re-run the audit, tests and a real browser smoke; record residual warnings.
