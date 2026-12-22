---
id: NF-DOMAIN-cafe_restaurant
type: domain-pack
domain: cafe_restaurant
title: "cafe_restaurant - Cafe / Restaurant"
description: "Product domain requirements, lifecycles, risks and test prompts for cafe_restaurant."
tags: [product, domain, cafe_restaurant]
---
# cafe_restaurant - Cafe / Restaurant

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **Cafe / Restaurant** (کافه و رستوران)
- Keywords: cafe, coffee shop, restaurant, menu, food ordering, kitchen, waiter, dine-in, takeaway, bakery, pizzeria, fast food
- کلیدواژه‌ها: کافه, رستوران, منو, غذا, نوشیدنی, آشپزخانه, گارسون, سفارش غذا, بیرون بر, فست فود, قنادی, کافه رستوران

## Roles and entities
- Roles: guest, customer, waiter, barista, kitchen_staff, cashier, manager
- Entities: Category, MenuItem, Modifier, Recipe, Ingredient, Table, Order, OrderLine, KitchenTicket, Shift, Payment

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `cr.order_lifecycle` | essential | Clear order and kitchen status lifecycle visible to staff | Floor staff and kitchen must see the same state to avoid lost or duplicated orders. | Orders are missed, repeated or served cold. | status, preparing, ready, served, kitchen, وضعیت |
| `cr.item_availability` | essential | Mark items unavailable in real time across menu and ordering | A printed or cached digital menu keeps selling sold-out items. | Staff must reject orders after they were paid. | available, sold_out, unavailable, ناموجود |
| `cr.recipe_stock_deduction` | expected | Deduct ingredients through recipes when items are sold | Cafes manage pastries, coffee beans and milk at ingredient level. | Ingredient stock and food-cost reports are wrong. | recipe, ingredient, deduct, consumption, دستور پخت |
| `cr.order_cancellation` | expected | Cancel or void an order with reason and payment adjustment | Mistaken orders and customer changes happen every shift. | Cashiers edit totals manually and reports drift. | cancel, void, لغو |
| `cr.price_and_cost_history` | expected | Keep price and recipe cost history for margin tracking | Ingredient prices rise while menu prices stay fixed unless history is tracked. | Margins silently shrink. | price, cost, margin, pricing |
| `cr.shift_cash_settlement` | expected | Open/close shifts, record cash counted and settlement differences | Cash handling must be reconcilable per cashier and shift. | Cash shortages cannot be traced to a shift. | shift, settlement, cash, float, تسویه |
| `cr.table_qr_menu` | optional | Table-specific QR menu with ordering or call-waiter action | Reduces waiter trips and helps guests see current availability. | Guests rely on paper menus that go out of date. | qr, table, menu_token, میز |
| `cr.allergen_information` | expected | Allergen and modifier information per menu item | Food allergies are a safety issue and guests ask staff repeatedly. | Staff give inconsistent answers with health risk. | allergen, modifier, allergy, آلرژن |
| `cr.waste_and_inventory_count` | optional | Record waste and periodic stock counts | Recipe deduction only explains expected usage; waste explains the difference. | Inventory variance has no explanation. | waste, count, inventory_count, دورریز |

## Lifecycles
### dine_in_order
- States: draft, placed, confirmed, preparing, ready, served, paid, closed, cancelled
- placed -> confirmed: actors=waiter, cashier; condition=order reviewed and items available; side_effects=notify_kitchen, lock_item_availability
- confirmed -> preparing: actors=kitchen_staff, barista; condition=kitchen accepts ticket; side_effects=start_ticket_timer
- preparing -> ready: actors=kitchen_staff, barista; condition=all items prepared; side_effects=notify_waiter
- ready -> served: actors=waiter; condition=items delivered to table; side_effects=record_served_time
- placed -> cancelled: actors=waiter, customer, manager; condition=before preparation started; side_effects=release_ingredient_reservation
- Failure handling: A cancelled or delayed ticket must notify the floor staff and release reserved ingredients.
- Audit: Voided items and discounts record the staff member and reason.

## Edge cases
- Two waiters add the same last slice of cake at once.
- Guest changes order after the kitchen started preparing it.
- Ingredient price changes mid-day; existing recipes keep their stored cost until recalculated.
- Cashier closes a shift while a table is still open.

## Security rules
- Discount and void actions must require a staff role and be logged.
- QR table tokens must not allow one table to see or modify another table's order.

## Testing prompts
- Place an order containing a recipe-linked item and verify both order total and ingredient deduction.
- Mark an item sold out and verify the customer UI cannot order it.
- Void a paid item and confirm the shift totals and audit log update.

## User journeys
- **guest: Dine-in order** -> scan_or_browse_menu -> choose_items -> add_to_table_order -> kitchen_prepares -> receive_delivery -> pay_bill
- **manager: End of day** -> close_shift -> reconcile_cash -> review_sales_and_cost_report -> review_stock_variance

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
