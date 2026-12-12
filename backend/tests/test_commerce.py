"""API and SQL accuracy tests for Phase 4 & 5 /commerce/* read-only endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from scripts.import_olist import import_olist_dataset
from tests.test_olist_etl import _write_synthetic_olist_csvs


def test_commerce_endpoints_report_empty_state_cleanly_before_import(
    client: TestClient,
) -> None:
    res = client.get("/commerce/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["kpis"]["dataset_imported"] is False
    assert data["kpis"]["total_orders"] == 0
    assert data["kpis"]["total_revenue"] == 0.0

    conn_res = client.get("/commerce/data-connections")
    assert conn_res.status_code == 200
    conn_data = conn_res.json()
    assert conn_data["dataset_imported"] is False
    assert len(conn_data["tables"]) == 9


def test_commerce_endpoints_calculate_exact_metrics_without_double_counting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_dir = tmp_path / "raw_olist"
    _write_synthetic_olist_csvs(raw_dir)

    legacy_db = tmp_path / "voiceops.db"
    commerce_db = tmp_path / "commerce.db"
    monkeypatch.setenv("DATABASE_PATH", str(legacy_db))
    monkeypatch.setenv("COMMERCE_DATABASE_PATH", str(commerce_db))
    monkeypatch.setenv("OLIST_RAW_DIR", str(raw_dir))

    import_olist_dataset(
        raw_dir=raw_dir,
        db_path=commerce_db,
        order_limit=0,
        report_path=tmp_path / "report.json",
    )

    with TestClient(app) as c:
        overview = c.get("/commerce/overview").json()
        kpis = overview["kpis"]

        # Exact fixture totals: 3 orders, 2 unique buyers across 3 customer records, 2 sellers, 3 products
        assert kpis["dataset_imported"] is True
        assert kpis["total_products"] == 3
        assert kpis["total_orders"] == 3
        assert kpis["total_customers"] == 3
        assert kpis["unique_customers"] == 2
        assert kpis["total_sellers"] == 2
        # Total payments = (230 + 50) + 220 + 92 = 592.0 (NOT double-counted on 2-item ord-1)
        assert kpis["total_revenue"] == pytest.approx(592.0)
        assert kpis["average_order_value"] == pytest.approx(197.33, abs=0.01)
        # Reviews = (5 + 3 + 4) / 3 = 4.0
        assert kpis["average_review_score"] == pytest.approx(4.0)
        assert kpis["historical_period_start"] == "2018-05-01 10:00:00"
        assert kpis["historical_period_end"] == "2018-08-20 09:10:00"

        # Delivery: 2 delivered (ord-1 on-time, ord-2 late) => 50.0%
        delivery = overview["delivery_performance"]
        assert delivery["delivered_orders"] == 2
        assert delivery["on_time_orders"] == 1
        assert delivery["late_orders"] == 1
        assert delivery["on_time_rate_percent"] == pytest.approx(50.0)

        # Date filter isolating June-August excludes ord-1 (280.0) => 312.0 revenue
        filtered = c.get(
            "/commerce/overview?start_date=2018-06-01&end_date=2018-09-01"
        ).json()
        assert filtered["kpis"]["total_orders"] == 2
        assert filtered["kpis"]["total_revenue"] == pytest.approx(312.0)

        # Products, Orders, Customers, Sellers, Payments, Reviews, Inventory endpoints
        products = c.get("/commerce/products").json()
        assert products["total"] == 3
        assert len(products["categories"]) == 3

        orders = c.get("/commerce/orders").json()
        assert orders["total"] == 3
        ord1 = next(row for row in orders["orders"] if row["order_id"] == "ord-1")
        assert ord1["item_count"] == 2
        assert ord1["payment_total"] == pytest.approx(280.0)
        assert ord1["review_score"] == 5

        customers = c.get("/commerce/customers").json()
        assert customers["total_unique_customers"] == 2
        assert customers["repeat_buyers_count"] == 1
        assert customers["repeat_rate_percent"] == pytest.approx(50.0)

        sellers = c.get("/commerce/sellers").json()
        assert sellers["total"] == 2

        payments = c.get("/commerce/payments").json()
        assert payments["total_transactions"] == 4
        assert payments["total_payment_volume"] == pytest.approx(592.0)

        reviews = c.get("/commerce/reviews").json()
        assert reviews["total_reviews"] == 3
        assert reviews["average_score"] == pytest.approx(4.0)

        inventory = c.get("/commerce/inventory").json()
        assert inventory["is_simulated"] is True
        assert "simulated" in inventory["disclaimer"].lower()
        assert inventory["total_skus"] == 3
        assert len(inventory["recent_movements"]) == 3

        conns = c.get("/commerce/data-connections").json()
        assert conns["dataset_imported"] is True
        assert conns["last_import"] is not None
        assert conns["last_import"]["orders_inserted"] == 3
