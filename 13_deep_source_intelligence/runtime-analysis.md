---
id: DSI-06
type: reference
title: Runtime behavior analysis
description: Treat runtime behavior as unverified until safely executed in isolation with approval.
tags: [dsi]
---

# Runtime behavior analysis

- **Default:** static analysis only; the DSI runtime never executes repository code (`trust.executes_source_code == false`).
- **When runtime evidence is required:** use an isolated environment, explicit approval, restricted network/credentials, and record commands/results as `runtime_confirmed` evidence. Never run untrusted scripts on the host.
- **Check:** distinguish static inference from runtime-confirmed behavior; report skipped dynamic checks and the safe next probe.
