# Decision 0011: Shop Application Core Architecture

## Context
Phase V1 builds the shop testbed application to simulate realistic baseline e-commerce traffic and targeted destructive failure modes. The application core must provide reliable data contracts, clean separation of concerns, and resilient configuration handling, while ensuring safe development on macOS without local PostgreSQL dependencies.

## Decision
1. **Money in integer cents**: All monetary amounts (`price_cents`, `unit_price_cents`, `total_cents`) are represented as integer cents to prevent floating-point rounding errors across sales calculations and inventory audits.
2. **Lenient configuration parsing**: `AppConfig` validates data types (float, int, str) but deliberately omits strict positive range validations (e.g. `interval > 0` or `workers >= 1`). This allows the `config_error` fault in V1-3 to inject faulty values (such as `interval: 0`) without being rejected at parse time.
3. **Health check reports rather than failing**: The `/health` endpoint always returns HTTP 200, reporting `{"status": "ok"|"degraded", "db_ok": bool, "config_version": ..., "config_last_error": ...}`. This prevents systemd process monitoring or health checkers from prematurely terminating the service during transient database downtime, while data endpoints return HTTP 503.
4. **Lazy psycopg import**: `PostgresShopDatabase` imports `psycopg` lazily inside its `__init__` constructor (with an optional `psycopg_module` parameter so `ping()` can be unit-tested with `(psycopg.Error, OSError)` handling and no real database). This allows the module to be imported and typechecked cleanly on macOS where psycopg is absent, while `InMemoryShopDatabase` satisfies the `ShopDatabase` protocol for unit tests.

## Alternatives considered
- **Floating-point prices**: Rejected due to floating-point rounding hazards across multi-item cart calculations.
- **Strict config validation**: Rejected because the planned `config_error` fault specifically mutates configuration into an invalid spinning state (e.g. 0 interval) to generate CPU load.
- **Failing /health on DB down**: Rejected because `/health` must report diagnostic state for observability without triggering restart loops before the agent can inspect or repair the service.
- **Top-level psycopg import with stubbing**: Rejected because top-level imports would fail module loading on developer Mac machines without global psycopg installs.

## Consequences
- Unit tests run completely in-memory on macOS with zero external services.
- `PostgresShopDatabase` is tested exclusively in the VM where PostgreSQL 16 and psycopg are provisioned.
- The next free decision number is 0012 (reserved for V2 criteria).
