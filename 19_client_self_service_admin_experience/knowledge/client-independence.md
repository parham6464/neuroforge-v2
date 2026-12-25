# Client Independence Assessment (CIS)
Definition: the weighted share of realistic, recurring, customer-owned business operations that the customer can perform after delivery without developer intervention. NOT settings/pages/forms count.
Steps:
1. Derive expected operations from the real business domain and owner expectations (e.g. restaurant: update prices, menu availability, hours, orders, discounts, delivery zones, SMS config).
2. For each operation record independence level: FULLY_SELF_SERVICE (factor 1.0), SELF_SERVICE_WITH_APPROVAL (0.85), PARTIALLY_SELF_SERVICE (0.5), DEVELOPER_REQUIRED (0.0), NOT_APPLICABLE (excluded). Importance 1..3 reflects business impact.
3. Status factor reflects evidence, never wishes: verified 1.0 (executed admin tests/E2E evidence), tested_static_evidence 0.85, implemented_in_code 0.7, planned 0.4, recommended 0.0.
4. current_score = Σ(importance × independence_factor × status_factor) / Σ(importance) over applicable operations; target_score = same with status_factor = 1. Explain formulas and every factor.
5. Report what is independent, with approval, partial, developer-required and why; list missing capabilities by potential weighted gain; note verification limits.
6. Honesty: no artificial scores, no counting every internal variable as a setting, no claiming verified without executed evidence; structural/deployment changes stay developer-owned by design.
