---
id: NF-DEPLOY
type: reference
title: Deployment strategy and readiness
description: From single process to redundant topologies in proportion to real constraints.
tags: [deployment, readiness]
---
# Deployment readiness

Checklist: health endpoint, environment variables documented, secrets outside source, database migrations planned, backup verified, static assets built/cached, logs without secrets, error monitoring, rollback artifact and smoke test.

Topology choices: single process + managed DB for small apps; multiple app workers behind a reverse proxy for concurrency; managed queue/cache when background work exists; database replication/read replicas only with measured read pressure. Every extra component adds operational cost. Release always has a human approval gate.
