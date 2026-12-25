# Business Configuration
Customer-owned operational values that should not require a developer:
- Prices, plans, discounts/coupons, tax, fees, shipping/delivery zones and costs, minimum order, business hours/holidays, reservation rules, subscription trials/grace periods, usage limits/quotas, feature availability.
- Keep four layers separate: business data (products/orders), business configuration (rules/prices/limits), system configuration (queues/cache/workers) and security-sensitive configuration (credentials/keys/permissions). Only the first two (and approved parts of the third) belong in admin.
- Typed schema: type, default, required, min/max, pattern/format, enum options, validation errors are field-specific and visible.
- Business invariants: changing a setting must not silently violate domain logic (e.g. trial days within 0..90; discount never negative; timezone-aware hours; disabled item hidden from orders).
- Safe defaults when unset; preview/impact summary for risky values; versioned snapshots and rollback for B-class changes.
- Never expose arbitrary code/expression evaluation or raw environment/database internals as settings.
