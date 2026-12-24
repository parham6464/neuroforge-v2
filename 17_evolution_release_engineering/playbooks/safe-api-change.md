# Playbook: Safe API contract change

**Activation:** request adds/removes/renames/changes API request or response fields, enums, types or semantics.

1. Capture real before/after schemas (OpenAPI component, JSON Schema or sample JSON) and direction (`request` or `response`).
2. Run `neuroforge ere contracts --old-contract OLD --new-contract NEW --direction response|request --json`.
3. Inspect every breaking change and semantic review item. Do not hide uncertain meaning changes.
4. For breaking changes, add version detection + adapters to a canonical DTO, or introduce `/v2` with a legacy `/v1` adapter; fill defaults, map aliases/enums and test both contracts.
5. For non-breaking additive changes, do not bump the API version; still run contract tests and verify strict/generated clients.
6. Update `ere plan`/`run` artifacts, contract tests and deprecation records; only fresh verification may pass release gates.
