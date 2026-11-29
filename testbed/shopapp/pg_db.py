"""PostgreSQL implementation of ShopDatabase with lazy psycopg import."""

from __future__ import annotations

from typing import Any

from testbed.shopapp.db import (
    DatabaseUnavailableError,
    InsufficientStockError,
    NotFoundError,
)
from testbed.shopapp.models import Product, ProductIn, Sale, SaleItem, SaleItemIn


class PostgresShopDatabase:
    """ShopDatabase backed by PostgreSQL via psycopg (VM only)."""

    def __init__(self, conninfo: str, psycopg_module: Any = None) -> None:
        if psycopg_module is None:
            try:
                import psycopg  # type: ignore[import-not-found]
            except ImportError as exc:
                raise ImportError(
                    "psycopg is required for PostgresShopDatabase. "
                    "Install it in the VM with: pip install 'psycopg[binary]'"
                ) from exc
            psycopg_module = psycopg
        self._conninfo = conninfo
        self._psycopg: Any = psycopg_module
        self._conn: Any = None

    def _connect(self) -> Any:
        if self._conn is None:
            self._conn = self._psycopg.connect(self._conninfo)
            self._conn.autocommit = False
        return self._conn

    def ping(self) -> bool:
        try:
            with self._connect().cursor() as cur:
                cur.execute("SELECT 1")
            return True
        except (self._psycopg.Error, OSError):
            self._conn = None
            return False

    def add_product(self, data: ProductIn) -> Product:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO products (name, price_cents, stock) VALUES (%s, %s, %s) RETURNING id",
                (data.name, data.price_cents, data.stock),
            )
            row = cur.fetchone()
            assert row is not None
            self._conn.commit()
            return Product(
                id=int(row[0]),
                name=data.name,
                price_cents=data.price_cents,
                stock=data.stock,
            )

    def get_product(self, product_id: int) -> Product:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, price_cents, stock FROM products WHERE id = %s",
                (product_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError(f"Product {product_id} not found")
            return Product(
                id=int(row[0]),
                name=str(row[1]),
                price_cents=int(row[2]),
                stock=int(row[3]),
            )

    def list_products(self) -> list[Product]:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute("SELECT id, name, price_cents, stock FROM products ORDER BY id")
            return [
                Product(
                    id=int(r[0]), name=str(r[1]), price_cents=int(r[2]), stock=int(r[3])
                )
                for r in cur.fetchall()
            ]

    def update_product(self, product_id: int, data: ProductIn) -> Product:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE products SET name = %s, price_cents = %s, stock = %s WHERE id = %s RETURNING id",
                (data.name, data.price_cents, data.stock, product_id),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError(f"Product {product_id} not found")
            self._conn.commit()
            return Product(
                id=int(row[0]),
                name=data.name,
                price_cents=data.price_cents,
                stock=data.stock,
            )

    def delete_product(self, product_id: int) -> None:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute(
                "DELETE FROM products WHERE id = %s RETURNING id", (product_id,)
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError(f"Product {product_id} not found")
            self._conn.commit()

    def create_sale(self, items: list[SaleItemIn]) -> Sale:
        self._ensure_available()
        with self._conn.cursor() as cur:
            sale_items: list[SaleItem] = []
            total = 0

            for item_in in items:
                cur.execute(
                    "SELECT id, name, price_cents, stock FROM products WHERE id = %s FOR UPDATE",
                    (item_in.product_id,),
                )
                row = cur.fetchone()
                if row is None:
                    self._conn.rollback()
                    raise NotFoundError(f"Product {item_in.product_id} not found")
                stock = int(row[3])
                if stock < item_in.quantity:
                    self._conn.rollback()
                    raise InsufficientStockError(
                        f"Product {item_in.product_id} has {stock} units, "
                        f"requested {item_in.quantity}"
                    )
                line_total = int(row[2]) * item_in.quantity
                sale_items.append(
                    SaleItem(
                        product_id=int(row[0]),
                        product_name=str(row[1]),
                        quantity=item_in.quantity,
                        unit_price_cents=int(row[2]),
                        total_cents=line_total,
                    )
                )
                total += line_total
                cur.execute(
                    "UPDATE products SET stock = stock - %s WHERE id = %s",
                    (item_in.quantity, item_in.product_id),
                )

            cur.execute(
                "INSERT INTO sales (total_cents) VALUES (%s) RETURNING id, created_at",
                (total,),
            )
            sale_row = cur.fetchone()
            assert sale_row is not None
            sale_id = int(sale_row[0])
            created_at = float(sale_row[1])

            for si in sale_items:
                cur.execute(
                    "INSERT INTO sale_items (sale_id, product_id, product_name, quantity, "
                    "unit_price_cents, total_cents) VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        sale_id,
                        si.product_id,
                        si.product_name,
                        si.quantity,
                        si.unit_price_cents,
                        si.total_cents,
                    ),
                )

            self._conn.commit()
            return Sale(
                id=sale_id, items=sale_items, total_cents=total, created_at=created_at
            )

    def get_sale(self, sale_id: int) -> Sale:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT id, total_cents, created_at FROM sales WHERE id = %s",
                (sale_id,),
            )
            sale_row = cur.fetchone()
            if sale_row is None:
                raise NotFoundError(f"Sale {sale_id} not found")
            cur.execute(
                "SELECT product_id, product_name, quantity, unit_price_cents, total_cents "
                "FROM sale_items WHERE sale_id = %s ORDER BY product_id",
                (sale_id,),
            )
            items = [
                SaleItem(
                    product_id=int(r[0]),
                    product_name=str(r[1]),
                    quantity=int(r[2]),
                    unit_price_cents=int(r[3]),
                    total_cents=int(r[4]),
                )
                for r in cur.fetchall()
            ]
            return Sale(
                id=int(sale_row[0]),
                items=items,
                total_cents=int(sale_row[1]),
                created_at=float(sale_row[2]),
            )

    def list_sales(self) -> list[Sale]:
        self._ensure_available()
        with self._conn.cursor() as cur:
            cur.execute("SELECT id FROM sales ORDER BY id")
            sale_ids = [int(r[0]) for r in cur.fetchall()]
        return [self.get_sale(sid) for sid in sale_ids]

    def _ensure_available(self) -> None:
        if not self.ping():
            raise DatabaseUnavailableError("Database connection lost")
