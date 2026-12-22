---
id: NF-ASSIST
type: reference
title: AI-first assistance catalogue
description: Optional capabilities and host capability reporting.
tags: [assist, host, capabilities]
---
# Assistance catalogue

NeuroForge is optional assistance: route cards for reasoning, deterministic tools for scanning/verification, memory and evidence. Host tools (filesystem, shell, browser, database, git) are used when available; absence is reported as `unknown` or `unavailable`, never faked.

Run `python -m neuroforge assist --host-capability filesystem=available --json` to get the contract object with `identity`, `cognitive_sovereignty`, `decision_authority`, `assistance_role`, `principles`, `capabilities` and the supplied `host_capabilities`. The `assist` command does not inspect the host automatically; callers report facts they actually observed.
