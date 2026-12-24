---
id: DSI-03
type: reference
title: Code archaeology
description: Recover structural and semantic code facts from AST and language-aware lexical extraction.
tags: [dsi]
---

# Code archaeology

- **Structural facts:** modules, classes, methods, functions, arguments, annotations, decorators, imports, inheritance, public/internal APIs, routes, assignments.
- **Relationships:** internal import resolution, direct/inferred calls, inheritance, and basic local data-flow hints.
- **Evidence:** Python uses `ast` (`direct_static`); JS/TS/Go/Dart/other languages use lexical extraction labeled `static_inference`; syntax errors are reported, never hidden.
- **Runtime:** `neuroforge analyze` for the thin summary, `neuroforge dsi` for deep `analysis.symbols`, `analysis.parsed_files`, `analysis.graphs`.
- **Check:** cite file/line and parse mode; do not present lexical guesses as proven runtime facts.
