"""Tests that pg_db imports safely and handles ping without real psycopg."""

from __future__ import annotations

import sys
from types import TracebackType
from typing import Self

import pytest


class _FakePsycopgError(Exception):
    """Fake base psycopg.Error class."""


class _FakeOperationalError(_FakePsycopgError):
    """Fake Error subclass raised when connect() fails."""


class _FakeCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None

    def execute(self, query: str) -> None:
        self.queries.append(query)


class _FakeConnection:
    def __init__(self) -> None:
        self.autocommit = True
        self.cursor_obj = _FakeCursor()

    def cursor(self) -> _FakeCursor:
        return self.cursor_obj


class _FailingPsycopgModule:
    Error = _FakePsycopgError

    def connect(self, conninfo: str) -> _FakeConnection:
        raise _FakeOperationalError(f"cannot connect to {conninfo}")


class _WorkingPsycopgModule:
    Error = _FakePsycopgError

    def __init__(self) -> None:
        self.conn = _FakeConnection()

    def connect(self, conninfo: str) -> _FakeConnection:
        return self.conn


def test_pg_db_module_imports_without_psycopg() -> None:
    """The module must import cleanly even when psycopg is not available."""
    from testbed.shopapp import pg_db

    assert hasattr(pg_db, "PostgresShopDatabase")


def test_pg_db_construction_raises_without_psycopg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Constructing PostgresShopDatabase without psycopg raises ImportError."""
    from testbed.shopapp.pg_db import PostgresShopDatabase

    monkeypatch.setitem(sys.modules, "psycopg", None)
    with pytest.raises(ImportError, match="psycopg"):
        PostgresShopDatabase(conninfo="dbname=test")


def test_pg_db_ping_returns_false_on_psycopg_error() -> None:
    """ping() catches Error subclasses from the injected psycopg module."""
    from testbed.shopapp.pg_db import PostgresShopDatabase

    db = PostgresShopDatabase(
        conninfo="dbname=test", psycopg_module=_FailingPsycopgModule()
    )
    assert db.ping() is False


def test_pg_db_ping_returns_true_when_connect_succeeds() -> None:
    """ping() returns True and sets autocommit=False on a working connection."""
    from testbed.shopapp.pg_db import PostgresShopDatabase

    fake_pg = _WorkingPsycopgModule()
    db = PostgresShopDatabase(conninfo="dbname=test", psycopg_module=fake_pg)
    assert db.ping() is True
    assert fake_pg.conn.autocommit is False
    assert fake_pg.conn.cursor_obj.queries == ["SELECT 1"]
