"""Read-only field operations routes for retailers and district performance."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.database import get_db
from app.models import (
    DataConnectionsResponse,
    DistrictPerformanceResponse,
    DistributorListResponse,
    FieldVisitListResponse,
    FollowUpTaskListResponse,
    OrderListResponse,
    OverviewAnalyticsResponse,
    ProductListResponse,
    RetailerListResponse,
    UnscannedRetailersResponse,
)
from app.services.operations_service import (
    get_data_connections_info,
    get_district_performance,
    get_overview_analytics,
    list_distributors,
    list_field_visits,
    list_follow_up_tasks,
    list_orders,
    list_products,
    list_retailers,
    list_unscanned_retailers,
)

router = APIRouter(tags=["Field Operations"])


@router.get("/retailers", response_model=RetailerListResponse)
def read_retailers(
    state: str | None = Query(default=None, description="Filter by state name"),
    district: str | None = Query(default=None, description="Filter by district name"),
    qr_scanned: bool | None = Query(
        default=None,
        description="Optional filter: true for scanned, false for unscanned",
    ),
    conn: sqlite3.Connection = Depends(get_db),
) -> RetailerListResponse:
    """Return synthetic retailers with optional state, district, and QR scan filters."""
    return list_retailers(conn, state=state, district=district, qr_scanned=qr_scanned)


@router.get("/retailers/unscanned", response_model=UnscannedRetailersResponse)
def read_unscanned_retailers(
    state: str | None = Query(default=None, description="Optional state filter"),
    district: str | None = Query(default=None, description="Optional district filter"),
    conn: sqlite3.Connection = Depends(get_db),
) -> UnscannedRetailersResponse:
    """Return unscanned retailers and total unscanned count in the selected scope."""
    return list_unscanned_retailers(conn, state=state, district=district)


@router.get("/district-performance", response_model=DistrictPerformanceResponse)
def read_district_performance(
    state: str | None = Query(default=None, description="Optional state filter"),
    limit: int = Query(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of districts to return",
    ),
    conn: sqlite3.Connection = Depends(get_db),
) -> DistrictPerformanceResponse:
    """Return top districts ranked by unscanned retailer count."""
    return get_district_performance(conn, state=state, limit=limit)


@router.get("/distributors", response_model=DistributorListResponse)
def read_distributors(
    state: str | None = Query(default=None, description="Optional state filter"),
    conn: sqlite3.Connection = Depends(get_db),
) -> DistributorListResponse:
    """Return synthetic distributors and retailer scan counts."""
    return list_distributors(conn, state=state)


@router.get("/orders", response_model=OrderListResponse)
def read_orders(
    status: str | None = Query(default=None, description="Optional order status filter"),
    conn: sqlite3.Connection = Depends(get_db),
) -> OrderListResponse:
    """Return synthetic itemized orders."""
    return list_orders(conn, status=status)


@router.get("/products", response_model=ProductListResponse)
def read_products(
    category: str | None = Query(default=None, description="Optional product category"),
    conn: sqlite3.Connection = Depends(get_db),
) -> ProductListResponse:
    """Return synthetic products and inventory stock levels."""
    return list_products(conn, category=category)


@router.get("/field-visits", response_model=FieldVisitListResponse)
def read_field_visits(
    conn: sqlite3.Connection = Depends(get_db),
) -> FieldVisitListResponse:
    """Return synthetic field visit logs."""
    return list_field_visits(conn)


@router.get("/follow-up-tasks", response_model=FollowUpTaskListResponse)
def read_follow_up_tasks(
    status: str | None = Query(default=None, description="Optional task status filter"),
    conn: sqlite3.Connection = Depends(get_db),
) -> FollowUpTaskListResponse:
    """Return synthetic follow-up tasks."""
    return list_follow_up_tasks(conn, status=status)


@router.get("/analytics/overview", response_model=OverviewAnalyticsResponse)
def read_overview_analytics(
    start_date: str | None = Query(default=None, description="Optional YYYY-MM-DD start date"),
    end_date: str | None = Query(default=None, description="Optional YYYY-MM-DD end date"),
    conn: sqlite3.Connection = Depends(get_db),
) -> OverviewAnalyticsResponse:
    """Return aggregated KPIs, trends, state/district comparisons, and business insights."""
    return get_overview_analytics(conn, start_date=start_date, end_date=end_date)


@router.get("/data-connections", response_model=DataConnectionsResponse)
def read_data_connections(
    conn: sqlite3.Connection = Depends(get_db),
) -> DataConnectionsResponse:
    """Return live SQLite schema metadata without exposing filesystem paths."""
    return get_data_connections_info(conn)
