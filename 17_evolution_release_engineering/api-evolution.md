# API evolution and versioning

API version is the communication contract, not the application release number. Keep four concepts separate: API version, schema version, application version and client version.

- Version only when a public contract cannot remain compatible. Additive optional fields or new endpoints normally do not justify `/v2`.
- URL versioning (`/api/v1/...`, `/api/v2/...`) is explicit and cache-friendly; header/media-type versioning keeps URLs stable; body version fields are valid only when clients already send them.
- Keep old and new contracts alive simultaneously through version-specific validators/adapters at the API boundary. Do not duplicate business logic per version.
- Pipeline: Client Request -> Version Detection -> Version-Specific Validation -> Contract Adapter -> Canonical Internal DTO -> Domain Service -> Persistence. Reverse the transform for responses when old clients still consume the old shape.
- Map renames, enum aliases, defaults and explicit type conversions. Never silently reinterpret a legacy field when its meaning changed.
- Automatically discover version tags only from actual routes/config/docs; unknown client versions remain unknown.
- Deprecate legacy API versions with sunset dates and real usage evidence. Do not remove v1 merely because v2 exists.
