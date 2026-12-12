"""Tests for Phase 2 & 3 commerce.db schema, indexes, and pandas Olist ETL."""

import json
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from app.commerce_database import (
    get_readonly_commerce_connection,
    init_commerce_db,
)
from app.database import init_db
from scripts.import_olist import (
    OlistValidationError,
    import_olist_dataset,
    main as etl_cli_main,
)


def _write_synthetic_olist_csvs(raw_dir: Path) -> None:
    """Create valid synthetic Kaggle-shaped Olist CSV fixtures including edge cases."""
    raw_dir.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(
        [
            {"product_category_name": "roupas_masculinas", "product_category_name_english": "fashion_male_clothing"},
            {"product_category_name": "roupas_femininas", "product_category_name_english": "fashio_female_clothing"},
            {"product_category_name": "infantil", "product_category_name_english": "fashion_childrens_clothes"},
            {"product_category_name": "eletronicos", "product_category_name_english": "electronics"},
        ]
    ).to_csv(raw_dir / "product_category_name_translation.csv", index=False)

    # Includes duplicate PK row + historic Olist "lenght" column spelling
    pd.DataFrame(
        [
            {
                "product_id": "prod-shirt-01",
                "product_category_name": "roupas_masculinas",
                "product_name_lenght": 42,
                "product_description_lenght": 220,
                "product_photos_qty": 3,
                "product_weight_g": 280,
                "product_length_cm": 30,
                "product_height_cm": 4,
                "product_width_cm": 24,
            },
            {
                "product_id": "prod-dress-02",
                "product_category_name": "roupas_femininas",
                "product_name_lenght": 48,
                "product_description_lenght": 310,
                "product_photos_qty": 4,
                "product_weight_g": 340,
                "product_length_cm": 34,
                "product_height_cm": 5,
                "product_width_cm": 26,
            },
            {
                "product_id": "prod-kids-03",
                "product_category_name": "infantil",
                "product_name_lenght": 36,
                "product_description_lenght": None,
                "product_photos_qty": 2,
                "product_weight_g": 190,
                "product_length_cm": 25,
                "product_height_cm": 3,
                "product_width_cm": 20,
            },
            # Duplicate product_id should be deduplicated cleanly
            {
                "product_id": "prod-shirt-01",
                "product_category_name": "roupas_masculinas",
                "product_name_lenght": 42,
                "product_description_lenght": 220,
                "product_photos_qty": 3,
                "product_weight_g": 280,
                "product_length_cm": 30,
                "product_height_cm": 4,
                "product_width_cm": 24,
            },
        ]
    ).to_csv(raw_dir / "olist_products_dataset.csv", index=False)

    pd.DataFrame(
        [
            {
                "customer_id": "cust-1",
                "customer_unique_id": "uniq-1",
                "customer_zip_code_prefix": "01001",
                "customer_city": "sao paulo",
                "customer_state": "SP",
            },
            {
                "customer_id": "cust-2",
                "customer_unique_id": "uniq-2",
                "customer_zip_code_prefix": "20010",
                "customer_city": "rio de janeiro",
                "customer_state": "RJ",
            },
            {
                "customer_id": "cust-3",
                "customer_unique_id": "uniq-1",  # Repeat buyer across two order customer_ids
                "customer_zip_code_prefix": "01001",
                "customer_city": "sao paulo",
                "customer_state": "SP",
            },
        ]
    ).to_csv(raw_dir / "olist_customers_dataset.csv", index=False)

    pd.DataFrame(
        [
            {
                "seller_id": "sell-1",
                "seller_zip_code_prefix": "01310",
                "seller_city": "sao paulo",
                "seller_state": "SP",
            },
            {
                "seller_id": "sell-2",
                "seller_zip_code_prefix": "30110",
                "seller_city": "belo horizonte",
                "seller_state": "MG",
            },
        ]
    ).to_csv(raw_dir / "olist_sellers_dataset.csv", index=False)

    pd.DataFrame(
        [
            {
                "order_id": "ord-1",
                "customer_id": "cust-1",
                "order_status": "delivered",
                "order_purchase_timestamp": "2018-05-01 10:00:00",
                "order_approved_at": "2018-05-01 10:15:00",
                "order_delivered_carrier_date": "2018-05-02 12:00:00",
                "order_delivered_customer_date": "2018-05-06 16:00:00",
                "order_estimated_delivery_date": "2018-05-10 00:00:00",
            },
            {
                "order_id": "ord-2",
                "customer_id": "cust-2",
                "order_status": "delivered",
                "order_purchase_timestamp": "2018-06-15 11:30:00",
                "order_approved_at": "2018-06-15 11:45:00",
                "order_delivered_carrier_date": "2018-06-16 09:00:00",
                "order_delivered_customer_date": "2018-06-25 14:00:00",
                "order_estimated_delivery_date": "2018-06-22 00:00:00",  # Late delivery
            },
            {
                "order_id": "ord-3",
                "customer_id": "cust-3",
                "order_status": "shipped",
                "order_purchase_timestamp": "2018-08-20 09:10:00",
                "order_approved_at": "2018-08-20 09:20:00",
                "order_delivered_carrier_date": "2018-08-21 15:00:00",
                "order_delivered_customer_date": None,
                "order_estimated_delivery_date": "2018-08-30 00:00:00",
            },
            # Orphan order pointing to nonexistent customer must be dropped safely
            {
                "order_id": "ord-orphan",
                "customer_id": "missing-cust",
                "order_status": "canceled",
                "order_purchase_timestamp": "2018-08-21 09:00:00",
                "order_approved_at": None,
                "order_delivered_carrier_date": None,
                "order_delivered_customer_date": None,
                "order_estimated_delivery_date": None,
            },
        ]
    ).to_csv(raw_dir / "olist_orders_dataset.csv", index=False)

    # Multi-item order ord-1 + single-item orders
    pd.DataFrame(
        [
            {
                "order_id": "ord-1",
                "order_item_id": 1,
                "product_id": "prod-shirt-01",
                "seller_id": "sell-1",
                "shipping_limit_date": "2018-05-04 10:00:00",
                "price": 100.0,
                "freight_value": 15.0,
            },
            {
                "order_id": "ord-1",
                "order_item_id": 2,
                "product_id": "prod-dress-02",
                "seller_id": "sell-1",
                "shipping_limit_date": "2018-05-04 10:00:00",
                "price": 150.0,
                "freight_value": 15.0,
            },
            {
                "order_id": "ord-2",
                "order_item_id": 1,
                "product_id": "prod-dress-02",
                "seller_id": "sell-2",
                "shipping_limit_date": "2018-06-18 11:30:00",
                "price": 200.0,
                "freight_value": 20.0,
            },
            {
                "order_id": "ord-3",
                "order_item_id": 1,
                "product_id": "prod-kids-03",
                "seller_id": "sell-1",
                "shipping_limit_date": "2018-08-23 09:10:00",
                "price": 80.0,
                "freight_value": 12.0,
            },
        ]
    ).to_csv(raw_dir / "olist_order_items_dataset.csv", index=False)

    # Split payment on ord-1 (voucher + credit_card = 280.0)
    pd.DataFrame(
        [
            {"order_id": "ord-1", "payment_sequential": 1, "payment_type": "credit_card", "payment_installments": 2, "payment_value": 230.0},
            {"order_id": "ord-1", "payment_sequential": 2, "payment_type": "voucher", "payment_installments": 1, "payment_value": 50.0},
            {"order_id": "ord-2", "payment_sequential": 1, "payment_type": "boleto", "payment_installments": 1, "payment_value": 220.0},
            {"order_id": "ord-3", "payment_sequential": 1, "payment_type": "credit_card", "payment_installments": 1, "payment_value": 92.0},
        ]
    ).to_csv(raw_dir / "olist_order_payments_dataset.csv", index=False)

    # Shared review_id across ord-1 and ord-2 tests composite PK handling cleanly
    pd.DataFrame(
        [
            {
                "review_id": "rev-shared",
                "order_id": "ord-1",
                "review_score": 5,
                "review_comment_title": "Great fit",
                "review_comment_message": "Fast delivery",
                "review_creation_date": "2018-05-07 00:00:00",
                "review_answer_timestamp": "2018-05-07 12:00:00",
            },
            {
                "review_id": "rev-shared",
                "order_id": "ord-2",
                "review_score": 3,
                "review_comment_title": None,
                "review_comment_message": "Arrived slightly late",
                "review_creation_date": "2018-06-26 00:00:00",
                "review_answer_timestamp": "2018-06-27 08:00:00",
            },
            {
                "review_id": "rev-3",
                "order_id": "ord-3",
                "review_score": 4,
                "review_comment_title": None,
                "review_comment_message": None,
                "review_creation_date": "2018-08-29 00:00:00",
                "review_answer_timestamp": None,
            },
        ]
    ).to_csv(raw_dir / "olist_order_reviews_dataset.csv", index=False)


def test_validate_olist_directory_reports_missing_files_clearly(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_olist"
    empty_dir.mkdir(parents=True)

    with pytest.raises(OlistValidationError) as exc_info:
        import_olist_dataset(
            raw_dir=empty_dir,
            db_path=tmp_path / "commerce.db",
        )

    msg = str(exc_info.value)
    assert "olist_orders_dataset.csv" in msg
    assert "olist_products_dataset.csv" in msg


def test_validate_olist_directory_reports_missing_columns_clearly(tmp_path: Path) -> None:
    raw_dir = tmp_path / "broken_olist"
    _write_synthetic_olist_csvs(raw_dir)
    pd.DataFrame([{"order_id": "x"}]).to_csv(
        raw_dir / "olist_orders_dataset.csv", index=False
    )

    with pytest.raises(OlistValidationError) as exc_info:
        import_olist_dataset(
            raw_dir=raw_dir,
            db_path=tmp_path / "commerce.db",
        )

    assert "olist_orders_dataset.csv missing columns" in str(exc_info.value)


def test_init_commerce_db_keeps_legacy_voiceops_db_untouched(tmp_path: Path) -> None:
    legacy_db = tmp_path / "voiceops.db"
    commerce_db = tmp_path / "commerce.db"

    init_db(legacy_db)
    init_commerce_db(commerce_db)

    conn_legacy = sqlite3.connect(legacy_db)
    legacy_retailers = conn_legacy.execute("SELECT COUNT(*) FROM retailers").fetchone()[0]
    conn_legacy.close()
    assert legacy_retailers == 15

    conn_comm = sqlite3.connect(commerce_db)
    tables = {
        row[0]
        for row in conn_comm.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    indexes = {
        row[0]
        for row in conn_comm.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
        ).fetchall()
    }
    conn_comm.close()

    for required in (
        "products",
        "customers",
        "orders",
        "order_items",
        "sellers",
        "payments",
        "reviews",
        "inventory",
        "stock_movements",
        "import_runs",
    ):
        assert required in tables
    assert "idx_orders_purchase_ts" in indexes
    assert "idx_inventory_stock_qty" in indexes


def test_import_olist_etl_integrity_repeatability_and_readonly(tmp_path: Path) -> None:
    raw_dir = tmp_path / "olist"
    _write_synthetic_olist_csvs(raw_dir)
    commerce_db = tmp_path / "commerce.db"
    report_path = tmp_path / "report.json"

    first = import_olist_dataset(
        raw_dir=raw_dir,
        db_path=commerce_db,
        order_limit=0,
        batch_size=2,
        initialize_inventory=True,
        report_path=report_path,
    )

    assert first.tables["products"].inserted_rows == 3
    assert first.tables["products"].duplicates_or_orphans_dropped == 1
    assert first.tables["customers"].inserted_rows == 3
    assert first.tables["sellers"].inserted_rows == 2
    assert first.tables["orders"].inserted_rows == 3
    assert first.tables["orders"].duplicates_or_orphans_dropped == 1  # ord-orphan
    assert first.tables["order_items"].inserted_rows == 4
    assert first.tables["payments"].inserted_rows == 4
    assert first.tables["reviews"].inserted_rows == 3
    assert first.simulated_inventory_initialized == 3
    assert first.simulated_movements_inserted == 3
    assert first.min_order_timestamp == "2018-05-01 10:00:00"
    assert first.max_order_timestamp == "2018-08-20 09:10:00"
    assert report_path.is_file()
    saved_report = json.loads(report_path.read_text(encoding="utf-8"))
    assert saved_report["tables"]["orders"]["total_rows_in_db"] == 3

    # Second run must be repeatable with 0 duplicate insertions anywhere
    second = import_olist_dataset(
        raw_dir=raw_dir,
        db_path=commerce_db,
        order_limit=0,
        batch_size=2,
        initialize_inventory=True,
        report_path=report_path,
    )
    for table_name in (
        "products",
        "customers",
        "sellers",
        "orders",
        "order_items",
        "payments",
        "reviews",
        "inventory",
        "stock_movements",
    ):
        assert second.tables[table_name].inserted_rows == 0

    # Verify simulated flags and read-only enforcement
    ro_conn = get_readonly_commerce_connection(commerce_db)
    try:
        inv_rows = ro_conn.execute(
            "SELECT is_simulated, data_source FROM inventory"
        ).fetchall()
        assert len(inv_rows) == 3
        assert all(r["is_simulated"] == 1 for r in inv_rows)
        assert all(r["data_source"] == "simulated_prototype_inventory" for r in inv_rows)

        # Anti-double-counting check: ord-1 has 2 items AND 2 payments totaling 280.0
        rev_by_payments = ro_conn.execute(
            "SELECT SUM(payment_value) FROM payments"
        ).fetchone()[0]
        assert rev_by_payments == pytest.approx(592.0)

        with pytest.raises(sqlite3.OperationalError):
            ro_conn.execute("DELETE FROM orders")
    finally:
        ro_conn.close()


def test_import_olist_cli_handles_limit_and_errors(tmp_path: Path) -> None:
    raw_dir = tmp_path / "olist_cli"
    _write_synthetic_olist_csvs(raw_dir)
    commerce_db = tmp_path / "cli_commerce.db"

    exit_ok = etl_cli_main(
        [
            "--raw-dir",
            str(raw_dir),
            "--db-path",
            str(commerce_db),
            "--limit",
            "2",
        ]
    )
    assert exit_ok == 0

    conn = sqlite3.connect(commerce_db)
    order_ids = [r[0] for r in conn.execute("SELECT order_id FROM orders ORDER BY order_purchase_timestamp").fetchall()]
    conn.close()
    assert order_ids == ["ord-2", "ord-3"]

    exit_err = etl_cli_main(["--raw-dir", str(tmp_path / "nonexistent"), "--db-path", str(commerce_db)])
    assert exit_err == 1
