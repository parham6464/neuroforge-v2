---
id: NF-DOMAIN-lms_education
type: domain-pack
domain: lms_education
title: "lms_education - LMS / Online Education"
description: "Product domain requirements, lifecycles, risks and test prompts for lms_education."
tags: [product, domain, lms_education]
---
# lms_education - LMS / Online Education

One job: surface implicit requirements and risks for this product domain without pretending every project needs every feature.

## Overview
- Domain: **LMS / Online Education** (سیستم آموزش آنلاین (LMS))
- Keywords: lms, course, courses, student, students, lesson, quiz, exam, e-learning, elearning, learning platform, academy, classroom, instructor, teacher
- کلیدواژه‌ها: آموزش, آموزشی, دوره, دوره آموزشی, کلاس, دانشجو, دانش آموز, آزمون, درس, مدرس, استاد, امتحان, آکادمی, آموزش آنلاین

## Roles and entities
- Roles: guest, student, instructor, teaching_assistant, admin, finance_operator
- Entities: Course, Section, Lesson, Enrollment, Progress, Quiz, Question, Attempt, Certificate, Payment, Refund

## Requirements

| ID | Category | Requirement | Rationale | Risk if missing | Signals |
|---|---|---|---|---|---|
| `lms.enrollment_access_control` | essential | Gate lessons and downloads server-side by enrollment entitlement | Course content is the product; hiding links in the UI is not protection. | Unpaid users download or stream paid content. | enrollment, access, enrolled, purchase, entitlement |
| `lms.course_authoring` | essential | Structured course sections and lessons with ordering and publish state | Learners need stable structure and instructors need drafts. | Instructors publish broken or empty chapters. | course, lesson, section, chapter, publish, draft |
| `lms.refund_policy` | expected | Configurable refund window based on lesson progress | Online courses usually limit refunds once a large share is viewed. | Learners consume the full course then refund. | refund, policy, progress, window, refunded |
| `lms.progress_tracking` | expected | Per-lesson completion and course progress percentage | Progress drives completion and learner motivation. | Students cannot resume and instructors cannot see drop-offs. | progress, completed, completion, last_viewed, percentage |
| `lms.assessments_scoring` | expected | Quizzes/exams with attempt limits, scoring and answer review policy | Assessment logic is sensitive to leaks and must be deterministic. | Correct answers leak or scores change on retry. | quiz, exam, question, attempt, score, grade |
| `lms.certificate` | optional | Verifiable certificate with unique code and revocation state | Certificates add value mainly for job-oriented courses. | Learners cannot prove completion to employers. | certificate, certificate_code, verify, credential |
| `lms.content_protection` | expected | Signed/expiring media links and abuse controls on download endpoints | Even with enrollment checks, shareable direct file URLs leak. | Paid videos or PDFs are redistributed. | signed_url, secure_link, watermark, download, expiry |
| `lms.assessment_integrity` | optional | Shuffle questions and time limits where exams are graded | Integrity controls depend on the stakes of the assessment. | Casual copying between learners. | shuffle, time_limit, proctor, randomize |
| `lms.instructor_payouts` | assumption | Instructor revenue share statement and payout ledger | Only needed if external instructors earn revenue. | Manual payout errors and instructor disputes. | payout, revenue_share, instructor_earning, commission |

## Lifecycles
### enrollment
- States: pending_payment, active, expired, completed, refunded, cancelled
- pending_payment -> active: actors=system, student; condition=payment captured and verified; side_effects=grant_course_access, send_receipt
- active -> completed: actors=system, student; condition=all required lessons and final assessment passed; side_effects=issue_certificate, notify_instructor
- active -> refunded: actors=support_agent, admin; condition=within refund window and policy; side_effects=revoke_access, remove_certificate_entitlement, ledger_refund
- active -> expired: actors=system; condition=course access period ended; side_effects=revoke_lesson_access, keep_progress_record
- Failure handling: Revoking a paid enrollment must separate payment state from access; refund failure must not silently remove access without recording a pending reversal.
- Audit: Grade changes, refunds and instructor overrides are recorded.

## Edge cases
- A learner opens a lesson while their enrollment is being refunded.
- A quiz is submitted twice from two tabs.
- An instructor unpublishes a lesson that is inside an active course.
- Refund requested after certificate issued.

## Security rules
- Verify enrollment and role on media/download routes, not only lesson pages.
- Do not expose correct answers in the page payload when the attempt is in progress.

## Testing prompts
- Request a paid lesson and its media URL as a non-enrolled user; expect denial.
- Submit a quiz twice concurrently and assert one scored attempt.
- Refund an enrollment and verify access is revoked while the payment ledger stays balanced.

## User journeys
- **student: Learn and complete** -> browse_catalog -> enroll_and_pay -> study_lessons -> take_quiz -> view_progress -> earn_certificate
- **instructor: Publish a course** -> create_course -> add_sections_lessons -> upload_media -> create_quiz -> publish -> monitor_students

## Check
Matched requirements are labeled `covered` only with code/test evidence; everything else stays `missing` or `unknown`. Never silently turn a recommendation into a requirement.
