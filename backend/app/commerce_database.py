"""Separate SQLite schema, indexes, and read-only helpers for Commerce Operations (Phase 3)."""

import sqlite3
from collections.abc import Generator
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.db_adapter import (
    get_table_columns,
    is_postgres_conn,
    open_postgres_connection,
    should_use_postgres,
)

COMMERCE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    product_category_name TEXT,
    product_category_name_english TEXT NOT NULL,
    product_name_length INTEGER,
    product_description_length INTEGER,
    product_photos_qty INTEGER,
    product_weight_g REAL,
    product_length_cm REAL,
    product_height_cm REAL,
    product_width_cm REAL,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist'
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    customer_unique_id TEXT NOT NULL,
    customer_zip_code_prefix TEXT,
    customer_city TEXT,
    customer_state TEXT NOT NULL,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist'
);

CREATE TABLE IF NOT EXISTS sellers (
    seller_id TEXT PRIMARY KEY,
    seller_zip_code_prefix TEXT,
    seller_city TEXT,
    seller_state TEXT NOT NULL,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist'
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    order_status TEXT NOT NULL,
    order_purchase_timestamp TEXT NOT NULL,
    order_approved_at TEXT,
    order_delivered_carrier_date TEXT,
    order_delivered_customer_date TEXT,
    order_estimated_delivery_date TEXT,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist',
    FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
);

CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL,
    order_item_id INTEGER NOT NULL,
    product_id TEXT NOT NULL,
    seller_id TEXT NOT NULL,
    shipping_limit_date TEXT,
    price REAL NOT NULL,
    freight_value REAL NOT NULL,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist',
    PRIMARY KEY (order_id, order_item_id),
    FOREIGN KEY (order_id) REFERENCES orders (order_id),
    FOREIGN KEY (product_id) REFERENCES products (product_id),
    FOREIGN KEY (seller_id) REFERENCES sellers (seller_id)
);

CREATE TABLE IF NOT EXISTS payments (
    order_id TEXT NOT NULL,
    payment_sequential INTEGER NOT NULL,
    payment_type TEXT NOT NULL,
    payment_installments INTEGER NOT NULL DEFAULT 1,
    payment_value REAL NOT NULL,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist',
    PRIMARY KEY (order_id, payment_sequential),
    FOREIGN KEY (order_id) REFERENCES orders (order_id)
);

CREATE TABLE IF NOT EXISTS reviews (
    review_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    review_score INTEGER NOT NULL,
    review_comment_title TEXT,
    review_comment_message TEXT,
    review_creation_date TEXT,
    review_answer_timestamp TEXT,
    data_source TEXT NOT NULL DEFAULT 'historical_kaggle_olist',
    PRIMARY KEY (review_id, order_id),
    FOREIGN KEY (order_id) REFERENCES orders (order_id)
);

-- Simulated prototype tables (Kaggle Olist has no live warehouse stock feed)
CREATE TABLE IF NOT EXISTS inventory (
    product_id TEXT PRIMARY KEY,
    sku TEXT UNIQUE NOT NULL,
    warehouse_code TEXT NOT NULL,
    stock_qty INTEGER NOT NULL,
    reorder_level INTEGER NOT NULL,
    unit_cost REAL NOT NULL DEFAULT 0.0,
    last_updated TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 1,
    data_source TEXT NOT NULL DEFAULT 'simulated_prototype_inventory',
    FOREIGN KEY (product_id) REFERENCES products (product_id)
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    movement_type TEXT NOT NULL,
    qty_delta INTEGER NOT NULL,
    previous_qty INTEGER NOT NULL,
    new_qty INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 1,
    data_source TEXT NOT NULL DEFAULT 'simulated_prototype_inventory',
    FOREIGN KEY (product_id) REFERENCES products (product_id)
);

CREATE TABLE IF NOT EXISTS import_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    imported_at TEXT NOT NULL,
    raw_dir TEXT NOT NULL,
    order_limit INTEGER NOT NULL,
    orders_inserted INTEGER NOT NULL,
    order_items_inserted INTEGER NOT NULL,
    customers_inserted INTEGER NOT NULL,
    products_inserted INTEGER NOT NULL,
    sellers_inserted INTEGER NOT NULL,
    payments_inserted INTEGER NOT NULL,
    reviews_inserted INTEGER NOT NULL,
    inventory_initialized INTEGER NOT NULL,
    min_order_timestamp TEXT,
    max_order_timestamp TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS media_search_cache (
    query_text TEXT PRIMARY KEY,
    response_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS product_media (
    product_id TEXT PRIMARY KEY,
    query_used TEXT NOT NULL,
    pixabay_id INTEGER NOT NULL,
    local_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    photographer TEXT NOT NULL,
    page_url TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS catalog_products (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    brand TEXT NOT NULL,
    department TEXT NOT NULL,
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL,
    olist_category TEXT NOT NULL,
    price REAL NOT NULL,
    mrp REAL NOT NULL,
    discount_percent INTEGER NOT NULL,
    rating REAL NOT NULL,
    review_count INTEGER NOT NULL,
    sizes_json TEXT NOT NULL,
    tag TEXT NOT NULL,
    fabric_or_spec TEXT NOT NULL,
    delivery_note TEXT NOT NULL,
    description TEXT NOT NULL,
    image_url TEXT NOT NULL,
    model_3d_url TEXT,
    extra_images_json TEXT NOT NULL DEFAULT '[]',
    colors_json TEXT NOT NULL DEFAULT '[]',
    warranty TEXT,
    fit TEXT,
    style TEXT,
    age_group TEXT,
    dimensions TEXT,
    material TEXT,
    simulated_stock_qty INTEGER NOT NULL DEFAULT 25,
    reorder_level INTEGER NOT NULL DEFAULT 8,
    is_simulated_stock INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS catalog_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    reviewer_name TEXT NOT NULL,
    rating INTEGER NOT NULL,
    title TEXT NOT NULL,
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES catalog_products (id)
);

CREATE TABLE IF NOT EXISTS customer_profiles (
    session_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    address_line TEXT NOT NULL,
    city TEXT NOT NULL,
    state TEXT NOT NULL,
    pincode TEXT NOT NULL,
    preferred_language TEXT NOT NULL DEFAULT 'English',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shopping_cart (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    selected_variant TEXT NOT NULL,
    selected_color TEXT NOT NULL DEFAULT '',
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    updated_at TEXT NOT NULL,
    UNIQUE (session_id, product_id, selected_variant, selected_color),
    FOREIGN KEY (product_id) REFERENCES catalog_products (id)
);

CREATE TABLE IF NOT EXISTS pending_checkouts (
    checkout_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    cart_hash TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    subtotal REAL NOT NULL,
    delivery_fee REAL NOT NULL,
    total_amount REAL NOT NULL,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL DEFAULT '',
    delivery_address TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS demo_orders (
    order_code TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    checkout_id TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL DEFAULT '',
    delivery_address TEXT NOT NULL,
    subtotal REAL NOT NULL,
    delivery_fee REAL NOT NULL,
    total_amount REAL NOT NULL,
    status TEXT NOT NULL,
    estimated_delivery TEXT NOT NULL,
    language_used TEXT NOT NULL DEFAULT 'English',
    is_demo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS demo_order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_code TEXT NOT NULL,
    product_id TEXT NOT NULL,
    product_title TEXT NOT NULL,
    selected_variant TEXT NOT NULL,
    selected_color TEXT NOT NULL DEFAULT '',
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    line_total REAL NOT NULL,
    FOREIGN KEY (order_code) REFERENCES demo_orders (order_code)
);

CREATE TABLE IF NOT EXISTS order_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    checkout_id TEXT,
    order_code TEXT,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

COMMERCE_INDEXES_SQL = """
CREATE INDEX IF NOT EXISTS idx_products_category_en ON products (product_category_name_english);
CREATE INDEX IF NOT EXISTS idx_products_category_pt ON products (product_category_name);
CREATE INDEX IF NOT EXISTS idx_customers_unique_id ON customers (customer_unique_id);
CREATE INDEX IF NOT EXISTS idx_customers_state ON customers (customer_state);
CREATE INDEX IF NOT EXISTS idx_sellers_state ON sellers (seller_state);
CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders (customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (order_status);
CREATE INDEX IF NOT EXISTS idx_orders_purchase_ts ON orders (order_purchase_timestamp);
CREATE INDEX IF NOT EXISTS idx_orders_delivered_ts ON orders (order_delivered_customer_date);
CREATE INDEX IF NOT EXISTS idx_order_items_product_id ON order_items (product_id);
CREATE INDEX IF NOT EXISTS idx_order_items_seller_id ON order_items (seller_id);
CREATE INDEX IF NOT EXISTS idx_payments_order_id ON payments (order_id);
CREATE INDEX IF NOT EXISTS idx_payments_type ON payments (payment_type);
CREATE INDEX IF NOT EXISTS idx_reviews_order_id ON reviews (order_id);
CREATE INDEX IF NOT EXISTS idx_reviews_score ON reviews (review_score);
CREATE INDEX IF NOT EXISTS idx_inventory_stock_qty ON inventory (stock_qty);
CREATE INDEX IF NOT EXISTS idx_inventory_warehouse ON inventory (warehouse_code);
CREATE INDEX IF NOT EXISTS idx_stock_movements_product_id ON stock_movements (product_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_created_at ON stock_movements (created_at);
CREATE INDEX IF NOT EXISTS idx_catalog_products_category ON catalog_products (category);
CREATE INDEX IF NOT EXISTS idx_catalog_products_subcategory ON catalog_products (subcategory);
CREATE INDEX IF NOT EXISTS idx_catalog_products_price ON catalog_products (price);
CREATE INDEX IF NOT EXISTS idx_shopping_cart_session ON shopping_cart (session_id);
CREATE INDEX IF NOT EXISTS idx_demo_orders_session ON demo_orders (session_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_session ON order_audit_logs (session_id);
"""


def _to_postgres_ddl(sql_script: str) -> str:
    return sql_script.replace(
        "INTEGER PRIMARY KEY AUTOINCREMENT",
        "INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY",
    ).replace(" REAL", " DOUBLE PRECISION")


def get_commerce_connection(db_path: Path | str | None = None) -> Any:
    """Open a read-write connection for the commerce database (Supabase PostgreSQL or SQLite)."""
    if should_use_postgres(db_path):
        return open_postgres_connection(schema="public", readonly=False)
    resolved = (
        Path(db_path)
        if db_path is not None
        else get_settings().commerce_database_path
    )
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_readonly_commerce_connection(
    db_path: Path | str | None = None,
) -> Any:
    """Open a commerce DB connection locked to read-only mode at the DB engine level."""
    if should_use_postgres(db_path):
        return open_postgres_connection(schema="public", readonly=True)
    resolved = (
        Path(db_path)
        if db_path is not None
        else get_settings().commerce_database_path
    )
    if resolved.exists():
        conn = sqlite3.connect(
            f"file:{resolved.resolve().as_posix()}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
    else:
        conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    return conn


def create_commerce_tables(conn: Any) -> None:
    """Create the commerce operations and storefront tables cleanly in SQLite or PostgreSQL."""
    if is_postgres_conn(conn):
        conn.executescript(_to_postgres_ddl(COMMERCE_SCHEMA_SQL))
    else:
        conn.executescript(COMMERCE_SCHEMA_SQL)
    conn.commit()


def create_commerce_indexes(conn: Any) -> None:
    """Create performance indexes across the commerce database."""
    conn.executescript(COMMERCE_INDEXES_SQL)
    conn.commit()


def _ensure_commerce_migrations(conn: Any) -> None:
    """Apply safe, idempotent schema migrations for multi-category variants and demo phone fields."""
    catalog_cols = get_table_columns(conn, "catalog_products")
    catalog_additions = [
        ("model_3d_url", "TEXT"),
        ("colors_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("extra_images_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("warranty", "TEXT"),
        ("fit", "TEXT"),
        ("style", "TEXT"),
        ("age_group", "TEXT"),
        ("dimensions", "TEXT"),
        ("material", "TEXT"),
    ]
    for col_name, col_def in catalog_additions:
        if col_name not in catalog_cols:
            conn.execute(f"ALTER TABLE catalog_products ADD COLUMN {col_name} {col_def}")

    cart_cols = get_table_columns(conn, "shopping_cart")
    if "selected_color" not in cart_cols:
        if is_postgres_conn(conn):
            conn.execute(
                "ALTER TABLE shopping_cart ADD COLUMN selected_color TEXT NOT NULL DEFAULT ''"
            )
        else:
            conn.executescript(
                """
                PRAGMA foreign_keys = OFF;
                CREATE TABLE shopping_cart_migrated (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    product_id TEXT NOT NULL,
                    selected_variant TEXT NOT NULL,
                    selected_color TEXT NOT NULL DEFAULT '',
                    quantity INTEGER NOT NULL CHECK (quantity > 0),
                    updated_at TEXT NOT NULL,
                    UNIQUE (session_id, product_id, selected_variant, selected_color),
                    FOREIGN KEY (product_id) REFERENCES catalog_products (id)
                );
                INSERT INTO shopping_cart_migrated (id, session_id, product_id, selected_variant, selected_color, quantity, updated_at)
                SELECT id, session_id, product_id, selected_variant, '', quantity, updated_at FROM shopping_cart;
                DROP TABLE shopping_cart;
                ALTER TABLE shopping_cart_migrated RENAME TO shopping_cart;
                PRAGMA foreign_keys = ON;
                """
            )

    for table in ("pending_checkouts", "demo_orders"):
        cols = get_table_columns(conn, table)
        if "customer_phone" not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN customer_phone TEXT NOT NULL DEFAULT ''"
            )
        if "cart_version" not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN cart_version INTEGER NOT NULL DEFAULT 0"
            )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cart_states (
            session_id TEXT PRIMARY KEY,
            cart_version INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
        """
    )

    order_item_cols = get_table_columns(conn, "demo_order_items")
    if "selected_color" not in order_item_cols:
        conn.execute(
            "ALTER TABLE demo_order_items ADD COLUMN selected_color TEXT NOT NULL DEFAULT ''"
        )
    conn.commit()


def _is_commerce_schema_ready(conn: Any) -> bool:
    """Single-query fast-path check on Postgres to skip ~50 redundant DDL/index round-trips."""
    if not is_postgres_conn(conn):
        return False
    try:
        row = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM public.catalog_products) AS cat_cnt,
                EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'cart_states' AND column_name = 'cart_version'
                ) AS has_cart_states,
                EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'pending_checkouts' AND column_name = 'cart_version'
                ) AS has_pending_ver,
                EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = 'demo_orders' AND column_name = 'cart_version'
                ) AS has_order_ver,
                EXISTS (
                    SELECT 1 FROM public.customer_profiles
                    WHERE session_id = 'default' AND full_name = 'Aarav Sharma'
                ) AS has_legacy_profile
            """
        ).fetchone()
        if row is None:
            return False
        return bool(
            int(row["cat_cnt"]) >= 100
            and row["has_cart_states"]
            and row["has_pending_ver"]
            and row["has_order_ver"]
            and not row["has_legacy_profile"]
        )
    except Exception:
        conn.rollback()
        return False


def init_commerce_db(db_path: Path | str | None = None) -> None:
    """Initialize the commerce SQLite/PostgreSQL schema, migrations, indexes, and 100-item catalog safely."""
    from app.catalog_seed import seed_catalog_data

    conn = get_commerce_connection(db_path)
    try:
        if _is_commerce_schema_ready(conn):
            return
        create_commerce_tables(conn)
        _ensure_commerce_migrations(conn)
        create_commerce_indexes(conn)
        seed_catalog_data(conn)
    finally:
        conn.close()


def get_commerce_db() -> Generator[Any, None, None]:
    """FastAPI dependency yielding a commerce DB connection and closing it afterwards."""
    conn = get_commerce_connection()
    try:
        yield conn
    finally:
        conn.close()
