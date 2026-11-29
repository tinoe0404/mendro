"""HTTP client protocol and adapters for the load generator."""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from typing import Any, Protocol

_ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


@dataclass(frozen=True)
class Response:
    """Minimal HTTP response returned by the client adapters."""

    status: int
    ok: bool
    json_data: Any = None


class HttpClient(Protocol):
    """Protocol for HTTP clients used by the load runner."""

    def request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
    ) -> Response: ...


class TestClientAdapter:
    """Wraps a Starlette TestClient to satisfy HttpClient."""

    __test__ = False

    def __init__(self, test_client: Any) -> None:
        self._client = test_client

    def request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
    ) -> Response:
        resp = self._client.request(method, path, json=json)
        data: Any = None
        if resp.headers.get("content-type", "").startswith("application/json"):
            try:
                data = resp.json()
            except ValueError:
                data = None
        return Response(
            status=resp.status_code,
            ok=200 <= resp.status_code < 400,
            json_data=data,
        )


def _validate_loopback_url(base_url: str) -> str:
    """Validate that base_url is http:// to a loopback address.

    Uses urllib.parse.urlparse to avoid string-matching bypasses like
    ``http://127.0.0.1@evil.example``.
    """
    parsed = urllib.parse.urlparse(base_url)

    if parsed.scheme != "http":
        raise ValueError(f"Only http:// scheme is allowed, got {parsed.scheme!r}")

    hostname = parsed.hostname
    if hostname is None or hostname not in _ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(
            f"Only loopback hosts ({', '.join(sorted(_ALLOWED_LOOPBACK_HOSTS))}) "
            f"are allowed, got hostname {hostname!r} from URL {base_url!r}"
        )

    return base_url


class HttpxClient:
    """Real httpx-based HTTP client for VM use.

    Validates that base_url points to a loopback address.
    Constructed with trust_env=False and follow_redirects=False.
    Network errors become Response(status=0, ok=False).
    """

    def __init__(
        self,
        base_url: str,
        timeout: float = 5.0,
        *,
        transport: Any = None,
    ) -> None:
        import httpx

        _validate_loopback_url(base_url)
        kwargs: dict[str, Any] = {
            "base_url": base_url,
            "timeout": timeout,
            "trust_env": False,
            "follow_redirects": False,
        }
        if transport is not None:
            kwargs["transport"] = transport
        self._client = httpx.Client(**kwargs)

    def request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
    ) -> Response:
        import httpx

        try:
            resp = self._client.request(method, path, json=json)
            data: Any = None
            if resp.headers.get("content-type", "").startswith("application/json"):
                try:
                    data = resp.json()
                except ValueError:
                    data = None
            return Response(
                status=resp.status_code,
                ok=200 <= resp.status_code < 400,
                json_data=data,
            )
        except httpx.HTTPError:
            return Response(status=0, ok=False)

    def close(self) -> None:
        self._client.close()
