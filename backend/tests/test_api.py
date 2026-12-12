"""Backend API tests for VoiceOps AI Step 1 read-only endpoints."""

from fastapi.testclient import TestClient


def test_health_endpoint_reports_seeded_tables(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["tables"] == {
        "retailers": 15,
        "distributors": 5,
        "products": 6,
        "field_visits": 8,
        "follow_up_tasks": 6,
        "orders": 8,
    }


def test_list_retailers_returns_all_synthetic_retailers(client: TestClient) -> None:
    response = client.get("/retailers")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 15
    assert payload["scanned_count"] == 5
    assert payload["unscanned_count"] == 10
    assert payload["available_states"] == ["Gujarat", "Karnataka", "Maharashtra"]
    assert len(payload["retailers"]) == 15

    first_retailer = payload["retailers"][0]
    assert first_retailer["qr_scanned"] is False
    assert "distributor_name" in first_retailer


def test_list_retailers_filters_by_state_case_insensitively(client: TestClient) -> None:
    response = client.get("/retailers", params={"state": "maharashtra"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 8
    assert payload["unscanned_count"] == 6
    assert payload["scanned_count"] == 2
    assert all(item["state"] == "Maharashtra" for item in payload["retailers"])


def test_unscanned_retailers_all_and_by_state(client: TestClient) -> None:
    all_response = client.get("/retailers/unscanned")
    assert all_response.status_code == 200
    all_payload = all_response.json()
    assert all_payload["unscanned_count"] == 10
    assert all_payload["total_retailers_in_scope"] == 15
    assert all(item["qr_scanned"] is False for item in all_payload["retailers"])

    state_response = client.get("/retailers/unscanned", params={"state": "Karnataka"})
    assert state_response.status_code == 200
    state_payload = state_response.json()
    assert state_payload["state"] == "Karnataka"
    assert state_payload["unscanned_count"] == 2
    assert state_payload["total_retailers_in_scope"] == 4
    assert {item["code"] for item in state_payload["retailers"]} == {
        "RET-201",
        "RET-202",
    }


def test_district_performance_ranks_by_unscanned_count(client: TestClient) -> None:
    response = client.get("/district-performance")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_districts"] == 7

    districts = payload["districts"]
    assert districts[0]["district"] == "Pune"
    assert districts[0]["state"] == "Maharashtra"
    assert districts[0]["unscanned_retailers"] == 3
    assert districts[0]["total_retailers"] == 4
    assert districts[0]["scan_rate_percent"] == 25.0
    assert districts[0]["open_follow_up_tasks"] == 2

    unscanned_counts = [item["unscanned_retailers"] for item in districts]
    assert unscanned_counts == sorted(unscanned_counts, reverse=True)


def test_district_performance_supports_state_and_limit_filters(client: TestClient) -> None:
    response = client.get(
        "/district-performance",
        params={"state": "Maharashtra", "limit": 2},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "Maharashtra"
    assert payload["total_districts"] == 2
    assert [item["district"] for item in payload["districts"]] == ["Pune", "Nashik"]


def test_write_methods_are_not_allowed(client: TestClient) -> None:
    response = client.post("/retailers", json={"name": "Unauthorized Write"})
    assert response.status_code == 405


def test_new_saas_read_only_endpoints_return_real_sqlite_data(
    client: TestClient,
) -> None:
    dist_res = client.get("/distributors")
    assert dist_res.status_code == 200
    assert dist_res.json()["total"] == 5

    orders_res = client.get("/orders")
    assert orders_res.status_code == 200
    assert orders_res.json()["total"] == 8
    assert orders_res.json()["pending_count"] == 6

    products_res = client.get("/products")
    assert products_res.status_code == 200
    assert products_res.json()["total"] == 6
    assert products_res.json()["low_stock_count"] == 1

    visits_res = client.get("/field-visits")
    assert visits_res.status_code == 200
    assert visits_res.json()["total"] == 8

    tasks_res = client.get("/follow-up-tasks")
    assert tasks_res.status_code == 200
    assert tasks_res.json()["total"] == 6
    assert tasks_res.json()["open_count"] == 5

    overview_res = client.get("/analytics/overview")
    assert overview_res.status_code == 200
    overview = overview_res.json()
    assert overview["kpis"]["total_retailers"] == 15
    assert overview["kpis"]["scan_coverage_percent"] == 33.3
    assert len(overview["state_performance"]) == 3
    assert len(overview["scan_trends"]) >= 5
    assert len(overview["business_insights"]) >= 3

    filtered_overview = client.get(
        "/analytics/overview",
        params={"start_date": "2026-12-09", "end_date": "2026-12-10"},
    )
    assert filtered_overview.status_code == 200
    assert filtered_overview.json()["kpis"]["pending_orders_count"] == 5

    conn_res = client.get("/data-connections")
    assert conn_res.status_code == 200
    assert conn_res.json()["is_synthetic_demo"] is True
    assert len(conn_res.json()["tables"]) == 6
