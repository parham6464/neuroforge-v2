# Configuration Lifecycle & Change Classification
Every customer change falls into one of five classes with different safety rules:
- A · Content: draft → preview → publish → revision history/rollback; no deploy.
- B · Business configuration: validate typed schema + invariants → preview impact → versioned snapshot → apply at runtime → rollback; approval for high-impact rules.
- C · Integration configuration: select supported provider → validate fields → server-side test → save version → activate (approval for payment/critical) → health monitoring → rollback to last good.
- D · Structural: new entity/workflow/module/provider type — engineering work, release process, tests, migrations.
- E · Deployment-dependent: dependencies, infra, runtime, cloud region — engineering + release approval (ERE).
Rules: never let an invalid setting break the service (validate before save/apply, safe defaults); version history for content/B/C; audit trail for all sensitive changes; import/export excludes secrets; bulk operations preview + confirm + audit; configuration health status visible; recovery documented (`csae classify` states deploy/code needed honestly).
