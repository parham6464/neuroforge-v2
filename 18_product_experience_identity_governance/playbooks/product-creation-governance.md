# Playbook: Product Creation Governance (Design-Time)
1. Extract from the request: product name (or ask), primary language, audience, tone, core jobs, user roles.
2. Run `neuroforge peig policy --project <path> --request "<request>" --json`; inspect inferred vs owner-approved fields.
3. Define public/authenticated/operational/sensitive surfaces before writing UI; admin areas live under separate routes with backend auth.
4. Choose restrained brand defaults if none exist; never invent legal/company facts.
5. Plan product-native states for each core journey (empty/loading/error/success/disabled), metadata and attribution.
6. Record the policy decisions in project memory; carry them into implementation and later `peig audit`.
