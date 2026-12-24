---
id: NF-16
type: map
title: Adaptive Exploration & Anti-Fixation (AEAF)
description: Prevent an agent from repeating one narrow strategy after failure; track state, detect fixation contextually, trigger independent reasoning and preserve user objectives.
tags: [aeaf, exploration, anti-fixation, hypotheses, planning, resilience]
---
# 15_adaptive_exploration - change direction when evidence demands it

One job: keep the user's objective stable while making the agent's interpretations, assumptions, strategies and experiments revisable, evidence-driven and resistant to unproductive fixation.

## Inputs
- Working (this run): project, task/objective, attempts/results, constraints and optional existing AEAF state
- Reference (every run): `exploration-state.md`
- Reference (every run): `strategy-classification.md`
- Reference (every run): `anti-fixation.md`
- Reference (every run): `independent-reasoning.md`
- Reference (every run): `multi-perspective.md`
- Reference (every run): `hypotheses-and-experiments.md`
- Reference (every run): `failure-learning.md`
- Reference (every run): `modes.md`
- Reference (every run): `constraints-and-safety.md`
- Reference (every run): `planner-integration.md`

Do NOT load: fake cognitive simulations or arbitrary attempt limits. Use the runtime state and only the references needed for the current risk/stagnation.

## Process
1. `python -m neuroforge aeaf init --project <path> --task-id <id> --objective "<user objective>" --json` when starting a tracked exploration; preserve the exact user objective and classify user/legal/provenance hard constraints vs agent soft assumptions.
2. Record each serious attempt with `aeaf attempt` including strategy family/level, result, error cause, evidence and measurable progress. Use `aeaf hypothesis`/`experiment` for competing explanations.
3. `aeaf status/evaluate` runs contextual anti-fixation detection (similar families, parameter-only tuning, repeated failure/no progress, ignored contradictions, unsupported impossibility) without using attempt count alone.
4. On fixation/uncertainty, run `aeaf reset` (independent reasoning pass) to reconstruct from original objective and verified facts, separate assumptions, recover excluded possibilities and generate genuinely different strategy families; record the transition reason.
5. If evidence supports progress or genuinely diverse productive attempts, stay NORMAL and continue; do not reset needlessly.
6. Only claim impossibility with `aeaf limitation` (explicit evidence + search boundary) and verify with `aeaf impossible`; otherwise recover excluded possibilities.
7. Revisit rejected strategies when new evidence, changed conditions, invalid tests or different interpretation justify it; never permanently blacklist a family from one failed scope.
8. Planner integration: `neuroforge plan` reads active AEAF state and injects `NF-16`/alternative-strategy guidance when fixation or stagnation is detected. DSI broadens source understanding; PESM keeps actual modifications bounded.

## Outputs
- `.neuroforge/aeaf/<task-id>.json` exploration state (objective, constraints, assumptions, attempts, hypotheses, experiments, failed scopes, transitions, verified limitations)
- Anti-fixation assessment, reset brief with independent perspectives/questions, next experiments, impossibility assessment
- Planner `aeaf` block and optional `NF-16` route/step

## Check
Original objective never silently changes; hard constraints are never violated; fixation detection is contextual and behavioral; reset produces genuinely diverse perspectives; productive iteration is not reset; no impossibility claim without explicit evidence and search boundary; changes remain governed by PESM and fresh verification evidence.
