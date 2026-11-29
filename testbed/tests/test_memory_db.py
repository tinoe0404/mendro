"""Tests for the in-memory shop database."""

from __future__ import annotations

import pytest

from testbed.shopapp.db import (
    DatabaseUnavailableError,
    InsufficientStockError,
    NotFoundError,
)
from testbed.shopapp.memory_db import InMemoryShopDatabase
from testbed.shopapp.models import ProductIn, SaleItemIn


@pytest.fixture
def db() -> InMemoryShopDatabase:
    return InMemoryShopDatabase()


class TestProductCRUD:
    def test_add_and_get(self, db: InMemoryShopDatabase) -> None:
        product = db.add_product(ProductIn(name="Widget", price_cents=1500, stock=10))
        assert product.id == 1
        assert product.name == "Widget"
        assert product.price_cents == 1500
        assert product.stock == 10

        fetched = db.get_product(1)
        assert fetched.name == "Widget"

    def test_list_products(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="A", price_cents=100, stock=1))
        db.add_product(ProductIn(name="B", price_cents=200, stock=2))
        products = db.list_products()
        assert len(products) == 2
        names = {p.name for p in products}
        assert names == {"A", "B"}

    def test_update_product(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="Widget", price_cents=1500, stock=10))
        updated = db.update_product(
            1, ProductIn(name="Gadget", price_cents=2000, stock=5)
        )
        assert updated.name == "Gadget"
        assert updated.price_cents == 2000
        assert updated.stock == 5

    def test_delete_product(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="Widget", price_cents=1500, stock=10))
        db.delete_product(1)
        with pytest.raises(NotFoundError):
            db.get_product(1)

    def test_get_not_found(self, db: InMemoryShopDatabase) -> None:
        with pytest.raises(NotFoundError):
            db.get_product(999)

    def test_update_not_found(self, db: InMemoryShopDatabase) -> None:
        with pytest.raises(NotFoundError):
            db.update_product(999, ProductIn(name="X", price_cents=100))

    def test_delete_not_found(self, db: InMemoryShopDatabase) -> None:
        with pytest.raises(NotFoundError):
            db.delete_product(999)

    def test_auto_increment_ids(self, db: InMemoryShopDatabase) -> None:
        p1 = db.add_product(ProductIn(name="A", price_cents=100))
        p2 = db.add_product(ProductIn(name="B", price_cents=200))
        assert p2.id == p1.id + 1


class TestSales:
    def test_create_sale_decrements_stock(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="Widget", price_cents=1000, stock=10))
        sale = db.create_sale([SaleItemIn(product_id=1, quantity=3)])
        assert sale.id == 1
        assert len(sale.items) == 1
        assert sale.items[0].quantity == 3
        assert sale.items[0].unit_price_cents == 1000
        assert sale.items[0].total_cents == 3000
        assert sale.total_cents == 3000

        product = db.get_product(1)
        assert product.stock == 7

    def test_create_sale_multiple_items(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="A", price_cents=500, stock=10))
        db.add_product(ProductIn(name="B", price_cents=300, stock=5))
        sale = db.create_sale(
            [
                SaleItemIn(product_id=1, quantity=2),
                SaleItemIn(product_id=2, quantity=1),
            ]
        )
        assert sale.total_cents == 2 * 500 + 1 * 300
        assert db.get_product(1).stock == 8
        assert db.get_product(2).stock == 4

    def test_insufficient_stock_leaves_stock_unchanged(
        self, db: InMemoryShopDatabase
    ) -> None:
        db.add_product(ProductIn(name="Widget", price_cents=1000, stock=2))
        with pytest.raises(InsufficientStockError):
            db.create_sale([SaleItemIn(product_id=1, quantity=5)])

        product = db.get_product(1)
        assert product.stock == 2

    def test_insufficient_stock_multi_item_rollback(
        self, db: InMemoryShopDatabase
    ) -> None:
        db.add_product(ProductIn(name="A", price_cents=100, stock=10))
        db.add_product(ProductIn(name="B", price_cents=200, stock=1))
        with pytest.raises(InsufficientStockError):
            db.create_sale(
                [
                    SaleItemIn(product_id=1, quantity=5),
                    SaleItemIn(product_id=2, quantity=3),
                ]
            )
        assert db.get_product(1).stock == 10
        assert db.get_product(2).stock == 1

    def test_sale_product_not_found(self, db: InMemoryShopDatabase) -> None:
        with pytest.raises(NotFoundError):
            db.create_sale([SaleItemIn(product_id=999, quantity=1)])

    def test_get_sale(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="Widget", price_cents=1000, stock=10))
        db.create_sale([SaleItemIn(product_id=1, quantity=1)])
        sale = db.get_sale(1)
        assert sale.id == 1
        assert sale.total_cents == 1000

    def test_get_sale_not_found(self, db: InMemoryShopDatabase) -> None:
        with pytest.raises(NotFoundError):
            db.get_sale(999)

    def test_list_sales(self, db: InMemoryShopDatabase) -> None:
        db.add_product(ProductIn(name="Widget", price_cents=1000, stock=10))
        db.create_sale([SaleItemIn(product_id=1, quantity=1)])
        db.create_sale([SaleItemIn(product_id=1, quantity=2)])
        sales = db.list_sales()
        assert len(sales) == 2


class TestPing:
    def test_ping_returns_true(self, db: InMemoryShopDatabase) -> None:
        assert db.ping() is True

    def test_unavailable_ping_returns_false(self, db: InMemoryShopDatabase) -> None:
        db.set_available(False)
        assert db.ping() is False

    def test_unavailable_operations_raise(self, db: InMemoryShopDatabase) -> None:
        db.set_available(False)
        with pytest.raises(DatabaseUnavailableError):
            db.add_product(ProductIn(name="X", price_cents=100))

    def test_unavailable_then_available(self, db: InMemoryShopDatabase) -> None:
        db.set_available(False)
        assert db.ping() is False
        db.set_available(True)
        assert db.ping() is True
        p = db.add_product(ProductIn(name="X", price_cents=100))
        assert p.id == 1
