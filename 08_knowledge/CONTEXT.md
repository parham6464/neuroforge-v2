---
id: NF-08
type: map
title: Engineering knowledge
description: Cited corpus for security, testing, accessibility, performance and context engineering.
tags: [knowledge, references]
---
# 08_knowledge - cited guidance, not vibes

One job: answer a design or risk question from a small cited note instead of guessing.

## Inputs
- Working (this run): the specific engineering question
- Reference (every run): `sources.md`
- Reference (every run): `corpus/owasp-authz.md`
- Reference (every run): `corpus/context-engineering.md`
- Reference (every run): `corpus/testing-database.md`
- Reference (every run): `corpus/testing-playwright.md`
- Reference (every run): `corpus/security-uploads-ssrf.md`
- Reference (every run): `corpus/payments-idempotency.md`
- Reference (every run): `corpus/accessibility-wcag.md`
- Reference (every run): `corpus/web-performance-seo.md`
- Reference (every run): `corpus/observability-reliability.md`
- Reference (every run): `corpus/deployment-capacity.md`
- Reference (every run): `corpus/django-data-integrity.md`

Do NOT load: the whole corpus. Open the one or two cards matching the boundary.

## Process
1. Choose the matching corpus note.
2. Apply only rules relevant to the current project; check the project's framework/version before assuming syntax.
3. Cite the note and the project file that confirms applicability.
4. If the corpus is insufficient, say so and use an authoritative external source when available.

## Outputs
- Rule + citation + concrete project action

## Check
Every non-trivial claim names a corpus card or inspected project file; no fabricated source.
