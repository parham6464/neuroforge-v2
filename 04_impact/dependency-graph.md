---
id: NF-DEPS
type: reference
title: Dependency inventory and graph
description: Read dependency declarations and imports without pretending offline inventory is a security audit.
tags: [dependencies, graph]
---
# Dependency inventory

- Runtime `deps` reads `pyproject.toml`, `requirements.txt`, `package.json`, `pubspec.yaml`, `go.mod`, `Cargo.toml`, `composer.json`, `*.csproj` when present.
- Counts and names are local evidence. Offline output never means "no vulnerable dependencies"; online advisory scanning requires network and explicit action.
- Pin/lockfile drift, duplicate major versions and unused declarations are review prompts, not automatic rewrites.
- Prefer upgrading one dependency at a time with its tests.
