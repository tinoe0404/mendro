"""Tests that pg_db module imports safely without psycopg installed."""

from __future__ import annotations

import pytest


def test_pg_db_module_imports_without_psycopg() -> None:
    """The module must import cleanly even when psycopg is not available."""
    from testbed.shopapp import pg_db

    assert hasattr(pg_db, "PostgresShopDatabase")


def test_pg_db_construction_raises_without_psycopg() -> None:
    """Constructing PostgresShopDatabase without psycopg raises ImportError."""
    from testbed.shopapp.pg_db import PostgresShopDatabase

    with pytest.raises(ImportError, match="psycopg"):
        PostgresShopDatabase(conninfo="dbname=test")
