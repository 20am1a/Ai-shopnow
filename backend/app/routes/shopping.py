"""Customer E-Commerce Storefront, Cart, Demo Checkout, Order Tracking, and Admin API routes."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.commerce_database import get_commerce_db
from app.services import shopping_service

router = APIRouter(prefix="/shop", tags=["VoiceOps Customer Shopping"])


class CompareProductsRequest(BaseModel):
    product_ids: list[str] = Field(..., min_length=2, max_length=4)


class AddToCartRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    product_id: str = Field(..., min_length=1, max_length=120)
    quantity: int = Field(default=1, ge=1, le=20)
    selected_variant: str | None = Field(default=None, max_length=64)
    selected_color: str | None = Field(default=None, max_length=64)


class UpdateCartRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    product_id: str = Field(..., min_length=1, max_length=120)
    quantity: int = Field(..., ge=0, le=20)
    selected_variant: str | None = Field(default=None, max_length=64)
    selected_color: str | None = Field(default=None, max_length=64)


class UpdateCartVariantRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    product_id: str = Field(..., min_length=1, max_length=120)
    new_size: str | None = Field(default=None, max_length=64)
    new_color: str | None = Field(default=None, max_length=64)
    current_variant: str | None = Field(default=None, max_length=64)
    current_color: str | None = Field(default=None, max_length=64)


class ValidateCheckoutRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=32)
    delivery_address: str | None = Field(default=None, max_length=320)


class CancelCheckoutRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    checkout_id: str | None = Field(default=None, max_length=64)
    reason: str = Field(default="Customer cancelled checkout", max_length=240)


class CreateOrderRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    checkout_id: str | None = Field(default=None, max_length=64)
    confirmed: bool = False
    expected_cart_version: int | None = Field(default=None, ge=0)
    language_used: str = Field(default="English", max_length=32)


class CustomerProfileUpdateRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=4, max_length=120)
    phone: str = Field(..., min_length=6, max_length=32)
    address_line: str = Field(..., min_length=4, max_length=200)
    city: str = Field(..., min_length=2, max_length=80)
    state: str = Field(..., min_length=2, max_length=80)
    pincode: str = Field(..., min_length=4, max_length=16)
    preferred_language: str = Field(default="English", max_length=32)


class AdjustStockRequest(BaseModel):
    new_stock_qty: int = Field(..., ge=0, le=5000)


@router.get("/products")
def list_shop_products(
    query: str | None = Query(default=None),
    category: str | None = Query(default=None),
    subcategory: str | None = Query(default=None),
    max_price: float | None = Query(default=None, gt=0),
    min_price: float | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    brand: str | None = Query(default=None),
    size: str | None = Query(default=None),
    color: str | None = Query(default=None),
    age_group: str | None = Query(default=None),
    in_stock_only: bool = Query(default=False),
    sort: str = Query(default="relevance"),
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Search and filter the 100-item catalog backed by SQLite."""
    return shopping_service.search_products(
        conn,
        query=query,
        category=category,
        subcategory=subcategory,
        max_price=max_price,
        min_price=min_price,
        min_rating=min_rating,
        brand=brand,
        size=size,
        color=color,
        age_group=age_group,
        in_stock_only=in_stock_only,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@router.post("/products/compare")
def compare_shop_products(
    payload: CompareProductsRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Compare 2 to 4 products side by side from SQLite records."""
    return shopping_service.compare_products(conn, payload.product_ids)


@router.get("/products/{product_id}")
def get_shop_product_detail(
    product_id: str,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Return complete details, simulated stock, reviews, and related items for a SKU."""
    detail = shopping_service.get_product_details(conn, product_id)
    if not detail.get("found"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail["message"])
    return detail


@router.get("/categories")
def list_shop_categories(
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Return category and subcategory totals cleanly computed from SQLite."""
    return shopping_service.list_categories_summary(conn)


@router.get("/cart")
def read_shop_cart(
    session_id: str = Query(default="default", min_length=1, max_length=64),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Return shopping cart items and authoritative SQLite-calculated totals."""
    return shopping_service.get_cart_summary(conn, session_id=session_id)


@router.post("/cart")
def add_item_to_cart(
    payload: AddToCartRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Add product to cart using server-side catalog pricing and simulated stock checks."""
    result = shopping_service.add_to_cart(
        conn,
        session_id=payload.session_id,
        product_id_or_title=payload.product_id,
        quantity=payload.quantity,
        selected_variant=payload.selected_variant,
        selected_color=payload.selected_color,
        actor="storefront",
    )
    if not result["success"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result["message"])
    return result


@router.patch("/cart")
def update_item_in_cart(
    payload: UpdateCartRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Change quantity (`0` deletes row) with automatic pending-checkout invalidation."""
    result = shopping_service.update_cart_quantity(
        conn,
        session_id=payload.session_id,
        product_id_or_title=payload.product_id,
        quantity=payload.quantity,
        selected_variant=payload.selected_variant,
        selected_color=payload.selected_color,
        actor="storefront",
    )
    if not result["success"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result["message"])
    return result


@router.patch("/cart/variant")
def update_item_variant_in_cart(
    payload: UpdateCartVariantRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Change selected size and/or colour on an existing cart line safely."""
    result = shopping_service.update_cart_variant(
        conn,
        session_id=payload.session_id,
        product_id_or_title=payload.product_id,
        new_size=payload.new_size,
        new_color=payload.new_color,
        current_variant=payload.current_variant,
        current_color=payload.current_color,
        actor="storefront",
    )
    if not result["success"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result["message"])
    return result


@router.delete("/cart/{product_id}")
def delete_item_from_cart(
    product_id: str,
    session_id: str = Query(default="default", min_length=1, max_length=64),
    selected_variant: str | None = Query(default=None),
    selected_color: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Remove product from cart safely."""
    result = shopping_service.remove_from_cart(
        conn,
        session_id=session_id,
        product_id_or_title=product_id,
        selected_variant=selected_variant,
        selected_color=selected_color,
        actor="storefront",
    )
    if not result["success"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=result["message"])
    return result


@router.post("/cart/clear")
def clear_shop_cart(
    session_id: str = Query(default="default", min_length=1, max_length=64),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Empty cart and invalidate active pending checkouts."""
    return shopping_service.clear_cart(conn, session_id=session_id, actor="storefront")


@router.post("/checkout/validate")
def validate_shop_checkout(
    payload: ValidateCheckoutRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Validate cart and create confirmation-pending checkout summary (demo only)."""
    result = shopping_service.validate_checkout(
        conn,
        session_id=payload.session_id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        delivery_address=payload.delivery_address,
        actor="storefront",
    )
    if not result["valid"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result["message"])
    return result


@router.post("/checkout/cancel")
def cancel_shop_checkout(
    payload: CancelCheckoutRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Cancel pending checkout without placing any order."""
    return shopping_service.cancel_pending_checkout(
        conn,
        session_id=payload.session_id,
        checkout_id=payload.checkout_id,
        actor="storefront",
        reason=payload.reason,
    )


@router.post("/orders")
def place_demo_order(
    payload: CreateOrderRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Place a demo order ONLY when confirmed=True and active checkout hash matches live cart."""
    result = shopping_service.create_order(
        conn,
        session_id=payload.session_id,
        checkout_id=payload.checkout_id,
        confirmed=payload.confirmed,
        expected_cart_version=payload.expected_cart_version,
        language_used=payload.language_used,
        actor="storefront",
    )
    if not result.get("order_created"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result["message"])
    return result


@router.get("/orders")
def list_customer_orders(
    session_id: str = Query(default="default", min_length=1, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Return customer demo orders with items and tracking timeline."""
    orders = shopping_service.list_demo_orders(conn, session_id=session_id, limit=limit)
    return {
        "session_id": session_id,
        "count": len(orders),
        "is_demo": True,
        "orders": orders,
    }


@router.get("/orders/{order_code}")
def track_customer_order(
    order_code: str,
    session_id: str = Query(default="default", min_length=1, max_length=64),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Track a demo order or lookup historical Olist archive order status honestly."""
    result = shopping_service.get_order_status(conn, order_code=order_code, session_id=session_id)
    if not result.get("found"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=result["message"])
    return result


@router.get("/profile")
def read_customer_profile(
    session_id: str = Query(default="default", min_length=1, max_length=64),
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Read customer delivery address and preferred voice language."""
    return shopping_service.get_customer_profile(conn, session_id=session_id)


@router.put("/profile")
def save_customer_profile(
    payload: CustomerProfileUpdateRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Update customer delivery details and default voice assistant language."""
    return shopping_service.update_customer_profile(
        conn,
        session_id=payload.session_id,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        address_line=payload.address_line,
        city=payload.city,
        state=payload.state,
        pincode=payload.pincode,
        preferred_language=payload.preferred_language,
    )


@router.get("/admin/dashboard")
def read_admin_dashboard(
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Return storefront metrics, simulated low-stock alerts, demo orders, reviews, and Olist status."""
    return shopping_service.get_admin_dashboard(conn)


@router.patch("/admin/inventory/{product_id}")
def update_simulated_stock(
    product_id: str,
    payload: AdjustStockRequest,
    conn: sqlite3.Connection = Depends(get_commerce_db),
) -> dict[str, Any]:
    """Update simulated SKU stock for admin prototype inventory control."""
    result = shopping_service.adjust_catalog_stock(
        conn, product_id=product_id, new_stock_qty=payload.new_stock_qty
    )
    if not result["updated"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=result["message"])
    return result
