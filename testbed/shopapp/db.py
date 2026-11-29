"""Shop database protocol and error types."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from testbed.shopapp.models import Product, ProductIn, Sale, SaleItemIn


class NotFoundError(Exception):
    """Raised when a requested record does not exist."""


class InsufficientStockError(Exception):
    """Raised when a sale requests more units than available."""


class DatabaseUnavailableError(Exception):
    """Raised when the database cannot be reached."""


@runtime_checkable
class ShopDatabase(Protocol):
    """Protocol for the shop database layer."""

    def add_product(self, data: ProductIn) -> Product: ...
    def get_product(self, product_id: int) -> Product: ...
    def list_products(self) -> list[Product]: ...
    def update_product(self, product_id: int, data: ProductIn) -> Product: ...
    def delete_product(self, product_id: int) -> None: ...
    def create_sale(self, items: list[SaleItemIn]) -> Sale: ...
    def get_sale(self, sale_id: int) -> Sale: ...
    def list_sales(self) -> list[Sale]: ...
    def ping(self) -> bool: ...
