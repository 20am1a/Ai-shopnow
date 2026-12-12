"""Repeatable pandas ETL importer for the Kaggle Brazilian E-Commerce (Olist) dataset.

Reads raw CSV files from backend/data/raw/olist/, validates schemas, null values,
primary keys, and foreign-key relationships, batch-inserts into a separate SQLite
commerce database (backend/data/commerce.db), builds indexes, and initializes
explicitly badged simulated prototype inventory and stock movements.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.commerce_database import (
    create_commerce_indexes,
    create_commerce_tables,
    get_commerce_connection,
)
from app.config import get_settings
from app.db_adapter import is_postgres_conn


class OlistValidationError(ValueError):
    """Raised when required Olist CSV files or columns are missing or invalid."""


EXPECTED_FILES: dict[str, tuple[str, ...]] = {
    "orders": ("olist_orders_dataset.csv",),
    "order_items": ("olist_order_items_dataset.csv",),
    "customers": ("olist_customers_dataset.csv",),
    "products": ("olist_products_dataset.csv",),
    "sellers": ("olist_sellers_dataset.csv",),
    "payments": ("olist_order_payments_dataset.csv",),
    "reviews": ("olist_order_reviews_dataset.csv",),
    "translations": ("product_category_name_translation.csv",),
}

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "orders": (
        "order_id",
        "customer_id",
        "order_status",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ),
    "order_items": (
        "order_id",
        "order_item_id",
        "product_id",
        "seller_id",
        "shipping_limit_date",
        "price",
        "freight_value",
    ),
    "customers": (
        "customer_id",
        "customer_unique_id",
        "customer_zip_code_prefix",
        "customer_city",
        "customer_state",
    ),
    "products": (
        "product_id",
        "product_category_name",
        "product_photos_qty",
        "product_weight_g",
        "product_length_cm",
        "product_height_cm",
        "product_width_cm",
    ),
    "sellers": (
        "seller_id",
        "seller_zip_code_prefix",
        "seller_city",
        "seller_state",
    ),
    "payments": (
        "order_id",
        "payment_sequential",
        "payment_type",
        "payment_installments",
        "payment_value",
    ),
    "reviews": (
        "review_id",
        "order_id",
        "review_score",
        "review_comment_title",
        "review_comment_message",
        "review_creation_date",
        "review_answer_timestamp",
    ),
    "translations": (
        "product_category_name",
        "product_category_name_english",
    ),
}

WAREHOUSE_CODES = ("WH-SP-01", "WH-RJ-02", "WH-MG-03", "WH-PR-04")


@dataclass
class TableImportStats:
    source_rows: int
    cleaned_rows: int
    duplicates_or_orphans_dropped: int
    inserted_rows: int
    skipped_existing_rows: int
    total_rows_in_db: int


@dataclass
class ImportReport:
    imported_at: str
    raw_dir: str
    db_path: str
    order_limit: int
    min_order_timestamp: str | None
    max_order_timestamp: str | None
    tables: dict[str, TableImportStats]
    simulated_inventory_initialized: int
    simulated_movements_inserted: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "imported_at": self.imported_at,
            "raw_dir": self.raw_dir,
            "db_path": self.db_path,
            "order_limit": self.order_limit,
            "min_order_timestamp": self.min_order_timestamp,
            "max_order_timestamp": self.max_order_timestamp,
            "simulated_inventory_initialized": self.simulated_inventory_initialized,
            "simulated_movements_inserted": self.simulated_movements_inserted,
            "tables": {k: asdict(v) for k, v in self.tables.items()},
        }


def _clean_str(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text if text and text.lower() != "nan" else None


def _clean_int(value: Any) -> int | None:
    if value is None or pd.isna(value):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _clean_float(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _batched_insert(
    conn: sqlite3.Connection,
    sql: str,
    rows: Sequence[tuple[Any, ...]],
    table_name: str,
    batch_size: int = 2000,
) -> tuple[int, int]:
    """Batch-insert rows using INSERT OR IGNORE and return (inserted, skipped)."""
    before = int(conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0])
    for start in range(0, len(rows), batch_size):
        chunk = rows[start : start + batch_size]
        conn.executemany(sql, chunk)
    after = int(conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0])
    inserted = after - before
    skipped = max(0, len(rows) - inserted)
    return inserted, skipped


def validate_olist_directory(raw_dir: Path) -> dict[str, Path]:
    """Verify all expected Kaggle Olist CSV files and required columns exist."""
    if not raw_dir.exists() or not raw_dir.is_dir():
        raise OlistValidationError(
            f"Olist dataset directory does not exist: {raw_dir}. "
            "Extract the Kaggle ZIP into backend/data/raw/olist/ before importing."
        )

    missing_files: list[str] = []
    resolved: dict[str, Path] = {}
    for key, names in EXPECTED_FILES.items():
        path = raw_dir / names[0]
        if not path.is_file():
            missing_files.append(names[0])
        else:
            resolved[key] = path

    if missing_files:
        raise OlistValidationError(
            "Missing expected Olist CSV file(s) in "
            f"{raw_dir}: {', '.join(missing_files)}."
        )

    missing_cols_errors: list[str] = []
    for key, csv_path in resolved.items():
        try:
            header_cols = list(pd.read_csv(csv_path, nrows=0).columns)
        except Exception as exc:
            raise OlistValidationError(
                f"Unable to read CSV header from {csv_path.name}: {exc}"
            ) from exc

        col_set = {str(col).strip() for col in header_cols}
        missing = [c for c in REQUIRED_COLUMNS[key] if c not in col_set]
        if key == "products":
            if (
                "product_name_lenght" not in col_set
                and "product_name_length" not in col_set
            ):
                missing.append("product_name_lenght/product_name_length")
            if (
                "product_description_lenght" not in col_set
                and "product_description_length" not in col_set
            ):
                missing.append(
                    "product_description_lenght/product_description_length"
                )
        if missing:
            missing_cols_errors.append(
                f"{csv_path.name} missing columns: {', '.join(missing)}"
            )

    if missing_cols_errors:
        raise OlistValidationError(" | ".join(missing_cols_errors))

    return resolved


def _read_csv_strings(csv_path: Path, dtype_cols: Iterable[str]) -> pd.DataFrame:
    dtype_map = {col: str for col in dtype_cols}
    df = pd.read_csv(csv_path, dtype=dtype_map, low_memory=False)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _format_english_category(raw_cat: str | None) -> str:
    if not raw_cat:
        return "uncategorized"
    return raw_cat.strip()


def _deterministic_inventory_values(
    product_id: str,
    avg_price: float,
    category_en: str,
) -> tuple[str, str, int, int, float]:
    """Generate deterministic, repeatable prototype stock metrics per SKU."""
    digest = hashlib.sha256(product_id.encode("utf-8")).digest()
    sku = f"OLIST-{product_id[:8].upper()}"
    warehouse = WAREHOUSE_CODES[digest[0] % len(WAREHOUSE_CODES)]

    # Seed realistic spread including a healthy subset of low-stock SKUs for demos.
    bucket = digest[1] % 10
    if bucket == 0:
        stock_qty = 2 + (digest[2] % 6)
        reorder_level = 15
    elif bucket <= 2:
        stock_qty = 10 + (digest[2] % 15)
        reorder_level = 25
    else:
        stock_qty = 35 + ((digest[2] * 3 + digest[3]) % 190)
        reorder_level = 20

    base_price = avg_price if avg_price > 0 else 49.9
    if "fashion" in category_en:
        base_price = max(base_price, 29.0)
    unit_cost = round(base_price * 0.58, 2)
    return sku, warehouse, stock_qty, reorder_level, unit_cost


def initialize_simulated_inventory(
    conn: sqlite3.Connection,
    timestamp_iso: str,
    batch_size: int = 2000,
) -> tuple[int, int]:
    """Populate simulated prototype inventory rows for products lacking inventory."""
    existing_ids = {
        row[0]
        for row in conn.execute("SELECT product_id FROM inventory").fetchall()
    }
    product_rows = conn.execute(
        """
        SELECT
            p.product_id,
            p.product_category_name_english,
            COALESCE(AVG(oi.price), 0.0) AS avg_price
        FROM products AS p
        LEFT JOIN order_items AS oi ON oi.product_id = p.product_id
        GROUP BY p.product_id, p.product_category_name_english
        """
    ).fetchall()

    inv_to_insert: list[tuple[Any, ...]] = []
    mov_to_insert: list[tuple[Any, ...]] = []

    for row in product_rows:
        product_id = row["product_id"]
        if product_id in existing_ids:
            continue
        sku, warehouse, stock_qty, reorder_level, unit_cost = (
            _deterministic_inventory_values(
                product_id=product_id,
                avg_price=float(row["avg_price"] or 0.0),
                category_en=str(row["product_category_name_english"] or ""),
            )
        )
        inv_to_insert.append(
            (
                product_id,
                sku,
                warehouse,
                stock_qty,
                reorder_level,
                unit_cost,
                timestamp_iso,
                1,
                "simulated_prototype_inventory",
            )
        )
        mov_to_insert.append(
            (
                product_id,
                "INITIAL_SIMULATION",
                stock_qty,
                0,
                stock_qty,
                f"Simulated prototype baseline initialized in {warehouse}",
                timestamp_iso,
                1,
                "simulated_prototype_inventory",
            )
        )

    if not inv_to_insert:
        return 0, 0

    inv_inserted, _ = _batched_insert(
        conn,
        """
        INSERT INTO inventory (
            product_id, sku, warehouse_code, stock_qty, reorder_level,
            unit_cost, last_updated, is_simulated, data_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT DO NOTHING
        """,
        inv_to_insert,
        table_name="inventory",
        batch_size=batch_size,
    )
    mov_inserted, _ = _batched_insert(
        conn,
        """
        INSERT INTO stock_movements (
            product_id, movement_type, qty_delta, previous_qty, new_qty,
            reason, created_at, is_simulated, data_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        mov_to_insert,
        table_name="stock_movements",
        batch_size=batch_size,
    )
    return inv_inserted, mov_inserted


def import_olist_dataset(
    raw_dir: Path,
    db_path: Path,
    order_limit: int = 25000,
    batch_size: int = 2000,
    initialize_inventory: bool = True,
    report_path: Path | None = None,
) -> ImportReport:
    """Validate, clean, and batch-import Olist CSVs into a dedicated SQLite DB."""
    csv_paths = validate_olist_directory(raw_dir)
    imported_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    translations_df = _read_csv_strings(
        csv_paths["translations"],
        ("product_category_name", "product_category_name_english"),
    )
    customers_raw = _read_csv_strings(
        csv_paths["customers"],
        ("customer_id", "customer_unique_id", "customer_zip_code_prefix"),
    )
    sellers_raw = _read_csv_strings(
        csv_paths["sellers"],
        ("seller_id", "seller_zip_code_prefix"),
    )
    products_raw = _read_csv_strings(csv_paths["products"], ("product_id",))
    orders_raw = _read_csv_strings(csv_paths["orders"], ("order_id", "customer_id"))
    items_raw = _read_csv_strings(
        csv_paths["order_items"], ("order_id", "product_id", "seller_id")
    )
    payments_raw = _read_csv_strings(csv_paths["payments"], ("order_id",))
    reviews_raw = _read_csv_strings(
        csv_paths["reviews"], ("review_id", "order_id")
    )

    # 1. Category translation lookup
    translation_map: dict[str, str] = {}
    for row in translations_df.itertuples(index=False):
        pt = _clean_str(getattr(row, "product_category_name", None))
        en = _clean_str(getattr(row, "product_category_name_english", None))
        if pt and en:
            translation_map[pt] = en

    # 2. Normalize Products (preserving Olist spellings safely)
    if "product_name_lenght" in products_raw.columns and "product_name_length" not in products_raw.columns:
        products_raw["product_name_length"] = products_raw["product_name_lenght"]
    if "product_description_lenght" in products_raw.columns and "product_description_length" not in products_raw.columns:
        products_raw["product_description_length"] = products_raw["product_description_lenght"]

    products_clean = products_raw.copy()
    products_clean["product_id"] = products_clean["product_id"].map(_clean_str)
    products_clean = products_clean.dropna(subset=["product_id"]).drop_duplicates(
        subset=["product_id"], keep="first"
    )

    # 3. Normalize Customers & Sellers
    customers_clean = customers_raw.copy()
    customers_clean["customer_id"] = customers_clean["customer_id"].map(_clean_str)
    customers_clean["customer_unique_id"] = customers_clean["customer_unique_id"].map(
        _clean_str
    )
    customers_clean["customer_state"] = customers_clean["customer_state"].map(
        _clean_str
    )
    customers_clean = customers_clean.dropna(
        subset=["customer_id", "customer_unique_id", "customer_state"]
    ).drop_duplicates(subset=["customer_id"], keep="first")

    sellers_clean = sellers_raw.copy()
    sellers_clean["seller_id"] = sellers_clean["seller_id"].map(_clean_str)
    sellers_clean["seller_state"] = sellers_clean["seller_state"].map(_clean_str)
    sellers_clean = sellers_clean.dropna(
        subset=["seller_id", "seller_state"]
    ).drop_duplicates(subset=["seller_id"], keep="first")

    valid_customer_ids = set(customers_clean["customer_id"])
    valid_product_ids = set(products_clean["product_id"])
    valid_seller_ids = set(sellers_clean["seller_id"])

    # 4. Normalize Orders & apply chronological subset with FK integrity
    orders_clean = orders_raw.copy()
    orders_clean["order_id"] = orders_clean["order_id"].map(_clean_str)
    orders_clean["customer_id"] = orders_clean["customer_id"].map(_clean_str)
    orders_clean["order_status"] = orders_clean["order_status"].map(_clean_str)
    orders_clean["order_purchase_timestamp"] = orders_clean[
        "order_purchase_timestamp"
    ].map(_clean_str)
    orders_clean = orders_clean.dropna(
        subset=[
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
        ]
    ).drop_duplicates(subset=["order_id"], keep="first")
    orders_clean = orders_clean[
        orders_clean["customer_id"].isin(valid_customer_ids)
    ]

    orders_pre_limit_count = len(orders_clean)
    if order_limit > 0 and len(orders_clean) > order_limit:
        orders_clean = (
            orders_clean.sort_values("order_purchase_timestamp", ascending=True)
            .tail(order_limit)
            .reset_index(drop=True)
        )

    selected_order_ids = set(orders_clean["order_id"])
    selected_customer_ids = set(orders_clean["customer_id"])
    customers_final = customers_clean[
        customers_clean["customer_id"].isin(selected_customer_ids)
    ]

    # 5. Filter Order Items, Payments, Reviews strictly to selected valid orders
    items_clean = items_raw.copy()
    items_clean["order_id"] = items_clean["order_id"].map(_clean_str)
    items_clean["product_id"] = items_clean["product_id"].map(_clean_str)
    items_clean["seller_id"] = items_clean["seller_id"].map(_clean_str)
    items_clean["order_item_id"] = pd.to_numeric(
        items_clean["order_item_id"], errors="coerce"
    )
    items_clean["price"] = pd.to_numeric(items_clean["price"], errors="coerce")
    items_clean["freight_value"] = pd.to_numeric(
        items_clean["freight_value"], errors="coerce"
    ).fillna(0.0)
    items_clean = items_clean.dropna(
        subset=["order_id", "order_item_id", "product_id", "seller_id", "price"]
    ).drop_duplicates(subset=["order_id", "order_item_id"], keep="first")
    items_final = items_clean[
        items_clean["order_id"].isin(selected_order_ids)
        & items_clean["product_id"].isin(valid_product_ids)
        & items_clean["seller_id"].isin(valid_seller_ids)
    ]

    referenced_product_ids = set(items_final["product_id"])
    referenced_seller_ids = set(items_final["seller_id"])
    products_final = (
        products_clean[products_clean["product_id"].isin(referenced_product_ids)]
        if order_limit > 0 and referenced_product_ids
        else products_clean
    )
    sellers_final = (
        sellers_clean[sellers_clean["seller_id"].isin(referenced_seller_ids)]
        if order_limit > 0 and referenced_seller_ids
        else sellers_clean
    )

    payments_clean = payments_raw.copy()
    payments_clean["order_id"] = payments_clean["order_id"].map(_clean_str)
    payments_clean["payment_type"] = payments_clean["payment_type"].map(_clean_str)
    payments_clean["payment_sequential"] = pd.to_numeric(
        payments_clean["payment_sequential"], errors="coerce"
    )
    payments_clean["payment_installments"] = (
        pd.to_numeric(payments_clean["payment_installments"], errors="coerce")
        .fillna(1)
    )
    payments_clean["payment_value"] = pd.to_numeric(
        payments_clean["payment_value"], errors="coerce"
    )
    payments_clean = payments_clean.dropna(
        subset=["order_id", "payment_sequential", "payment_type", "payment_value"]
    ).drop_duplicates(subset=["order_id", "payment_sequential"], keep="first")
    payments_final = payments_clean[
        payments_clean["order_id"].isin(selected_order_ids)
    ]

    reviews_clean = reviews_raw.copy()
    reviews_clean["review_id"] = reviews_clean["review_id"].map(_clean_str)
    reviews_clean["order_id"] = reviews_clean["order_id"].map(_clean_str)
    reviews_clean["review_score"] = pd.to_numeric(
        reviews_clean["review_score"], errors="coerce"
    )
    reviews_clean = reviews_clean.dropna(
        subset=["review_id", "order_id", "review_score"]
    )
    reviews_clean = reviews_clean[
        (reviews_clean["review_score"] >= 1) & (reviews_clean["review_score"] <= 5)
    ].drop_duplicates(subset=["review_id", "order_id"], keep="first")
    reviews_final = reviews_clean[
        reviews_clean["order_id"].isin(selected_order_ids)
    ]

    # Prepare tuples cleanly (converting NaN -> None)
    product_tuples = [
        (
            row.product_id,
            _clean_str(getattr(row, "product_category_name", None)),
            _format_english_category(
                translation_map.get(
                    _clean_str(getattr(row, "product_category_name", None)) or "",
                    _clean_str(getattr(row, "product_category_name", None)) or "",
                )
            ),
            _clean_int(getattr(row, "product_name_length", None)),
            _clean_int(getattr(row, "product_description_length", None)),
            _clean_int(getattr(row, "product_photos_qty", None)),
            _clean_float(getattr(row, "product_weight_g", None)),
            _clean_float(getattr(row, "product_length_cm", None)),
            _clean_float(getattr(row, "product_height_cm", None)),
            _clean_float(getattr(row, "product_width_cm", None)),
            "historical_kaggle_olist",
        )
        for row in products_final.itertuples(index=False)
    ]

    customer_tuples = [
        (
            row.customer_id,
            row.customer_unique_id,
            _clean_str(getattr(row, "customer_zip_code_prefix", None)),
            _clean_str(getattr(row, "customer_city", None)),
            row.customer_state,
            "historical_kaggle_olist",
        )
        for row in customers_final.itertuples(index=False)
    ]

    seller_tuples = [
        (
            row.seller_id,
            _clean_str(getattr(row, "seller_zip_code_prefix", None)),
            _clean_str(getattr(row, "seller_city", None)),
            row.seller_state,
            "historical_kaggle_olist",
        )
        for row in sellers_final.itertuples(index=False)
    ]

    order_tuples = [
        (
            row.order_id,
            row.customer_id,
            row.order_status,
            row.order_purchase_timestamp,
            _clean_str(getattr(row, "order_approved_at", None)),
            _clean_str(getattr(row, "order_delivered_carrier_date", None)),
            _clean_str(getattr(row, "order_delivered_customer_date", None)),
            _clean_str(getattr(row, "order_estimated_delivery_date", None)),
            "historical_kaggle_olist",
        )
        for row in orders_clean.itertuples(index=False)
    ]

    item_tuples = [
        (
            row.order_id,
            int(row.order_item_id),
            row.product_id,
            row.seller_id,
            _clean_str(getattr(row, "shipping_limit_date", None)),
            float(row.price),
            float(row.freight_value),
            "historical_kaggle_olist",
        )
        for row in items_final.itertuples(index=False)
    ]

    payment_tuples = [
        (
            row.order_id,
            int(row.payment_sequential),
            row.payment_type,
            int(row.payment_installments),
            float(row.payment_value),
            "historical_kaggle_olist",
        )
        for row in payments_final.itertuples(index=False)
    ]

    review_tuples = [
        (
            row.review_id,
            row.order_id,
            int(row.review_score),
            _clean_str(getattr(row, "review_comment_title", None)),
            _clean_str(getattr(row, "review_comment_message", None)),
            _clean_str(getattr(row, "review_creation_date", None)),
            _clean_str(getattr(row, "review_answer_timestamp", None)),
            "historical_kaggle_olist",
        )
        for row in reviews_final.itertuples(index=False)
    ]

    min_ts = (
        str(orders_clean["order_purchase_timestamp"].min())
        if len(orders_clean) > 0
        else None
    )
    max_ts = (
        str(orders_clean["order_purchase_timestamp"].max())
        if len(orders_clean) > 0
        else None
    )

    conn = get_commerce_connection(db_path)
    try:
        if not is_postgres_conn(conn):
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        create_commerce_tables(conn)

        with conn:
            p_ins, p_skip = _batched_insert(
                conn,
                """
                INSERT INTO products (
                    product_id, product_category_name, product_category_name_english,
                    product_name_length, product_description_length, product_photos_qty,
                    product_weight_g, product_length_cm, product_height_cm, product_width_cm,
                    data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                product_tuples,
                "products",
                batch_size,
            )
            c_ins, c_skip = _batched_insert(
                conn,
                """
                INSERT INTO customers (
                    customer_id, customer_unique_id, customer_zip_code_prefix,
                    customer_city, customer_state, data_source
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                customer_tuples,
                "customers",
                batch_size,
            )
            s_ins, s_skip = _batched_insert(
                conn,
                """
                INSERT INTO sellers (
                    seller_id, seller_zip_code_prefix, seller_city, seller_state, data_source
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                seller_tuples,
                "sellers",
                batch_size,
            )
            o_ins, o_skip = _batched_insert(
                conn,
                """
                INSERT INTO orders (
                    order_id, customer_id, order_status, order_purchase_timestamp,
                    order_approved_at, order_delivered_carrier_date,
                    order_delivered_customer_date, order_estimated_delivery_date,
                    data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                order_tuples,
                "orders",
                batch_size,
            )
            oi_ins, oi_skip = _batched_insert(
                conn,
                """
                INSERT INTO order_items (
                    order_id, order_item_id, product_id, seller_id,
                    shipping_limit_date, price, freight_value, data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                item_tuples,
                "order_items",
                batch_size,
            )
            pay_ins, pay_skip = _batched_insert(
                conn,
                """
                INSERT INTO payments (
                    order_id, payment_sequential, payment_type,
                    payment_installments, payment_value, data_source
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                payment_tuples,
                "payments",
                batch_size,
            )
            rev_ins, rev_skip = _batched_insert(
                conn,
                """
                INSERT INTO reviews (
                    review_id, order_id, review_score, review_comment_title,
                    review_comment_message, review_creation_date,
                    review_answer_timestamp, data_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                review_tuples,
                "reviews",
                batch_size,
            )

            if initialize_inventory:
                inv_init, mov_init = initialize_simulated_inventory(
                    conn, timestamp_iso=imported_at, batch_size=batch_size
                )
            else:
                inv_init, mov_init = 0, 0

            conn.execute(
                """
                INSERT INTO import_runs (
                    imported_at, raw_dir, order_limit,
                    orders_inserted, order_items_inserted, customers_inserted,
                    products_inserted, sellers_inserted, payments_inserted,
                    reviews_inserted, inventory_initialized,
                    min_order_timestamp, max_order_timestamp, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    imported_at,
                    str(raw_dir),
                    order_limit,
                    o_ins,
                    oi_ins,
                    c_ins,
                    p_ins,
                    s_ins,
                    pay_ins,
                    rev_ins,
                    inv_init,
                    min_ts,
                    max_ts,
                    "Olist CC BY-NC-SA 4.0 historical ETL + simulated prototype inventory",
                ),
            )

        create_commerce_indexes(conn)

        if not is_postgres_conn(conn):
            fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
            if fk_violations:
                raise OlistValidationError(
                    f"Foreign key check failed with {len(fk_violations)} violation(s)."
                )

        def count_db(tbl: str) -> int:
            return int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])

        table_stats = {
            "products": TableImportStats(
                source_rows=len(products_raw),
                cleaned_rows=len(product_tuples),
                duplicates_or_orphans_dropped=len(products_raw) - len(products_clean),
                inserted_rows=p_ins,
                skipped_existing_rows=p_skip,
                total_rows_in_db=count_db("products"),
            ),
            "customers": TableImportStats(
                source_rows=len(customers_raw),
                cleaned_rows=len(customer_tuples),
                duplicates_or_orphans_dropped=len(customers_raw) - len(customers_clean),
                inserted_rows=c_ins,
                skipped_existing_rows=c_skip,
                total_rows_in_db=count_db("customers"),
            ),
            "sellers": TableImportStats(
                source_rows=len(sellers_raw),
                cleaned_rows=len(seller_tuples),
                duplicates_or_orphans_dropped=len(sellers_raw) - len(sellers_clean),
                inserted_rows=s_ins,
                skipped_existing_rows=s_skip,
                total_rows_in_db=count_db("sellers"),
            ),
            "orders": TableImportStats(
                source_rows=len(orders_raw),
                cleaned_rows=len(order_tuples),
                duplicates_or_orphans_dropped=len(orders_raw) - orders_pre_limit_count,
                inserted_rows=o_ins,
                skipped_existing_rows=o_skip,
                total_rows_in_db=count_db("orders"),
            ),
            "order_items": TableImportStats(
                source_rows=len(items_raw),
                cleaned_rows=len(item_tuples),
                duplicates_or_orphans_dropped=len(items_raw) - len(items_clean),
                inserted_rows=oi_ins,
                skipped_existing_rows=oi_skip,
                total_rows_in_db=count_db("order_items"),
            ),
            "payments": TableImportStats(
                source_rows=len(payments_raw),
                cleaned_rows=len(payment_tuples),
                duplicates_or_orphans_dropped=len(payments_raw) - len(payments_clean),
                inserted_rows=pay_ins,
                skipped_existing_rows=pay_skip,
                total_rows_in_db=count_db("payments"),
            ),
            "reviews": TableImportStats(
                source_rows=len(reviews_raw),
                cleaned_rows=len(review_tuples),
                duplicates_or_orphans_dropped=len(reviews_raw) - len(reviews_clean),
                inserted_rows=rev_ins,
                skipped_existing_rows=rev_skip,
                total_rows_in_db=count_db("reviews"),
            ),
            "inventory": TableImportStats(
                source_rows=0,
                cleaned_rows=inv_init,
                duplicates_or_orphans_dropped=0,
                inserted_rows=inv_init,
                skipped_existing_rows=0,
                total_rows_in_db=count_db("inventory"),
            ),
            "stock_movements": TableImportStats(
                source_rows=0,
                cleaned_rows=mov_init,
                duplicates_or_orphans_dropped=0,
                inserted_rows=mov_init,
                skipped_existing_rows=0,
                total_rows_in_db=count_db("stock_movements"),
            ),
        }

        report = ImportReport(
            imported_at=imported_at,
            raw_dir=str(raw_dir),
            db_path=str(db_path),
            order_limit=order_limit,
            min_order_timestamp=min_ts,
            max_order_timestamp=max_ts,
            tables=table_stats,
            simulated_inventory_initialized=inv_init,
            simulated_movements_inserted=mov_init,
        )

        resolved_report_path = report_path or (
            BACKEND_DIR / "data" / "reports" / "last_import_report.json"
        )
        resolved_report_path.parent.mkdir(parents=True, exist_ok=True)
        resolved_report_path.write_text(
            json.dumps(report.to_dict(), indent=2),
            encoding="utf-8",
        )
        return report
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Import Kaggle Olist CSV dataset into separate SQLite commerce.db."
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=settings.olist_raw_dir,
        help="Directory containing extracted Olist CSV files.",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=settings.commerce_database_path,
        help="Target commerce SQLite database path.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=25000,
        help="Maximum recent valid orders to import (0 imports the full dataset).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=2000,
        help="Batch size for executemany inserts.",
    )
    parser.add_argument(
        "--skip-simulated-inventory",
        action="store_true",
        help="Skip initializing simulated inventory & stock_movements rows.",
    )
    args = parser.parse_args(argv)

    try:
        report = import_olist_dataset(
            raw_dir=args.raw_dir,
            db_path=args.db_path,
            order_limit=args.limit,
            batch_size=args.batch_size,
            initialize_inventory=not args.skip_simulated_inventory,
        )
    except OlistValidationError as exc:
        print(f"[ERROR] Validation failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"[OK] Imported Olist dataset into {report.db_path} "
        f"(period: {report.min_order_timestamp} .. {report.max_order_timestamp})"
    )
    for table_name, stats in report.tables.items():
        print(
            f"  - {table_name:16s} | source={stats.source_rows:6d} "
            f"| inserted={stats.inserted_rows:6d} "
            f"| skipped={stats.skipped_existing_rows:6d} "
            f"| total_in_db={stats.total_rows_in_db:6d}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
