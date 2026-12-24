# Deployment and release strategies

Choose only strategies the evidenced infrastructure can support.

- Shared hosting / single process without load balancing: use a staged maintenance window with backup, Expand/Contract compatibility and smoke checks. Do not claim zero downtime.
- Multiple instances behind a load balancer/orchestrator: rolling deployment is possible only if old and new code can both run against the transition schema.
- Blue-green and canary need duplicate capacity and traffic switching/splitting evidence (or explicit infrastructure setup). Repository absence means "not verified", not "impossible forever".
- Feature flags separate deployment from activation. Use them for staged rollout/kill switches when a flag mechanism exists or is intentionally added; they never replace database migration safety.
- Never recommend Kubernetes-style strategies for a single shared-hosting Django process without verifying infrastructure. Keep deployment decisions conditional on evidence.
