"""MIG v0.1 client boundary for AROS.

This module implements the HTTP binding only. It is transport glue, not an
intelligence engine. It deliberately does not retry invocations automatically.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import re
import urllib.error
import urllib.request
import uuid
from typing import Any, Callable


class MIGError(RuntimeError):
    """A protocol, transport, or authorization failure."""

    def __init__(self, message: str, *, code: str = "MIG_INTERNAL",
                 retryable: bool = False, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.status = status


@dataclass(frozen=True)
class MIGConfig:
    base_url: str
    tenant_id: str
    bearer_token: str | None = None
    timeout_seconds: float = 5.0
    version: str = "0.1"
    # Invocation is read-only unless the capability is explicitly allowlisted.
    allowed_capabilities: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not self.base_url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise ValueError("MIG requires HTTPS except for loopback development")
        if not self.tenant_id.strip():
            raise ValueError("tenant_id is required")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")


Transport = Callable[[str, str, dict[str, str], dict[str, Any] | None, float], dict[str, Any]]


def _stdlib_transport(method: str, url: str, headers: dict[str, str],
                      body: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            parsed = json.loads(raw.decode() or "{}")
            err = parsed.get("error", {})
        except (ValueError, AttributeError):
            err = {}
        raise MIGError(err.get("message", str(exc)),
                       code=err.get("code", "MIG_UNAVAILABLE"),
                       retryable=bool(err.get("retryable", exc.code >= 500)),
                       status=exc.code) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MIGError(str(exc), code="MIG_UNAVAILABLE", retryable=True) from exc
    try:
        return json.loads(raw.decode() or "{}")
    except ValueError as exc:
        raise MIGError("MIG returned invalid JSON", code="MIG_INVALID_RESPONSE") from exc


class MIGClient:
    """Small MIG HTTP binding client with explicit capability authorization."""

    def __init__(self, config: MIGConfig, transport: Transport | None = None):
        self.config = config
        self._transport = transport or _stdlib_transport

    def _header(self, *, deadline_ms: int | None = None,
                idempotency_key: str | None = None,
                traceparent: str | None = None) -> dict[str, Any]:
        h: dict[str, Any] = {
            "mig_version": self.config.version,
            "message_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "tenant_id": self.config.tenant_id,
            "meta": {"aros.component": "aros-mig-adapter"},
        }
        if deadline_ms is not None:
            h["deadline_ms"] = int(deadline_ms)
        if idempotency_key:
            h["idempotency_key"] = idempotency_key
        if traceparent:
            h["traceparent"] = traceparent
        return h

    def _request(self, method: str, path: str,
                 body: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/json", "Content-Type": "application/json",
                   "X-Tenant-ID": self.config.tenant_id}
        if self.config.bearer_token:
            headers["Authorization"] = "Bearer " + self.config.bearer_token
        result = self._transport(method, self.config.base_url.rstrip("/") + path,
                                 headers, body, self.config.timeout_seconds)
        if not isinstance(result, dict):
            raise MIGError("MIG response must be a JSON object", code="MIG_INVALID_RESPONSE")
        return result

    def hello(self) -> dict[str, Any]:
        return self._request("POST", "/mig/v0.1/hello", {
            "header": self._header(),
            "supported_versions": [self.config.version],
            "requested_bindings": ["http"],
        })

    def discover(self, query: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"header": self._header(),
                                "include_schema_refs": True, "include_qos": True}
        if query:
            body["query"] = query
        return self._request("POST", "/mig/v0.1/discover", body)

    def invoke(self, capability: str, payload: dict[str, Any], *,
               deadline_ms: int = 5000, idempotency_key: str | None = None,
               traceparent: str | None = None) -> dict[str, Any]:
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", capability):
            raise MIGError("invalid capability identifier", code="MIG_INVALID_REQUEST")
        if capability not in self.config.allowed_capabilities:
            raise MIGError("capability is not allowlisted for AROS",
                           code="MIG_FORBIDDEN", retryable=False)
        if deadline_ms <= 0:
            raise ValueError("deadline_ms must be positive")
        return self._request("POST", "/mig/v0.1/invoke/" + capability, {
            "header": self._header(deadline_ms=deadline_ms,
                                   idempotency_key=idempotency_key,
                                   traceparent=traceparent),
            "payload": payload,
        })

    def publish(self, topic: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not re.fullmatch(r"aros\\.[a-zA-Z0-9_.-]+", topic):
            raise MIGError("AROS event topics must use the aros. namespace",
                           code="MIG_FORBIDDEN")
        return self._request("POST", "/mig/v0.1/publish/" + topic, {
            "header": self._header(), "payload": payload,
        })

    def heartbeat(self, interval_ms: int = 15000) -> dict[str, Any]:
        if interval_ms <= 0:
            raise ValueError("interval_ms must be positive")
        return self._request("POST", "/mig/v0.1/heartbeat", {
            "header": self._header(), "interval_ms": interval_ms,
        })
