"""FastAPI shop application factory."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, TypeVar

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from testbed.sandbox import SandboxGuard, guard_from_settings
from testbed.shopapp.config import Clock, ConfigStore
from testbed.shopapp.db import (
    DatabaseUnavailableError,
    InsufficientStockError,
    NotFoundError,
    ShopDatabase,
)
from testbed.shopapp.faults import FaultFlags
from testbed.shopapp.models import ProductIn, SaleItemIn
from testbed.shopapp.reports import CacheFiller, ReportCache

EXPORT_ROW_PAD_BYTES = 1024
from testbed.shopapp.workers import Sleeper, TimeSleeper, WorkerPool

_DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {"127.0.0.1", "::1", "localhost", "testclient"}
)
DEFAULT_MAX_RETRY_ATTEMPTS: int = 5
DEFAULT_RETRY_DELAY_S: float = 0.05

T = TypeVar("T")


def create_app(
    db: ShopDatabase,
    config_store: ConfigStore,
    clock: Clock,
    fault_flags: FaultFlags | None = None,
    allowed_hosts: set[str] | frozenset[str] | None = None,
    sandbox_guard: SandboxGuard | None = None,
    tmp_dir: Path | None = None,
    report_cache: ReportCache | None = None,
    logs_dir: Path | None = None,
    verbose_log_lines: int = 200,
    sleeper: Sleeper | None = None,
    max_retry_attempts: int = DEFAULT_MAX_RETRY_ATTEMPTS,
    retry_delay_s: float = DEFAULT_RETRY_DELAY_S,
    worker_pool: WorkerPool | None = None,
) -> FastAPI:
    """Create the shop FastAPI application with injected dependencies."""
    flags = fault_flags if fault_flags is not None else FaultFlags()
    admin_hosts = (
        frozenset(allowed_hosts)
        if allowed_hosts is not None
        else _DEFAULT_ALLOWED_HOSTS
    )
    guard = sandbox_guard if sandbox_guard is not None else guard_from_settings()
    export_tmp_dir = tmp_dir if tmp_dir is not None else guard.root / "app" / "tmp"
    cache = report_cache if report_cache is not None else ReportCache()
    cache_filler = CacheFiller(cache=cache, clock=clock)
    retry_sleeper = sleeper if sleeper is not None else TimeSleeper()

    # Set up access logger (FileHandler if logs_dir is injected, else NullHandler)
    file_handler: logging.Handler
    if logs_dir is not None:
        log_file_path = guard.resolve(logs_dir / "access.log")
        log_file_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        )
    else:
        file_handler = logging.NullHandler()

    app_logger = logging.getLogger(f"shopapp.{uuid.uuid4().hex}")
    app_logger.setLevel(logging.INFO)
    app_logger.addHandler(file_handler)
    app_logger.propagate = False

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncGenerator[None, None]:
        yield
        file_handler.close()
        app_logger.removeHandler(file_handler)

    app = FastAPI(title="Mendro Shop Testbed", lifespan=lifespan)
    app.state.logger = app_logger
    app.state.log_handler = file_handler

    def _maybe_reload_config() -> None:
        """Rate-limited config reload using the injected clock."""
        config_store.reload_if_changed()
        if worker_pool is not None:
            worker_pool.apply_config(
                config_store.config.background_workers,
                config_store.config.report_interval_s,
            )
        cache_filler.step(
            unbounded=flags.get("unbounded_cache"),
            kb_per_s=config_store.config.cache_fill_kb_per_s,
        )

    @app.middleware("http")
    async def request_lifecycle_middleware(
        request: Request, call_next: Any
    ) -> Response:
        _maybe_reload_config()
        response: Response = await call_next(request)
        if flags.get("verbose_logging"):
            padding = " " + ("X" * 128)
            for i in range(verbose_log_lines):
                app_logger.info(
                    "VERBOSE [%d] %s %s status=%d%s",
                    i,
                    request.method,
                    request.url.path,
                    response.status_code,
                    padding,
                )
        else:
            app_logger.info(
                "REQUEST %s %s status=%d",
                request.method,
                request.url.path,
                response.status_code,
            )
        return response

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(InsufficientStockError)
    async def insufficient_stock_handler(
        request: Request, exc: InsufficientStockError
    ) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(DatabaseUnavailableError)
    async def db_unavailable_handler(
        request: Request, exc: DatabaseUnavailableError
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    def _with_db_retry(op: Callable[[], T]) -> T:
        if not flags.get("db_retry_loop"):
            return op()
        attempts = 0
        while True:
            try:
                return op()
            except DatabaseUnavailableError:
                attempts += 1
                app_logger.warning(
                    "Database unavailable, retry attempt %d/%d",
                    attempts,
                    max_retry_attempts,
                )
                if attempts >= max_retry_attempts:
                    raise
                retry_sleeper.sleep(retry_delay_s)

    # --- Product routes ---

    @app.post("/products", status_code=201)
    def create_product(data: ProductIn) -> dict[str, Any]:
        product = _with_db_retry(lambda: db.add_product(data))
        return product.model_dump()

    @app.get("/products")
    def list_products() -> list[dict[str, Any]]:
        return [p.model_dump() for p in _with_db_retry(db.list_products)]

    @app.get("/products/{product_id}")
    def get_product(product_id: int) -> dict[str, Any]:
        return _with_db_retry(lambda: db.get_product(product_id)).model_dump()

    @app.put("/products/{product_id}")
    def update_product(product_id: int, data: ProductIn) -> dict[str, Any]:
        return _with_db_retry(lambda: db.update_product(product_id, data)).model_dump()

    @app.delete("/products/{product_id}", status_code=204)
    def delete_product(product_id: int) -> None:
        _with_db_retry(lambda: db.delete_product(product_id))

    # --- Sale routes ---

    @app.post("/sales", status_code=201)
    def create_sale(data: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
        try:
            items = [SaleItemIn(**item) for item in data["items"]]
        except ValidationError as exc:
            return JSONResponse(  # type: ignore[return-value]
                status_code=422, content={"detail": exc.errors()}
            )
        sale = _with_db_retry(lambda: db.create_sale(items))
        return sale.model_dump()

    @app.get("/sales")
    def list_sales() -> list[dict[str, Any]]:
        return [s.model_dump() for s in _with_db_retry(db.list_sales)]

    @app.get("/sales/{sale_id}")
    def get_sale(sale_id: int) -> dict[str, Any]:
        return _with_db_retry(lambda: db.get_sale(sale_id)).model_dump()

    # --- Export route ---

    @app.get("/export")
    def export_sales() -> Response:
        sales = _with_db_retry(db.list_sales)
        target_rows = max(0, config_store.config.export_rows)
        rows = ["id,total_cents,created_at,item_count"]
        for i in range(target_rows):
            if sales:
                s = sales[i % len(sales)]
                base_row = f"{s.id},{s.total_cents},{s.created_at},{len(s.items)}"
            else:
                base_row = "0,0,0,0"
            if len(base_row) < EXPORT_ROW_PAD_BYTES:
                padded_row = (
                    f"{base_row},{'X' * (EXPORT_ROW_PAD_BYTES - len(base_row) - 1)}"
                )
            else:
                padded_row = base_row
            rows.append(padded_row)
        csv_data = "\n".join(rows) + "\n"
        filename = f"export_{uuid.uuid4().hex}.csv"
        target_path = export_tmp_dir / filename
        resolved_path = guard.resolve(target_path)
        resolved_path.parent.mkdir(parents=True, exist_ok=True)
        resolved_path.write_text(csv_data, encoding="utf-8")
        content = resolved_path.read_text(encoding="utf-8")
        if not flags.get("export_leak"):
            resolved_path.unlink()
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # --- Report route ---

    @app.get("/report/{key}")
    def get_report(key: str) -> dict[str, Any]:
        cached_payload = cache.get(key)
        if cached_payload is not None:
            return {
                "key": key,
                "cached": True,
                "payload_len": len(cached_payload),
                "cache_size": len(cache),
            }
        payload_kb = config_store.config.report_payload_kb
        payload = "X" * (payload_kb * 1024)
        is_unbounded = flags.get("unbounded_cache")
        cache.put(key, payload, unbounded=is_unbounded)
        return {
            "key": key,
            "cached": False,
            "payload_len": len(payload),
            "cache_size": len(cache),
        }

    # --- Health ---

    @app.get("/health")
    def health() -> dict[str, Any]:
        db_ok = db.ping()
        return {
            "status": "ok" if db_ok else "degraded",
            "db_ok": db_ok,
            "config_version": config_store.version,
            "config_mtime": config_store.config_mtime,
            "config_last_error": config_store.last_error,
        }

    # --- Admin routes ---

    def _check_admin_host(request: Request) -> JSONResponse | None:
        if request.client is None or request.client.host not in admin_hosts:
            return JSONResponse(status_code=403, content={"detail": "Forbidden"})
        return None

    @app.get("/admin/faults")
    def get_faults(request: Request) -> Any:
        forbidden = _check_admin_host(request)
        if forbidden is not None:
            return forbidden
        return flags.all_flags()

    @app.post("/admin/faults/{name}")
    def set_fault(name: str, data: dict[str, Any], request: Request) -> Any:
        forbidden = _check_admin_host(request)
        if forbidden is not None:
            return forbidden
        try:
            flags.set(name, bool(data.get("enabled", False)))
        except KeyError:
            return JSONResponse(
                status_code=404,
                content={"detail": f"Unknown fault flag '{name}'"},
            )
        return {"name": name, "enabled": flags.get(name)}

    return app
