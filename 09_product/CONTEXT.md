---
id: NF-09
type: map
title: Product domain knowledge
description: Ten domain packs converted from the v1 product matrix into readable cards and a workbook.
tags: [product, domains, requirements]
---
# 09_product - surface what the user forgot to say

One job: match the request/project to a product domain and expose relevant requirements, risks and test ideas.

## Inputs
- Working (this run): request, project scan and known user constraints
- Reference (every run): `_index.md`
- Reference (every run): `domain_packs.xlsx`
- Reference (every run): `packs/ecommerce.md`
- Reference (every run): `packs/payments_fintech.md`
- Reference (every run): `packs/cafe_restaurant.md`
- Reference (every run): `packs/booking_reservation.md`
- Reference (every run): `packs/crm.md`
- Reference (every run): `packs/saas_subscription.md`
- Reference (every run): `packs/lms_education.md`
- Reference (every run): `packs/logistics_delivery.md`
- Reference (every run): `packs/healthcare_clinic.md`
- Reference (every run): `packs/social_community.md`

Do NOT load: all ten packs. Open the one or two matched domains.

## Process
1. Match domain keywords or code signals from the request and scan.
2. Read the matched pack's requirements table and lifecycle risks.
3. Mark a requirement `covered` only when code/test evidence shows it; otherwise `missing` or `unknown`.
4. Treat recommendations as prompts for the user, not invented legal or business obligations.
5. Run `python -m neuroforge product --project <path> -- "<request>" --json` for the deterministic match list.

## Outputs
- Classified requirements with coverage and evidence
- Domain risks and concrete test prompts

## Check
No unsupported claim that a domain requirement is legally required; coverage reflects actual code/test evidence.
