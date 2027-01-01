# AROS genericity test — v0.14

## Question
Can a previously unseen platform vocabulary be normalized through the connector contract and evaluated by the same structural intelligence engine without changing that engine?

## Test design
Two independent connector implementations emit the v0.13 Resource, Telemetry and Dependency contracts:
1. Kubernetes-like source: service/database resources and Prometheus-style metric names.
2. Legacy middleware source: Tomcat/JVM and Oracle resource identities with agent-style metric names and JDBC dependency relation.

Each source uses explicit metric-name and resource-kind mappings to produce the same NodeSignal and edge representation. Both are passed to the unchanged v0.9 build_action_plan function. Tests compare normalized pressure, ranked scores, selected component kinds and action ordering. Missing and duplicate required metrics must fail closed.

## What this demonstrates
- The intelligence engine does not need to know Kubernetes, Prometheus, Tomcat, JVM, Oracle, or source-specific metric names.
- Resource identity, platform, telemetry source and dependency relation can differ while the same normalized contract is consumed.
- Source-specific semantics still require explicit mappings; arbitrary metric meaning is not automatically inferred.
- Invalid or incomplete required metrics are rejected rather than silently defaulted.

## Evidence boundary
This is a deterministic cross-platform contract test using two in-repository connector implementations. It is stronger than a single-adapter unit test, but it is not a live connection to a customer Tomcat/Oracle estate and does not prove arbitrary vendor compatibility, topology discovery quality, operational scale, or production actuation. The Kubernetes/Prometheus HTTP adapter remains separately covered by fixture-backed protocol tests. The legacy connector is a controlled test double, not a deployed adapter.