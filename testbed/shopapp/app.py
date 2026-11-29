"""FastAPI shop application factory."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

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
from testbed.shopapp.reports import ReportCache

_DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {"127.0.0.1", "::1", "localhost", "testclient"}
)


def create_app(
    db: ShopDatabase,
    config_store: ConfigStore,
    clock: Clock,
    fault_flags: FaultFlags | None = None,
    allowed_hosts: set[str] | frozenset[str] | None = None,
    sandbox_guard: SandboxGuard | None = None,
    tmp_dir: Path | None = None,
    report_cache: ReportCache | None = None,
) -> FastAPI:
    """Create the shop FastAPI application with injected dependencies."""
    app = FastAPI(title="Mendro Shop Testbed")
    flags = fault_flags if fault_flags is not None else FaultFlags()
    admin_hosts = (
        frozenset(allowed_hosts)
        if allowed_hosts is not None
        else _DEFAULT_ALLOWED_HOSTS
    )
    guard = sandbox_guard if sandbox_guard is not None else guard_from_settings()
    export_tmp_dir = tmp_dir if tmp_dir is not None else guard.root / "app" / "tmp"
    cache = report_cache if report_cache is not None else ReportCache()

    def _maybe_reload_config() -> None:
        """Rate-limited config reload using the injected clock."""
        config_store.reload_if_changed()

    @app.middleware("http")
    async def reload_config_middleware(request: Request, call_next: Any) -> Response:
        _maybe_reload_config()
        return await call_next(request)  # type: ignore[no-any-return]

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

    # --- Product routes ---

    @app.post("/products", status_code=201)
    def create_product(data: ProductIn) -> dict[str, Any]:
        product = db.add_product(data)
        return product.model_dump()

    @app.get("/products")
    def list_products() -> list[dict[str, Any]]:
        return [p.model_dump() for p in db.list_products()]

    @app.get("/products/{product_id}")
    def get_product(product_id: int) -> dict[str, Any]:
        return db.get_product(product_id).model_dump()

    @app.put("/products/{product_id}")
    def update_product(product_id: int, data: ProductIn) -> dict[str, Any]:
        return db.update_product(product_id, data).model_dump()

    @app.delete("/products/{product_id}", status_code=204)
    def delete_product(product_id: int) -> None:
        db.delete_product(product_id)

    # --- Sale routes ---

    @app.post("/sales", status_code=201)
    def create_sale(data: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
        try:
            items = [SaleItemIn(**item) for item in data["items"]]
        except ValidationError as exc:
            return JSONResponse(  # type: ignore[return-value]
                status_code=422, content={"detail": exc.errors()}
            )
        sale = db.create_sale(items)
        return sale.model_dump()

    @app.get("/sales")
    def list_sales() -> list[dict[str, Any]]:
        return [s.model_dump() for s in db.list_sales()]

    @app.get("/sales/{sale_id}")
    def get_sale(sale_id: int) -> dict[str, Any]:
        return db.get_sale(sale_id).model_dump()

    # --- Export route ---

    @app.get("/export")
    def export_sales() -> Response:
        sales = db.list_sales()
        rows = ["id,total_cents,created_at,item_count"]
        for s in sales:
            rows.append(f"{s.id},{s.total_cents},{s.created_at},{len(s.items)}")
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
