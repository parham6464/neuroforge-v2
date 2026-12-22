---
id: NF-DOMAIN-payments_fintech
type: domain-pack
domain: payments_fintech
title: "payments_fintech - Payments / Fintech"
description: "Product domain requirements, lifecycles, risks and test prompts for payments_fintech."
tags: [product, domain, payments_fintech]
---
# payments_fintech - Payments / Fintech

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **Payments / Fintech** (پرداخت و فناوری مالی)
- Keywords: payment, payments, gateway, wallet, transaction, ledger, refund, accounting, invoice, billing, bank, fintech, payout, settlement, double entry
- کلیدواژه‌ها: پرداخت, درگاه, کیف پول, تراکنش, حسابداری, فاکتور, مالی, بانک, تسویه, واریز, برداشت, صورتحساب

## Roles and entities
- Roles: customer, merchant, finance_operator, support_agent, auditor, system
- Entities: Account, Wallet, LedgerEntry, Transaction, PaymentIntent, Refund, Invoice, Settlement, Payout, AuditEvent

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `fin.double_entry_ledger` | essential | Append-only double-entry ledger for every money movement | Balances must always be explainable from entries, not mutated in place. | Money appears or disappears and audits fail. | ledger, debit, credit, entry, double_entry, دفتر |
| `fin.idempotent_operations` | essential | Idempotent payment, refund and payout operations | Clients retry on timeouts and gateways deliver duplicate webhooks. | Double charges and double payouts. | idempotency, idempotent, unique_reference, transaction_id, duplicate |
| `fin.webhook_signature` | essential | Verify webhook signatures, timestamp and amount before changing state | Callbacks come from the public internet and can be forged or replayed. | Attackers can mark unpaid transactions as paid. | signature, hmac, webhook, verify, امضا |
| `fin.refund_and_reversal` | essential | Controlled refunds and reversals including partial refunds | Refunds are financial operations requiring approval limits and history. | Over-refunding and untraceable manual corrections. | refund, reversal, reverse, partial_refund, بازگشت وجه |
| `fin.audit_trail` | essential | Tamper-evident audit trail for admin and financial actions | Finance actions require accountability. | Fraud or mistakes cannot be attributed. | audit, immutable, trail, history, log |
| `fin.failed_payment_recovery` | essential | Reconcile pending or unknown transactions against the gateway | Timeout after sending a request leaves the true outcome unknown. | Ledger diverges from the bank or gateway. | pending, retry, reconcile, callback, recovery |
| `fin.reconciliation` | expected | Settlement reconciliation reports with discrepancy workflow | Operators need to compare internal ledger with gateway/bank statements. | Discrepancies are found months later. | reconcile, reconciliation, settlement, mismatch, مغایرت |
| `fin.amount_validation` | essential | Server-side amount, currency and negative-value validation | Client-provided amounts are untrusted input. | Paying less than the required amount. | amount, currency, minor_unit, validate, مبلغ |
| `fin.kyc_aml` | assumption | Identity verification and anti-money-laundering checks if regulated | Whether KYC/AML is required depends on the jurisdiction and product. | Regulatory non-compliance if the product falls under financial regulation. | kyc, aml, identity_verification, احراز هویت |

## Lifecycles
### payment_intent
- States: created, requires_action, processing, succeeded, failed, cancelled
- created -> requires_action: actors=customer, system; condition=payment method needs gateway confirmation; side_effects=call_gateway
- processing -> succeeded: actors=gateway_callback, system; condition=signature valid, amount and currency match, not already finalised; side_effects=post_ledger_entries, emit_payment_succeeded
- processing -> failed: actors=gateway_callback, system; condition=gateway reports decline or expiry; side_effects=mark_failed, notify_customer
- Failure handling: Callbacks are retried, arrive out of order and may be duplicated. Persist raw event ids and enforce one final transition per transaction.
- Audit: Ledger entries are append-only; corrections are new reversing entries.

### refund
- States: requested, approved, processing, completed, rejected, failed
- requested -> approved: actors=support_agent, finance_operator; condition=within policy and transaction is settled; side_effects=record_approver, reserve_amount
- approved -> completed: actors=system, gateway_callback; condition=gateway confirms refund; side_effects=post_reversing_ledger_entries, notify_customer
- Failure handling: A failed refund remains visible and retryable; it never silently disappears.

## Edge cases
- A refund is submitted twice by two operators at the same time.
- Webhooks arrive out of order: refund before capture.
- Amount and currency differ from the original payment.
- Currency has different minor-unit exponents (2 vs 0 vs 3 decimals).
- User closes the browser after paying but before returning to the site.

## Security rules
- Store money as integer minor units or validated decimals; never floats.
- Separate who can request a refund from who can approve large refunds, and enforce server-side.
- Never log full card numbers, API keys or webhook secrets.

## Testing prompts
- Assert sum of debits equals sum of credits after a mixed sequence of captures and refunds.
- Replay an out-of-order webhook and verify final state and idempotent response.
- Attempt to refund above the captured amount and expect rejection with no ledger change.

## User journeys
- **customer: Pay and get refunded** -> initiate_payment -> confirm_at_gateway -> see_success -> request_refund -> receive_funds
- **finance_operator: Daily settlement** -> review_pending -> reconcile_with_gateway -> resolve_discrepancies -> export_report

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
