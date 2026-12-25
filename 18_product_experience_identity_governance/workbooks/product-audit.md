---
type: workbook
title: Product Audit Workbook
---
# Product Audit Workbook
| Check | Evidence to capture | Status |
|---|---|---|
| `peig audit` run | artifact path + date + gate | |
| Critical FAILs resolved | finding IDs + re-audit output | |
| Identity verified before commit | `git identity --json` + owner confirmation | |
| Public pages rendered (desktop+mobile) | screenshots/DOM excerpts | |
| Admin routes protected by backend | 401/403 responses without session | |
| Error responses sanitized | sample response body (no stack trace) | |
| Legal/third-party notices kept | file paths | |
