---
type: template
title: Role & Permission Matrix
---
# Role & Permission Matrix
| Module | Owner | Administrator | Content Manager | Editor | Finance Manager | Integration Manager | Support | Auditor |
|---|---|---|---|---|---|---|---|---|
| pages | crud+publish | crud+publish | crud+publish | create/edit | view | — | view | view |
| payments | full+secrets | view | — | — | configure+approve | configure+test | — | view |
Rule: deny by default; backend authorization; separation of duties; audit sensitive actions.
