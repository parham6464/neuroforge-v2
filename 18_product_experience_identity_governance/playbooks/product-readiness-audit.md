# Playbook: Product Readiness Audit (Release-Time)
1. Run `neuroforge peig audit --project <path> --json` (optionally `neuroforge verify --peig --test-cmd "<cmd>"`).
2. Any FAIL (secrets, raw stack trace/exception responses, debug mode) blocks release.
3. Any identity finding with `blocks_git_commit=true` blocks the commit/release until the owner resolves attribution.
4. Warnings require explicit owner review; UNVERIFIED dimensions (e.g. admin authorization) require real runtime evidence before claiming readiness.
5. Verify critical journeys in a real browser on desktop and mobile (copy, empty/loading/error states, console errors, RTL/LTR).
6. Produce `PRODUCT_READINESS_REPORT.md` alongside Quality Gate evidence; never report PASS with skipped required checks.
