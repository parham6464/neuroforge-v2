---
id: NF-01
type: map
title: Intake and steering
description: Classify a request, choose routes and decide whether questions are truly needed.
tags: [intake, routing, modes]
---
# 01_intake - turn a request into a small route

One job: detect the working mode and select the smallest set of maps to read.

## Inputs
- Working (this run): the raw user request
- Reference (every run): `ROUTING.md`
- Reference (every run): `modes.md`
- Reference (every run): `question-policy.md`
- Reference (every run): `../MAP.md`

Do NOT load: playbooks from unmapped folders.

## Process
1. Detect the language and preserve the user's wording.
2. Choose one mode from `modes.md`: `report`, `debug` or `full_engineering`. Only these three modes exist.
3. Match request signals against `ROUTING.md`; add any explicitly named file, project or risk to the route.
4. Ask a question only under `question-policy.md`; otherwise make reversible assumptions and record them.
5. Run `python -m neuroforge route "<request>" --json` when a machine-checkable route is useful.

## Outputs
- Selected mode, selected map IDs and a one-line reason
- Optional route JSON

## Check
Every selected map ID exists in `../MAP.md`; the mode is one of the three allowed values; the route is small enough to read without loading unrelated folders.
