---
type: template
title: Configuration Schema
---
# Configuration Schema (typed, validated, versioned)
| Key | Group | Type | Default | Validation | Change class | Secret | Roles | Approval | Runtime effect |
|---|---|---|---|---|---|---|---|---|---|
| integrations.payment.provider | integration | select | — | enum providers | integration_config | no | owner, finance | yes | payment flow |
| integrations.payment.api_key | integration | secret | — | write-only, masked | integration_config | yes | owner, integration_manager | yes | server-side only |
Secret policy: encrypted at rest (existing vault), never returned/logged/exported/AI-context, server-side test, rotate/revoke.
