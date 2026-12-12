"""Read-only Commerce Operations API endpoints backed by the separate commerce SQLite database."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.commerce_database import get_commerce_db
from app.config import get_settings
from app.models_commerce import (
    CommerceConnectionsResponse,
    CommerceCustomersResponse,
    CommerceInventoryResponse,
    CommerceOrdersResponse,
    CommerceOverviewResponse,
    CommercePaymentsResponse,
    CommerceProductsResponse,
    CommerceReviewsResponse,
    CommerceSellersResponse,
)
from app.services.commerce_service import (
    get_commerce_connections_status,
    get_commerce_overview,
    list_commerce_customers,
    list_commerce_inventory,
    list_commerce_orders,
    list_commerce_payments,
    list_commerce_products,
    list_commerce_reviews,
    list_commerce_sellers,
)

router = APIRouter(prefix="/commerce", tags=["Commerce Operations"])


@router.get("/overview", response_model=CommerceOverviewResponse)
def read_commerce_overview(
    start_date: str | None = Query(default=None, description="Optional YYYY-MM-DD start date"),
    end_date: str | None = Query(default=None, description="Optional YYYY-MM-DD end date"),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceOverviewResponse:
    """Return de-duplicated KPIs, monthly revenue trends, top categories, sellers, and delivery."""
    return get_commerce_overview(conn, start_date=start_date, end_date=end_date)


@router.get("/products", response_model=CommerceProductsResponse)
def read_commerce_products(
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    sort: str = Query(default="revenue"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceProductsResponse:
    """Return Olist product catalog with sales totals, reviews, and simulated inventory."""
    return list_commerce_products(
        conn, category=category, search=search, sort=sort, limit=limit, offset=offset
    )


@router.get("/orders", response_model=CommerceOrdersResponse)
def read_commerce_orders(
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceOrdersResponse:
    """Return historical orders with aggregated item counts, payments, and review scores."""
    return list_commerce_orders(
        conn,
        status=status,
        search=search,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )


@router.get("/customers", response_model=CommerceCustomersResponse)
def read_commerce_customers(
    state: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceCustomersResponse:
    """Return customer insights, repeat-buyer rates, and state breakdown."""
    return list_commerce_customers(
        conn, state=state, search=search, limit=limit, offset=offset
    )


@router.get("/sellers", response_model=CommerceSellersResponse)
def read_commerce_sellers(
    state: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceSellersResponse:
    """Return marketplace seller rankings by revenue, orders, review score, and on-time rate."""
    return list_commerce_sellers(
        conn, state=state, search=search, limit=limit, offset=offset
    )


@router.get("/payments", response_model=CommercePaymentsResponse)
def read_commerce_payments(
    payment_type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommercePaymentsResponse:
    """Return payment type distribution, installment averages, and payment rows."""
    return list_commerce_payments(
        conn, payment_type=payment_type, limit=limit, offset=offset
    )


@router.get("/reviews", response_model=CommerceReviewsResponse)
def read_commerce_reviews(
    score: int | None = Query(default=None, ge=1, le=5),
    search: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceReviewsResponse:
    """Return review star histogram and customer review feed."""
    return list_commerce_reviews(
        conn, score=score, search=search, limit=limit, offset=offset
    )


@router.get("/inventory", response_model=CommerceInventoryResponse)
def read_commerce_inventory(
    low_stock_only: bool = Query(default=False),
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceInventoryResponse:
    """Return explicitly labeled simulated prototype inventory and stock movements."""
    return list_commerce_inventory(
        conn,
        low_stock_only=low_stock_only,
        category=category,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/data-connections", response_model=CommerceConnectionsResponse)
def read_commerce_connections(
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> CommerceConnectionsResponse:
    """Return commerce database schema, import run history, and raw CSV readiness."""
    settings = get_settings()
    return get_commerce_connections_status(
        conn,
        commerce_db_path=settings.commerce_database_path,
        legacy_db_path=settings.database_path,
        raw_dir=settings.olist_raw_dir,
    )
