"""Tests for the shop app FastAPI routes and health endpoint."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest
import yaml
from starlette.exceptions import StarletteDeprecationWarning

from testbed.shopapp.app import create_app
from testbed.shopapp.config import ConfigStore
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.tests.conftest import FakeClock

with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"^Using `httpx` with `starlette\.testclient` is deprecated; install `httpx2` instead\.$",
        category=StarletteDeprecationWarning,
    )
    from starlette.testclient import TestClient


@pytest.fixture
def db() -> InMemoryShopDatabase:
    return InMemoryShopDatabase()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(start=1000.0)


@pytest.fixture
def config_store(tmp_path: Path, clock: FakeClock) -> ConfigStore:
    cfg_file = tmp_path / "settings.yaml"
    return ConfigStore(cfg_file, clock=clock)


@pytest.fixture
def client(
    db: InMemoryShopDatabase, config_store: ConfigStore, clock: FakeClock
) -> TestClient:
    app = create_app(db=db, config_store=config_store, clock=clock)
    return TestClient(app)


class TestProductRoutes:
    def test_create_product(self, client: TestClient) -> None:
        resp = client.post(
            "/products", json={"name": "Widget", "price_cents": 1500, "stock": 10}
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Widget"
        assert data["price_cents"] == 1500
        assert data["id"] == 1

    def test_get_product(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1500, "stock": 10}
        )
        resp = client.get("/products/1")
        assert resp.status_code == 200
        assert resp.json()["name"] == "Widget"

    def test_get_product_not_found(self, client: TestClient) -> None:
        resp = client.get("/products/999")
        assert resp.status_code == 404

    def test_list_products(self, client: TestClient) -> None:
        client.post("/products", json={"name": "A", "price_cents": 100})
        client.post("/products", json={"name": "B", "price_cents": 200})
        resp = client.get("/products")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_update_product(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1500, "stock": 10}
        )
        resp = client.put(
            "/products/1", json={"name": "Gadget", "price_cents": 2000, "stock": 5}
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Gadget"

    def test_update_product_not_found(self, client: TestClient) -> None:
        resp = client.put("/products/999", json={"name": "X", "price_cents": 100})
        assert resp.status_code == 404

    def test_delete_product(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1500, "stock": 10}
        )
        resp = client.delete("/products/1")
        assert resp.status_code == 204
        assert client.get("/products/1").status_code == 404

    def test_delete_product_not_found(self, client: TestClient) -> None:
        resp = client.delete("/products/999")
        assert resp.status_code == 404

    def test_create_product_validation_error(self, client: TestClient) -> None:
        resp = client.post("/products", json={"name": "", "price_cents": 100})
        assert resp.status_code == 422

    def test_create_product_negative_price(self, client: TestClient) -> None:
        resp = client.post("/products", json={"name": "X", "price_cents": -1})
        assert resp.status_code == 422


class TestSaleRoutes:
    def test_create_sale(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1000, "stock": 10}
        )
        resp = client.post("/sales", json={"items": [{"product_id": 1, "quantity": 3}]})
        assert resp.status_code == 201
        data = resp.json()
        assert data["total_cents"] == 3000
        assert len(data["items"]) == 1

    def test_create_sale_insufficient_stock(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1000, "stock": 2}
        )
        resp = client.post("/sales", json={"items": [{"product_id": 1, "quantity": 5}]})
        assert resp.status_code == 409

    def test_create_sale_product_not_found(self, client: TestClient) -> None:
        resp = client.post(
            "/sales", json={"items": [{"product_id": 999, "quantity": 1}]}
        )
        assert resp.status_code == 404

    def test_get_sale(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1000, "stock": 10}
        )
        client.post("/sales", json={"items": [{"product_id": 1, "quantity": 1}]})
        resp = client.get("/sales/1")
        assert resp.status_code == 200
        assert resp.json()["id"] == 1

    def test_get_sale_not_found(self, client: TestClient) -> None:
        resp = client.get("/sales/999")
        assert resp.status_code == 404

    def test_list_sales(self, client: TestClient) -> None:
        client.post(
            "/products", json={"name": "Widget", "price_cents": 1000, "stock": 10}
        )
        client.post("/sales", json={"items": [{"product_id": 1, "quantity": 1}]})
        client.post("/sales", json={"items": [{"product_id": 1, "quantity": 2}]})
        resp = client.get("/sales")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_create_sale_invalid_input(self, client: TestClient) -> None:
        resp = client.post("/sales", json={"items": [{"product_id": 1, "quantity": 0}]})
        assert resp.status_code == 422


class TestHealthEndpoint:
    def test_health_ok(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["db_ok"] is True

    def test_health_db_down(self, client: TestClient, db: InMemoryShopDatabase) -> None:
        db.set_available(False)
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["db_ok"] is False

    def test_data_route_503_when_db_down(
        self, client: TestClient, db: InMemoryShopDatabase
    ) -> None:
        db.set_available(False)
        resp = client.get("/products")
        assert resp.status_code == 503

        resp = client.post("/products", json={"name": "X", "price_cents": 100})
        assert resp.status_code == 503

    def test_health_shows_config_info(self, client: TestClient) -> None:
        resp = client.get("/health")
        data = resp.json()
        assert "config_version" in data
        assert "config_last_error" in data


class TestConfigReloadViaHealth:
    def test_reload_visible_after_interval(
        self,
        tmp_path: Path,
        db: InMemoryShopDatabase,
    ) -> None:
        cfg_file = tmp_path / "settings.yaml"
        cfg_file.write_text(yaml.dump({"reload_interval_s": 5.0, "log_level": "INFO"}))
        clock = FakeClock(start=1000.0)
        store = ConfigStore(cfg_file, clock=clock)
        store.load()
        app = create_app(db=db, config_store=store, clock=clock)
        client = TestClient(app)

        resp = client.get("/health")
        v1 = resp.json()["config_version"]

        cfg_file.write_text(yaml.dump({"reload_interval_s": 5.0, "log_level": "DEBUG"}))

        clock.advance(1.0)
        resp = client.get("/health")
        assert resp.json()["config_version"] == v1

        clock.advance(5.0)
        resp = client.get("/health")
        assert resp.json()["config_version"] > v1


def test_unrelated_user_warning_not_suppressed() -> None:
    """Narrow Starlette filter must not suppress unrelated UserWarnings."""
    with pytest.warns(UserWarning, match="unrelated test warning"):
        warnings.warn("unrelated test warning", UserWarning, stacklevel=2)
