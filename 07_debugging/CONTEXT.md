---
id: NF-07
type: map
title: Debugging and repair
description: Reproduce the fault, test hypotheses and stop blind retries.
tags: [debugging, root-cause, repair]
---
# 07_debugging - find the cause before changing code

One job: reproduce a failure, isolate its cause and apply a bounded fix.

## Inputs
- Working (this run): failing request/test/traceback and project scan
- Reference (every run): `root-cause.md`
- Reference (every run): `hypotheses.md`
- Reference (every run): `repair-loop.md`

Do NOT load: broad product or operations cards.

## Process
1. Capture the exact failure (command, input, stack trace, expected vs actual).
2. Write one or more falsifiable hypotheses with evidence for/against in the debugging note.
3. Run the smallest discriminating check; reject a hypothesis when evidence disagrees.
4. Fix the root cause once located, then re-run the reproduction and relevant suite.
5. Stop after repeated identical failures and reassess instead of retrying blindly.

## Outputs
- Reproduction evidence, root cause statement, changed files, regression test result

## Check
The reproduction failed before the fix and passes after it; no unrelated behavior changed; gate passes for the fix.
