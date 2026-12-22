---
id: NF-DOMAIN-healthcare_clinic
type: domain-pack
domain: healthcare_clinic
title: "healthcare_clinic - Clinic / Healthcare"
description: "Product domain requirements, lifecycles, risks and test prompts for healthcare_clinic."
tags: [product, domain, healthcare_clinic]
---
# healthcare_clinic - Clinic / Healthcare

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **Clinic / Healthcare** (کلینیک و سلامت)
- Keywords: clinic, patient, patients, doctor, doctors, medical, health, prescription, dental, dentistry, physiotherapy, physiotherapist, healthcare, ehr, medical record, appointment
- کلیدواژه‌ها: کلینیک, بیمار, پزشک, دکتر, مطب, سلامت, درمان, نسخه, دندانپزشکی, فیزیوتراپی, ویزیت, پرونده پزشکی, سلامت الکترونیک

## Roles and entities
- Roles: patient, receptionist, doctor, nurse, clinic_manager, system
- Entities: Patient, Practitioner, Appointment, MedicalRecord, Encounter, Prescription, PrescriptionItem, ConsentForm, Invoice, AuditEvent

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `health.medical_record_access_control` | essential | Need-to-know access to medical records with per-role permissions | Medical records are among the most sensitive personal data. | Staff or attackers can read or alter patient records unlawfully. | permission, role, access, practitioner, patient, record |
| `health.audit_trail` | essential | Audit log for every view and edit of clinical data | Accountability and breach investigation require access logs. | Snooping by staff cannot be detected. | audit, access_log, trail, history, log |
| `health.medical_record_versioning` | essential | Versioned clinical notes and addenda instead of silent overwrites | Clinical documentation has legal weight. | Original observations are lost and notes are disputed. | version, addendum, signed, locked, immutable, record |
| `health.patient_confidentiality` | essential | Encrypt sensitive data and exclude it from logs, exports and analytics | Diagnosis, phone and national ids leak easily through debug logs or error trackers. | Data breach and regulatory penalties. | encrypt, redact, pii, sensitive, masked |
| `health.prescription_safety` | expected | Structured prescriptions with dose, allergies and interaction warnings where applicable | Free-text prescriptions are error-prone and cannot be checked. | Medication errors and unsafe repeats. | prescription, medicine, drug, dose, allergy, interaction |
| `health.patient_consent` | expected | Versioned consent and privacy forms before treatment | Clinics must demonstrate which consent version a patient accepted. | Disputes over treatment consent. | consent, form, signature, privacy |
| `health.insurance_billing` | optional | Invoice/insurance tracking and payment status | Billing complexity depends on how the clinic charges patients. | Manual invoice follow-up. | insurance, invoice, payment, billing, payout |
| `health.breach_and_retention` | assumption | Backups, retention rules and data export/deletion workflow | Retention obligations vary by jurisdiction and must be confirmed by the clinic. | Records kept too long or lost too early. | retention, backup, archive, export, purge |

## Lifecycles
### appointment
- States: scheduled, confirmed, arrived, in_consultation, completed, cancelled, no_show
- scheduled -> confirmed: actors=patient, receptionist; condition=patient confirms attendance; side_effects=send_reminder
- confirmed -> arrived: actors=receptionist; condition=patient checked in at reception; side_effects=mark_waiting, notify_practitioner
- in_consultation -> completed: actors=doctor; condition=clinical note signed; side_effects=lock_note, create_invoice_if_needed, schedule_follow_up
- Failure handling: A completed encounter must keep its signed clinical note immutable; corrections become addenda with author and time.
- Audit: Every read or change of a medical record records user, role, patient, time and reason where required.

## Edge cases
- A receptionist opens a patient record for a celebrity or relative.
- A doctor edits a note after it was signed and invoiced.
- Two staff members open the same record and edit concurrently.
- A patient asks for a copy or deletion of their data.

## Security rules
- Do not log request bodies for clinical endpoints; redact sensitive identifiers.
- Require strong authentication and short idle sessions for staff accounts.

## Testing prompts
- Assert a receptionist cannot read diagnosis notes or another practitioner's records.
- Attempt to overwrite a signed note and expect an addendum to be created instead.
- Search application logs after a test encounter and assert no diagnosis text leaks.

## User journeys
- **patient: Book and visit** -> book_appointment -> fill_consent_form -> check_in -> consultation -> receive_prescription -> pay_and_book_follow_up
- **doctor: Consultation** -> open_today_list -> review_history -> record_visit_note -> prescribe -> sign_note -> schedule_follow_up

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
