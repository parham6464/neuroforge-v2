# Playbook: Public Surface Audit
1. Inventory public surfaces: HTML entry pages, SPA routes, emails, notifications, README, package metadata, mobile manifests, shareable images.
2. Run `neuroforge peig audit`; verify metadata findings: title, description, lang/dir, Open Graph, canonical host.
3. Confirm sitemap.xml/robots.txt are present and legitimate; ensure no "Sitemap" navigation link is rendered to users.
4. Compare product names across manifests/title/README; resolve conflicts with the owner; update consistently.
5. Fetch public pages and inspect HTML head and rendered text for leaks, placeholders and broken links.
6. Re-run audit; report metadata quality and unresolved owner decisions.
