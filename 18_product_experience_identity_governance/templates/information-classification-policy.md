---
type: template
title: Information Classification Policy
---
# Information Classification Policy
| Class | Examples | Allowed surfaces | Enforcement |
|---|---|---|---|
| PUBLIC | features, help, own-action status | public pages | reviewed copy |
| AUTHENTICATED | account data, history | after login | backend authn/authz |
| OPERATIONAL | admin routes, internal status, logs | internal tools only | backend role checks |
| SENSITIVE | secrets, tokens, stack traces, DB internals | never in UI/logs | vault + redaction + logging policy |
Remember: hiding a UI element is not authorization.
