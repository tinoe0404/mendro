-- Shop application schema for PostgreSQL 16
-- Run once in the VM: psql -d shopapp -f testbed/shopapp/schema.sql

CREATE TABLE IF NOT EXISTS products (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL CHECK (char_length(name) > 0),
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock       INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)
);

CREATE TABLE IF NOT EXISTS sales (
    id          SERIAL PRIMARY KEY,
    total_cents INTEGER NOT NULL,
    created_at  DOUBLE PRECISION NOT NULL DEFAULT extract(epoch FROM now())
);

CREATE TABLE IF NOT EXISTS sale_items (
    id               SERIAL PRIMARY KEY,
    sale_id          INTEGER NOT NULL REFERENCES sales(id),
    product_id       INTEGER NOT NULL REFERENCES products(id),
    product_name     TEXT NOT NULL,
    quantity         INTEGER NOT NULL CHECK (quantity >= 1),
    unit_price_cents INTEGER NOT NULL,
    total_cents      INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sale_items_sale_id ON sale_items(sale_id);
