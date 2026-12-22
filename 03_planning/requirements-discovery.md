---
id: NF-REQUIREMENTS
type: reference
title: Implicit requirement discovery
description: Ask what a real user would need beyond the literal request.
tags: [requirements, product]
---
# Requirements beyond the sentence

For feature work, ask quietly:

- What must remain true for existing users or data?
- What error, empty, loading and retry paths exist?
- Who is allowed to do this, and can one object be accessed by another owner?
- What is persisted and what happens on duplicate submission or refresh?
- What will be tested in a real runtime rather than only asserted by the model?

Classify findings as `essential`, `expected`, `optional` or `assumption`. A requirement is `covered` only when code or evidence proves it; otherwise mark `missing` or `unknown`. Never invent a user's business rule as fact; label it a recommendation.
