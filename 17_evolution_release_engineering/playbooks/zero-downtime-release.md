# Playbook: Zero-downtime release assessment

**Activation:** user requests zero-downtime, blue-green, rolling or canary release.

1. Inspect infrastructure evidence: orchestrator/Kubernetes manifests, replicas, load balancer/ingress, traffic splitting, feature flags, health probes.
2. If only shared hosting/single instance is evidenced, say zero-downtime is unverified and recommend a staged maintenance window; never pretend blue-green exists.
3. If multi-instance/orchestrator evidence exists, verify old and new app versions can coexist against the expanded schema before choosing rolling/blue-green/canary.
4. Define health gates and rollback traffic switch. Keep zero-downtime claim unverified until a real staging/production check passes.
5. Rehearse migration on a copy and confirm backup/restore.
