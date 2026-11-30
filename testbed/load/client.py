"""HTTP client protocol and adapters for the load generator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from testbed.loopback import validate_loopback_url

_validate_loopback_url = validate_loopback_url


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
