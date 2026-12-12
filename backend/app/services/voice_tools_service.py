"""Read-only SQLite business tools exposed to Gemini Live via explicit function calling."""

import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.database import get_connection, get_readonly_connection
from app.db_adapter import (
    get_table_columns as adapter_get_table_columns,
    table_exists as adapter_table_exists,
)
from app.services.operations_service import (
    get_district_performance as query_district_performance,
    list_unscanned_retailers as query_unscanned_retailers,
)


def _clean_optional_str(value: str | None) -> str | None:
    """Trim optional strings and convert blank values to None."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _normalize_code(value: str) -> str:
    """Normalize codes like DIST001 and DIST-001 into a consistent lookup token."""
    return re.sub(r"[^A-Z0-9]", "", value.upper())


class _StrictToolArgs(BaseModel):
    """Base Pydantic schema rejecting unknown arguments passed by the model."""

    model_config = ConfigDict(extra="forbid")


class RetailerDetailsArgs(_StrictToolArgs):
    query: str | None = Field(default=None, max_length=120)
    retailer_id: int | None = Field(default=None, ge=1)
    code: str | None = Field(default=None, max_length=40)
    mobile_number: str | None = Field(default=None, max_length=30)

    @field_validator("query", "code", "mobile_number", mode="before")
    @classmethod
    def normalize_strings(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be a string")
        return _clean_optional_str(value)


class DistributorDetailsArgs(_StrictToolArgs):
    query: str | None = Field(default=None, max_length=120)
    distributor_id: int | None = Field(default=None, ge=1)
    code: str | None = Field(default=None, max_length=40)

    @field_validator("query", "code", mode="before")
    @classmethod
    def normalize_strings(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be a string")
        return _clean_optional_str(value)


class PendingOrdersArgs(_StrictToolArgs):
    retailer_query: str | None = Field(default=None, max_length=120)
    distributor_query: str | None = Field(default=None, max_length=120)

    @field_validator("retailer_query", "distributor_query", mode="before")
    @classmethod
    def normalize_strings(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be a string")
        return _clean_optional_str(value)


class UnscannedRetailersArgs(_StrictToolArgs):
    state: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)

    @field_validator("state", "district", mode="before")
    @classmethod
    def normalize_strings(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be a string")
        return _clean_optional_str(value)


class DistrictPerformanceArgs(_StrictToolArgs):
    state: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=10, ge=1, le=25)

    @field_validator("state", mode="before")
    @classmethod
    def normalize_state(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be a string")
        return _clean_optional_str(value)


class ProductStockArgs(_StrictToolArgs):
    product_query: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=80)

    @field_validator("product_query", "category", mode="before")
    @classmethod
    def normalize_strings(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("must be a string")
        return _clean_optional_str(value)


@dataclass(frozen=True)
class ToolExecutionOutcome:
    """Result returned both to Gemini Live and as a safe summary to the frontend UI."""

    tool_name: str
    status: str  # "completed" | "not_found" | "error"
    found: bool
    summary: str
    payload: dict[str, Any]
    insight: str = ""
    metrics: dict[str, str | int | float] = field(default_factory=dict)


def _get_overall_retailer_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute overall and state-wise retailer scan counts directly from SQLite."""
    rows = conn.execute(
        """
        SELECT
            state,
            COUNT(*) AS total_retailers,
            SUM(CASE WHEN qr_scanned = 1 THEN 1 ELSE 0 END) AS scanned_retailers,
            SUM(CASE WHEN qr_scanned = 0 THEN 1 ELSE 0 END) AS unscanned_retailers
        FROM retailers
        GROUP BY state
        ORDER BY unscanned_retailers DESC, state ASC
        """
    ).fetchall()

    state_breakdown = []
    total_all = 0
    scanned_all = 0
    unscanned_all = 0

    for row in rows:
        total = int(row["total_retailers"])
        scanned = int(row["scanned_retailers"])
        unscanned = int(row["unscanned_retailers"])
        rate = round((scanned / total) * 100, 1) if total > 0 else 0.0
        total_all += total
        scanned_all += scanned
        unscanned_all += unscanned
        state_breakdown.append(
            {
                "state": row["state"],
                "total_retailers": total,
                "scanned_retailers": scanned,
                "unscanned_retailers": unscanned,
                "scan_rate_percent": rate,
            }
        )

    overall_rate = round((scanned_all / total_all) * 100, 1) if total_all > 0 else 0.0
    return {
        "total_registered": total_all,
        "scanned_count": scanned_all,
        "unscanned_count": unscanned_all,
        "scan_rate_percent": overall_rate,
        "state_breakdown": state_breakdown,
    }


def _get_table_columns(conn: sqlite3.Connection | Any, table_name: str) -> set[str]:
    """Inspect existing columns for a table using SQLite or PostgreSQL metadata."""
    return adapter_get_table_columns(conn, table_name)


def _table_exists(conn: sqlite3.Connection | Any, table_name: str) -> bool:
    """Return True if the specified table exists in the active schema."""
    return adapter_table_exists(conn, table_name)


def _open_readonly_connection(db_path: Path | str | None = None) -> Any:
    """Open connection locked to read-only mode at the database engine level."""
    return get_readonly_connection(db_path)


def _run_get_retailer_details(
    conn: sqlite3.Connection, args: RetailerDetailsArgs
) -> ToolExecutionOutcome:
    search_term = args.query or args.code or args.mobile_number
    if args.retailer_id is None and not search_term:
        return ToolExecutionOutcome(
            tool_name="get_retailer_details",
            status="error",
            found=False,
            summary="Please provide a retailer name, ID, or code to look up.",
            payload={
                "found": False,
                "error": "Please specify a retailer name, numeric ID, or code such as RET-101.",
            },
        )

    columns = _get_table_columns(conn, "retailers")
    has_mobile_col = "mobile_number" in columns

    # If user explicitly passed a mobile number and the schema has no mobile_number column:
    if args.mobile_number and not has_mobile_col and args.retailer_id is None and not args.query and not args.code:
        return ToolExecutionOutcome(
            tool_name="get_retailer_details",
            status="not_found",
            found=False,
            summary="Mobile numbers are not stored in the current retailers table.",
            payload={
                "found": False,
                "mobile_number_supported": False,
                "message": (
                    "The current retailers table does not store mobile_number or street location. "
                    "You can search by retailer name, numeric ID, or retailer code (for example RET-101)."
                ),
            },
        )

    clauses: list[str] = []
    params: list[object] = []

    if args.retailer_id is not None:
        clauses.append("r.id = ?")
        params.append(args.retailer_id)

    lookup_text = args.code or args.query
    if lookup_text:
        normalized = _normalize_code(lookup_text)
        sub_clauses = [
            "LOWER(r.name) LIKE LOWER(?)",
            "REPLACE(UPPER(r.code), '-', '') = ?",
        ]
        params.extend([f"%{lookup_text}%", normalized])
        if lookup_text.isdigit():
            sub_clauses.append("r.id = ?")
            params.append(int(lookup_text))
        clauses.append(f"({' OR '.join(sub_clauses)})")

    where_sql = f"WHERE {' AND '.join(clauses)}"
    rows = conn.execute(
        f"""
        SELECT
            r.id,
            r.code,
            r.name,
            r.state,
            r.district,
            r.qr_scanned,
            r.last_scan_date,
            r.pending_order_value,
            r.tier,
            d.code AS distributor_code,
            d.name AS distributor_name,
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
        {where_sql}
        ORDER BY r.name ASC
        LIMIT 10
        """,
        params,
    ).fetchall()

    if not rows:
        label = str(args.retailer_id) if args.retailer_id is not None else (lookup_text or "")
        digits_only = bool(lookup_text and re.fullmatch(r"[+\d\s-]{7,20}", lookup_text))
        extra_note = (
            " Note: the current retailers table does not store mobile numbers."
            if digits_only and not has_mobile_col
            else ""
        )
        return ToolExecutionOutcome(
            tool_name="get_retailer_details",
            status="not_found",
            found=False,
            summary=f"No retailer matched '{label}'.",
            payload={
                "found": False,
                "query": label,
                "count": 0,
                "message": f"No retailer found matching '{label}'.{extra_note}",
                "retailers": [],
            },
        )

    retailers = [
        {
            "id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "location": f"{row['district']}, {row['state']}",
            "district": row["district"],
            "state": row["state"],
            "tier": row["tier"],
            "qr_scanned": bool(row["qr_scanned"]),
            "last_scan_date": row["last_scan_date"],
            "pending_order_value": float(row["pending_order_value"]),
            "distributor_code": row["distributor_code"],
            "distributor_name": row["distributor_name"],
            "open_tasks": int(row["open_tasks"]),
            "last_visit_date": row["last_visit_date"],
            "mobile_number": None,
        }
        for row in rows
    ]

    if len(retailers) > 1:
        names = ", ".join(f"{r['name']} ({r['code']}, {r['district']})" for r in retailers[:4])
        return ToolExecutionOutcome(
            tool_name="get_retailer_details",
            status="completed",
            found=True,
            summary=f"Found {len(retailers)} matching retailers: {names}.",
            payload={
                "found": True,
                "ambiguous": True,
                "count": len(retailers),
                "message": "Multiple retailers matched. Please clarify which store the user wants.",
                "missing_schema_fields": ["mobile_number", "street_location"],
                "retailers": retailers,
            },
        )

    item = retailers[0]
    scan_text = "QR scanned" if item["qr_scanned"] else "QR not scanned"
    insight = (
        f"{item['name']} ({item['tier']} tier) in {item['district']}, {item['state']} "
        f"is served by {item['distributor_name']} ({item['distributor_code']}). "
        f"Status: {scan_text}, {item['open_tasks']} open follow-up task(s), "
        f"pending order balance ₹{item['pending_order_value']:,.0f}."
    )
    return ToolExecutionOutcome(
        tool_name="get_retailer_details",
        status="completed",
        found=True,
        summary=(
            f"{item['name']} ({item['code']}) in {item['district']}, {item['state']} · "
            f"{scan_text} · Pending ₹{item['pending_order_value']:,.0f}"
        ),
        insight=insight,
        metrics={
            "Tier": item["tier"],
            "QR Status": "Scanned" if item["qr_scanned"] else "Unscanned",
            "Open Tasks": item["open_tasks"],
            "Pending Value": f"₹{item['pending_order_value']:,.0f}",
        },
        payload={
            "found": True,
            "ambiguous": False,
            "count": 1,
            "missing_schema_fields": ["mobile_number", "street_location"],
            "insight": insight,
            "retailer": item,
        },
    )


def _run_get_distributor_details(
    conn: sqlite3.Connection, args: DistributorDetailsArgs
) -> ToolExecutionOutcome:
    lookup_text = args.code or args.query
    if args.distributor_id is None and not lookup_text:
        return ToolExecutionOutcome(
            tool_name="get_distributor_details",
            status="error",
            found=False,
            summary="Please provide a distributor name, ID, or code (such as DIST001).",
            payload={
                "found": False,
                "error": "Please provide a distributor name, ID, or code such as DIST-001.",
            },
        )

    clauses: list[str] = []
    params: list[object] = []

    if args.distributor_id is not None:
        clauses.append("d.id = ?")
        params.append(args.distributor_id)

    if lookup_text:
        normalized = _normalize_code(lookup_text)
        sub_clauses = [
            "LOWER(d.name) LIKE LOWER(?)",
            "LOWER(d.contact_name) LIKE LOWER(?)",
            "REPLACE(UPPER(d.code), '-', '') = ?",
        ]
        params.extend([f"%{lookup_text}%", f"%{lookup_text}%", normalized])
        if lookup_text.isdigit():
            sub_clauses.append("d.id = ?")
            params.append(int(lookup_text))
        clauses.append(f"({' OR '.join(sub_clauses)})")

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
            COUNT(r.id) AS retailer_count
        FROM distributors d
        LEFT JOIN retailers r ON r.distributor_id = d.id
        WHERE {' AND '.join(clauses)}
        GROUP BY d.id
        ORDER BY d.code ASC
        LIMIT 10
        """,
        params,
    ).fetchall()

    if not rows:
        label = str(args.distributor_id) if args.distributor_id is not None else (lookup_text or "")
        return ToolExecutionOutcome(
            tool_name="get_distributor_details",
            status="not_found",
            found=False,
            summary=f"No distributor matched '{label}'.",
            payload={
                "found": False,
                "query": label,
                "count": 0,
                "message": f"No distributor found matching '{label}'.",
                "distributors": [],
            },
        )

    distributors = [
        {
            "id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "contact_name": row["contact_name"],
            "district": row["district"],
            "state": row["state"],
            "active": bool(row["active"]),
            "retailer_count": int(row["retailer_count"]),
            "mobile_number": None,
        }
        for row in rows
    ]

    if len(distributors) > 1:
        names = ", ".join(f"{d['name']} ({d['code']})" for d in distributors[:4])
        return ToolExecutionOutcome(
            tool_name="get_distributor_details",
            status="completed",
            found=True,
            summary=f"Found {len(distributors)} distributors: {names}.",
            payload={
                "found": True,
                "ambiguous": True,
                "count": len(distributors),
                "missing_schema_fields": ["mobile_number"],
                "distributors": distributors,
            },
        )

    item = distributors[0]
    scan_stats = conn.execute(
        """
        SELECT
            SUM(CASE WHEN qr_scanned = 1 THEN 1 ELSE 0 END) AS scanned_retailers,
            SUM(CASE WHEN qr_scanned = 0 THEN 1 ELSE 0 END) AS unscanned_retailers,
            ROUND(CAST(COALESCE(SUM(pending_order_value), 0) AS NUMERIC), 2) AS total_pending_value
        FROM retailers
        WHERE distributor_id = ?
        """,
        (item["id"],),
    ).fetchone()
    dist_scanned = int(scan_stats["scanned_retailers"] or 0)
    dist_unscanned = int(scan_stats["unscanned_retailers"] or 0)
    dist_pending = float(scan_stats["total_pending_value"] or 0.0)
    item["scanned_retailers"] = dist_scanned
    item["unscanned_retailers"] = dist_unscanned
    item["total_pending_order_value"] = dist_pending

    insight = (
        f"{item['name']} ({item['code']}) covers {item['district']}, {item['state']} "
        f"with {item['retailer_count']} assigned retailers ({dist_scanned} scanned, "
        f"{dist_unscanned} unscanned) and ₹{dist_pending:,.0f} in aggregate pending orders."
    )
    return ToolExecutionOutcome(
        tool_name="get_distributor_details",
        status="completed",
        found=True,
        summary=(
            f"{item['name']} ({item['code']}) in {item['district']}, {item['state']} · "
            f"Contact: {item['contact_name']} · {item['retailer_count']} retailers"
        ),
        insight=insight,
        metrics={
            "Retailers": item["retailer_count"],
            "Scanned": dist_scanned,
            "Unscanned": dist_unscanned,
            "Pending Value": f"₹{dist_pending:,.0f}",
        },
        payload={
            "found": True,
            "ambiguous": False,
            "count": 1,
            "missing_schema_fields": ["mobile_number"],
            "insight": insight,
            "distributor": item,
        },
    )


def _run_get_pending_orders(
    conn: sqlite3.Connection, args: PendingOrdersArgs
) -> ToolExecutionOutcome:
    orders_exists = _table_exists(conn, "orders")

    if orders_exists:
        clauses = ["LOWER(o.status) = 'pending'"]
        params: list[object] = []

        if args.retailer_query:
            norm = _normalize_code(args.retailer_query)
            clauses.append(
                "(LOWER(r.name) LIKE LOWER(?) OR REPLACE(UPPER(r.code), '-', '') = ?)"
            )
            params.extend([f"%{args.retailer_query}%", norm])

        if args.distributor_query:
            norm = _normalize_code(args.distributor_query)
            clauses.append(
                "(LOWER(d.name) LIKE LOWER(?) OR REPLACE(UPPER(d.code), '-', '') = ?)"
            )
            params.extend([f"%{args.distributor_query}%", norm])

        rows = conn.execute(
            f"""
            SELECT
                o.order_code,
                o.order_date,
                o.quantity,
                o.amount,
                o.status,
                o.is_synthetic,
                p.sku,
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
            WHERE {' AND '.join(clauses)}
            ORDER BY o.order_date DESC, o.amount DESC, o.order_code ASC
            LIMIT 25
            """,
            params,
        ).fetchall()

        if not rows:
            scope_note = args.retailer_query or args.distributor_query or "the database"
            return ToolExecutionOutcome(
                tool_name="get_pending_orders",
                status="not_found",
                found=False,
                summary=f"No pending orders matched '{scope_note}'.",
                insight=f"No rows with status 'Pending' were found for {scope_note}.",
                payload={
                    "found": False,
                    "orders_table_exists": True,
                    "is_synthetic_demo_data": True,
                    "pending_order_count": 0,
                    "total_pending_quantity": 0,
                    "total_pending_amount": 0.0,
                    "orders": [],
                },
            )

        orders = [
            {
                "order_id": row["order_code"],
                "order_date": row["order_date"],
                "product_name": row["product_name"],
                "sku": row["sku"],
                "quantity": int(row["quantity"]),
                "amount": float(row["amount"]),
                "status": row["status"],
                "retailer_code": row["retailer_code"],
                "retailer_name": row["retailer_name"],
                "distributor_code": row["distributor_code"],
                "distributor_name": row["distributor_name"],
                "district": row["district"],
                "state": row["state"],
                "is_synthetic": bool(row["is_synthetic"]),
            }
            for row in rows
        ]
        pending_count = len(orders)
        total_qty = sum(item["quantity"] for item in orders)
        total_amount = round(sum(item["amount"] for item in orders), 2)
        largest = max(orders, key=lambda item: item["amount"])
        insight = (
            f"{pending_count} synthetic pending orders totaling {total_qty:,} units "
            f"(₹{total_amount:,.0f}). Highest-value pending order is {largest['order_id']} "
            f"from {largest['retailer_name']} ({largest['quantity']} units, ₹{largest['amount']:,.0f})."
        )
        return ToolExecutionOutcome(
            tool_name="get_pending_orders",
            status="completed",
            found=True,
            summary=(
                f"{pending_count} pending orders · {total_qty:,} total units · "
                f"₹{total_amount:,.0f} (synthetic demo orders)"
            ),
            insight=insight,
            metrics={
                "Pending Orders": pending_count,
                "Total Qty": total_qty,
                "Total Amount": f"₹{total_amount:,.0f}",
            },
            payload={
                "found": True,
                "orders_table_exists": True,
                "is_synthetic_demo_data": True,
                "pending_order_count": pending_count,
                "total_pending_quantity": total_qty,
                "total_pending_amount": total_amount,
                "insight": insight,
                "orders": orders,
            },
        )

    clauses = []
    params = []

    if args.retailer_query:
        norm = _normalize_code(args.retailer_query)
        clauses.append("(LOWER(r.name) LIKE LOWER(?) OR REPLACE(UPPER(r.code), '-', '') = ?)")
        params.extend([f"%{args.retailer_query}%", norm])

    if args.distributor_query:
        norm = _normalize_code(args.distributor_query)
        clauses.append("(LOWER(d.name) LIKE LOWER(?) OR REPLACE(UPPER(d.code), '-', '') = ?)")
        params.extend([f"%{args.distributor_query}%", norm])

    if not clauses:
        clauses.append("r.pending_order_value > 0")

    rows = conn.execute(
        f"""
        SELECT
            r.code AS retailer_code,
            r.name AS retailer_name,
            r.district,
            r.state,
            r.pending_order_value,
            d.code AS distributor_code,
            d.name AS distributor_name
        FROM retailers r
        JOIN distributors d ON d.id = r.distributor_id
        WHERE {' AND '.join(clauses)}
        ORDER BY r.pending_order_value DESC, r.name ASC
        LIMIT 10
        """,
        params,
    ).fetchall()

    summaries = [
        {
            "retailer_code": row["retailer_code"],
            "retailer_name": row["retailer_name"],
            "district": row["district"],
            "state": row["state"],
            "distributor_code": row["distributor_code"],
            "distributor_name": row["distributor_name"],
            "pending_order_value": float(row["pending_order_value"]),
        }
        for row in rows
    ]

    if not summaries:
        return ToolExecutionOutcome(
            tool_name="get_pending_orders",
            status="not_found",
            found=False,
            summary="No matching retailer/distributor pending order balances found.",
            payload={
                "found": False,
                "orders_table_exists": False,
                "missing_schema_fields": ["order_id", "order_date", "quantity", "status"],
                "message": (
                    "No itemized orders table exists yet, and no retailer matched the filter."
                ),
                "retailer_pending_summaries": [],
            },
        )

    total_value = round(sum(item["pending_order_value"] for item in summaries), 2)
    return ToolExecutionOutcome(
        tool_name="get_pending_orders",
        status="completed",
        found=True,
        summary=(
            f"No itemized orders table yet; aggregate pending order value across "
            f"{len(summaries)} matching retailer(s) is ₹{total_value:,.0f}."
        ),
        payload={
            "found": True,
            "orders_table_exists": False,
            "missing_schema_fields": ["order_id", "order_date", "quantity", "status"],
            "note": (
                "No itemized 'orders' table (order_id, date, quantity, status) exists in SQLite yet. "
                "Only aggregate pending_order_value on the retailers table is available."
            ),
            "total_pending_order_value": total_value,
            "retailer_pending_summaries": summaries,
        },
    )


def _run_get_unscanned_retailers(
    conn: sqlite3.Connection, args: UnscannedRetailersArgs
) -> ToolExecutionOutcome:
    overall = _get_overall_retailer_stats(conn)
    result = query_unscanned_retailers(conn, state=args.state, district=args.district)
    available_states = [item["state"] for item in overall["state_breakdown"]]

    scope_parts = [p for p in (result.district, result.state) if p]
    scope_label = ", ".join(scope_parts) if scope_parts else "all states"

    if result.total_retailers_in_scope == 0 and scope_parts:
        return ToolExecutionOutcome(
            tool_name="get_unscanned_retailers",
            status="not_found",
            found=False,
            summary=f"No retailers found in {scope_label}. Available states: {', '.join(available_states)}.",
            insight=f"No records exist for {scope_label}. Currently registered states are {', '.join(available_states)}.",
            payload={
                "found": False,
                "state": result.state,
                "district": result.district,
                "unscanned_count": 0,
                "total_retailers_in_scope": 0,
                "total_registered_overall": overall["total_registered"],
                "available_states": available_states,
                "message": f"No records found for {scope_label}.",
                "retailers": [],
            },
        )

    scanned_in_scope = result.total_retailers_in_scope - result.unscanned_count
    scope_scan_rate = (
        round((scanned_in_scope / result.total_retailers_in_scope) * 100, 1)
        if result.total_retailers_in_scope > 0
        else 0.0
    )
    top_names = ", ".join(item.name for item in result.retailers[:4])
    summary = (
        f"{result.unscanned_count} of {result.total_retailers_in_scope} retailers are "
        f"unscanned in {scope_label}"
        + (f" ({top_names})." if top_names else ".")
    )

    if scope_parts:
        insight = (
            f"In {scope_label}, {scanned_in_scope} of {result.total_retailers_in_scope} retailers "
            f"are scanned ({scope_scan_rate}%) and {result.unscanned_count} remain unscanned, "
            f"compared to {overall['scan_rate_percent']}% scanned overall across "
            f"{overall['total_registered']} registered retailers."
        )
    else:
        top_state = overall["state_breakdown"][0] if overall["state_breakdown"] else None
        state_note = (
            f" {top_state['state']} accounts for the most unscanned stores "
            f"({top_state['unscanned_retailers']} of {top_state['total_retailers']})."
            if top_state
            else ""
        )
        insight = (
            f"Out of {overall['total_registered']} registered retailers, "
            f"{overall['scanned_count']} are scanned ({overall['scan_rate_percent']}%) "
            f"and {overall['unscanned_count']} are unscanned.{state_note}"
        )

    return ToolExecutionOutcome(
        tool_name="get_unscanned_retailers",
        status="completed",
        found=True,
        summary=summary,
        insight=insight,
        metrics={
            "Registered": result.total_retailers_in_scope,
            "Scanned": scanned_in_scope,
            "Unscanned": result.unscanned_count,
            "Scan Rate": f"{scope_scan_rate}%",
        },
        payload={
            "found": True,
            "state": result.state,
            "district": result.district,
            "unscanned_count": result.unscanned_count,
            "scanned_count_in_scope": scanned_in_scope,
            "total_retailers_in_scope": result.total_retailers_in_scope,
            "scan_rate_percent": scope_scan_rate,
            "total_registered_overall": overall["total_registered"],
            "scanned_overall": overall["scanned_count"],
            "unscanned_overall": overall["unscanned_count"],
            "overall_scan_rate_percent": overall["scan_rate_percent"],
            "state_breakdown": overall["state_breakdown"],
            "available_states": available_states,
            "insight": insight,
            "retailers": [
                {
                    "code": r.code,
                    "name": r.name,
                    "district": r.district,
                    "state": r.state,
                    "pending_order_value": r.pending_order_value,
                    "distributor_name": r.distributor_name,
                }
                for r in result.retailers[:10]
            ],
        },
    )


def _run_get_district_performance(
    conn: sqlite3.Connection, args: DistrictPerformanceArgs
) -> ToolExecutionOutcome:
    overall = _get_overall_retailer_stats(conn)
    result = query_district_performance(conn, state=args.state, limit=args.limit)
    if result.total_districts == 0:
        scope = args.state or "the database"
        return ToolExecutionOutcome(
            tool_name="get_district_performance",
            status="not_found",
            found=False,
            summary=f"No district performance records found for {scope}.",
            payload={
                "found": False,
                "state": result.state,
                "total_districts": 0,
                "districts": [],
            },
        )

    max_scanned = max(item.scanned_retailers for item in result.districts)
    highest_scanned_districts = sorted(
        item.district
        for item in result.districts
        if item.scanned_retailers == max_scanned
    )
    max_rate = max(item.scan_rate_percent for item in result.districts)
    highest_rate_districts = sorted(
        item.district
        for item in result.districts
        if item.scan_rate_percent == max_rate
    )
    max_unscanned = max(item.unscanned_retailers for item in result.districts)
    highest_unscanned_districts = sorted(
        item.district
        for item in result.districts
        if item.unscanned_retailers == max_unscanned
    )

    top = result.districts[0]
    scope = args.state or "all states"
    summary = (
        f"{result.total_districts} districts in {scope}; top priority is {top.district} "
        f"({top.unscanned_retailers}/{top.total_retailers} unscanned, {top.scan_rate_percent}% scanned)."
    )
    insight = (
        f"Across {overall['total_registered']} retailers ({overall['scanned_count']} scanned, "
        f"{overall['unscanned_count']} unscanned), the highest scanned count per district is "
        f"{max_scanned} (tied across {', '.join(highest_scanned_districts)}). "
        f"{', '.join(highest_rate_districts)} lead(s) in scan rate at {max_rate}%, while "
        f"{', '.join(highest_unscanned_districts)} need(s) the most follow-up with {max_unscanned} unscanned."
    )
    return ToolExecutionOutcome(
        tool_name="get_district_performance",
        status="completed",
        found=True,
        summary=summary,
        insight=insight,
        metrics={
            "Districts": result.total_districts,
            "Max Scanned": max_scanned,
            "Best Rate": f"{max_rate}% ({highest_rate_districts[0]})",
            "Top Unscanned": f"{max_unscanned} ({highest_unscanned_districts[0]})",
        },
        payload={
            "found": True,
            "state": result.state,
            "total_districts": result.total_districts,
            "overall_summary": {
                "total_registered": overall["total_registered"],
                "total_scanned": overall["scanned_count"],
                "total_unscanned": overall["unscanned_count"],
                "overall_scan_rate_percent": overall["scan_rate_percent"],
            },
            "highest_scanned_count": max_scanned,
            "highest_scanned_count_districts": highest_scanned_districts,
            "highest_scan_rate_percent": max_rate,
            "highest_scan_rate_districts": highest_rate_districts,
            "highest_unscanned_count": max_unscanned,
            "highest_unscanned_districts": highest_unscanned_districts,
            "state_breakdown": overall["state_breakdown"],
            "insight": insight,
            "districts": [item.model_dump() for item in result.districts],
        },
    )


def _run_get_product_stock(
    conn: sqlite3.Connection, args: ProductStockArgs
) -> ToolExecutionOutcome:
    if not _table_exists(conn, "products"):
        return ToolExecutionOutcome(
            tool_name="get_product_stock",
            status="not_found",
            found=False,
            summary="No product inventory table exists in the database.",
            payload={
                "found": False,
                "inventory_table_exists": False,
                "message": "Product inventory data is not available in the database.",
                "products": [],
            },
        )

    all_products_rows = conn.execute(
        "SELECT sku, name, category FROM products ORDER BY name ASC"
    ).fetchall()
    catalog_summary = [f"{r['name']} ({r['sku']})" for r in all_products_rows]

    clauses: list[str] = []
    params: list[object] = []

    if args.product_query:
        norm = _normalize_code(args.product_query)
        clauses.append("(LOWER(name) LIKE LOWER(?) OR REPLACE(UPPER(sku), '-', '') = ?)")
        params.extend([f"%{args.product_query}%", norm])

    if args.category:
        clauses.append("LOWER(category) LIKE LOWER(?)")
        params.append(f"%{args.category}%")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT id, sku, name, category, unit_price, stock_qty, reorder_level
        FROM products
        {where_sql}
        ORDER BY name ASC
        LIMIT 20
        """,
        params,
    ).fetchall()

    if not rows:
        target = args.product_query or args.category or "the requested product"
        return ToolExecutionOutcome(
            tool_name="get_product_stock",
            status="not_found",
            found=False,
            summary=f"No inventory record found for '{target}'.",
            payload={
                "found": False,
                "inventory_table_exists": True,
                "query": target,
                "message": (
                    f"No product matching '{target}' was found in the inventory database. "
                    "Do not invent quantities."
                ),
                "available_products": catalog_summary,
                "products": [],
            },
        )

    products = [
        {
            "id": row["id"],
            "sku": row["sku"],
            "name": row["name"],
            "category": row["category"],
            "unit_price": float(row["unit_price"]),
            "stock_qty": int(row["stock_qty"]),
            "reorder_level": int(row["reorder_level"]),
            "below_reorder": int(row["stock_qty"]) <= int(row["reorder_level"]),
        }
        for row in rows
    ]

    total_units = sum(item["stock_qty"] for item in products)
    low_stock_items = [item for item in products if item["below_reorder"]]
    if len(products) == 1:
        item = products[0]
        summary = f"{item['name']} ({item['sku']}): {item['stock_qty']} units in stock (reorder level {item['reorder_level']})."
        insight = (
            f"{item['name']} has {item['stock_qty']} units available and is "
            + (
                f"below its reorder threshold ({item['reorder_level']})."
                if item["below_reorder"]
                else f"above its reorder threshold ({item['reorder_level']})."
            )
        )
    else:
        summary = f"Found {len(products)} products totaling {total_units:,} units in stock."
        low_names = ", ".join(item["name"] for item in low_stock_items)
        insight = (
            f"Inventory holds {total_units:,} total units across {len(products)} products. "
            + (
                f"Below reorder threshold: {low_names}."
                if low_names
                else "All matched products are above reorder thresholds."
            )
        )

    return ToolExecutionOutcome(
        tool_name="get_product_stock",
        status="completed",
        found=True,
        summary=summary,
        insight=insight,
        metrics={
            "Products": len(products),
            "Total Units": total_units,
            "Low Stock": len(low_stock_items),
        },
        payload={
            "found": True,
            "inventory_table_exists": True,
            "count": len(products),
            "total_stock_units": total_units,
            "low_stock_count": len(low_stock_items),
            "insight": insight,
            "products": products,
        },
    )


_TOOL_REGISTRY: dict[
    str, tuple[type[BaseModel], Callable[[sqlite3.Connection, Any], ToolExecutionOutcome]]
] = {
    "get_retailer_details": (RetailerDetailsArgs, _run_get_retailer_details),
    "get_distributor_details": (DistributorDetailsArgs, _run_get_distributor_details),
    "get_pending_orders": (PendingOrdersArgs, _run_get_pending_orders),
    "get_unscanned_retailers": (UnscannedRetailersArgs, _run_get_unscanned_retailers),
    "get_district_performance": (DistrictPerformanceArgs, _run_get_district_performance),
    "get_product_stock": (ProductStockArgs, _run_get_product_stock),
}


def get_live_tool_declarations() -> list[types.Tool]:
    """Return explicit read-only FunctionDeclarations registered for Gemini Live."""
    declarations = [
        types.FunctionDeclaration(
            name="get_retailer_details",
            description=(
                "Search read-only retailer records by name, numeric ID, retailer code "
                "(e.g. RET-101), or mobile number if stored."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Retailer store name or code to search.",
                    },
                    "retailer_id": {
                        "type": "INTEGER",
                        "description": "Numeric retailer ID if known.",
                    },
                    "code": {
                        "type": "STRING",
                        "description": "Retailer code such as RET-101.",
                    },
                    "mobile_number": {
                        "type": "STRING",
                        "description": "Retailer mobile number if provided.",
                    },
                },
            },
        ),
        types.FunctionDeclaration(
            name="get_distributor_details",
            description=(
                "Search read-only distributor records by distributor name, code "
                "(such as DIST001 or DIST-001), contact name, or ID."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "query": {
                        "type": "STRING",
                        "description": "Distributor name, contact name, or code.",
                    },
                    "distributor_id": {
                        "type": "INTEGER",
                        "description": "Numeric distributor ID if known.",
                    },
                    "code": {
                        "type": "STRING",
                        "description": "Distributor code like DIST001 or DIST-001.",
                    },
                },
            },
        ),
        types.FunctionDeclaration(
            name="get_pending_orders",
            description=(
                "Retrieve pending order details or aggregate pending order value for a "
                "retailer or distributor if available."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "retailer_query": {
                        "type": "STRING",
                        "description": "Optional retailer name or code.",
                    },
                    "distributor_query": {
                        "type": "STRING",
                        "description": "Optional distributor name or code.",
                    },
                },
            },
        ),
        types.FunctionDeclaration(
            name="get_unscanned_retailers",
            description=(
                "Retrieve total registered retailers, scanned and unscanned retailer counts, "
                "state breakdown, and the list of unscanned retailers overall or filtered by "
                "state and district."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "state": {
                        "type": "STRING",
                        "description": "Optional state filter such as Karnataka or Maharashtra.",
                    },
                    "district": {
                        "type": "STRING",
                        "description": "Optional district filter such as Pune or Bengaluru Urban.",
                    },
                },
            },
        ),
        types.FunctionDeclaration(
            name="get_district_performance",
            description=(
                "Retrieve overall registered retailer totals, state-wise summaries, and "
                "district-wise QR scan counts and performance ranked by unscanned count."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "state": {
                        "type": "STRING",
                        "description": "Optional state filter.",
                    },
                    "limit": {
                        "type": "INTEGER",
                        "description": "Maximum number of districts to return (1 to 25).",
                    },
                },
            },
        ),
        types.FunctionDeclaration(
            name="get_product_stock",
            description=(
                "Retrieve available product inventory stock quantities by product name, "
                "SKU, or category from the products table."
            ),
            parameters={
                "type": "OBJECT",
                "properties": {
                    "product_query": {
                        "type": "STRING",
                        "description": "Product name or SKU to look up.",
                    },
                    "category": {
                        "type": "STRING",
                        "description": "Optional product category such as Beverages or Pantry.",
                    },
                },
            },
        ),
    ]
    return [types.Tool(function_declarations=declarations)]


def execute_voice_tool(
    tool_name: str,
    raw_args: dict[str, Any] | None,
    db_path: Path | str | None = None,
) -> ToolExecutionOutcome:
    """Validate tool name and arguments, then execute the read-only SQLite query."""
    entry = _TOOL_REGISTRY.get(tool_name)
    if entry is None:
        return ToolExecutionOutcome(
            tool_name=tool_name,
            status="error",
            found=False,
            summary=f"Blocked unauthorized or unknown tool '{tool_name}'.",
            payload={
                "ok": False,
                "error": f"Function '{tool_name}' is not registered as an allowed read-only tool.",
            },
        )

    schema_cls, handler = entry
    try:
        validated_args = schema_cls.model_validate(raw_args or {})
    except ValidationError as exc:
        first_error = exc.errors()[0] if exc.errors() else {"msg": "Invalid arguments"}
        reason = first_error.get("msg", "Invalid arguments")
        return ToolExecutionOutcome(
            tool_name=tool_name,
            status="error",
            found=False,
            summary=f"Invalid arguments for {tool_name}: {reason}",
            payload={
                "ok": False,
                "error": f"Invalid arguments for '{tool_name}': {reason}",
            },
        )

    conn = _open_readonly_connection(db_path)
    try:
        return handler(conn, validated_args)
    finally:
        conn.close()
