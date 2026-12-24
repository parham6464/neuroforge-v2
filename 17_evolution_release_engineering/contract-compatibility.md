# Contract compatibility and adapters

Classify changes relative to the direction that is under compatibility review:

| Change | Request contract | Response contract |
|---|---|---|
| Remove/rename field | Breaking if old clients still send it or unknown | Breaking for consumers of the field |
| Add optional/defaulted field | Non-breaking | Non-breaking structurally (verify strict SDKs/generated clients) |
| Add required field without default | Breaking | n/a |
| Change field type | Breaking unless explicit compatible coercion/adapter | Breaking |
| Remove enum value | Breaking for old requests | Breaking for strict clients |
| Add enum value | Usually non-breaking for requests; verify validation | Potentially breaking for strict response clients |
| Change meaning/description semantics | Breaking when confirmed | Breaking when confirmed regardless of identical JSON shape |

Use explicit JSON Schema/OpenAPI comparison with code/identifier safety on the tool boundary. Generate adapter mappings and contract tests; never copy billing/domain rules into each version serializer. A semantic-only change still needs review: identical field names do not prove identical meaning. No breaking change should be called backward compatible without adapter tests and real client evidence.
