---
id: NF-DOMAIN-saas_subscription
type: domain-pack
domain: saas_subscription
title: "saas_subscription - SaaS / Subscriptions"
description: "Product domain requirements, lifecycles, risks and test prompts for saas_subscription."
tags: [product, domain, saas_subscription]
---
# saas_subscription - SaaS / Subscriptions

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **SaaS / Subscriptions** (سرویس اشتراکی (ساس))
- Keywords: saas, subscription, subscriptions, recurring, billing cycle, plan, plans, trial, membership, tenant, tenant workspace, entitlement, usage limit
- کلیدواژه‌ها: اشتراک, اشتراکی, ماهانه, سالانه, پلن, ساس, سرویس ابری, تمدید, عضویت, کمپین

## Roles and entities
- Roles: visitor, member, workspace_admin, billing_admin, support_agent, system
- Entities: Plan, Subscription, SubscriptionItem, Invoice, PaymentMethod, Entitlement, UsageRecord, Tenant, Member

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `saas.subscription_lifecycle` | essential | Explicit subscription states with period start/end and grace rules | Access decisions depend on precise period boundaries. | Users get access after expiry or lose access while paid. | subscription, trial, active, past_due, period_end, cancel |
| `saas.entitlement_enforcement` | essential | Enforce plan limits/features server-side from entitlements | UI-only paywalls are bypassed by direct API calls. | Free users consume paid features. | entitlement, feature, quota, limit, plan |
| `saas.renewal_and_dunning` | essential | Renewal invoicing with retry schedule and dunning notifications | Involuntary churn is mostly recoverable with a clear retry process. | Failed cards silently expire subscriptions. | renew, renewal, dunning, retry, invoice, تمدید |
| `saas.tenant_isolation` | essential | Strict workspace/tenant isolation on every query and permission check | Multi-tenant products fail catastrophically on cross-tenant leaks. | One customer can read another customer's data. | tenant, workspace, organization, members, isolation |
| `saas.webhook_idempotency` | essential | Idempotent handling of billing webhooks | Billing providers retry events and can deliver them out of order. | Double invoices and conflicting subscription states. | webhook, event_id, idempotency, idempotent |
| `saas.proration_and_plan_change` | expected | Upgrade/downgrade with proration or scheduled effective dates | Customers change plans mid-cycle and expect clear billing. | Billing disputes and manual credit math. | proration, upgrade, downgrade, change_plan |
| `saas.self_service_cancel` | expected | Self-service cancel and reactivate without contacting support | Forced phone/email cancellation erodes trust and may violate consumer rules. | Support load and chargebacks. | cancel, reactivate, cancellation, reactivation |
| `saas.usage_metering` | optional | Metered usage with quota warnings if plans are usage-based | Usage-based plans need accurate, auditable counters. | Surprise overage bills or unbounded free usage. | usage, meter, quota, metered |

## Lifecycles
### subscription
- States: trialing, active, past_due, grace_period, suspended, cancelled, expired
- trialing -> active: actors=system, workspace_admin; condition=first successful payment before trial ends; side_effects=activate_entitlements, send_receipt
- trialing -> expired: actors=system; condition=trial ends without a payment method; side_effects=disable_entitlements, keep_data_read_only
- active -> past_due: actors=system; condition=renewal charge fails; side_effects=start_dunning, notify_billing_admin
- past_due -> active: actors=system, billing_admin; condition=payment succeeds during dunning; side_effects=clear_suspension, extend_period
- past_due -> suspended: actors=system; condition=dunning retries exhausted; side_effects=restrict_entitlements, keep_data_read_only
- active -> cancelled: actors=workspace_admin, support_agent; condition=explicit cancel request; side_effects=keep_access_until_period_end, record_cancellation
- Failure handling: Never lose or immediately delete customer data when a renewal fails; suspend features first and keep a recovery path.
- Audit: Plan changes, cancellations and entitlement overrides record actor and effective period.

## Edge cases
- A payment webhook for an old period arrives after the user upgraded.
- A user is removed from a workspace while their request is in flight.
- Trial ends on the same day the payment retry succeeds.
- Workspace owner cancels and the last admin leaves before period end.

## Security rules
- Scope every query by tenant id, including admin and export views.
- Do not trust plan or price identifiers coming from the browser during checkout.

## Testing prompts
- Create two tenants and verify every endpoint rejects cross-tenant object ids.
- Simulate renewal failure, retry success and assert access state for each day.
- Change plan mid-cycle and assert invoice line items and next period totals.

## User journeys
- **workspace_admin: Subscribe and manage billing** -> start_trial -> choose_plan -> pay -> invite_members -> upgrade_or_cancel
- **system: Renewal** -> issue_invoice -> attempt_charge -> retry_or_suspend -> notify -> restore_on_payment

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
