"""Tests for HTTP client adapters: MockTransport, loopback, scheme, redirects, trust_env."""

from __future__ import annotations

import warnings
from pathlib import Path

import httpx
import pytest
from starlette.exceptions import StarletteDeprecationWarning

from testbed.load.client import HttpxClient, TestClientAdapter
from testbed.sandbox import SandboxGuard
from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.tests.conftest import FakeClock


class TestTestClientAdapter:
    """TestClientAdapter wraps Starlette TestClient correctly."""

    def test_adapter_returns_status_and_ok(self, tmp_path: Path) -> None:
        db = InMemoryShopDatabase()
        clock = FakeClock()
        store = ConfigStore(tmp_path / "settings.yaml", clock=clock)
        app = create_app(
            db=db,
            config_store=store,
            clock=clock,
            sandbox_guard=SandboxGuard(tmp_path),
        )

        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"^Using `httpx` with `starlette\.testclient` is deprecated",
                category=StarletteDeprecationWarning,
            )
            from starlette.testclient import TestClient

        tc = TestClient(app)
        adapter = TestClientAdapter(tc)
        resp = adapter.request("GET", "/health")
        assert resp.status == 200
        assert resp.ok is True


class TestHttpxClientMockTransport:
    """HttpxClient with MockTransport returns correct status and ok."""

    def test_mock_transport_returns_status(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"status": "ok"})

        transport = httpx.MockTransport(handler)
        client = HttpxClient("http://127.0.0.1:8000", transport=transport)
        try:
            result = client.request("GET", "/health")
            assert result.status == 200
            assert result.ok is True
            assert result.json_data == {"status": "ok"}
        finally:
            client.close()

    def test_connection_error_becomes_status_0(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection refused")

        transport = httpx.MockTransport(handler)
        client = HttpxClient("http://127.0.0.1:8000", transport=transport)
        try:
            result = client.request("GET", "/health")
            assert result.status == 0
            assert result.ok is False
        finally:
            client.close()


class TestHttpxClientLoopbackValidation:
    """URL validation rejects non-loopback hosts and non-http schemes."""

    def test_non_loopback_host_rejected(self) -> None:
        with pytest.raises(ValueError, match="loopback"):
            HttpxClient("http://evil.example.com:8000")

    def test_userinfo_bypass_rejected(self) -> None:
        """http://127.0.0.1@evil.example must be rejected."""
        with pytest.raises(ValueError, match="loopback"):
            HttpxClient("http://127.0.0.1@evil.example:8000")

    def test_https_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="http://"):
            HttpxClient("https://127.0.0.1:8000")

    @pytest.mark.parametrize(
        "url",
        [
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://[::1]:8000",
        ],
    )
    def test_loopback_http_accepted(self, url: str) -> None:
        transport = httpx.MockTransport(lambda req: httpx.Response(200))
        client = HttpxClient(url, transport=transport)
        try:
            resp = client.request("GET", "/health")
            assert resp.status == 200
        finally:
            client.close()


class TestHttpxClientRedirect:
    """A 302 redirect is NOT followed."""

    def test_302_not_followed(self) -> None:
        call_count = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return httpx.Response(
                    302, headers={"Location": "http://evil.example.com/steal"}
                )
            return httpx.Response(200)

        transport = httpx.MockTransport(handler)
        client = HttpxClient("http://127.0.0.1:8000", transport=transport)
        try:
            resp = client.request("GET", "/redirect-test")
            assert resp.status == 302, "Should return the 302, not follow it"
            assert call_count == 1, "Should make only one request, not follow redirect"
        finally:
            client.close()


class TestHttpxClientTrustEnv:
    """HttpxClient is built with trust_env=False."""

    def test_trust_env_false(self) -> None:
        transport = httpx.MockTransport(lambda req: httpx.Response(200))
        client = HttpxClient("http://127.0.0.1:8000", transport=transport)
        try:
            assert client._client._trust_env is False
        finally:
            client.close()
