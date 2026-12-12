"""Read-only SQLite query service for Phase 4 & 5 Commerce Operations APIs.

Strictly enforces anti-double-counting aggregations across orders, order_items,
payments, and reviews, and clearly marks simulated prototype inventory tables.
"""

import sqlite3
from pathlib import Path
from typing import Any

from app.db_adapter import (
    date_gt_sql,
    date_lte_sql,
    days_diff_sql,
    get_table_column_names,
    is_postgres_conn,
)

from app.models_commerce import (
    CategoryPerformanceItem,
    CommerceConnectionsResponse,
    CommerceCustomerRow,
    CommerceCustomersResponse,
    CommerceInventoryResponse,
    CommerceOrderRow,
    CommerceOrdersResponse,
    CommerceOverviewKPIs,
    CommerceOverviewResponse,
    CommercePaymentRow,
    CommercePaymentsResponse,
    CommerceProductRow,
    CommerceProductsResponse,
    CommerceReviewRow,
    CommerceReviewsResponse,
    CommerceSellersResponse,
    CommerceTableStatus,
    CustomerStateStat,
    DeliveryPerformanceSummary,
    ImportRunSummary,
    MonthlyRevenuePoint,
    OrderStatusCount,
    PaymentTypeSummary,
    ReviewScoreBucket,
    SellerPerformanceItem,
    SimulatedInventoryItem,
    StockMovementItem,
    TopProductItem,
)
from scripts.import_olist import EXPECTED_FILES

ORDERED_COMMERCE_TABLES = (
    ("products", "historical_kaggle_olist"),
    ("customers", "historical_kaggle_olist"),
    ("sellers", "historical_kaggle_olist"),
    ("orders", "historical_kaggle_olist"),
    ("order_items", "historical_kaggle_olist"),
    ("payments", "historical_kaggle_olist"),
    ("reviews", "historical_kaggle_olist"),
    ("inventory", "simulated_prototype_inventory"),
    ("stock_movements", "simulated_prototype_inventory"),
)


def _build_date_clause(
    start_date: str | None,
    end_date: str | None,
    column: str = "o.order_purchase_timestamp",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if start_date:
        clauses.append(f"substr({column}, 1, 10) >= ?")
        params.append(start_date.strip())
    if end_date:
        clauses.append(f"substr({column}, 1, 10) <= ?")
        params.append(end_date.strip())
    if not clauses:
        return "", []
    return "WHERE " + " AND ".join(clauses), params


def _empty_delivery_summary() -> DeliveryPerformanceSummary:
    return DeliveryPerformanceSummary(
        delivered_orders=0,
        on_time_orders=0,
        late_orders=0,
        on_time_rate_percent=0.0,
        avg_delivery_days=0.0,
        avg_estimated_days=0.0,
    )


def get_commerce_overview(
    conn: sqlite3.Connection,
    start_date: str | None = None,
    end_date: str | None = None,
) -> CommerceOverviewResponse:
    """Compute de-duplicated commerce KPIs, monthly trends, categories, sellers, and delivery."""
    total_orders_all = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
    dataset_imported = total_orders_all > 0

    where_sql, params = _build_date_clause(start_date, end_date, "o.order_purchase_timestamp")

    # Anti-double-counting: aggregate payments per order_id first, then join orders.
    kpi_row = conn.execute(
        f"""
        WITH order_payments AS (
            SELECT order_id, SUM(payment_value) AS order_revenue
            FROM payments
            GROUP BY order_id
        ),
        order_reviews AS (
            SELECT order_id, AVG(review_score) AS order_score
            FROM reviews
            GROUP BY order_id
        )
        SELECT
            COUNT(o.order_id) AS total_orders,
            COUNT(DISTINCT o.customer_id) AS total_customers,
            COUNT(DISTINCT c.customer_unique_id) AS unique_customers,
            COALESCE(SUM(op.order_revenue), 0.0) AS total_revenue,
            COALESCE(AVG(orv.order_score), 0.0) AS avg_review_score,
            MIN(o.order_purchase_timestamp) AS min_ts,
            MAX(o.order_purchase_timestamp) AS max_ts
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        LEFT JOIN order_payments AS op ON op.order_id = o.order_id
        LEFT JOIN order_reviews AS orv ON orv.order_id = o.order_id
        {where_sql}
        """,
        params,
    ).fetchone()

    total_orders = int(kpi_row["total_orders"] or 0)
    total_revenue = round(float(kpi_row["total_revenue"] or 0.0), 2)
    aov = round(total_revenue / total_orders, 2) if total_orders > 0 else 0.0

    total_products = int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])
    total_sellers = int(conn.execute("SELECT COUNT(*) FROM sellers").fetchone()[0])

    inv_stats = conn.execute(
        """
        SELECT
            COUNT(*) AS total_skus,
            COALESCE(SUM(CASE WHEN stock_qty <= reorder_level THEN 1 ELSE 0 END), 0) AS low_stock_count,
            COALESCE(SUM(stock_qty), 0) AS total_units
        FROM inventory
        """
    ).fetchone()

    status_rows = conn.execute(
        f"""
        SELECT o.order_status AS status, COUNT(*) AS cnt
        FROM orders AS o
        {where_sql}
        GROUP BY o.order_status
        ORDER BY cnt DESC, o.order_status ASC
        """,
        params,
    ).fetchall()
    order_status_distribution = [
        OrderStatusCount(
            status=str(r["status"]),
            count=int(r["cnt"]),
            percent=round((int(r["cnt"]) / total_orders) * 100, 1) if total_orders > 0 else 0.0,
        )
        for r in status_rows
    ]

    monthly_rows = conn.execute(
        f"""
        WITH order_payments AS (
            SELECT order_id, SUM(payment_value) AS order_revenue
            FROM payments
            GROUP BY order_id
        )
        SELECT
            substr(o.order_purchase_timestamp, 1, 7) AS month,
            COUNT(o.order_id) AS orders_count,
            COALESCE(SUM(op.order_revenue), 0.0) AS revenue
        FROM orders AS o
        LEFT JOIN order_payments AS op ON op.order_id = o.order_id
        {where_sql}
        GROUP BY month
        ORDER BY month ASC
        """,
        params,
    ).fetchall()
    monthly_revenue_trends = [
        MonthlyRevenuePoint(
            month=str(r["month"]),
            orders_count=int(r["orders_count"]),
            revenue=round(float(r["revenue"] or 0.0), 2),
            avg_order_value=(
                round(float(r["revenue"] or 0.0) / int(r["orders_count"]), 2)
                if int(r["orders_count"]) > 0
                else 0.0
            ),
        )
        for r in monthly_rows
        if r["month"]
    ]

    # Top categories use item price/freight directly (plus pre-aggregated order review score)
    cat_rows = conn.execute(
        f"""
        WITH order_reviews AS (
            SELECT order_id, AVG(review_score) AS order_score
            FROM reviews
            GROUP BY order_id
        )
        SELECT
            p.product_category_name_english AS category,
            COUNT(DISTINCT p.product_id) AS products_count,
            COUNT(oi.order_item_id) AS items_sold,
            COALESCE(SUM(oi.price), 0.0) AS revenue,
            COALESCE(SUM(oi.freight_value), 0.0) AS freight,
            AVG(orv.order_score) AS avg_score
        FROM order_items AS oi
        JOIN orders AS o ON o.order_id = oi.order_id
        JOIN products AS p ON p.product_id = oi.product_id
        LEFT JOIN order_reviews AS orv ON orv.order_id = oi.order_id
        {where_sql}
        GROUP BY p.product_category_name_english
        ORDER BY revenue DESC, items_sold DESC
        LIMIT 10
        """,
        params,
    ).fetchall()
    top_categories = [
        CategoryPerformanceItem(
            category=str(r["category"]),
            products_count=int(r["products_count"]),
            items_sold=int(r["items_sold"]),
            revenue=round(float(r["revenue"] or 0.0), 2),
            freight=round(float(r["freight"] or 0.0), 2),
            avg_review_score=(
                round(float(r["avg_score"]), 2) if r["avg_score"] is not None else None
            ),
        )
        for r in cat_rows
    ]

    prod_rows = conn.execute(
        f"""
        WITH order_reviews AS (
            SELECT order_id, AVG(review_score) AS order_score
            FROM reviews
            GROUP BY order_id
        )
        SELECT
            p.product_id,
            p.product_category_name_english AS category,
            COUNT(oi.order_item_id) AS items_sold,
            COALESCE(SUM(oi.price), 0.0) AS revenue,
            COALESCE(AVG(oi.price), 0.0) AS avg_price,
            AVG(orv.order_score) AS avg_score,
            inv.stock_qty,
            inv.reorder_level
        FROM order_items AS oi
        JOIN orders AS o ON o.order_id = oi.order_id
        JOIN products AS p ON p.product_id = oi.product_id
        LEFT JOIN order_reviews AS orv ON orv.order_id = oi.order_id
        LEFT JOIN inventory AS inv ON inv.product_id = p.product_id
        {where_sql}
        GROUP BY p.product_id, p.product_category_name_english, inv.stock_qty, inv.reorder_level
        ORDER BY revenue DESC, items_sold DESC
        LIMIT 10
        """,
        params,
    ).fetchall()
    top_products = [
        TopProductItem(
            product_id=str(r["product_id"]),
            category=str(r["category"]),
            items_sold=int(r["items_sold"]),
            revenue=round(float(r["revenue"] or 0.0), 2),
            avg_price=round(float(r["avg_price"] or 0.0), 2),
            avg_review_score=(
                round(float(r["avg_score"]), 2) if r["avg_score"] is not None else None
            ),
            simulated_stock_qty=(
                int(r["stock_qty"]) if r["stock_qty"] is not None else None
            ),
            below_reorder=(
                r["stock_qty"] is not None
                and r["reorder_level"] is not None
                and int(r["stock_qty"]) <= int(r["reorder_level"])
            ),
        )
        for r in prod_rows
    ]

    delivered_lte_est = date_lte_sql(conn, "o.order_delivered_customer_date", "o.order_estimated_delivery_date")
    delivered_gt_est = date_gt_sql(conn, "o.order_delivered_customer_date", "o.order_estimated_delivery_date")
    delivery_days_expr = days_diff_sql(conn, "o.order_delivered_customer_date", "o.order_purchase_timestamp")
    estimated_days_expr = days_diff_sql(conn, "o.order_estimated_delivery_date", "o.order_purchase_timestamp")

    seller_rows = conn.execute(
        f"""
        WITH order_reviews AS (
            SELECT order_id, AVG(review_score) AS order_score
            FROM reviews
            GROUP BY order_id
        )
        SELECT
            s.seller_id,
            s.seller_city,
            s.seller_state,
            COUNT(DISTINCT oi.order_id) AS orders_count,
            COUNT(oi.order_item_id) AS items_sold,
            COALESCE(SUM(oi.price), 0.0) AS revenue,
            AVG(orv.order_score) AS avg_score,
            AVG(
                CASE
                    WHEN o.order_status = 'delivered'
                     AND o.order_delivered_customer_date IS NOT NULL
                     AND o.order_estimated_delivery_date IS NOT NULL
                    THEN CASE
                        WHEN {delivered_lte_est}
                        THEN 100.0 ELSE 0.0
                    END
                    ELSE NULL
                END
            ) AS on_time_pct
        FROM order_items AS oi
        JOIN orders AS o ON o.order_id = oi.order_id
        JOIN sellers AS s ON s.seller_id = oi.seller_id
        LEFT JOIN order_reviews AS orv ON orv.order_id = oi.order_id
        {where_sql}
        GROUP BY s.seller_id, s.seller_city, s.seller_state
        ORDER BY revenue DESC, orders_count DESC
        LIMIT 10
        """,
        params,
    ).fetchall()
    seller_performance = [
        SellerPerformanceItem(
            seller_id=str(r["seller_id"]),
            seller_city=r["seller_city"],
            seller_state=str(r["seller_state"]),
            orders_count=int(r["orders_count"]),
            items_sold=int(r["items_sold"]),
            revenue=round(float(r["revenue"] or 0.0), 2),
            avg_review_score=(
                round(float(r["avg_score"]), 2) if r["avg_score"] is not None else None
            ),
            on_time_rate_percent=(
                round(float(r["on_time_pct"]), 1) if r["on_time_pct"] is not None else None
            ),
        )
        for r in seller_rows
    ]

    deliv_filter = (
        f"{where_sql} AND " if where_sql else "WHERE "
    ) + (
        "o.order_status = 'delivered' "
        "AND o.order_delivered_customer_date IS NOT NULL "
        "AND o.order_estimated_delivery_date IS NOT NULL"
    )
    deliv_row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS delivered_orders,
            COALESCE(SUM(CASE WHEN {delivered_lte_est} THEN 1 ELSE 0 END), 0) AS on_time_orders,
            COALESCE(SUM(CASE WHEN {delivered_gt_est} THEN 1 ELSE 0 END), 0) AS late_orders,
            COALESCE(AVG({delivery_days_expr}), 0.0) AS avg_delivery_days,
            COALESCE(AVG({estimated_days_expr}), 0.0) AS avg_estimated_days
        FROM orders AS o
        {deliv_filter}
        """,
        params,
    ).fetchone()
    delivered_orders = int(deliv_row["delivered_orders"] or 0)
    on_time_orders = int(deliv_row["on_time_orders"] or 0)
    delivery_performance = (
        DeliveryPerformanceSummary(
            delivered_orders=delivered_orders,
            on_time_orders=on_time_orders,
            late_orders=int(deliv_row["late_orders"] or 0),
            on_time_rate_percent=round((on_time_orders / delivered_orders) * 100, 1)
            if delivered_orders > 0
            else 0.0,
            avg_delivery_days=round(float(deliv_row["avg_delivery_days"] or 0.0), 1),
            avg_estimated_days=round(float(deliv_row["avg_estimated_days"] or 0.0), 1),
        )
        if delivered_orders > 0
        else _empty_delivery_summary()
    )

    return CommerceOverviewResponse(
        start_date=start_date,
        end_date=end_date,
        kpis=CommerceOverviewKPIs(
            dataset_imported=dataset_imported,
            total_products=total_products,
            total_orders=total_orders,
            total_customers=int(kpi_row["total_customers"] or 0),
            unique_customers=int(kpi_row["unique_customers"] or 0),
            total_sellers=total_sellers,
            total_revenue=total_revenue,
            average_order_value=aov,
            average_review_score=round(float(kpi_row["avg_review_score"] or 0.0), 2),
            historical_period_start=kpi_row["min_ts"],
            historical_period_end=kpi_row["max_ts"],
            low_stock_sku_count=int(inv_stats["low_stock_count"] or 0),
            total_simulated_units=int(inv_stats["total_units"] or 0),
        ),
        order_status_distribution=order_status_distribution,
        monthly_revenue_trends=monthly_revenue_trends,
        top_categories=top_categories,
        top_products=top_products,
        seller_performance=seller_performance,
        delivery_performance=delivery_performance,
    )


def list_commerce_products(
    conn: sqlite3.Connection,
    category: str | None = None,
    search: str | None = None,
    sort: str = "revenue",
    limit: int = 30,
    offset: int = 0,
) -> CommerceProductsResponse:
    """List Olist products enriched with English category, sales stats, and simulated stock."""
    total_products = int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])
    cat_rows = conn.execute(
        "SELECT DISTINCT product_category_name_english AS cat FROM products ORDER BY cat ASC"
    ).fetchall()
    categories = [str(r["cat"]) for r in cat_rows if r["cat"]]

    clauses: list[str] = []
    params: list[Any] = []
    if category and category.strip():
        clauses.append("LOWER(p.product_category_name_english) = LOWER(?)")
        params.append(category.strip())
    if search and search.strip():
        token = f"%{search.strip()}%"
        clauses.append(
            "(LOWER(p.product_id) LIKE LOWER(?) OR LOWER(p.product_category_name_english) LIKE LOWER(?) OR LOWER(COALESCE(inv.sku, '')) LIKE LOWER(?))"
        )
        params.extend([token, token, token])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(
        conn.execute(
            f"SELECT COUNT(*) FROM products AS p LEFT JOIN inventory AS inv ON inv.product_id = p.product_id {where_sql}",
            params,
        ).fetchone()[0]
    )

    order_by = {
        "revenue": "revenue DESC, items_sold DESC",
        "sales": "items_sold DESC, revenue DESC",
        "price_asc": "avg_price ASC, items_sold DESC",
        "price_desc": "avg_price DESC, items_sold DESC",
        "rating": "COALESCE(avg_score, 0) DESC, items_sold DESC",
    }.get(sort, "revenue DESC, items_sold DESC")

    rows = conn.execute(
        f"""
        WITH item_stats AS (
            SELECT
                product_id,
                COUNT(order_item_id) AS items_sold,
                COALESCE(SUM(price), 0.0) AS revenue,
                COALESCE(AVG(price), 0.0) AS avg_price
            FROM order_items
            GROUP BY product_id
        ),
        product_reviews AS (
            SELECT
                oi.product_id,
                AVG(r.review_score) AS avg_score
            FROM order_items AS oi
            JOIN reviews AS r ON r.order_id = oi.order_id
            GROUP BY oi.product_id
        )
        SELECT
            p.product_id,
            p.product_category_name,
            p.product_category_name_english,
            p.product_photos_qty,
            p.product_weight_g,
            COALESCE(ist.items_sold, 0) AS items_sold,
            COALESCE(ist.revenue, 0.0) AS revenue,
            COALESCE(ist.avg_price, 0.0) AS avg_price,
            pr.avg_score,
            inv.sku,
            inv.stock_qty,
            inv.reorder_level
        FROM products AS p
        LEFT JOIN item_stats AS ist ON ist.product_id = p.product_id
        LEFT JOIN product_reviews AS pr ON pr.product_id = p.product_id
        LEFT JOIN inventory AS inv ON inv.product_id = p.product_id
        {where_sql}
        ORDER BY {order_by}
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return CommerceProductsResponse(
        total=total,
        dataset_imported=total_products > 0,
        categories=categories,
        products=[
            CommerceProductRow(
                product_id=str(r["product_id"]),
                sku=r["sku"],
                category=str(r["product_category_name_english"]),
                category_raw=r["product_category_name"],
                photos_qty=r["product_photos_qty"],
                weight_g=r["product_weight_g"],
                items_sold=int(r["items_sold"]),
                revenue=round(float(r["revenue"] or 0.0), 2),
                avg_price=round(float(r["avg_price"] or 0.0), 2),
                avg_review_score=(
                    round(float(r["avg_score"]), 2) if r["avg_score"] is not None else None
                ),
                simulated_stock_qty=(
                    int(r["stock_qty"]) if r["stock_qty"] is not None else None
                ),
                reorder_level=(
                    int(r["reorder_level"]) if r["reorder_level"] is not None else None
                ),
                below_reorder=(
                    r["stock_qty"] is not None
                    and r["reorder_level"] is not None
                    and int(r["stock_qty"]) <= int(r["reorder_level"])
                ),
            )
            for r in rows
        ],
    )


def list_commerce_orders(
    conn: sqlite3.Connection,
    status: str | None = None,
    search: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> CommerceOrdersResponse:
    total_all = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
    status_rows = conn.execute(
        "SELECT DISTINCT order_status FROM orders ORDER BY order_status ASC"
    ).fetchall()
    statuses = [str(r["order_status"]) for r in status_rows]

    clauses: list[str] = []
    params: list[Any] = []
    if status and status.strip():
        clauses.append("LOWER(o.order_status) = LOWER(?)")
        params.append(status.strip())
    if start_date and start_date.strip():
        clauses.append("substr(o.order_purchase_timestamp, 1, 10) >= ?")
        params.append(start_date.strip())
    if end_date and end_date.strip():
        clauses.append("substr(o.order_purchase_timestamp, 1, 10) <= ?")
        params.append(end_date.strip())
    if search and search.strip():
        token = f"%{search.strip()}%"
        clauses.append(
            "(LOWER(o.order_id) LIKE LOWER(?) OR LOWER(COALESCE(c.customer_city, '')) LIKE LOWER(?) OR LOWER(c.customer_state) LIKE LOWER(?))"
        )
        params.extend([token, token, token])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = int(
        conn.execute(
            f"SELECT COUNT(*) FROM orders AS o JOIN customers AS c ON c.customer_id = o.customer_id {where_sql}",
            params,
        ).fetchone()[0]
    )

    rows = conn.execute(
        f"""
        WITH item_agg AS (
            SELECT order_id, COUNT(*) AS item_count
            FROM order_items
            GROUP BY order_id
        ),
        payment_agg AS (
            SELECT
                order_id,
                SUM(payment_value) AS payment_total,
                MIN(payment_type) AS primary_payment_type
            FROM payments
            GROUP BY order_id
        ),
        review_agg AS (
            SELECT order_id, CAST(ROUND(AVG(review_score)) AS INTEGER) AS review_score
            FROM reviews
            GROUP BY order_id
        )
        SELECT
            o.order_id,
            o.order_status,
            o.order_purchase_timestamp,
            o.order_delivered_customer_date,
            o.order_estimated_delivery_date,
            o.customer_id,
            c.customer_city,
            c.customer_state,
            COALESCE(ia.item_count, 0) AS item_count,
            COALESCE(pa.payment_total, 0.0) AS payment_total,
            pa.primary_payment_type,
            ra.review_score
        FROM orders AS o
        JOIN customers AS c ON c.customer_id = o.customer_id
        LEFT JOIN item_agg AS ia ON ia.order_id = o.order_id
        LEFT JOIN payment_agg AS pa ON pa.order_id = o.order_id
        LEFT JOIN review_agg AS ra ON ra.order_id = o.order_id
        {where_sql}
        ORDER BY o.order_purchase_timestamp DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return CommerceOrdersResponse(
        total=total,
        dataset_imported=total_all > 0,
        statuses=statuses,
        orders=[
            CommerceOrderRow(
                order_id=str(r["order_id"]),
                order_status=str(r["order_status"]),
                order_purchase_timestamp=str(r["order_purchase_timestamp"]),
                order_delivered_customer_date=r["order_delivered_customer_date"],
                order_estimated_delivery_date=r["order_estimated_delivery_date"],
                customer_id=str(r["customer_id"]),
                customer_city=r["customer_city"],
                customer_state=str(r["customer_state"]),
                item_count=int(r["item_count"]),
                payment_total=round(float(r["payment_total"] or 0.0), 2),
                primary_payment_type=r["primary_payment_type"],
                review_score=int(r["review_score"]) if r["review_score"] is not None else None,
            )
            for r in rows
        ],
    )


def list_commerce_customers(
    conn: sqlite3.Connection,
    state: str | None = None,
    search: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> CommerceCustomersResponse:
    total_records = int(conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0])
    total_unique = int(
        conn.execute("SELECT COUNT(DISTINCT customer_unique_id) FROM customers").fetchone()[0]
    )
    repeat_row = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM (
            SELECT c.customer_unique_id
            FROM customers AS c
            JOIN orders AS o ON o.customer_id = c.customer_id
            GROUP BY c.customer_unique_id
            HAVING COUNT(o.order_id) > 1
        ) AS repeat_customers
        """
    ).fetchone()
    repeat_buyers = int(repeat_row["cnt"] or 0)
    repeat_rate = round((repeat_buyers / total_unique) * 100, 1) if total_unique > 0 else 0.0

    state_rows = conn.execute(
        "SELECT DISTINCT customer_state FROM customers ORDER BY customer_state ASC"
    ).fetchall()
    states = [str(r["customer_state"]) for r in state_rows]

    breakdown_rows = conn.execute(
        """
        WITH order_payments AS (
            SELECT order_id, SUM(payment_value) AS order_revenue
            FROM payments
            GROUP BY order_id
        )
        SELECT
            c.customer_state AS state,
            COUNT(DISTINCT c.customer_id) AS customer_records,
            COUNT(DISTINCT c.customer_unique_id) AS unique_customers,
            COUNT(o.order_id) AS orders_count,
            COALESCE(SUM(op.order_revenue), 0.0) AS revenue
        FROM customers AS c
        LEFT JOIN orders AS o ON o.customer_id = c.customer_id
        LEFT JOIN order_payments AS op ON op.order_id = o.order_id
        GROUP BY c.customer_state
        ORDER BY orders_count DESC, state ASC
        LIMIT 12
        """
    ).fetchall()

    clauses: list[str] = []
    params: list[Any] = []
    if state and state.strip():
        clauses.append("UPPER(c.customer_state) = UPPER(?)")
        params.append(state.strip())
    if search and search.strip():
        token = f"%{search.strip()}%"
        clauses.append(
            "(LOWER(c.customer_unique_id) LIKE LOWER(?) OR LOWER(COALESCE(c.customer_city, '')) LIKE LOWER(?))"
        )
        params.extend([token, token])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    cust_rows = conn.execute(
        f"""
        WITH order_payments AS (
            SELECT order_id, SUM(payment_value) AS order_revenue
            FROM payments
            GROUP BY order_id
        )
        SELECT
            c.customer_unique_id,
            MAX(c.customer_city) AS customer_city,
            c.customer_state,
            COUNT(o.order_id) AS orders_count,
            COALESCE(SUM(op.order_revenue), 0.0) AS total_spent,
            MAX(o.order_purchase_timestamp) AS last_order_date
        FROM customers AS c
        LEFT JOIN orders AS o ON o.customer_id = c.customer_id
        LEFT JOIN order_payments AS op ON op.order_id = o.order_id
        {where_sql}
        GROUP BY c.customer_unique_id, c.customer_state
        ORDER BY total_spent DESC, orders_count DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return CommerceCustomersResponse(
        total_unique_customers=total_unique,
        total_customer_records=total_records,
        repeat_buyers_count=repeat_buyers,
        repeat_rate_percent=repeat_rate,
        states=states,
        state_breakdown=[
            CustomerStateStat(
                state=str(r["state"]),
                customer_records=int(r["customer_records"]),
                unique_customers=int(r["unique_customers"]),
                orders_count=int(r["orders_count"]),
                revenue=round(float(r["revenue"] or 0.0), 2),
            )
            for r in breakdown_rows
        ],
        customers=[
            CommerceCustomerRow(
                customer_unique_id=str(r["customer_unique_id"]),
                customer_city=r["customer_city"],
                customer_state=str(r["customer_state"]),
                orders_count=int(r["orders_count"]),
                total_spent=round(float(r["total_spent"] or 0.0), 2),
                last_order_date=r["last_order_date"],
            )
            for r in cust_rows
        ],
    )


def list_commerce_sellers(
    conn: sqlite3.Connection,
    state: str | None = None,
    search: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> CommerceSellersResponse:
    state_rows = conn.execute(
        "SELECT DISTINCT seller_state FROM sellers ORDER BY seller_state ASC"
    ).fetchall()
    states = [str(r["seller_state"]) for r in state_rows]

    clauses: list[str] = []
    params: list[Any] = []
    if state and state.strip():
        clauses.append("UPPER(s.seller_state) = UPPER(?)")
        params.append(state.strip())
    if search and search.strip():
        token = f"%{search.strip()}%"
        clauses.append(
            "(LOWER(s.seller_id) LIKE LOWER(?) OR LOWER(COALESCE(s.seller_city, '')) LIKE LOWER(?))"
        )
        params.extend([token, token])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    total = int(
        conn.execute(f"SELECT COUNT(*) FROM sellers AS s {where_sql}", params).fetchone()[0]
    )

    rows = conn.execute(
        f"""
        WITH order_reviews AS (
            SELECT order_id, AVG(review_score) AS order_score
            FROM reviews
            GROUP BY order_id
        )
        SELECT
            s.seller_id,
            s.seller_city,
            s.seller_state,
            COUNT(DISTINCT oi.order_id) AS orders_count,
            COUNT(oi.order_item_id) AS items_sold,
            COALESCE(SUM(oi.price), 0.0) AS revenue,
            AVG(orv.order_score) AS avg_score,
            AVG(
                CASE
                    WHEN o.order_status = 'delivered'
                     AND o.order_delivered_customer_date IS NOT NULL
                     AND o.order_estimated_delivery_date IS NOT NULL
                    THEN CASE
                        WHEN {date_lte_sql(conn, 'o.order_delivered_customer_date', 'o.order_estimated_delivery_date')}
                        THEN 100.0 ELSE 0.0
                    END
                    ELSE NULL
                END
            ) AS on_time_pct
        FROM sellers AS s
        LEFT JOIN order_items AS oi ON oi.seller_id = s.seller_id
        LEFT JOIN orders AS o ON o.order_id = oi.order_id
        LEFT JOIN order_reviews AS orv ON orv.order_id = oi.order_id
        {where_sql}
        GROUP BY s.seller_id, s.seller_city, s.seller_state
        ORDER BY revenue DESC, items_sold DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return CommerceSellersResponse(
        total=total,
        states=states,
        sellers=[
            SellerPerformanceItem(
                seller_id=str(r["seller_id"]),
                seller_city=r["seller_city"],
                seller_state=str(r["seller_state"]),
                orders_count=int(r["orders_count"] or 0),
                items_sold=int(r["items_sold"] or 0),
                revenue=round(float(r["revenue"] or 0.0), 2),
                avg_review_score=(
                    round(float(r["avg_score"]), 2) if r["avg_score"] is not None else None
                ),
                on_time_rate_percent=(
                    round(float(r["on_time_pct"]), 1) if r["on_time_pct"] is not None else None
                ),
            )
            for r in rows
        ],
    )


def list_commerce_payments(
    conn: sqlite3.Connection,
    payment_type: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> CommercePaymentsResponse:
    summary_rows = conn.execute(
        """
        SELECT
            payment_type,
            COUNT(*) AS transactions,
            COALESCE(SUM(payment_value), 0.0) AS total_value,
            COALESCE(AVG(payment_value), 0.0) AS avg_value,
            COALESCE(AVG(payment_installments), 1.0) AS avg_installments
        FROM payments
        GROUP BY payment_type
        ORDER BY total_value DESC
        """
    ).fetchall()

    payment_types = [
        PaymentTypeSummary(
            payment_type=str(r["payment_type"]),
            transactions=int(r["transactions"]),
            total_value=round(float(r["total_value"] or 0.0), 2),
            avg_value=round(float(r["avg_value"] or 0.0), 2),
            avg_installments=round(float(r["avg_installments"] or 1.0), 1),
        )
        for r in summary_rows
    ]

    where_sql = ""
    params: list[Any] = []
    if payment_type and payment_type.strip():
        where_sql = "WHERE LOWER(p.payment_type) = LOWER(?)"
        params.append(payment_type.strip())

    totals_row = conn.execute(
        f"SELECT COUNT(*) AS cnt, COALESCE(SUM(p.payment_value), 0.0) AS vol FROM payments AS p {where_sql}",
        params,
    ).fetchone()

    tx_rows = conn.execute(
        f"""
        SELECT
            p.order_id,
            p.payment_sequential,
            p.payment_type,
            p.payment_installments,
            p.payment_value,
            o.order_status,
            o.order_purchase_timestamp
        FROM payments AS p
        JOIN orders AS o ON o.order_id = p.order_id
        {where_sql}
        ORDER BY o.order_purchase_timestamp DESC, p.payment_sequential ASC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return CommercePaymentsResponse(
        total_transactions=int(totals_row["cnt"] or 0),
        total_payment_volume=round(float(totals_row["vol"] or 0.0), 2),
        payment_types=payment_types,
        payments=[
            CommercePaymentRow(
                order_id=str(r["order_id"]),
                payment_sequential=int(r["payment_sequential"]),
                payment_type=str(r["payment_type"]),
                payment_installments=int(r["payment_installments"]),
                payment_value=round(float(r["payment_value"]), 2),
                order_status=str(r["order_status"]),
                order_purchase_timestamp=str(r["order_purchase_timestamp"]),
            )
            for r in tx_rows
        ],
    )


def list_commerce_reviews(
    conn: sqlite3.Connection,
    score: int | None = None,
    search: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> CommerceReviewsResponse:
    total_all = int(conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0])
    avg_row = conn.execute("SELECT COALESCE(AVG(review_score), 0.0) FROM reviews").fetchone()

    dist_rows = conn.execute(
        """
        SELECT review_score AS score, COUNT(*) AS cnt
        FROM reviews
        GROUP BY review_score
        ORDER BY review_score DESC
        """
    ).fetchall()
    score_map = {int(r["score"]): int(r["cnt"]) for r in dist_rows}
    score_distribution = [
        ReviewScoreBucket(
            score=s,
            count=score_map.get(s, 0),
            percent=round((score_map.get(s, 0) / total_all) * 100, 1) if total_all > 0 else 0.0,
        )
        for s in (5, 4, 3, 2, 1)
    ]

    clauses: list[str] = []
    params: list[Any] = []
    if score is not None:
        clauses.append("r.review_score = ?")
        params.append(score)
    if search and search.strip():
        token = f"%{search.strip()}%"
        clauses.append(
            "(LOWER(COALESCE(r.review_comment_title, '')) LIKE LOWER(?) OR LOWER(COALESCE(r.review_comment_message, '')) LIKE LOWER(?) OR LOWER(r.order_id) LIKE LOWER(?))"
        )
        params.extend([token, token, token])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    rows = conn.execute(
        f"""
        WITH order_primary_cat AS (
            SELECT oi.order_id, MIN(p.product_category_name_english) AS primary_category
            FROM order_items AS oi
            JOIN products AS p ON p.product_id = oi.product_id
            GROUP BY oi.order_id
        )
        SELECT
            r.review_id,
            r.order_id,
            r.review_score,
            r.review_comment_title,
            r.review_comment_message,
            r.review_creation_date,
            o.order_status,
            opc.primary_category
        FROM reviews AS r
        LEFT JOIN orders AS o ON o.order_id = r.order_id
        LEFT JOIN order_primary_cat AS opc ON opc.order_id = r.order_id
        {where_sql}
        ORDER BY COALESCE(r.review_creation_date, '') DESC, r.review_score DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    return CommerceReviewsResponse(
        total_reviews=total_all,
        average_score=round(float(avg_row[0] or 0.0), 2),
        score_distribution=score_distribution,
        reviews=[
            CommerceReviewRow(
                review_id=str(r["review_id"]),
                order_id=str(r["order_id"]),
                review_score=int(r["review_score"]),
                review_comment_title=r["review_comment_title"],
                review_comment_message=r["review_comment_message"],
                review_creation_date=r["review_creation_date"],
                order_status=r["order_status"],
                primary_category=r["primary_category"],
            )
            for r in rows
        ],
    )


def list_commerce_inventory(
    conn: sqlite3.Connection,
    low_stock_only: bool = False,
    category: str | None = None,
    search: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> CommerceInventoryResponse:
    summary = conn.execute(
        """
        SELECT
            COUNT(*) AS total_skus,
            COALESCE(SUM(CASE WHEN stock_qty <= reorder_level THEN 1 ELSE 0 END), 0) AS low_stock_count,
            COALESCE(SUM(stock_qty), 0) AS total_units
        FROM inventory
        """
    ).fetchone()

    clauses: list[str] = []
    params: list[Any] = []
    if low_stock_only:
        clauses.append("inv.stock_qty <= inv.reorder_level")
    if category and category.strip():
        clauses.append("LOWER(p.product_category_name_english) = LOWER(?)")
        params.append(category.strip())
    if search and search.strip():
        token = f"%{search.strip()}%"
        clauses.append(
            "(LOWER(inv.sku) LIKE LOWER(?) OR LOWER(inv.product_id) LIKE LOWER(?) OR LOWER(p.product_category_name_english) LIKE LOWER(?))"
        )
        params.extend([token, token, token])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    items = conn.execute(
        f"""
        SELECT
            inv.product_id,
            inv.sku,
            p.product_category_name_english AS category,
            inv.warehouse_code,
            inv.stock_qty,
            inv.reorder_level,
            inv.unit_cost,
            inv.last_updated,
            inv.data_source
        FROM inventory AS inv
        JOIN products AS p ON p.product_id = inv.product_id
        {where_sql}
        ORDER BY (inv.stock_qty <= inv.reorder_level) DESC, inv.stock_qty ASC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    movements = conn.execute(
        """
        SELECT
            m.id,
            m.product_id,
            inv.sku,
            p.product_category_name_english AS category,
            m.movement_type,
            m.qty_delta,
            m.previous_qty,
            m.new_qty,
            m.reason,
            m.created_at,
            m.data_source
        FROM stock_movements AS m
        LEFT JOIN inventory AS inv ON inv.product_id = m.product_id
        LEFT JOIN products AS p ON p.product_id = m.product_id
        ORDER BY m.id DESC
        LIMIT 20
        """
    ).fetchall()

    return CommerceInventoryResponse(
        disclaimer=(
            "Simulated prototype inventory & stock movement feed. The Kaggle Olist "
            "dataset contains historical transactions only and has no live warehouse feed."
        ),
        total_skus=int(summary["total_skus"] or 0),
        low_stock_count=int(summary["low_stock_count"] or 0),
        total_units=int(summary["total_units"] or 0),
        items=[
            SimulatedInventoryItem(
                product_id=str(r["product_id"]),
                sku=str(r["sku"]),
                category=str(r["category"]),
                warehouse_code=str(r["warehouse_code"]),
                stock_qty=int(r["stock_qty"]),
                reorder_level=int(r["reorder_level"]),
                unit_cost=round(float(r["unit_cost"]), 2),
                below_reorder=int(r["stock_qty"]) <= int(r["reorder_level"]),
                last_updated=str(r["last_updated"]),
                data_source=str(r["data_source"]),
            )
            for r in items
        ],
        recent_movements=[
            StockMovementItem(
                id=int(m["id"]),
                product_id=str(m["product_id"]),
                sku=m["sku"],
                category=m["category"],
                movement_type=str(m["movement_type"]),
                qty_delta=int(m["qty_delta"]),
                previous_qty=int(m["previous_qty"]),
                new_qty=int(m["new_qty"]),
                reason=str(m["reason"]),
                created_at=str(m["created_at"]),
                data_source=str(m["data_source"]),
            )
            for m in movements
        ],
    )


def get_commerce_connections_status(
    conn: Any,
    commerce_db_path: Path,
    legacy_db_path: Path,
    raw_dir: Path,
) -> CommerceConnectionsResponse:
    tables: list[CommerceTableStatus] = []
    for table_name, layer in ORDERED_COMMERCE_TABLES:
        row_count = int(conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0])
        cols = get_table_column_names(conn, table_name)
        tables.append(
            CommerceTableStatus(
                name=table_name,
                row_count=row_count,
                layer=layer,
                columns=cols,
            )
        )

    last_run_row = conn.execute(
        """
        SELECT
            id, imported_at, order_limit, orders_inserted, products_inserted,
            customers_inserted, sellers_inserted, min_order_timestamp, max_order_timestamp
        FROM import_runs
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()

    orders_count = next((t.row_count for t in tables if t.name == "orders"), 0)
    raw_files_present = sum(
        1 for names in EXPECTED_FILES.values() if (raw_dir / names[0]).is_file()
    )

    return CommerceConnectionsResponse(
        commerce_db_path="Supabase PostgreSQL (public schema)" if is_postgres_conn(conn) else str(commerce_db_path),
        legacy_db_path="Supabase PostgreSQL (ops schema)" if is_postgres_conn(conn) else str(legacy_db_path),
        dataset_imported=orders_count > 0,
        read_only_tools_enabled=True,
        raw_dir=str(raw_dir),
        raw_files_present=raw_files_present,
        raw_files_expected=len(EXPECTED_FILES),
        tables=tables,
        last_import=(
            ImportRunSummary(
                id=int(last_run_row["id"]),
                imported_at=str(last_run_row["imported_at"]),
                order_limit=int(last_run_row["order_limit"]),
                orders_inserted=int(last_run_row["orders_inserted"]),
                products_inserted=int(last_run_row["products_inserted"]),
                customers_inserted=int(last_run_row["customers_inserted"]),
                sellers_inserted=int(last_run_row["sellers_inserted"]),
                min_order_timestamp=last_run_row["min_order_timestamp"],
                max_order_timestamp=last_run_row["max_order_timestamp"],
            )
            if last_run_row is not None
            else None
        ),
    )
