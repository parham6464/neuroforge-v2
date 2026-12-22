---
id: NF-DOMAIN-booking_reservation
type: domain-pack
domain: booking_reservation
title: "booking_reservation - Booking / Reservations"
description: "Product domain requirements, lifecycles, risks and test prompts for booking_reservation."
tags: [product, domain, booking_reservation]
---
# booking_reservation - Booking / Reservations

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **Booking / Reservations** (رزرو و نوبت‌دهی)
- Keywords: booking, reservation, reserve, appointment, schedule, calendar, slot, slots, room, salon, hotel, clinic appointment, table reservation, barber, class scheduling
- کلیدواژه‌ها: رزرو, نوبت, نوبت‌دهی, تقویم, سالن, اتاق, هتل, میز, ساعت خالی, وقت, نوبت دهی, آرایشگاه

## Roles and entities
- Roles: customer, staff_member, receptionist, manager, system
- Entities: Resource, Service, AvailabilityRule, Slot, Booking, Customer, Payment, CancellationPolicy, Reminder

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `book.double_booking_prevention` | essential | Atomic slot reservation preventing double booking under concurrency | Two users can submit the same open slot simultaneously. | Two customers arrive for one chair/room. | lock, unique, conflict, overlap, transaction, capacity |
| `book.timezone_handling` | essential | Store times in UTC with explicit business timezone and DST rules | Daylight-saving shifts and remote bookings create hour errors. | Reminders and bookings land an hour off. | timezone, utc, tz, zoneinfo, dst |
| `book.cancellation_policy` | essential | Explicit cancellation/reschedule deadlines and fee rules | Without a policy, staff and customers disagree about refunds at the desk. | Refund disputes and unnecessary staffing cost. | cancel, cancellation, policy, deadline, refund, لغو |
| `book.availability_rules` | essential | Availability derived from resource working hours, breaks and exceptions | Booking calendar must match the real resource schedule. | Customers book outside working hours. | availability, working_hours, schedule, holiday, slot, break |
| `book.no_show_handling` | expected | No-show marking and deposit/fee effect | No-shows have a direct cost and need a consistent record. | Staff cannot track repeat offenders or explain fees. | no_show, checked_in, attendance, deposit |
| `book.reschedule` | expected | Reschedule as cancel-and-rebook with audit trail | Customers need to move appointments without phone calls. | Support overhead and lost bookings. | reschedule, move, change_time |
| `book.reminders` | optional | Configurable reminders before the appointment | Reminders reduce no-shows. | Higher no-show rate. | reminder, notify, sms, email, یادآوری |
| `book.deposit_payment` | assumption | Optional deposit or prepayment linked to the booking | Whether a deposit is needed is a product decision, not a default. | Higher no-show cost if the business needs commitment. | deposit, prepay, payment, requires_payment, بیعانه |

## Lifecycles
### booking
- States: held, pending_payment, confirmed, checked_in, completed, cancelled, no_show, expired
- held -> pending_payment: actors=customer; condition=deposit required; side_effects=expire_hold_after_timeout
- held -> confirmed: actors=customer, staff_member, system; condition=slot locked and any payment captured; side_effects=notify_customer, notify_staff, block_slot
- confirmed -> checked_in: actors=customer, staff_member; condition=within arrival window; side_effects=record_arrival_time
- confirmed -> cancelled: actors=customer, staff_member; condition=before cancellation deadline or staff override; side_effects=release_slot, apply_cancellation_policy, refund_if_due
- confirmed -> no_show: actors=staff_member, system; condition=grace period after start time with no arrival; side_effects=release_slot, apply_no_show_policy
- Failure handling: Stale holds must expire and release capacity. A payment failure after hold expiry must not keep the slot blocked.
- Audit: Staff overrides of availability, refunds and policy exceptions are logged.

## Edge cases
- Two customers click 'reserve' on the same last slot within milliseconds.
- Customer reschedules to a slot overlapping their old slot.
- Staff changes working hours after bookings already exist.
- Daylight-saving change falls inside a reminder window.

## Security rules
- Only staff with permission can create bookings on behalf of others or override availability.
- Cancellation and reschedule tokens must be unguessable and scoped to one booking.

## Testing prompts
- Fire two concurrent bookings for the same slot; assert exactly one confirmation.
- Run availability across a DST boundary and assert local clock times match policy.
- Cancel inside and outside the deadline and assert refund/fee rules.

## User journeys
- **customer: Book an appointment** -> choose_service -> choose_staff_or_resource -> pick_slot -> confirm_identity -> pay_deposit_if_needed -> receive_reminder -> arrive
- **receptionist: Manage the day** -> view_calendar -> reschedule -> check_in -> mark_no_show -> apply_policy_exception

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
