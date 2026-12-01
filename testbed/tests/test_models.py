"""Tests for shop app Pydantic models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from testbed.shopapp.models import Product, ProductIn, Sale, SaleItem, SaleItemIn


class TestProductIn:
    def test_valid_product(self) -> None:
        p = ProductIn(name="Widget", price_cents=1500, stock=10)
        assert p.name == "Widget"
        assert p.price_cents == 1500
        assert p.stock == 10

    def test_default_stock_is_zero(self) -> None:
        p = ProductIn(name="Widget", price_cents=500)
        assert p.stock == 0

    def test_rejects_empty_name(self) -> None:
        with pytest.raises(ValidationError, match="name"):
            ProductIn(name="", price_cents=100)

    def test_rejects_negative_price(self) -> None:
        with pytest.raises(ValidationError, match="price_cents"):
            ProductIn(name="Widget", price_cents=-1)

    def test_rejects_negative_stock(self) -> None:
        with pytest.raises(ValidationError, match="stock"):
            ProductIn(name="Widget", price_cents=100, stock=-1)

    def test_is_frozen(self) -> None:
        p = ProductIn(name="Widget", price_cents=100)
        with pytest.raises(ValidationError):
            p.name = "Other"  # type: ignore[misc]


class TestProduct:
    def test_round_trip(self) -> None:
        p = Product(id=1, name="Widget", price_cents=1500, stock=10)
        assert p.id == 1
        assert p.name == "Widget"
        assert p.price_cents == 1500
        assert p.stock == 10

    def test_is_frozen(self) -> None:
        p = Product(id=1, name="Widget", price_cents=1500, stock=10)
        with pytest.raises(ValidationError):
            p.id = 2  # type: ignore[misc]


class TestSaleItemIn:
    def test_valid_item(self) -> None:
        item = SaleItemIn(product_id=1, quantity=3)
        assert item.product_id == 1
        assert item.quantity == 3

    def test_rejects_zero_quantity(self) -> None:
        with pytest.raises(ValidationError, match="quantity"):
            SaleItemIn(product_id=1, quantity=0)

    def test_rejects_negative_quantity(self) -> None:
        with pytest.raises(ValidationError, match="quantity"):
            SaleItemIn(product_id=1, quantity=-1)


class TestSaleItem:
    def test_round_trip(self) -> None:
        item = SaleItem(
            product_id=1,
            product_name="Widget",
            quantity=2,
            unit_price_cents=500,
            total_cents=1000,
        )
        assert item.product_name == "Widget"
        assert item.total_cents == 1000


class TestSale:
    def test_round_trip(self) -> None:
        sale = Sale(
            id=1,
            items=[
                SaleItem(
                    product_id=1,
                    product_name="Widget",
                    quantity=2,
                    unit_price_cents=500,
                    total_cents=1000,
                )
            ],
            total_cents=1000,
            created_at=1234567890.0,
        )
        assert sale.id == 1
        assert len(sale.items) == 1
        assert sale.total_cents == 1000

    def test_is_frozen(self) -> None:
        sale = Sale(
            id=1,
            items=[],
            total_cents=0,
            created_at=1234567890.0,
        )
        with pytest.raises(ValidationError):
            sale.id = 2  # type: ignore[misc]
