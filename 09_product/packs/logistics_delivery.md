---
id: NF-DOMAIN-logistics_delivery
type: domain-pack
domain: logistics_delivery
title: "logistics_delivery - Logistics / Delivery"
description: "Product domain requirements, lifecycles, risks and test prompts for logistics_delivery."
tags: [product, domain, logistics_delivery]
---
# logistics_delivery - Logistics / Delivery

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **Logistics / Delivery** (لجستیک و ارسال)
- Keywords: logistics, delivery, courier, couriers, shipment, shipping, tracking, fleet, driver, drivers, dispatch, warehouse, parcel, last-mile, route
- کلیدواژه‌ها: لجستیک, ارسال, پیک, رهگیری, انبار, راننده, مسیر, تحویل, مرسوله, باربری, ارسال سفارش, آخرین مایل

## Roles and entities
- Roles: customer, dispatcher, driver, warehouse_operator, support_agent, finance_operator
- Entities: Shipment, Package, Order, DeliveryAssignment, Driver, Vehicle, RouteStop, DeliveryAttempt, ProofOfDelivery, CodCollection

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `log.delivery_status_tracking` | essential | Customer-visible tracking timeline with defined delivery states | Tracking questions are the biggest support cost in delivery. | High call volume and trust loss. | status, tracking, timeline, shipment, delivered |
| `log.delivery_proof` | essential | Proof of delivery (OTP, signature or photo) bound to the stop | Disputes about delivered/not-delivered need evidence. | Drivers cannot prove handoff and fraud rises. | proof, otp, signature, photo, pod |
| `log.driver_assignment` | essential | Driver/vehicle assignment respecting active load and shift | Overloading one driver creates delays and safety risks. | Unfair dispatch, late deliveries and safety incidents. | driver, assign, assignment, vehicle, shift, capacity |
| `log.failed_attempt_handling` | essential | Coded failed-attempt reasons with retry scheduling | Failed deliveries need a next action, not a dead-end status. | Parcels sit at the depot indefinitely. | attempt, failed, reason_code, retry, reschedule |
| `log.location_history` | expected | Timestamped driver/parcel location updates with throttling | ETA and disputes depend on accurate breadcrumbs. | No evidence of route or delay cause. | location, latitude, longitude, lat, lng, geofence |
| `log.route_optimization` | optional | Route ordering and ETA computation with re-optimization | Optimization adds value with enough stops per run but needs map data. | Manual sequencing, higher fuel cost. | route, optimize, eta, distance, sequence |
| `log.cod_collection` | expected | Cash-on-delivery collection recorded and reconciled with driver settlement | COD moves cash outside the system unless explicitly tracked. | Driver cash shortages cannot be traced. | cod, cash, collect, settlement, reconcile |
| `log.offline_driver_sync` | expected | Offline-first driver status updates with idempotent sync | Drivers work in basements, elevators and low-coverage streets. | Scans are lost or replayed twice. | offline, sync, queue, idempotency, client_event_id |

## Lifecycles
### delivery
- States: created, assigned, picked_up, in_transit, out_for_delivery, delivered, failed_attempt, returning, returned
- created -> assigned: actors=dispatcher, system; condition=available driver and vehicle capacity; side_effects=notify_driver, add_route_stop
- assigned -> picked_up: actors=driver, warehouse_operator; condition=parcel scanned at pickup; side_effects=record_pickup_time, record_handler
- in_transit -> out_for_delivery: actors=driver, dispatcher; condition=driver starts delivery run; side_effects=start_eta_tracking
- out_for_delivery -> delivered: actors=driver; condition=recipient accepts and proof recorded; side_effects=store_proof, capture_cod_if_required, notify_customer, settle_driver_run
- out_for_delivery -> failed_attempt: actors=driver; condition=recipient unavailable or address wrong with reason code; side_effects=schedule_retry, notify_customer, keep_parcel_chain
- Failure handling: A lost scan or lost network must not erase the last known state. Offline driver updates need idempotent sync with timestamps and conflicts flagged for the dispatcher.
- Audit: Custody of a parcel changes only through scan/assignment events that record who, where and when.

## Edge cases
- Driver's phone goes offline mid-delivery and reconnects after two hours.
- Same parcel appears in two delivery runs after dispatcher reassigns.
- Customer refuses COD at the door after the driver already collected elsewhere.
- Vehicle capacity is exceeded after a late large parcel is added.

## Security rules
- Verify parcel ownership before showing full tracking details/address to a phone number or tracking code.
- Driver location and customer address are personal data; restrict dashboards and logs accordingly.

## Testing prompts
- Replay an offline sync batch twice and assert delivery appears once.
- Attempt to record proof for a parcel assigned to another driver; expect denial.
- Settle a COD run and assert collected cash equals delivered COD orders minus failed attempts.

## User journeys
- **customer: Receive a parcel** -> place_order -> see_assignment -> track_in_transit -> receive_at_door -> confirm_or_complain
- **dispatcher: Dispatch morning run** -> review_pending_parcels -> assign_drivers -> handle_failed_attempts -> monitor_live_board

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
