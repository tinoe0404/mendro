"""Shop application entrypoint and composition root."""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from typing import Any

from fastapi import FastAPI

from testbed.sandbox import SandboxError, SandboxGuard, guard_from_settings
from testbed.settings import TestbedSettings, load_settings
from testbed.shopapp.app import create_app
from testbed.shopapp.config import Clock, ConfigStore
from testbed.shopapp.db import ShopDatabase
from testbed.shopapp.pg_db import PostgresShopDatabase
from testbed.shopapp.workers import Sleeper, TimeSleeper, WorkerPool


class SystemClock:
    """Real wall-clock for production runtime."""

    def time(self) -> float:
        return time.time()


def build_runtime(
    settings: TestbedSettings | None = None,
    db: ShopDatabase | None = None,
    clock: Clock | None = None,
    sleeper: Sleeper | None = None,
    allowed_hosts: set[str] | frozenset[str] = frozenset({"127.0.0.1", "::1"}),
) -> tuple[FastAPI, WorkerPool]:
    """Pure factory function wiring the FastAPI app and WorkerPool.

    The WorkerPool is created configured but not started.
    """
    app_settings = settings if settings is not None else load_settings()
    app_clock = clock if clock is not None else SystemClock()
    app_sleeper = sleeper if sleeper is not None else TimeSleeper()

    if db is None:
        raise ValueError("ShopDatabase instance must be provided to build_runtime")

    config_store = ConfigStore(app_settings.config_file, clock=app_clock)
    config_store.load()

    guard = SandboxGuard(app_settings.sandbox_root)

    pool = WorkerPool(
        count=config_store.config.background_workers,
        interval_s=config_store.config.report_interval_s,
        sleeper=app_sleeper,
    )

    app = create_app(
        db=db,
        config_store=config_store,
        clock=app_clock,
        sandbox_guard=guard,
        tmp_dir=app_settings.tmp_dir,
        logs_dir=app_settings.logs_dir,
        sleeper=app_sleeper,
        worker_pool=pool,
        allowed_hosts=allowed_hosts,
    )

    return app, pool


def main(argv: list[str] | None = None) -> int:
    """Run the shop application server."""
    parser = argparse.ArgumentParser(description="Mendro shop application server")
    parser.add_argument("--host", default="127.0.0.1", type=str)
    parser.add_argument("--port", default="8000", type=str)

    try:
        args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else 1

    # a. Validate host and port
    if args.host != "127.0.0.1":
        print(
            f"Error: --host must be exactly '127.0.0.1', got {args.host!r}",
            file=sys.stderr,
        )
        return 1

    try:
        port_num = int(args.port)
        if not (1024 <= port_num <= 65535):
            raise ValueError(f"Port out of range: {port_num}")
    except (ValueError, TypeError):
        print(
            f"Error: --port must be an integer between 1024 and 65535, got {args.port!r}",
            file=sys.stderr,
        )
        return 1

    # b. Mount guard BEFORE building anything else
    settings = load_settings()
    guard = guard_from_settings(settings)
    try:
        guard.require_mounted()
    except SandboxError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    # d. Build PostgresShopDatabase from DSN (never log or print DSN)
    dsn = os.environ.get("TESTBED_DATABASE_DSN", "dbname=shopapp user=mendro")
    db = PostgresShopDatabase(dsn)

    # c. Build runtime (app and unstarted pool)
    app, pool = build_runtime(settings=settings, db=db)

    # e. Lazy uvicorn import, signal handling, and server execution
    import uvicorn

    config = uvicorn.Config(
        app=app,
        host=args.host,
        port=port_num,
        log_level="info",
        access_log=False,
    )
    server = uvicorn.Server(config)

    orig_sigint = signal.getsignal(signal.SIGINT)
    orig_sigterm = signal.getsignal(signal.SIGTERM)

    def _handle_shutdown(signum: int, frame: Any) -> None:
        server.should_exit = True

    try:
        signal.signal(signal.SIGINT, _handle_shutdown)
        signal.signal(signal.SIGTERM, _handle_shutdown)

        pool.start()
        server.run()
    finally:
        pool.stop(timeout_s=2.0)
        signal.signal(signal.SIGINT, orig_sigint)
        signal.signal(signal.SIGTERM, orig_sigterm)

    return 0


if __name__ == "__main__":
    sys.exit(main())
