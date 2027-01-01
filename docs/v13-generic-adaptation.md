# AROS v0.13 — Generic Enterprise Adaptation Foundation

## Objective
Introduce a vendor-neutral integration boundary so infrastructure-specific connectors can be added without coupling vendor logic to AROS intelligence. This is additive over the v0.12 runtime.

## Contracts
The connector API version is 1.0. A connector declares a name, implementation version, supported platforms and capabilities:
- discovery: enumerate normalized resources;
- telemetry: produce normalized metric samples;
- topology: report dependency edges;
- actions: execute an explicitly supplied bounded action;
- verification: independently assess receipts and outcomes.

Normalized models are Resource, Telemetry, Dependency and ConnectorContext. Resource identity is tenant- and environment-scoped. Telemetry timestamps must be timezone-aware. Dependency endpoints must resolve to discovered resources before data is admitted to the core.

## Security and trust boundaries
- Registry registration is explicit and in-process; it does not dynamically import or execute arbitrary plugins.
- Connector output validation rejects cross-tenant/environment resources, unknown telemetry resources and unknown dependency endpoints.
- Capability declaration is descriptive, not authorization. Runtime policy and allowlists remain authoritative.
- Action and verification protocols are contracts only; no production actuator is implemented or enabled.
- Connector credentials, secret retrieval, RBAC, network isolation, signed packages and multi-tenant storage are not implemented in this milestone.

## Reference usage
A connector registers a manifest and implementation instance with ConnectorRegistry. It implements the provider protocols corresponding to its declared capabilities. One implementation may satisfy multiple protocols.

## Conformance expectations
1. Manifest and API-version compatibility.
2. Stable resource identity and tenant/environment scoping.
3. Timezone-aware telemetry and explicit units.
4. Dependency referential integrity.
5. Bounded timeouts, retries and rate limits at the adapter boundary.
6. Graceful partial failure and clear source attribution.
7. No action execution unless separately authorized by runtime policy.
8. Independent verification; an action acknowledgement is not recovery proof.

## Status and limitations
This release provides contracts, normalized models, a registry and local conformance checks. It does not yet ship live Prometheus, OpenTelemetry, Kubernetes, AWS, Azure, GCP, Tomcat, IBM MQ or database connectors. It does not include continuous polling, topology reconciliation, distributed workers, secrets integration, production actuation or enterprise scale benchmarks. Those are subsequent milestones.
