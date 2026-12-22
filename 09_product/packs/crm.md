---
id: NF-DOMAIN-crm
type: domain-pack
domain: crm
title: "crm - CRM / Customer Management"
description: "Product domain requirements, lifecycles, risks and test prompts for crm."
tags: [product, domain, crm]
---
# crm - CRM / Customer Management

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **CRM / Customer Management** (مدیریت ارتباط با مشتری (CRM))
- Keywords: crm, customer management, lead, leads, sales pipeline, contact management, customer relationship, follow-up, followup, sales representative, opportunity, deal
- کلیدواژه‌ها: مدیریت مشتریان, مشتریان, سرنخ, لید, پیگیری, قیف فروش, ارتباط با مشتری, مدیر فروش, فرصت فروش, مشتری

## Roles and entities
- Roles: sales_rep, sales_manager, marketing_user, support_agent, admin, system
- Entities: Contact, Company, Lead, Opportunity, Pipeline, Stage, Activity, Note, Task, Consent, Attachment

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `crm.contact_timeline` | essential | Unified interaction timeline (calls, emails, notes, meetings) per contact | A CRM is only useful if the next salesperson sees the full relationship. | Customers are contacted twice or forgotten. | activity, timeline, interaction, note, call_log |
| `crm.data_ownership_permissions` | essential | Role-based access and record ownership (rep sees own, manager sees team) | CRM data contains personal and commercial confidential information. | Sales reps can export competitors' or each other's books. | role, permission, owner, team, access, assignment |
| `crm.consent_management` | essential | Store consent, opt-out status, source and timestamp for each contact channel | Marketing messages without recorded consent violate privacy rules. | Unlawful outreach, spam complaints and fines. | consent, opt_out, unsubscribe, do_not_contact, رضایت |
| `crm.lead_assignment` | expected | Lead assignment/round-robin and reassignment with history | Unowned leads never get followed up. | Leads sit idle and revenue leaks. | assign, assignment, round_robin, owner |
| `crm.follow_up_tasks` | expected | Follow-up tasks and due-date reminders | Pipeline health depends on the next action being scheduled. | Deals stall without anyone noticing. | task, follow_up, due_date, remind, پیگیری |
| `crm.pipeline_stages` | expected | Configurable pipeline stages with conversion and forecasting reports | Management needs consistent stage semantics to forecast. | Reports are untrustworthy and reps maintain private spreadsheets. | pipeline, stage, opportunity, deal, forecast, funnel |
| `crm.duplicate_detection` | expected | Duplicate contact detection and merge preserving history | Leads arrive from web forms, imports and manual entry with the same phone/email. | Fragmented history and duplicate outreach. | duplicate, dedupe, merge, normalize_email, normalize_phone |
| `crm.data_export_audit` | expected | Audited CSV export and erasure process for data-subject requests | Privacy rules grant access and deletion rights. | Unable to answer lawful data requests within the deadline. | export, csv, erase, deletion_request, gdpr |
| `crm.email_integration` | optional | Two-way email sync with deduplication (if email is part of the product) | Email sync is valuable but adds OAuth, threading and storage complexity. | Users copy-paste email notes manually. | smtp, imap, oauth, email_sync, thread_id |

## Lifecycles
### lead
- States: new, contacted, qualified, unqualified, converted
- new -> contacted: actors=sales_rep; condition=first outreach logged; side_effects=set_owner, timestamp
- contacted -> qualified: actors=sales_rep, sales_manager; condition=budget, authority, need and timing confirmed; side_effects=create_opportunity_if_enabled
- contacted -> unqualified: actors=sales_rep; condition=recorded reason; side_effects=suppress_follow_up_tasks
- qualified -> converted: actors=sales_rep; condition=deal won or contact/company created; side_effects=link_records, create_onboarding_task
- Failure handling: Bulk imports and duplicate leads must be merged or flagged without losing activity history.
- Audit: Changes to ownership, stage, amounts and consent are logged with author and time.

## Edge cases
- A contact opts out while a scheduled campaign is queued.
- Two imports create overlapping contacts with different company names.
- A sales rep is deactivated: owned leads need reassignment.
- Deleting a contact must not erase legal/financial records that must be kept.

## Security rules
- Filter list, report and export queries by ownership/team, not only hide UI buttons.
- Incoming lead forms need spam protection and rate limiting.

## Testing prompts
- Verify a sales rep cannot fetch or export a colleague's contacts by changing ids.
- Import the same contact twice and assert duplicate detection proposes a merge.
- Opt out a contact and verify queued messages are not sent.

## User journeys
- **sales_rep: Work a lead to a deal** -> receive_lead -> log_call_or_email -> schedule_follow_up -> qualify -> create_opportunity -> move_stages -> win_or_lose
- **sales_manager: Weekly forecast** -> review_pipeline -> reassign_stale_leads -> check_activity -> export_forecast

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
