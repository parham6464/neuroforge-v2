# NeuroForge v2 — Workspace Contract

One job: route an engineering request to the smallest Markdown playbook and real evidence, using a thin deterministic runtime for work code does better.

## Inputs
- Working (this run): the user's request and the project tree named by the caller
- Reference (every run): `MAP.md`
- Reference (every run): `00_identity/contract.md`
- Reference (every run): `01_intake/ROUTING.md`

Do NOT load: every numbered folder, every knowledge card, all legacy docs, or the whole product workbook. Load the route selected for this task and stop at its check.

## Process
1. Classify the request in `01_intake/CONTEXT.md`; select routes from `01_intake/ROUTING.md`.
2. Read only the selected `CONTEXT.md` cards and the reference files they name.
3. When a deterministic fact is needed, run the thin runtime from the workspace root, for example `python -m neuroforge route "<request>" --json`, `python -m neuroforge analyze --project <path> --json`, or `python -m neuroforge verify --project <path> ...`.
4. Keep factory knowledge (this workspace) separate from products (`.neuroforge/` and `.neurocode` in a target project).
5. Finish only when the selected check passes and evidence names what was executed, what was skipped and what remains unknown.

## Outputs
- Route/plan JSON or Markdown produced by the runtime or the agent
- Project metadata: `.neuroforge/` plus `.neurocode`
- Evidence under the target project's `.neuroforge/evidence/`

## Check
`python -I _tools/links.py` and `python -I _tools/validate_map.py` pass; for engineering completion the Quality Gate in `06_verification/CONTEXT.md` returns `PASS` (never `FAIL` or `INCOMPLETE`).
