# Playbook: Dynamic Admin Generation (No Universal Template)
1. Start from the map modules/entities — generate navigation only for the product's real modules; explicitly omit irrelevant ones.
2. For each module define list/view/create/edit/publish/delete/sort flows, typed fields, validation, empty/loading/error states and permissions.
3. Content entities use draft/publish/versioning; media uses safe upload + preview + alt text; business objects expose operational actions only (e.g. order status transitions allowed by rules).
4. Render forms from the configuration schema where possible; never hardcode prices, copy or provider keys in templates.
5. Verify responsive/RTL and role-specific visibility, then run admin E2E tests (allowed/denied, publish/rollback, integration test, masking).
