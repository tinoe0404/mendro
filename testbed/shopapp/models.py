"""Shop application Pydantic models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProductIn(BaseModel, frozen=True):
    """Input model for creating or updating a product."""

    name: str = Field(min_length=1)
    price_cents: int = Field(ge=0)
    stock: int = Field(ge=0, default=0)


class Product(BaseModel, frozen=True):
    """A product stored in the database."""

    id: int
    name: str
    price_cents: int
    stock: int


class SaleItemIn(BaseModel, frozen=True):
    """Input model for a sale line item."""

    product_id: int
    quantity: int = Field(ge=1)


class SaleItem(BaseModel, frozen=True):
    """A line item within a completed sale."""

    product_id: int
    product_name: str
    quantity: int
    unit_price_cents: int
    total_cents: int


class Sale(BaseModel, frozen=True):
    """A completed sale with line items."""

    id: int
    items: list[SaleItem]
    total_cents: int
    created_at: float
