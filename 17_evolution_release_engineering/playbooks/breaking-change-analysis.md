# Playbook: Breaking change analysis

**Activation:** any existing API/schema/client contract change.

1. Enumerate affected consumers from repository evidence; label unknown external consumers as unknown.
2. Compare contracts by direction; record path, change kind, evidence, classification and severity.
3. Confirm whether the break is structural (rename/remove/type/required/enum) or semantic (same shape, new meaning).
4. Check whether a compatibility adapter, Expand/Contract migration or API v2 preserves old contracts without duplicating domain logic.
5. Prefer the simplest strategy that preserves compatibility. Reject hard cutover while legacy consumers may still exist.
6. Define old/new contract tests, cross-version client checks, migration rehearsal and release gates. Leave gates not verified until executed.
