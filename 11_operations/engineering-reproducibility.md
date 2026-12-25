# Engineering Reproducibility (Capability E)
Secret-free environment intelligence, declaration drift and reproduction reports.

## Manifest (`neuroforge repro manifest --project P --json`)
Derived only from repository evidence: OS, Python/Node/Dart version declarations, `requires-python`, `.nvmrc`/engines, Dockerfile base images/platform/system packages, compose services, lockfiles with sha256 (uv/poetry/pipenv/npm/yarn/pnpm/bun/pub/cargo/go/composer), manifests, package managers, dependency pins, detected databases/services (conservative keyword evidence with sources), CI files, build/test commands, documented vs referenced environment KEY NAMES (never secret values; secret-looking values are never copied). Writes `.neuroforge/repro/environment.json`, `ENVIRONMENT.md`, `REPRODUCTION.md` with derived install steps and explicit verification status (`fresh-machine setup verification: not_run`).

## Drift (`neuroforge repro drift --project P [--other other-environment.json] --json`)
Local declaration checks: `.python-version` vs pyproject requires-python vs Docker image; `.nvmrc` vs engines/Docker node; missing lockfiles (package.json/pubspec/pyproject/requirements) → non-reproducible resolution; unpinned requirements; referenced env keys missing from `.env.example`/compose; compose `latest`/unpinned images; Docker/CI mismatch; absence of CI. Cross-machine comparison against another manifest: OS difference, runtime declarations, lockfile hash mismatch/missing, env key names missing, service/image differences. Each drift has id, kind, severity, subject, evidence, why, remediation.

## Diagnosis & report
`repro diagnose --symptom "works on my machine, module not found" [--other ..] --json` ranks likely differences with `likely`/`possible` confidence and returns reproduction steps, dependency keys, configuration requirements, external dependencies, verification `not_run` and unresolved assumptions — never confirmed root causes without failing-machine evidence.
`repro report` writes `.neuroforge/repro/REPRODUCTION_REPORT.md`, `drift.json`, `reproduction_report.json`. MCP tool `repro`. Never runs installs, changes environments or includes secret values.
