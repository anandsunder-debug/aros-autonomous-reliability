from aros_mvp.mig_adapter import MIGClient, MIGConfig, MIGError


def make_client(calls, allowed=frozenset()):
    def transport(method, url, headers, body, timeout):
        calls.append((method, url, headers, body, timeout))
        return {"ok": True, "capabilities": []}
    return MIGClient(MIGConfig("https://mig.example", "tenant-a",
                               bearer_token="test-token",
                               allowed_capabilities=allowed), transport)


def test_hello_uses_versioned_mig_envelope_and_tenant():
    calls = []
    client = make_client(calls)
    result = client.hello()
    method, url, headers, body, _ = calls[0]
    assert result["ok"]
    assert method == "POST" and url.endswith("/mig/v0.1/hello")
    assert headers["X-Tenant-ID"] == "tenant-a"
    assert headers["Authorization"] == "Bearer test-token"
    assert body["header"]["mig_version"] == "0.1"
    assert body["header"]["tenant_id"] == "tenant-a"


def test_invoke_requires_explicit_capability_allowlist():
    client = make_client([])
    try:
        client.invoke("aros.simulation.scale", {"target": "worker"})
    except MIGError as exc:
        assert exc.code == "MIG_FORBIDDEN"
    else:
        raise AssertionError("non-allowlisted invocation was accepted")


def test_invoke_passes_deadline_idempotency_and_trace_context():
    calls = []
    client = make_client(calls, frozenset({"aros.simulation.scale"}))
    client.invoke("aros.simulation.scale", {"target": "worker"},
                  deadline_ms=1200, idempotency_key="episode-1",
                  traceparent="00-abc-def-01")
    body = calls[0][3]
    assert body["header"]["deadline_ms"] == 1200
    assert body["header"]["idempotency_key"] == "episode-1"
    assert body["header"]["traceparent"] == "00-abc-def-01"


def test_publish_restricts_event_namespace():
    client = make_client([])
    try:
        client.publish("external.admin", {"x": 1})
    except MIGError as exc:
        assert exc.code == "MIG_FORBIDDEN"
    else:
        raise AssertionError("non-AROS topic was accepted")


def test_invoke_rejects_path_injection():
    client = make_client([], frozenset({"aros.simulation.scale"}))
    try:
        client.invoke("../admin", {"target": "worker"})
    except MIGError as exc:
        assert exc.code == "MIG_INVALID_REQUEST"
    else:
        raise AssertionError("invalid capability path was accepted")


def test_transport_requires_tls_outside_loopback():
    try:
        MIGConfig("http://mig.example", "tenant-a")
    except ValueError:
        pass
    else:
        raise AssertionError("non-TLS remote URL was accepted")
