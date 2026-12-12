"""Read-only SQLite query functions powering the VoiceOps AI Step 1 endpoints."""

import sqlite3
from typing import Any

from app.db_adapter import db_engine_label, get_table_column_names

from app.models import (
    ActivityFeedItem,
    DataConnectionsResponse,
    DistrictPerformanceItem,
    DistrictPerformanceResponse,
    DistributorItem,
    DistributorListResponse,
    FieldVisitItem,
    FieldVisitListResponse,
    FollowUpTaskItem,
    FollowUpTaskListResponse,
    HealthResponse,
    MonthlyTrendPoint,
    OrderItem,
    OrderListResponse,
    OverviewAnalyticsResponse,
    OverviewKPIs,
    ProductItem,
    ProductListResponse,
    RetailerListResponse,
    RetailerSummary,
    ScanTrendPoint,
    StatePerformanceItem,
    TableCounts,
    TableSchemaInfo,
    UnscannedRetailersResponse,
)

BASE_RETAILER_SELECT = """
SELECT
    r.id,
    r.code,
    r.name,
    r.state,
    r.district,
    r.distributor_id,
    d.name AS distributor_name,
    r.qr_scanned,
    r.last_scan_date,
    r.pending_order_value,
    r.tier,
    COALESCE(t.open_tasks, 0) AS open_tasks,
    v.last_visit_date
FROM retailers r
JOIN distributors d ON d.id = r.distributor_id
LEFT JOIN (
    SELECT retailer_id, COUNT(*) AS open_tasks
    FROM follow_up_tasks
    WHERE status != 'Completed'
    GROUP BY retailer_id
) t ON t.retailer_id = r.id
LEFT JOIN (
    SELECT retailer_id, MAX(visit_date) AS last_visit_date
    FROM field_visits
    GROUP BY retailer_id
) v ON v.retailer_id = r.id
"""


def _build_retailer_filters(
    state: str | None = None,
    district: str | None = None,
    qr_scanned: bool | None = None,
) -> tuple[str, list[object]]:
    """Build parameterized SQL WHERE clauses for optional retailer filters."""
    clauses: list[str] = []
    params: list[object] = []

    if state and state.strip():
        clauses.append("LOWER(r.state) = LOWER(?)")
        params.append(state.strip())

    if district and district.strip():
        clauses.append("LOWER(r.district) = LOWER(?)")
        params.append(district.strip())

    if qr_scanned is not None:
        clauses.append("r.qr_scanned = ?")
        params.append(1 if qr_scanned else 0)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def _row_to_retailer(row: sqlite3.Row) -> RetailerSummary:
    """Convert a SQLite row into a RetailerSummary model."""
    return RetailerSummary(
        id=row["id"],
        code=row["code"],
        name=row["name"],
        state=row["state"],
        district=row["district"],
        distributor_id=row["distributor_id"],
        distributor_name=row["distributor_name"],
        qr_scanned=bool(row["qr_scanned"]),
        last_scan_date=row["last_scan_date"],
        pending_order_value=float(row["pending_order_value"]),
        tier=row["tier"],
        open_tasks=int(row["open_tasks"]),
        last_visit_date=row["last_visit_date"],
    )


def _query_retailers(
    conn: sqlite3.Connection,
    state: str | None = None,
    district: str | None = None,
    qr_scanned: bool | None = None,
) -> list[RetailerSummary]:
    """Fetch matching retailers sorted by unscanned priority and pending order value."""
    where_sql, params = _build_retailer_filters(
        state=state,
        district=district,
        qr_scanned=qr_scanned,
    )
    query = f"""
    {BASE_RETAILER_SELECT}
    {where_sql}
    ORDER BY r.qr_scanned ASC, r.pending_order_value DESC, r.name ASC
    """
    rows = conn.execute(query, params).fetchall()
    return [_row_to_retailer(row) for row in rows]


def get_health_status(conn: sqlite3.Connection, service_name: str) -> HealthResponse:
    """Verify SQLite connectivity and collect row counts for all tables."""
    conn.execute("SELECT 1").fetchone()
    table_names = (
        "retailers",
        "distributors",
        "products",
        "field_visits",
        "follow_up_tasks",
        "orders",
    )
    counts = {
        name: int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
        for name in table_names
    }
    return HealthResponse(
        status="ok",
        service=service_name,
        database="connected",
        tables=TableCounts(**counts),
    )


def list_retailers(
    conn: sqlite3.Connection,
    state: str | None = None,
    district: str | None = None,
    qr_scanned: bool | None = None,
) -> RetailerListResponse:
    """Return retailers and summary counts matching the optional filters."""
    retailers = _query_retailers(
        conn,
        state=state,
        district=district,
        qr_scanned=qr_scanned,
    )
    state_rows = conn.execute(
        "SELECT DISTINCT state FROM retailers ORDER BY state ASC"
    ).fetchall()
    available_states = [row["state"] for row in state_rows]

    scanned_count = sum(1 for item in retailers if item.qr_scanned)
    unscanned_count = len(retailers) - scanned_count

    return RetailerListResponse(
        total=len(retailers),
        scanned_count=scanned_count,
        unscanned_count=unscanned_count,
        available_states=available_states,
        retailers=retailers,
    )


def list_unscanned_retailers(
    conn: sqlite3.Connection,
    state: str | None = None,
    district: str | None = None,
) -> UnscannedRetailersResponse:
    """Return retailers whose QR code has not been scanned yet in the selected scope."""
    unscanned = _query_retailers(
        conn,
        state=state,
        district=district,
        qr_scanned=False,
    )
    scope_where, scope_params = _build_retailer_filters(state=state, district=district)
    total_in_scope = int(
        conn.execute(
            f"SELECT COUNT(*) FROM retailers r {scope_where}",
            scope_params,
        ).fetchone()[0]
    )

    return UnscannedRetailersResponse(
        state=state.strip() if state and state.strip() else None,
        district=district.strip() if district and district.strip() else None,
        unscanned_count=len(unscanned),
        total_retailers_in_scope=total_in_scope,
        retailers=unscanned,
    )


def get_district_performance(
    conn: sqlite3.Connection,
    state: str | None = None,
    limit: int = 10,
) -> DistrictPerformanceResponse:
    """Rank districts by unscanned retailer count and pending order value."""
    where_sql, params = _build_retailer_filters(state=state)
    query = f"""
    SELECT
        r.state,
        r.district,
        COUNT(*) AS total_retailers,
        SUM(CASE WHEN r.qr_scanned = 1 THEN 1 ELSE 0 END) AS scanned_retailers,
        SUM(CASE WHEN r.qr_scanned = 0 THEN 1 ELSE 0 END) AS unscanned_retailers,
        ROUND(CAST(COALESCE(SUM(r.pending_order_value), 0) AS NUMERIC), 2) AS total_pending_order_value,
        COALESCE(SUM(t.open_tasks), 0) AS open_follow_up_tasks
    FROM retailers r
    LEFT JOIN (
        SELECT retailer_id, COUNT(*) AS open_tasks
        FROM follow_up_tasks
        WHERE status != 'Completed'
        GROUP BY retailer_id
    ) t ON t.retailer_id = r.id
    {where_sql}
    GROUP BY r.state, r.district
    ORDER BY unscanned_retailers DESC, total_pending_order_value DESC, r.district ASC
    LIMIT ?
    """
    rows = conn.execute(query, [*params, limit]).fetchall()

    districts: list[DistrictPerformanceItem] = []
    for row in rows:
        total = int(row["total_retailers"])
        scanned = int(row["scanned_retailers"])
        scan_rate = round((scanned / total) * 100, 1) if total > 0 else 0.0
        districts.append(
            DistrictPerformanceItem(
                state=row["state"],
                district=row["district"],
                total_retailers=total,
                scanned_retailers=scanned,
                unscanned_retailers=int(row["unscanned_retailers"]),
                scan_rate_percent=scan_rate,
                total_pending_order_value=float(row["total_pending_order_value"] or 0.0),
                open_follow_up_tasks=int(row["open_follow_up_tasks"]),
            )
        )

    return DistrictPerformanceResponse(
        state=state.strip() if state and state.strip() else None,
        total_districts=len(districts),
        districts=districts,
    )


def list_distributors(
    conn: sqlite3.Connection, state: str | None = None
) -> DistributorListResponse:
    """Return synthetic distributors with retailer scan metrics."""
    where_sql = "WHERE LOWER(d.state) = LOWER(?)" if state and state.strip() else ""
    params = [state.strip()] if state and state.strip() else []
    rows = conn.execute(
        f"""
        SELECT
            d.id,
            d.code,
            d.name,
            d.state,
            d.district,
            d.contact_name,
            d.active,
            COUNT(r.id) AS retailer_count,
            SUM(CASE WHEN r.qr_scanned = 1 THEN 1 ELSE 0 END) AS scanned_retailers,
            SUM(CASE WHEN r.qr_scanned = 0 THEN 1 ELSE 0 END) AS unscanned_retailers,
            ROUND(CAST(COALESCE(SUM(r.pending_order_value), 0) AS NUMERIC), 2) AS total_pending_order_value
        FROM distributors d
        LEFT JOIN retailers r ON r.distributor_id = d.id
        {where_sql}
        GROUP BY d.id
        ORDER BY d.code ASC
        """,
        params,
    ).fetchall()

    distributors = [
        DistributorItem(
            id=int(row["id"]),
            code=row["code"],
            name=row["name"],
            state=row["state"],
            district=row["district"],
            contact_name=row["contact_name"],
            active=bool(row["active"]),
            retailer_count=int(row["retailer_count"] or 0),
            scanned_retailers=int(row["scanned_retailers"] or 0),
            unscanned_retailers=int(row["unscanned_retailers"] or 0),
            total_pending_order_value=float(row["total_pending_order_value"] or 0.0),
        )
        for row in rows
    ]
    return DistributorListResponse(
        total=len(distributors),
        active_count=sum(1 for item in distributors if item.active),
        distributors=distributors,
    )


def list_orders(
    conn: sqlite3.Connection, status: str | None = None
) -> OrderListResponse:
    """Return synthetic itemized orders joined with retailer, distributor, and product."""
    where_sql = "WHERE LOWER(o.status) = LOWER(?)" if status and status.strip() else ""
    params = [status.strip()] if status and status.strip() else []
    rows = conn.execute(
        f"""
        SELECT
            o.id,
            o.order_code,
            o.order_date,
            o.quantity,
            o.amount,
            o.status,
            o.is_synthetic,
            p.sku AS product_sku,
            p.name AS product_name,
            r.code AS retailer_code,
            r.name AS retailer_name,
            r.district,
            r.state,
            d.code AS distributor_code,
            d.name AS distributor_name
        FROM orders o
        JOIN retailers r ON r.id = o.retailer_id
        JOIN distributors d ON d.id = r.distributor_id
        JOIN products p ON p.id = o.product_id
        {where_sql}
        ORDER BY o.order_date DESC, o.order_code ASC
        """,
        params,
    ).fetchall()

    orders = [
        OrderItem(
            id=int(row["id"]),
            order_code=row["order_code"],
            order_date=row["order_date"],
            quantity=int(row["quantity"]),
            amount=float(row["amount"]),
            status=row["status"],
            is_synthetic=bool(row["is_synthetic"]),
            product_sku=row["product_sku"],
            product_name=row["product_name"],
            retailer_code=row["retailer_code"],
            retailer_name=row["retailer_name"],
            distributor_code=row["distributor_code"],
            distributor_name=row["distributor_name"],
            district=row["district"],
            state=row["state"],
        )
        for row in rows
    ]
    pending = [o for o in orders if o.status.lower() == "pending"]
    return OrderListResponse(
        total=len(orders),
        pending_count=len(pending),
        total_quantity=sum(o.quantity for o in orders),
        total_amount=round(sum(o.amount for o in orders), 2),
        pending_amount=round(sum(o.amount for o in pending), 2),
        orders=orders,
    )


def list_products(
    conn: sqlite3.Connection, category: str | None = None
) -> ProductListResponse:
    """Return synthetic product inventory records."""
    where_sql = "WHERE LOWER(category) = LOWER(?)" if category and category.strip() else ""
    params = [category.strip()] if category and category.strip() else []
    rows = conn.execute(
        f"""
        SELECT id, sku, name, category, unit_price, stock_qty, reorder_level
        FROM products
        {where_sql}
        ORDER BY name ASC
        """,
        params,
    ).fetchall()

    cat_rows = conn.execute(
        "SELECT DISTINCT category FROM products ORDER BY category ASC"
    ).fetchall()
    products = [
        ProductItem(
            id=int(row["id"]),
            sku=row["sku"],
            name=row["name"],
            category=row["category"],
            unit_price=float(row["unit_price"]),
            stock_qty=int(row["stock_qty"]),
            reorder_level=int(row["reorder_level"]),
            below_reorder=int(row["stock_qty"]) <= int(row["reorder_level"]),
        )
        for row in rows
    ]
    return ProductListResponse(
        total=len(products),
        total_units=sum(p.stock_qty for p in products),
        low_stock_count=sum(1 for p in products if p.below_reorder),
        categories=[r["category"] for r in cat_rows],
        products=products,
    )


def list_field_visits(conn: sqlite3.Connection) -> FieldVisitListResponse:
    """Return field visit logs joined with retailer location info."""
    rows = conn.execute(
        """
        SELECT
            fv.id,
            r.code AS retailer_code,
            r.name AS retailer_name,
            r.district,
            r.state,
            fv.rep_name,
            fv.visit_date,
            fv.purpose,
            fv.notes,
            fv.qr_verified
        FROM field_visits fv
        JOIN retailers r ON r.id = fv.retailer_id
        ORDER BY fv.visit_date DESC, fv.id DESC
        """
    ).fetchall()

    visits = [
        FieldVisitItem(
            id=int(row["id"]),
            retailer_code=row["retailer_code"],
            retailer_name=row["retailer_name"],
            district=row["district"],
            state=row["state"],
            rep_name=row["rep_name"],
            visit_date=row["visit_date"],
            purpose=row["purpose"],
            notes=row["notes"],
            qr_verified=bool(row["qr_verified"]),
        )
        for row in rows
    ]
    return FieldVisitListResponse(
        total=len(visits),
        verified_count=sum(1 for v in visits if v.qr_verified),
        visits=visits,
    )


def list_follow_up_tasks(
    conn: sqlite3.Connection, status: str | None = None
) -> FollowUpTaskListResponse:
    """Return follow-up tasks joined with retailer info."""
    where_sql = "WHERE LOWER(t.status) = LOWER(?)" if status and status.strip() else ""
    params = [status.strip()] if status and status.strip() else []
    rows = conn.execute(
        f"""
        SELECT
            t.id,
            r.code AS retailer_code,
            r.name AS retailer_name,
            r.district,
            r.state,
            t.title,
            t.assigned_to,
            t.due_date,
            t.priority,
            t.status
        FROM follow_up_tasks t
        JOIN retailers r ON r.id = t.retailer_id
        {where_sql}
        ORDER BY
            CASE t.status WHEN 'Open' THEN 1 WHEN 'In Progress' THEN 2 ELSE 3 END,
            t.due_date ASC
        """,
        params,
    ).fetchall()

    tasks = [
        FollowUpTaskItem(
            id=int(row["id"]),
            retailer_code=row["retailer_code"],
            retailer_name=row["retailer_name"],
            district=row["district"],
            state=row["state"],
            title=row["title"],
            assigned_to=row["assigned_to"],
            due_date=row["due_date"],
            priority=row["priority"],
            status=row["status"],
        )
        for row in rows
    ]
    completed_count = sum(1 for t in tasks if t.status.lower() == "completed")
    return FollowUpTaskListResponse(
        total=len(tasks),
        open_count=len(tasks) - completed_count,
        completed_count=completed_count,
        tasks=tasks,
    )


def _date_clause(column: str, start_date: str | None, end_date: str | None) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    if start_date and start_date.strip():
        clauses.append(f"{column} >= ?")
        params.append(start_date.strip())
    if end_date and end_date.strip():
        clauses.append(f"{column} <= ?")
        params.append(end_date.strip())
    return (" AND ".join(clauses), params)


def get_overview_analytics(
    conn: sqlite3.Connection,
    start_date: str | None = None,
    end_date: str | None = None,
) -> OverviewAnalyticsResponse:
    """Compute real SQLite dashboard KPIs, state/district comparisons, trends, and insights."""
    total_retailers = int(conn.execute("SELECT COUNT(*) FROM retailers").fetchone()[0])
    total_distributors = int(conn.execute("SELECT COUNT(*) FROM distributors").fetchone()[0])
    scanned_retailers = int(
        conn.execute("SELECT COUNT(*) FROM retailers WHERE qr_scanned = 1").fetchone()[0]
    )
    unscanned_retailers = total_retailers - scanned_retailers
    scan_coverage = (
        round((scanned_retailers / total_retailers) * 100, 1)
        if total_retailers > 0
        else 0.0
    )

    order_date_sql, order_date_params = _date_clause("order_date", start_date, end_date)
    order_where = f"WHERE status = 'Pending'" + (f" AND {order_date_sql}" if order_date_sql else "")
    pending_row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS cnt,
            COALESCE(SUM(quantity), 0) AS qty,
            ROUND(CAST(COALESCE(SUM(amount), 0) AS NUMERIC), 2) AS amt
        FROM orders
        {order_where}
        """,
        order_date_params,
    ).fetchone()

    visit_date_sql, visit_date_params = _date_clause("visit_date", start_date, end_date)
    visit_where = f"WHERE {visit_date_sql}" if visit_date_sql else ""
    field_visits_count = int(
        conn.execute(
            f"SELECT COUNT(*) FROM field_visits {visit_where}",
            visit_date_params,
        ).fetchone()[0]
    )

    open_tasks_count = int(
        conn.execute(
            "SELECT COUNT(*) FROM follow_up_tasks WHERE status != 'Completed'"
        ).fetchone()[0]
    )
    total_products = int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])
    low_stock_products = int(
        conn.execute(
            "SELECT COUNT(*) FROM products WHERE stock_qty <= reorder_level"
        ).fetchone()[0]
    )

    state_rows = conn.execute(
        """
        SELECT
            state,
            COUNT(*) AS total_retailers,
            SUM(CASE WHEN qr_scanned = 1 THEN 1 ELSE 0 END) AS scanned_retailers,
            SUM(CASE WHEN qr_scanned = 0 THEN 1 ELSE 0 END) AS unscanned_retailers,
            ROUND(CAST(COALESCE(SUM(pending_order_value), 0) AS NUMERIC), 2) AS total_pending_order_value
        FROM retailers
        GROUP BY state
        ORDER BY unscanned_retailers DESC, state ASC
        """
    ).fetchall()
    state_performance = [
        StatePerformanceItem(
            state=row["state"],
            total_retailers=int(row["total_retailers"]),
            scanned_retailers=int(row["scanned_retailers"]),
            unscanned_retailers=int(row["unscanned_retailers"]),
            scan_rate_percent=round(
                (int(row["scanned_retailers"]) / int(row["total_retailers"])) * 100, 1
            )
            if int(row["total_retailers"]) > 0
            else 0.0,
            total_pending_order_value=float(row["total_pending_order_value"] or 0.0),
        )
        for row in state_rows
    ]

    district_perf = get_district_performance(conn, limit=15).districts

    # Build chronological daily and monthly trends from actual SQLite dates.
    scan_date_sql, scan_date_params = _date_clause("last_scan_date", start_date, end_date)
    scan_where = "WHERE last_scan_date IS NOT NULL" + (
        f" AND {scan_date_sql}" if scan_date_sql else ""
    )
    scan_by_date = {
        row["d"]: int(row["cnt"])
        for row in conn.execute(
            f"SELECT last_scan_date AS d, COUNT(*) AS cnt FROM retailers {scan_where} GROUP BY last_scan_date",
            scan_date_params,
        ).fetchall()
    }
    visits_by_date = {
        row["d"]: int(row["cnt"])
        for row in conn.execute(
            f"SELECT visit_date AS d, COUNT(*) AS cnt FROM field_visits {visit_where} GROUP BY visit_date",
            visit_date_params,
        ).fetchall()
    }
    orders_all_where = f"WHERE {order_date_sql}" if order_date_sql else ""
    orders_by_date = {
        row["d"]: (int(row["cnt"]), float(row["amt"] or 0.0))
        for row in conn.execute(
            f"SELECT order_date AS d, COUNT(*) AS cnt, SUM(amount) AS amt FROM orders {orders_all_where} GROUP BY order_date",
            order_date_params,
        ).fetchall()
    }

    all_dates = sorted(
        set(scan_by_date.keys()) | set(visits_by_date.keys()) | set(orders_by_date.keys())
    )
    scan_trends: list[ScanTrendPoint] = []
    running_scans = 0
    monthly_map: dict[str, dict[str, float]] = {}

    for d in all_dates:
        d_scans = scan_by_date.get(d, 0)
        d_visits = visits_by_date.get(d, 0)
        d_orders, d_order_amt = orders_by_date.get(d, (0, 0.0))
        running_scans += d_scans
        label = d[5:]  # MM-DD
        scan_trends.append(
            ScanTrendPoint(
                label=label,
                date=d,
                daily_scans=d_scans,
                cumulative_scans=running_scans,
                field_visits=d_visits,
                orders_count=d_orders,
            )
        )
        month_key = d[:7]
        bucket = monthly_map.setdefault(
            month_key, {"scans": 0, "visits": 0, "orders": 0, "amount": 0.0}
        )
        bucket["scans"] += d_scans
        bucket["visits"] += d_visits
        bucket["orders"] += d_orders
        bucket["amount"] += d_order_amt

    monthly_trends = [
        MonthlyTrendPoint(
            month=m,
            scans_count=int(vals["scans"]),
            visits_count=int(vals["visits"]),
            orders_count=int(vals["orders"]),
            orders_amount=round(float(vals["amount"]), 2),
        )
        for m, vals in sorted(monthly_map.items())
    ]

    # Recent activity feed combining real field visits, QR scans, and orders.
    activity_items: list[ActivityFeedItem] = []
    for v in list_field_visits(conn).visits[:5]:
        activity_items.append(
            ActivityFeedItem(
                id=f"visit-{v.id}",
                category="Field Visit",
                title=f"{v.retailer_name} ({v.retailer_code})",
                subtitle=f"{v.rep_name} · {v.purpose}",
                date=v.visit_date,
                status="Verified" if v.qr_verified else "Needs QR",
            )
        )
    for o in list_orders(conn).orders[:4]:
        activity_items.append(
            ActivityFeedItem(
                id=f"order-{o.id}",
                category="Order",
                title=f"{o.order_code} · {o.retailer_name}",
                subtitle=f"{o.product_name} ({o.quantity} units)",
                date=o.order_date,
                status=o.status,
            )
        )
    activity_items.sort(key=lambda item: item.date, reverse=True)

    insights: list[str] = [
        f"{scanned_retailers} of {total_retailers} registered retailers ({scan_coverage}%) have completed QR onboarding, leaving {unscanned_retailers} pending.",
    ]
    if state_performance:
        top_unscanned_state = state_performance[0]
        best_rate_state = max(state_performance, key=lambda s: s.scan_rate_percent)
        insights.append(
            f"{top_unscanned_state.state} holds the most unscanned stores ({top_unscanned_state.unscanned_retailers}/{top_unscanned_state.total_retailers}), while {best_rate_state.state} leads scan coverage at {best_rate_state.scan_rate_percent}%."
        )
    if district_perf:
        top_dist = district_perf[0]
        insights.append(
            f"{top_dist.district} ({top_dist.state}) is the #1 priority district with {top_dist.unscanned_retailers} unscanned retailers and ₹{top_dist.total_pending_order_value:,.0f} pending order balance."
        )
    if int(pending_row["cnt"]) > 0:
        insights.append(
            f"{int(pending_row['cnt'])} synthetic pending orders represent {int(pending_row['qty']):,} units (₹{float(pending_row['amt']):,.0f})."
        )
    if low_stock_products > 0:
        insights.append(
            f"{low_stock_products} product SKU is currently at or below its reorder threshold and needs replenishment attention."
        )

    return OverviewAnalyticsResponse(
        start_date=start_date.strip() if start_date and start_date.strip() else None,
        end_date=end_date.strip() if end_date and end_date.strip() else None,
        kpis=OverviewKPIs(
            total_retailers=total_retailers,
            total_distributors=total_distributors,
            scanned_retailers=scanned_retailers,
            unscanned_retailers=unscanned_retailers,
            scan_coverage_percent=scan_coverage,
            pending_orders_count=int(pending_row["cnt"]),
            pending_orders_qty=int(pending_row["qty"]),
            pending_orders_amount=float(pending_row["amt"] or 0.0),
            field_visits_count=field_visits_count,
            open_tasks_count=open_tasks_count,
            total_products=total_products,
            low_stock_products=low_stock_products,
        ),
        state_performance=state_performance,
        district_performance=district_perf,
        scan_trends=scan_trends,
        monthly_trends=monthly_trends,
        recent_activity=activity_items[:8],
        business_insights=insights,
    )


def get_data_connections_info(conn: sqlite3.Connection) -> DataConnectionsResponse:
    """Inspect real SQLite tables, columns, and row counts without exposing local paths."""
    table_names = (
        "retailers",
        "distributors",
        "orders",
        "products",
        "field_visits",
        "follow_up_tasks",
    )
    tables: list[TableSchemaInfo] = []
    for name in table_names:
        count = int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
        cols = get_table_column_names(conn, name)
        tables.append(TableSchemaInfo(name=name, row_count=count, columns=cols))

    return DataConnectionsResponse(
        engine=db_engine_label(conn),
        database_label="AI_ShopNow Operations Database (Synthetic)",
        read_only_tools_enabled=True,
        is_synthetic_demo=True,
        tables=tables,
    )
