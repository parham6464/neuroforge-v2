---
id: NF-STACK
type: reference
title: Stack detection signals
description: Manifest and file signals used to identify language, framework and tests.
tags: [stack, detection]
---
# Stack signals

| Signal | Meaning |
|---|---|
| `pyproject.toml`, `requirements.txt`, `setup.py` | Python project |
| `manage.py`, `django` in manifests | Django |
| `fastapi` dependency or imports | FastAPI |
| `flask` dependency or imports | Flask |
| `package.json` | Node/JavaScript ecosystem |
| `react` in dependencies, `.tsx`/`.jsx` files | React frontend |
| `next` dependency | Next.js |
| `vite` dependency | Vite build |
| `pubspec.yaml` | Dart/Flutter |
| `go.mod` | Go |
| `Cargo.toml` | Rust |
| `composer.json` | PHP |
| `*.csproj` | .NET |
| `pytest`, `tests/test_*.py`, `*.test.ts`, `*_test.dart` | Automated tests |

A framework claim needs a manifest, config or import signal. Absence of a signal is not proof that a framework is unused; label it `not detected`.
