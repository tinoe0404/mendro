"""In-memory implementation of ShopDatabase for testing."""

from __future__ import annotations

import time

from testbed.shopapp.db import (
    DatabaseUnavailableError,
    InsufficientStockError,
    NotFoundError,
)
from testbed.shopapp.models import Product, ProductIn, Sale, SaleItem, SaleItemIn


class InMemoryShopDatabase:
    """Thread-unsafe in-memory shop database for unit testing."""

    def __init__(self) -> None:
        self._products: dict[int, Product] = {}
        self._sales: dict[int, Sale] = {}
        self._next_product_id = 1
        self._next_sale_id = 1
        self._available = True

    def set_available(self, available: bool) -> None:
        """Toggle database availability for simulating outages."""
        self._available = available

    def _check_available(self) -> None:
        if not self._available:
            raise DatabaseUnavailableError("Database is unavailable")

    def ping(self) -> bool:
        return self._available

    def add_product(self, data: ProductIn) -> Product:
        self._check_available()
        product = Product(
            id=self._next_product_id,
            name=data.name,
            price_cents=data.price_cents,
            stock=data.stock,
        )
        self._products[product.id] = product
        self._next_product_id += 1
        return product

    def get_product(self, product_id: int) -> Product:
        self._check_available()
        product = self._products.get(product_id)
        if product is None:
            raise NotFoundError(f"Product {product_id} not found")
        return product

    def list_products(self) -> list[Product]:
        self._check_available()
        return list(self._products.values())

    def update_product(self, product_id: int, data: ProductIn) -> Product:
        self._check_available()
        if product_id not in self._products:
            raise NotFoundError(f"Product {product_id} not found")
        updated = Product(
            id=product_id,
            name=data.name,
            price_cents=data.price_cents,
            stock=data.stock,
        )
        self._products[product_id] = updated
        return updated

    def delete_product(self, product_id: int) -> None:
        self._check_available()
        if product_id not in self._products:
            raise NotFoundError(f"Product {product_id} not found")
        del self._products[product_id]

    def create_sale(self, items: list[SaleItemIn]) -> Sale:
        self._check_available()
        # Phase 1: validate all items and compute decrements
        sale_items: list[SaleItem] = []
        decrements: list[tuple[int, int]] = []
        for item_in in items:
            product = self._products.get(item_in.product_id)
            if product is None:
                raise NotFoundError(f"Product {item_in.product_id} not found")
            if product.stock < item_in.quantity:
                raise InsufficientStockError(
                    f"Product {item_in.product_id} has {product.stock} units, "
                    f"requested {item_in.quantity}"
                )
            sale_items.append(
                SaleItem(
                    product_id=product.id,
                    product_name=product.name,
                    quantity=item_in.quantity,
                    unit_price_cents=product.price_cents,
                    total_cents=product.price_cents * item_in.quantity,
                )
            )
            decrements.append((product.id, item_in.quantity))

        # Phase 2: apply decrements atomically (all validated above)
        for product_id, qty in decrements:
            old = self._products[product_id]
            self._products[product_id] = Product(
                id=old.id,
                name=old.name,
                price_cents=old.price_cents,
                stock=old.stock - qty,
            )

        total = sum(si.total_cents for si in sale_items)
        sale = Sale(
            id=self._next_sale_id,
            items=sale_items,
            total_cents=total,
            created_at=time.time(),
        )
        self._sales[sale.id] = sale
        self._next_sale_id += 1
        return sale

    def get_sale(self, sale_id: int) -> Sale:
        self._check_available()
        sale = self._sales.get(sale_id)
        if sale is None:
            raise NotFoundError(f"Sale {sale_id} not found")
        return sale

    def list_sales(self) -> list[Sale]:
        self._check_available()
        return list(self._sales.values())
