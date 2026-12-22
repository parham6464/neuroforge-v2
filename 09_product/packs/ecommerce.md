---
id: NF-DOMAIN-ecommerce
type: domain-pack
domain: ecommerce
title: "ecommerce - E-commerce / Online Store"
description: "Product domain requirements, lifecycles, risks and test prompts for ecommerce."
tags: [product, domain, ecommerce]
---
# ecommerce - E-commerce / Online Store

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **E-commerce / Online Store** (فروشگاه اینترنتی)
- Keywords: ecommerce, e-commerce, online store, store, storefront, e-shop, shop, cart, checkout, product catalog, catalog, retail, order management, product management
- کلیدواژه‌ها: فروشگاه, فروشگاهی, سبد خرید, سبدخرید, محصول, محصولات, کالا, سفارش, خرید آنلاین, مرجوعی, پنل فروشگاه

## Roles and entities
- Roles: customer, seller, store_admin, support_agent
- Entities: Product, ProductVariant, Category, Cart, CartItem, Order, OrderItem, Payment, Refund, InventoryItem, Shipment, Customer

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `ec.payment_failure_recovery` | essential | Recover from failed, cancelled or abandoned payment callbacks | Users often close the gateway page or the callback is lost while the money was captured. | Orders are lost while money is taken, or unpaid orders are treated as paid. | payment, callback, verify, gateway, پرداخت, درگاه |
| `ec.duplicate_payment_prevention` | essential | Prevent duplicate payment processing and double fulfilment | Gateways retry callbacks and users double-click pay buttons. | Double shipments, duplicate revenue and manual reconciliation work. | idempotency, idempotent, duplicate, transaction_id, reference_id, رفرنس, تراکنش تکراری |
| `ec.inventory_integrity` | essential | Keep stock consistent during concurrent orders and cancellations | Stock decremented at the wrong time oversells products or leaks reserved units. | Overselling, negative stock and lost sales. | stock, inventory, quantity, available, موجودی |
| `ec.order_cancellation` | expected | Allow cancellation before shipment with stock release and refund | Customers change their mind and support staff need a safe path. | Support has to edit the database manually. | cancel, cancelled, cancellation, لغو |
| `ec.refund_return` | expected | Return and refund workflow with reason and approval history | Returns are a normal part of online retail and must leave an audit trail. | Financial discrepancies and unresolved customer complaints. | refund, return, مرجوعی, بازگشت وجه |
| `ec.order_audit_history` | essential | Immutable order/payment status history with actor and reason | Disputes require knowing who changed what and why. | Disputes and erroneous admin edits cannot be investigated. | audit, history, status_history, order_event, تاریخچه |
| `ec.admin_permissions` | essential | Role-based admin permissions and protected staff actions | Order, price and refund actions are sensitive and must not be available to every user. | Customers or low-privilege staff can modify orders or prices. | permission, role, staff, superuser, دسترسی |
| `ec.customer_support_ticket` | optional | Customer support tickets linked to orders | Support requests need a trackable home once volume grows. | Support happens over scattered channels without history. | ticket, support_case, پشتیبانی |
| `ec.shipment_tracking` | expected | Shipment record with tracking code and delivery status | Customers expect to know when an order ships. | Repeated 'where is my order' contacts. | shipment, shipping, tracking, carrier, رهگیری |
| `ec.product_variant_stock` | expected | Track price and stock per variant, not only per parent product | Size/colour variants sell out independently. | Orders accepted for unavailable variants. | variant, sku, size, color, تنوع |

## Lifecycles
### order
- States: pending, confirmed, processing, shipped, delivered, cancelled, returned
- pending -> confirmed: actors=customer, store_admin, system; condition=payment captured or cash-on-delivery approved; side_effects=reserve_stock, create_payment_record, notify_customer
- confirmed -> processing: actors=store_admin, seller; condition=items picked and ready for fulfilment; side_effects=audit_status_change
- processing -> shipped: actors=store_admin, seller; condition=shipment handed to carrier with tracking reference; side_effects=decrement_stock, notify_customer, create_shipment
- shipped -> delivered: actors=customer, system, store_admin; condition=delivery confirmed by customer or carrier; side_effects=close_order, record_delivery_time
- pending -> cancelled: actors=customer, store_admin; condition=order not shipped yet; side_effects=release_stock, refund_if_paid, notify_customer
- delivered -> returned: actors=store_admin, support_agent; condition=return request accepted within policy window; side_effects=restock_or_write_off, create_refund_task, audit
- Failure handling: A failed or duplicate payment callback must not create a second order or a second paid state; resolve by transaction reference and reconcile asynchronously.
- Audit: Every order status change records actor, timestamp, previous state and reason.

### payment
- States: created, pending, authorized, captured, failed, refunded, partially_refunded
- created -> pending: actors=customer, system; condition=checkout submitted; side_effects=create_gateway_session
- pending -> captured: actors=system, gateway_callback; condition=gateway verification succeeds and amount matches; side_effects=mark_order_paid, emit_payment_captured
- pending -> failed: actors=system, customer; condition=gateway declines, times out or verification fails; side_effects=keep_order_pending_or_cancel, notify_customer
- captured -> refunded: actors=store_admin, support_agent; condition=approved refund for full amount; side_effects=gateway_refund, ledger_reversal, notify_customer
- Failure handling: Network failure after the user pays is ambiguous. Never mark unpaid without verifying with the gateway; use idempotency keys on verify and refund calls.

## Edge cases
- Two customers buy the last unit at the same moment.
- Gateway callback arrives twice, or arrives before the browser return.
- Admin cancels an order that already shipped.
- Refund is requested for an order paid with multiple payment attempts.
- Product price changes between add-to-cart and checkout.

## Security rules
- Never trust prices or totals from the client; recompute from the server-side cart.
- Check object ownership on every order/customer endpoint (IDOR/BOLA).
- Verify gateway callback signatures and amount/order binding.

## Testing prompts
- Create a real order through the API/UI, then verify persisted order lines, totals and stock.
- Replay the same payment callback twice and assert only one payment is captured.
- Place two concurrent orders for limited stock and assert inventory never goes negative.

## User journeys
- **customer: Purchase** -> browse_products -> add_to_cart -> checkout -> pay -> receive_confirmation -> track_delivery
- **store_admin: Order operations** -> login -> review_orders -> confirm_or_cancel -> follow_payment -> issue_refund -> review_audit_history

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
