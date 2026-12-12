"""Safe, idempotent Supabase PostgreSQL schema initializer and verification CLI.

Usage (from `backend/` directory):
    python -m scripts.init_supabase
    python -m scripts.init_supabase --skip-smoke

Safety guarantees:
- Never modifies or deletes local SQLite `.db` files.
- Never transfers personal customer orders or profiles from local SQLite automatically.
- Never logs or prints database passwords.
- Idempotent: re-running initializes missing tables/indexes without duplicating seed rows.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

# Allow running directly as `python scripts/init_supabase.py` as well as `python -m scripts.init_supabase`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.catalog_seed import seed_catalog_data  # noqa: E402
from app.commerce_database import (  # noqa: E402
    get_commerce_connection,
    get_readonly_commerce_connection,
    init_commerce_db,
)
from app.config import get_settings, redact_database_url  # noqa: E402
from app.database import get_connection, init_db  # noqa: E402
from app.db_adapter import close_pg_pools, is_postgres_conn  # noqa: E402
from app.seed import seed_sample_data  # noqa: E402
from app.services import commerce_service, shopping_service  # noqa: E402

OPS_EXPECTED_TABLES = (
    "distributors",
    "retailers",
    "products",
    "field_visits",
    "follow_up_tasks",
    "orders",
)

PUBLIC_EXPECTED_TABLES = (
    "products",
    "customers",
    "sellers",
    "orders",
    "order_items",
    "payments",
    "reviews",
    "inventory",
    "stock_movements",
    "import_runs",
    "media_search_cache",
    "product_media",
    "catalog_products",
    "catalog_reviews",
    "customer_profiles",
    "shopping_cart",
    "pending_checkouts",
    "demo_orders",
    "demo_order_items",
    "order_audit_logs",
)

SMOKE_SESSION_ID = "__supabase_verify_tmp__"


def _mask_secret_in_error(err: Exception) -> str:
    """Strip credentials if any driver exception text includes a PostgreSQL URI."""
    text = str(err)
    return re.sub(r"(postgres(?:ql)?://[^:\s/]+:)[^@\s]+(@)", r"\1***\2", text)


def _validate_configured_postgres_url() -> str:
    """Verify DATABASE_URL points to a real PostgreSQL host without unresolved placeholders."""
    settings = get_settings()
    dsn = settings.database_url.strip()
    if not dsn:
        raise RuntimeError(
            "DATABASE_URL is empty in backend/.env. Set your Supabase Session Pooler URI locally before running init_supabase."
        )
    if not dsn.lower().startswith(("postgresql://", "postgres://")):
        raise RuntimeError(
            f"DATABASE_URL is not a PostgreSQL URI ({redact_database_url(dsn)})."
        )
    lower_dsn = dsn.lower()
    if any(token in lower_dsn for token in ("[your-", "<region>", "your_actual_password", "your_password")):
        raise RuntimeError(
            f"DATABASE_URL still contains placeholder text ({redact_database_url(dsn)}). "
            "Replace it in backend/.env with your exact Supabase Connect -> Session pooler URI."
        )
    authority = dsn.split("://", 1)[1].split("/", 1)[0]
    if "[" in authority or "]" in authority:
        raise RuntimeError(
            "DATABASE_URL still has '[' or ']' brackets around the password in backend/.env. "
            "Remove both '[' and ']' around your database password."
        )
    if authority.count("@") > 1:
        raise RuntimeError(
            "Your database password contains an unescaped '@' character. "
            "In backend/.env, either replace '@' inside the password with '%40' (URL encoding) "
            "or reset your Supabase database password to letters/numbers only (Settings -> Database -> Reset database password)."
        )
    return dsn


def _collect_schema_inventory(conn: Any, schema_name: str, expected_tables: tuple[str, ...]) -> dict[str, Any]:
    """Query Postgres metadata tables for existing tables, FK constraints, indexes, and row counts."""
    rows = conn.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = ? AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """,
        (schema_name,),
    ).fetchall()
    existing = {str(r["table_name"]) for r in rows}
    missing = [name for name in expected_tables if name not in existing]

    fk_count = int(
        conn.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.table_constraints
            WHERE constraint_schema = ? AND constraint_type = 'FOREIGN KEY'
            """,
            (schema_name,),
        ).fetchone()[0]
    )
    index_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM pg_indexes WHERE schemaname = ?",
            (schema_name,),
        ).fetchone()[0]
    )

    counts: dict[str, int] = {}
    for table_name in expected_tables:
        if table_name in existing:
            counts[table_name] = int(
                conn.execute(f"SELECT COUNT(*) FROM {schema_name}.{table_name}").fetchone()[0]
            )

    return {
        "schema": schema_name,
        "existing_count": len([t for t in expected_tables if t in existing]),
        "expected_count": len(expected_tables),
        "missing_tables": missing,
        "foreign_keys": fk_count,
        "indexes": index_count,
        "row_counts": counts,
    }


def _cleanup_smoke_session(conn: Any) -> None:
    """Remove temporary verification rows and restore stock deltas cleanly."""
    orders = conn.execute(
        "SELECT order_code FROM demo_orders WHERE session_id = ?",
        (SMOKE_SESSION_ID,),
    ).fetchall()
    for row in orders:
        code = str(row["order_code"])
        items = conn.execute(
            "SELECT product_id, quantity FROM demo_order_items WHERE order_code = ?",
            (code,),
        ).fetchall()
        for item in items:
            conn.execute(
                "UPDATE catalog_products SET simulated_stock_qty = simulated_stock_qty + ? WHERE id = ?",
                (int(item["quantity"]), str(item["product_id"])),
            )
        conn.execute("DELETE FROM demo_order_items WHERE order_code = ?", (code,))
    conn.execute("DELETE FROM demo_orders WHERE session_id = ?", (SMOKE_SESSION_ID,))
    conn.execute("DELETE FROM pending_checkouts WHERE session_id = ?", (SMOKE_SESSION_ID,))
    conn.execute("DELETE FROM shopping_cart WHERE session_id = ?", (SMOKE_SESSION_ID,))
    conn.execute("DELETE FROM order_audit_logs WHERE session_id = ?", (SMOKE_SESSION_ID,))
    conn.execute("DELETE FROM customer_profiles WHERE session_id = ?", (SMOKE_SESSION_ID,))
    conn.commit()


def _run_postgres_roundtrip_smoke() -> dict[str, Any]:
    """Validate listing, search, cart, demo order creation, read-only guard, and reconnect persistence."""
    conn = get_commerce_connection()
    if not is_postgres_conn(conn):
        raise RuntimeError("Expected PostgreSQL connection for Supabase smoke verification.")

    created_order_code: str | None = None
    try:
        _cleanup_smoke_session(conn)

        listing = shopping_service.search_products(conn, limit=10)
        if listing["total"] < 100 or not listing["items"]:
            raise RuntimeError(f"Expected seeded 100-item catalog in Postgres, got {listing['total']}.")

        search_hits = shopping_service.search_products(conn, query="shirt", max_price=3000, limit=5)
        if not search_hits["items"]:
            raise RuntimeError("Product search returned zero matches for query='shirt' in Postgres.")

        chosen = search_hits["items"][0]
        pid = str(chosen["id"])

        cart_add = shopping_service.add_to_cart(
            conn,
            session_id=SMOKE_SESSION_ID,
            product_id_or_title=pid,
            quantity=1,
            actor="supabase_smoke_check",
        )
        if not cart_add.get("success"):
            raise RuntimeError(f"Cart add failed: {cart_add}")

        cart_upd = shopping_service.update_cart_quantity(
            conn,
            session_id=SMOKE_SESSION_ID,
            product_id_or_title=pid,
            quantity=2,
            actor="supabase_smoke_check",
        )
        if not cart_upd.get("success") or cart_upd["cart"]["item_count"] != 2:
            raise RuntimeError(f"Cart update failed: {cart_upd}")

        checkout = shopping_service.validate_checkout(
            conn,
            session_id=SMOKE_SESSION_ID,
            customer_name="Supabase Smoke Test",
            customer_phone="+91 90000 00001",
            delivery_address="Verification Street, Bengaluru",
            actor="supabase_smoke_check",
        )
        if not checkout.get("valid"):
            raise RuntimeError(f"Checkout validation failed: {checkout}")

        order_res = shopping_service.create_order(
            conn,
            session_id=SMOKE_SESSION_ID,
            checkout_id=checkout["checkout_id"],
            confirmed=True,
            actor="supabase_smoke_check",
        )
        if not order_res.get("order_created"):
            raise RuntimeError(f"Demo order creation failed: {order_res}")

        created_order_code = str(order_res["order"]["order_code"])

        # Verify the fixed subquery alias in commerce customers endpoint
        customers_resp = commerce_service.list_commerce_customers(conn, limit=5)
        if customers_resp.total_unique_customers < 0:
            raise RuntimeError("Invalid customers aggregation result.")
    finally:
        conn.close()

    # Verify DB-level read-only enforcement on readonly connections
    ro_conn = get_readonly_commerce_connection()
    readonly_blocked = False
    try:
        try:
            ro_conn.execute("DELETE FROM shopping_cart WHERE session_id = ?", (SMOKE_SESSION_ID,))
            ro_conn.commit()
        except Exception:
            ro_conn.rollback()
            readonly_blocked = True
    finally:
        ro_conn.close()
    if not readonly_blocked:
        raise RuntimeError("Read-only PostgreSQL session unexpectedly allowed a DELETE.")

    # Force pool shutdown + fresh reconnect to prove persistence across connections
    close_pg_pools()
    conn2 = get_commerce_connection()
    try:
        status_after_reconnect = shopping_service.get_order_status(
            conn2,
            order_code=created_order_code,
            session_id=SMOKE_SESSION_ID,
        )
        if not status_after_reconnect.get("found"):
            raise RuntimeError(f"Order {created_order_code} was not persisted after reconnect!")
        _cleanup_smoke_session(conn2)
    finally:
        conn2.close()

    return {
        "catalog_total": listing["total"],
        "search_matches": search_hits["total"],
        "test_order_code": created_order_code,
        "readonly_enforced": readonly_blocked,
        "reconnect_persisted": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Initialize AI_ShopNow tables on Supabase PostgreSQL safely and verify queries."
    )
    parser.add_argument(
        "--skip-smoke",
        action="store_true",
        help="Initialize schemas and verify idempotency without running the temporary cart/order smoke test.",
    )
    args = parser.parse_args(argv)

    try:
        dsn = _validate_configured_postgres_url()
        print(f"Connecting to Supabase PostgreSQL: {redact_database_url(dsn)}")

        # 1. Initialize both schemas idempotently
        init_db()
        init_commerce_db()

        # 2. Verify idempotency by running seed passes a second time cleanly
        ops_conn = get_connection()
        try:
            if not is_postgres_conn(ops_conn):
                raise RuntimeError("ops database connection did not resolve to PostgreSQL.")
            seed_sample_data(ops_conn)
            ops_info = _collect_schema_inventory(ops_conn, "ops", OPS_EXPECTED_TABLES)
        finally:
            ops_conn.close()

        pub_conn = get_commerce_connection()
        try:
            if not is_postgres_conn(pub_conn):
                raise RuntimeError("commerce database connection did not resolve to PostgreSQL.")
            seed_catalog_data(pub_conn)
            pub_info = _collect_schema_inventory(pub_conn, "public", PUBLIC_EXPECTED_TABLES)
        finally:
            pub_conn.close()

        print(
            f"[ops] Tables: {ops_info['existing_count']}/{ops_info['expected_count']}, "
            f"FKs: {ops_info['foreign_keys']}, Indexes: {ops_info['indexes']}"
        )
        for tbl, cnt in ops_info["row_counts"].items():
            print(f"  - ops.{tbl}: {cnt} rows")

        print(
            f"[public] Tables: {pub_info['existing_count']}/{pub_info['expected_count']}, "
            f"FKs: {pub_info['foreign_keys']}, Indexes: {pub_info['indexes']}"
        )
        for tbl, cnt in pub_info["row_counts"].items():
            print(f"  - public.{tbl}: {cnt} rows")

        if ops_info["missing_tables"] or pub_info["missing_tables"]:
            raise RuntimeError(
                f"Missing tables detected: ops={ops_info['missing_tables']}, public={pub_info['missing_tables']}"
            )

        if not args.skip_smoke:
            smoke = _run_postgres_roundtrip_smoke()
            print(
                "[smoke] Verified catalog listing ({catalog_total}), search ({search_matches}), "
                "cart -> checkout -> order creation ({test_order_code}), read-only lock ({readonly_enforced}), "
                "and reconnect persistence ({reconnect_persisted}). Cleaned temporary test rows.".format(**smoke)
            )

        return 0
    except Exception as exc:
        print(f"ERROR: {_mask_secret_in_error(exc)}", file=sys.stderr)
        return 1
    finally:
        close_pg_pools()


if __name__ == "__main__":
    raise SystemExit(main())
