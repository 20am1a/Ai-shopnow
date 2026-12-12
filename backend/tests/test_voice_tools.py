"""Automated tests for Step 4 read-only voice business tools."""

from pathlib import Path

import pytest

from app.database import init_db
from app.services.voice_tools_service import execute_voice_tool


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "tools_test.db"
    init_db(db_path)
    return db_path


def test_get_retailer_details_existing_ambiguous_and_missing(seeded_db: Path) -> None:
    exact = execute_voice_tool(
        "get_retailer_details",
        {"query": "Starlight Provision Mart"},
        db_path=seeded_db,
    )
    assert exact.status == "completed"
    assert exact.found is True
    assert exact.payload["ambiguous"] is False
    assert exact.payload["retailer"]["code"] == "RET-101"
    assert exact.payload["retailer"]["district"] == "Pune"
    assert exact.payload["retailer"]["state"] == "Maharashtra"
    assert exact.payload["retailer"]["mobile_number"] is None

    ambiguous = execute_voice_tool(
        "get_retailer_details",
        {"query": "Mart"},
        db_path=seeded_db,
    )
    assert ambiguous.status == "completed"
    assert ambiguous.found is True
    assert ambiguous.payload["ambiguous"] is True
    assert ambiguous.payload["count"] >= 2

    missing = execute_voice_tool(
        "get_retailer_details",
        {"query": "Sri Lakshmi Stores"},
        db_path=seeded_db,
    )
    assert missing.status == "not_found"
    assert missing.found is False
    assert missing.payload["retailers"] == []

    mobile_only = execute_voice_tool(
        "get_retailer_details",
        {"mobile_number": "9876543210"},
        db_path=seeded_db,
    )
    assert mobile_only.status == "not_found"
    assert mobile_only.payload["mobile_number_supported"] is False


def test_get_distributor_details_normalizes_code_and_handles_missing(
    seeded_db: Path,
) -> None:
    by_code = execute_voice_tool(
        "get_distributor_details",
        {"code": "DIST001"},
        db_path=seeded_db,
    )
    assert by_code.status == "completed"
    assert by_code.found is True
    assert by_code.payload["distributor"]["code"] == "DIST-001"
    assert by_code.payload["distributor"]["name"] == "Sunrise Distribution Hub"
    assert by_code.payload["distributor"]["district"] == "Pune"
    assert by_code.payload["distributor"]["mobile_number"] is None

    missing = execute_voice_tool(
        "get_distributor_details",
        {"code": "DIST999"},
        db_path=seeded_db,
    )
    assert missing.status == "not_found"
    assert missing.found is False


def test_get_pending_orders_returns_synthetic_itemized_orders(
    seeded_db: Path,
) -> None:
    all_pending = execute_voice_tool(
        "get_pending_orders",
        {},
        db_path=seeded_db,
    )
    assert all_pending.status == "completed"
    assert all_pending.found is True
    assert all_pending.payload["orders_table_exists"] is True
    assert all_pending.payload["is_synthetic_demo_data"] is True
    assert all_pending.payload["pending_order_count"] == 6
    assert all_pending.payload["total_pending_quantity"] == 1400
    assert all_pending.payload["total_pending_amount"] == 70000.0
    assert all(o["status"] == "Pending" for o in all_pending.payload["orders"])
    assert all_pending.insight

    by_retailer = execute_voice_tool(
        "get_pending_orders",
        {"retailer_query": "Starlight Provision Mart"},
        db_path=seeded_db,
    )
    assert by_retailer.found is True
    assert by_retailer.payload["pending_order_count"] == 1
    assert by_retailer.payload["orders"][0]["order_id"] == "ORD-5001"


def test_get_unscanned_retailers_and_district_performance(seeded_db: Path) -> None:
    overall = execute_voice_tool(
        "get_unscanned_retailers",
        {},
        db_path=seeded_db,
    )
    assert overall.payload["total_registered_overall"] == 15
    assert overall.payload["scanned_overall"] == 5
    assert overall.payload["unscanned_overall"] == 10
    assert "15 registered" in overall.insight.lower()

    unscanned = execute_voice_tool(
        "get_unscanned_retailers",
        {"state": "Karnataka"},
        db_path=seeded_db,
    )
    assert unscanned.status == "completed"
    assert unscanned.found is True
    assert unscanned.payload["unscanned_count"] == 2
    assert unscanned.payload["total_retailers_in_scope"] == 4
    assert unscanned.metrics["Scan Rate"] == "50.0%"

    districts = execute_voice_tool(
        "get_district_performance",
        {"limit": 10},
        db_path=seeded_db,
    )
    assert districts.status == "completed"
    assert districts.found is True
    assert districts.payload["total_districts"] == 7
    assert districts.payload["districts"][0]["district"] == "Pune"
    assert districts.payload["highest_scanned_count"] == 1
    assert "Mysuru" in districts.payload["highest_scan_rate_districts"]


def test_get_product_stock_existing_and_missing_product_a(seeded_db: Path) -> None:
    found = execute_voice_tool(
        "get_product_stock",
        {"product_query": "Sparkle Citrus"},
        db_path=seeded_db,
    )
    assert found.status == "completed"
    assert found.found is True
    assert found.payload["products"][0]["sku"] == "SKU-BEV-101"
    assert found.payload["products"][0]["stock_qty"] == 420

    missing = execute_voice_tool(
        "get_product_stock",
        {"product_query": "Product A"},
        db_path=seeded_db,
    )
    assert missing.status == "not_found"
    assert missing.found is False
    assert missing.payload["inventory_table_exists"] is True
    assert missing.payload["products"] == []
    assert any("SKU-BEV-101" in item for item in missing.payload["available_products"])


@pytest.mark.parametrize(
    ("tool_name", "args", "expected_fragment"),
    [
        ("delete_retailer", {"id": 1}, "not registered"),
        ("log_field_visit", {"retailer_id": 1}, "not registered"),
        ("execute_sql", {"sql": "SELECT * FROM retailers"}, "not registered"),
        ("get_district_performance", {"limit": 999}, "less than or equal to 25"),
        ("get_district_performance", {"unknown_arg": "x"}, "extra inputs are not permitted"),
        ("get_retailer_details", {"retailer_id": -5}, "greater than or equal to 1"),
        ("get_retailer_details", {}, "specify a retailer"),
    ],
)
def test_unauthorized_and_invalid_tool_calls_are_blocked(
    seeded_db: Path,
    tool_name: str,
    args: dict[str, object],
    expected_fragment: str,
) -> None:
    outcome = execute_voice_tool(tool_name, args, db_path=seeded_db)
    assert outcome.status == "error"
    assert outcome.found is False
    combined = (outcome.summary + " " + str(outcome.payload)).lower()
    assert expected_fragment in combined
