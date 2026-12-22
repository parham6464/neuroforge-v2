---
id: NF-ROUTES
type: reference
title: Routes, models and public boundaries
description: What counts as a route or model signal and why it matters for impact.
tags: [routes, models, impact]
---
# Routes, models and boundaries

- Route patterns look for common decorators and calls (`@app.get`, `@router.post`, `app.get(`, `router.post(`, Next.js route files).
- Model patterns look for class declarations inheriting `Model`, `BaseModel`, `Entity`, `Document`, dataclasses or schema classes.
- A route or model is a boundary: changing it can affect clients, storage, migrations, tests and docs.
- Before changing a boundary, read `04_impact/CONTEXT.md` and run `python -m neuroforge impact --project <path> <files...> --json`.
- Empty route/model lists mean only that the lightweight patterns found none; state that limitation.
