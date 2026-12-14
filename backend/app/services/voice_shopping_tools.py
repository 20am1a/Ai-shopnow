"""Strict Gemini Live function-calling declarations and execution for VoiceOps Customer Shopping.

All 13 registered tools obey:
- Strictly validated arguments (`extra="forbid"`, rejecting injected prices, totals, or SQL).
- Read-only discovery/tracking tools open SQLite with `PRAGMA query_only = ON`.
- Prices, totals, delivery fees, and stock come exclusively from SQLite `catalog_products`.
- `create_order` enforces `confirmed=True` and an unmodified awaiting `pending_checkouts` snapshot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.commerce_database import get_commerce_connection, get_readonly_commerce_connection
from app.services import shopping_service

ALLOWED_SHOPPING_TOOL_NAMES = (
    "search_products",
    "get_product_details",
    "compare_products",
    "get_product_reviews",
    "check_product_availability",
    "get_product_recommendations",
    "find_similar_or_cheaper_products",
    "remember_shopping_preference",
    "set_conversation_language",
    "control_product_view",
    "add_to_cart",
    "remove_from_cart",
    "update_cart_quantity",
    "update_cart_variant",
    "get_cart_summary",
    "validate_checkout",
    "create_order",
    "get_order_status",
)

SUPPORTED_CONVERSATION_LANGUAGES = ("English", "Telugu", "Hindi", "Kannada", "Tamil")


class _StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchProductsArgs(_StrictArgs):
    query: str | None = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=80)
    subcategory: str | None = Field(default=None, max_length=80)
    max_price: float | None = Field(default=None, gt=0, le=500000)
    min_price: float | None = Field(default=None, ge=0, le=500000)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    brand: str | None = Field(default=None, max_length=80)
    feature_keywords: str | None = Field(default=None, max_length=120)
    size: str | None = Field(default=None, max_length=32)
    color: str | None = Field(default=None, max_length=32)
    age_group: str | None = Field(default=None, max_length=32)
    material: str | None = Field(default=None, max_length=64)
    sort: str = Field(default="relevance", max_length=32)
    limit: int = Field(default=6, ge=1, le=20)


class ProductIdentifierArgs(_StrictArgs):
    product_id_or_title: str = Field(..., min_length=1, max_length=160)


class CompareProductsArgs(_StrictArgs):
    product_ids_or_names: list[str] = Field(..., min_length=2, max_length=4)

    @field_validator("product_ids_or_names")
    @classmethod
    def check_items(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if isinstance(v, str) and v.strip()]
        if len(cleaned) < 2:
            raise ValueError("Need at least two products to compare.")
        return cleaned[:4]


class CheckAvailabilityArgs(_StrictArgs):
    product_id_or_title: str = Field(..., min_length=1, max_length=160)
    quantity: int = Field(default=1, ge=1, le=20)


class RecommendProductsArgs(_StrictArgs):
    need_description: str = Field(..., min_length=2, max_length=240)
    budget: float | None = Field(default=None, gt=0, le=500000)
    category: str | None = Field(default=None, max_length=80)
    min_rating: float = Field(default=4.3, ge=1.0, le=5.0)
    limit: int = Field(default=5, ge=1, le=10)


class AddToCartArgs(_StrictArgs):
    product_id_or_title: str = Field(..., min_length=1, max_length=160)
    quantity: int = Field(default=1, ge=1, le=20)
    selected_variant: str | None = Field(default=None, max_length=64)
    selected_color: str | None = Field(default=None, max_length=64)


class RemoveFromCartArgs(_StrictArgs):
    product_id_or_title: str = Field(..., min_length=1, max_length=160)
    selected_variant: str | None = Field(default=None, max_length=64)
    selected_color: str | None = Field(default=None, max_length=64)


class UpdateCartQtyArgs(_StrictArgs):
    product_id_or_title: str = Field(..., min_length=1, max_length=160)
    quantity: int = Field(..., ge=0, le=20)
    selected_variant: str | None = Field(default=None, max_length=64)
    selected_color: str | None = Field(default=None, max_length=64)


class UpdateCartVariantArgs(_StrictArgs):
    product_id_or_title: str = Field(..., min_length=1, max_length=160)
    new_size: str | None = Field(default=None, max_length=64)
    new_color: str | None = Field(default=None, max_length=64)
    current_variant: str | None = Field(default=None, max_length=64)
    current_color: str | None = Field(default=None, max_length=64)


class EmptyCartSummaryArgs(_StrictArgs):
    pass


class ValidateCheckoutArgs(_StrictArgs):
    customer_name: str | None = Field(default=None, max_length=120)
    customer_phone: str | None = Field(default=None, max_length=32)
    delivery_address: str | None = Field(default=None, max_length=320)


class CreateOrderArgs(_StrictArgs):
    checkout_id: str | None = Field(default=None, max_length=64)
    confirmed: bool = False
    cancel_requested: bool = False
    expected_cart_version: int | None = Field(default=None, ge=0)
    language_used: str = Field(default="English", max_length=32)


class GetOrderStatusArgs(_StrictArgs):
    order_code: str | None = Field(default=None, max_length=80)


class RememberPreferenceArgs(_StrictArgs):
    preferred_color: str | None = Field(default=None, max_length=40)
    preferred_budget: float | None = Field(default=None, gt=0, le=500000)
    preferred_size: str | None = Field(default=None, max_length=32)
    preferred_category: str | None = Field(default=None, max_length=64)
    clear_preferences: bool = False


class SimilarProductsArgs(_StrictArgs):
    product_id_or_title: str | None = Field(default=None, max_length=160)
    mode: str = Field(default="similar", max_length=32)
    category: str | None = Field(default=None, max_length=80)
    max_price: float | None = Field(default=None, gt=0, le=500000)
    color: str | None = Field(default=None, max_length=40)
    limit: int = Field(default=5, ge=1, le=10)


class ControlProductViewArgs(_StrictArgs):
    action: str = Field(..., min_length=2, max_length=40)
    product_id_or_title: str | None = Field(default=None, max_length=160)
    color: str | None = Field(default=None, max_length=40)


class SetLanguageArgs(_StrictArgs):
    language: str = Field(..., min_length=3, max_length=32)
    reason: str | None = Field(default=None, max_length=120)


@dataclass
class ShoppingVoiceSessionContext:
    """Mutable per-WebSocket-session context for natural references, language lock, and session preferences."""

    session_id: str = "default"
    language: str = "English"
    last_listed_product_ids: list[str] = field(default_factory=list)
    last_cart_product_ids: list[str] = field(default_factory=list)
    last_cart_product_id: str | None = None
    last_checkout_id: str | None = None
    active_product_id: str | None = None
    preferred_color: str | None = None
    preferred_budget: float | None = None
    preferred_size: str | None = None
    preferred_category: str | None = None

    def preferences_dict(self) -> dict[str, Any]:
        return {
            "preferred_color": self.preferred_color,
            "preferred_budget": self.preferred_budget,
            "preferred_size": self.preferred_size,
            "preferred_category": self.preferred_category,
            "scope": "Current shopping session only (not permanent storage)",
        }


@dataclass(frozen=True)
class ShoppingToolOutcome:
    tool_name: str
    status: str  # "completed" | "not_found" | "error"
    found: bool
    summary: str
    payload: dict[str, Any]
    insight: str = ""
    metrics: dict[str, str | int | float] = field(default_factory=dict)
    ui_event: dict[str, Any] | None = None


_ORDINAL_MAP: dict[str, int] = {
    "1": 0,
    "first": 0,
    "first one": 0,
    "first product": 0,
    "item 1": 0,
    "option 1": 0,
    "2": 1,
    "second": 1,
    "second one": 1,
    "second product": 1,
    "item 2": 1,
    "option 2": 1,
    "3": 2,
    "third": 2,
    "third one": 2,
    "third product": 2,
    "item 3": 2,
    "option 3": 2,
    "4": 3,
    "fourth": 3,
    "fourth one": 3,
    "fourth product": 3,
    "5": 4,
    "fifth": 4,
}


_ACTIVE_REF_WORDS = {
    "this",
    "this one",
    "this product",
    "this item",
    "that",
    "that one",
    "that product",
    "that item",
    "it",
    "the item",
    "the product",
    "current",
    "current product",
    "last",
    "last one",
    "last item",
    "same",
    "same one",
}


def _resolve_ordinal_identifier(
    raw_identifier: str,
    context: ShoppingVoiceSessionContext | None,
    *,
    prefer_cart: bool = False,
) -> str:
    if context is None:
        return raw_identifier
    low = raw_identifier.strip().lower()
    if low in _ACTIVE_REF_WORDS:
        if prefer_cart:
            if (
                context.last_cart_product_id
                and context.last_cart_product_id in context.last_cart_product_ids
            ):
                return context.last_cart_product_id
            if context.last_cart_product_ids:
                return context.last_cart_product_ids[-1]
            if context.active_product_id:
                return context.active_product_id
        else:
            if context.active_product_id:
                return context.active_product_id
            if context.last_listed_product_ids:
                return context.last_listed_product_ids[0]
            if context.last_cart_product_ids:
                return context.last_cart_product_ids[-1]
    pool = (
        context.last_cart_product_ids
        if prefer_cart and context.last_cart_product_ids
        else context.last_listed_product_ids
    )
    if pool and low in _ORDINAL_MAP:
        idx = _ORDINAL_MAP[low]
        if 0 <= idx < len(pool):
            return pool[idx]
    return raw_identifier


def _sync_cart_context(context: ShoppingVoiceSessionContext | None, cart: dict[str, Any] | None) -> None:
    if context is not None and isinstance(cart, dict):
        context.last_cart_product_ids = [
            str(it["product_id"]) for it in cart.get("items", []) if isinstance(it, dict) and it.get("product_id")
        ]


@lru_cache(maxsize=1)
def _cached_shopping_tools_tuple() -> tuple[types.Tool, ...]:
    return (
        types.Tool(
            function_declarations=[
                types.FunctionDeclaration(
                    name="search_products",
                    description=(
                        "Search the real 100-item catalog by natural query, category, subcategory, max price (INR), "
                        "minimum rating, brand, or features. Always call this when a customer searches or sets a budget."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "query": types.Schema(type=types.Type.STRING, description="Keywords like headphones, laptop, shirt, dress, sofa."),
                            "category": types.Schema(type=types.Type.STRING, description="Electronics, Men's Shirts, Women's Dresses, Kids Clothing, Home & Living."),
                            "subcategory": types.Schema(type=types.Type.STRING, description="Optional subcategory like Laptops, Headphones & Audio, Footwear."),
                            "max_price": types.Schema(type=types.Type.NUMBER, description="Maximum budget in Indian Rupees."),
                            "min_price": types.Schema(type=types.Type.NUMBER, description="Minimum budget in Indian Rupees."),
                            "min_rating": types.Schema(type=types.Type.NUMBER, description="Minimum star rating (0 to 5)."),
                            "brand": types.Schema(type=types.Type.STRING, description="Optional brand filter."),
                            "feature_keywords": types.Schema(type=types.Type.STRING, description="Specific requirements like programming, ANC, cotton, wireless, kitchen."),
                            "size": types.Schema(type=types.Type.STRING, description="Optional garment size filter like S, M, L, XL, or 4-5Y."),
                            "color": types.Schema(type=types.Type.STRING, description="Optional colour filter like Red, Blue, Black, Emerald."),
                            "age_group": types.Schema(type=types.Type.STRING, description="Optional child age filter like 5-year-old or 4-5Y."),
                            "material": types.Schema(type=types.Type.STRING, description="Optional material/fabric filter like cotton, linen, ceramic, stainless steel."),
                            "sort": types.Schema(type=types.Type.STRING, description="relevance, price_asc, price_desc, rating, discount."),
                            "limit": types.Schema(type=types.Type.INTEGER, description="Max results to return (1-20)."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_product_details",
                    description="Get complete specifications, INR price, sizes, simulated stock, and top reviews for a product ID, ordinal ('second'), or title.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID like elec-14, ordinal like 'second', or exact/partial title."),
                        },
                        required=["product_id_or_title"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="compare_products",
                    description="Compare 2 to 4 products side by side on price, savings, ratings, specs, and simulated stock.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_ids_or_names": types.Schema(
                                type=types.Type.ARRAY,
                                items=types.Schema(type=types.Type.STRING),
                                description="List of 2 to 4 product IDs, titles, or ordinals ('first', 'second').",
                            ),
                        },
                        required=["product_ids_or_names"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_product_reviews",
                    description="Retrieve verified customer ratings and written reviews for a product.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID, ordinal, or name."),
                        },
                        required=["product_id_or_title"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="check_product_availability",
                    description="Check simulated prototype inventory availability and delivery estimate for a product and quantity.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID or title."),
                            "quantity": types.Schema(type=types.Type.INTEGER, description="Requested quantity (default 1)."),
                        },
                        required=["product_id_or_title"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_product_recommendations",
                    description="Recommend top-rated in-stock products from a customer's need description and optional budget (e.g., laptop under 60000 for programming).",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "need_description": types.Schema(type=types.Type.STRING, description="Customer need, use case, or style request."),
                            "budget": types.Schema(type=types.Type.NUMBER, description="Optional maximum price in INR."),
                            "category": types.Schema(type=types.Type.STRING, description="Optional category name."),
                            "min_rating": types.Schema(type=types.Type.NUMBER, description="Minimum rating threshold (default 4.3)."),
                            "limit": types.Schema(type=types.Type.INTEGER, description="Max recommendations (1-10)."),
                        },
                        required=["need_description"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="add_to_cart",
                    description="Add a product from any category to the customer's live shopping cart. Rejects invalid sizes/colours cleanly. Never invent prices.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID, title, or ordinal like 'second'."),
                            "quantity": types.Schema(type=types.Type.INTEGER, description="Quantity to add (default 1)."),
                            "selected_variant": types.Schema(type=types.Type.STRING, description="Size or option (e.g. M, L, UK 9, 4-5Y)."),
                            "selected_color": types.Schema(type=types.Type.STRING, description="Colour choice if specified (e.g. Red, Sky Blue)."),
                        },
                        required=["product_id_or_title"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="remove_from_cart",
                    description="Remove a product from the customer's shopping cart.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID or title to remove."),
                            "selected_variant": types.Schema(type=types.Type.STRING, description="Optional variant/size to remove."),
                            "selected_color": types.Schema(type=types.Type.STRING, description="Optional colour to remove."),
                        },
                        required=["product_id_or_title"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="update_cart_quantity",
                    description="Change the quantity of an item already in the cart (0 removes the item).",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID or title."),
                            "quantity": types.Schema(type=types.Type.INTEGER, description="New quantity (0 removes item)."),
                            "selected_variant": types.Schema(type=types.Type.STRING, description="Optional size/variant."),
                            "selected_color": types.Schema(type=types.Type.STRING, description="Optional colour."),
                        },
                        required=["product_id_or_title", "quantity"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="update_cart_variant",
                    description="Change the selected size and/or colour of an existing item in the shopping cart (e.g., change shirt size to large).",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID or title already in cart."),
                            "new_size": types.Schema(type=types.Type.STRING, description="New size/variant (e.g., large, L, M, XL)."),
                            "new_color": types.Schema(type=types.Type.STRING, description="New colour if requested."),
                            "current_variant": types.Schema(type=types.Type.STRING, description="Optional current size if multiple exist."),
                        },
                        required=["product_id_or_title"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_cart_summary",
                    description="Read the current shopping cart items, authoritative INR subtotal, delivery fee, and final total.",
                    parameters=types.Schema(type=types.Type.OBJECT, properties={}),
                ),
                types.FunctionDeclaration(
                    name="validate_checkout",
                    description=(
                        "Validate the shopping cart, check simulated stock, and prepare a demo checkout summary. "
                        "Always read back every item, quantity, price, final total, mobile number, and delivery address and ask the customer "
                        "for explicit spoken confirmation before calling create_order."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "customer_name": types.Schema(type=types.Type.STRING, description="Optional delivery recipient name override."),
                            "customer_phone": types.Schema(type=types.Type.STRING, description="Optional demo mobile number override."),
                            "delivery_address": types.Schema(type=types.Type.STRING, description="Optional delivery address override."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="create_order",
                    description=(
                        "Place a simulated demo order ONLY AFTER the customer gave clear explicit affirmative confirmation "
                        "('Yes, confirm', etc.) following the latest validate_checkout read-back. Pass expected_cart_version from the latest summary. "
                        "Set cancel_requested=true if the customer says No or cancels."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "checkout_id": types.Schema(type=types.Type.STRING, description="Checkout ID from latest validate_checkout."),
                            "confirmed": types.Schema(type=types.Type.BOOLEAN, description="MUST be true ONLY when customer explicitly confirmed the latest cart."),
                            "cancel_requested": types.Schema(type=types.Type.BOOLEAN, description="Set true if customer said no / cancelled checkout."),
                            "expected_cart_version": types.Schema(type=types.Type.INTEGER, description="Cart version from latest validate_checkout or cart summary to prevent stale confirmation."),
                            "language_used": types.Schema(type=types.Type.STRING, description="Language of the conversation (English, Telugu, Hindi, Kannada, Tamil)."),
                        },
                        required=["confirmed"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="get_order_status",
                    description="Track simulated demo orders or check historical Olist archive orders by order code.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "order_code": types.Schema(type=types.Type.STRING, description="Optional demo order code like DEMO-ORD-XXXX or Olist ID."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="remember_shopping_preference",
                    description="Remember customer preferences (colour, budget INR, size, category) within this current shopping session only.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "preferred_color": types.Schema(type=types.Type.STRING, description="Customer colour preference like Black, Blue, Red."),
                            "preferred_budget": types.Schema(type=types.Type.NUMBER, description="Preferred maximum budget in INR."),
                            "preferred_size": types.Schema(type=types.Type.STRING, description="Preferred garment size like M, L, UK 9."),
                            "preferred_category": types.Schema(type=types.Type.STRING, description="Preferred department like Electronics or Men's Shirts."),
                            "clear_preferences": types.Schema(type=types.Type.BOOLEAN, description="Set true to reset session preferences."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="find_similar_or_cheaper_products",
                    description="Find similar, cheaper, cheapest, or higher-rated alternatives for the current/discussed product or category.",
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID, 'this', ordinal ('first'), or title."),
                            "mode": types.Schema(type=types.Type.STRING, description="similar, cheaper, cheapest, or better_rated."),
                            "category": types.Schema(type=types.Type.STRING, description="Optional category filter."),
                            "max_price": types.Schema(type=types.Type.NUMBER, description="Optional INR budget ceiling."),
                            "color": types.Schema(type=types.Type.STRING, description="Optional colour filter."),
                            "limit": types.Schema(type=types.Type.INTEGER, description="Max items (1-10)."),
                        },
                    ),
                ),
                types.FunctionDeclaration(
                    name="set_conversation_language",
                    description=(
                        "Switch and lock the active conversation language ONLY when the customer explicitly requests another language "
                        "(e.g. 'Switch to Hindi', 'Speak in Telugu') or speaks a clear full request in another supported language."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "language": types.Schema(
                                type=types.Type.STRING,
                                description="Must be one of: English, Telugu, Hindi, Kannada, Tamil.",
                            ),
                            "reason": types.Schema(
                                type=types.Type.STRING,
                                description="Why the language switch occurred (e.g. explicit customer request).",
                            ),
                        },
                        required=["language"],
                    ),
                ),
                types.FunctionDeclaration(
                    name="control_product_view",
                    description=(
                        "Control product 3D viewer, image gallery, colour preview, or open shopping cart live in the UI. "
                        "Actions: open, open_3d, photos, rotate, stop_rotate, angle_front, angle_side, angle_back, angle_top, "
                        "zoom_in, zoom_out, reset_view, next_color, select_color, open_cart."
                    ),
                    parameters=types.Schema(
                        type=types.Type.OBJECT,
                        properties={
                            "action": types.Schema(
                                type=types.Type.STRING,
                                description="open, open_3d, photos, rotate, stop_rotate, angle_front, angle_side, angle_back, angle_top, zoom_in, zoom_out, reset_view, next_color, select_color, open_cart.",
                            ),
                            "product_id_or_title": types.Schema(type=types.Type.STRING, description="Product ID, 'this', ordinal ('second'), or title."),
                            "color": types.Schema(type=types.Type.STRING, description="Optional colour to preview when action is select_color."),
                        },
                        required=["action"],
                    ),
                ),
            ]
        ),
    )


def get_shopping_live_tool_declarations() -> list[types.Tool]:
    """Return cached Gemini Live Tool schema containing all registered shopping functions."""
    return list(_cached_shopping_tools_tuple())


def execute_shopping_voice_tool(
    tool_name: str,
    raw_args: dict[str, Any] | None,
    *,
    db_path: Path | str | None = None,
    context: ShoppingVoiceSessionContext | None = None,
) -> ShoppingToolOutcome:
    """Validate and execute one of the 13 registered shopping tools against commerce.db."""
    if tool_name not in ALLOWED_SHOPPING_TOOL_NAMES:
        return ShoppingToolOutcome(
            tool_name=tool_name or "unknown",
            status="error",
            found=False,
            summary=f"Unauthorized tool '{tool_name}'. Only registered VoiceOps shopping functions are allowed.",
            payload={"error": f"Tool '{tool_name}' is not registered."},
        )

    args = dict(raw_args) if isinstance(raw_args, dict) else {}
    session_id = context.session_id if context else "default"

    try:
        if tool_name == "remember_shopping_preference":
            parsed = RememberPreferenceArgs(**args)
            if context is not None:
                if parsed.clear_preferences:
                    context.preferred_color = None
                    context.preferred_budget = None
                    context.preferred_size = None
                    context.preferred_category = None
                else:
                    if parsed.preferred_color is not None:
                        context.preferred_color = parsed.preferred_color
                    if parsed.preferred_budget is not None:
                        context.preferred_budget = float(parsed.preferred_budget)
                    if parsed.preferred_size is not None:
                        context.preferred_size = parsed.preferred_size
                    if parsed.preferred_category is not None:
                        context.preferred_category = parsed.preferred_category
                prefs = context.preferences_dict()
            else:
                prefs = {
                    "preferred_color": parsed.preferred_color,
                    "preferred_budget": parsed.preferred_budget,
                    "preferred_size": parsed.preferred_size,
                    "preferred_category": parsed.preferred_category,
                    "scope": "Current shopping session only",
                }
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed",
                found=True,
                summary="Updated session shopping preferences (applies to this session only).",
                payload={"preferences": prefs},
                ui_event={"kind": "preferences_updated", "preferences": prefs},
            )

        if tool_name == "set_conversation_language":
            parsed = SetLanguageArgs(**args)
            canonical = next(
                (lang for lang in SUPPORTED_CONVERSATION_LANGUAGES if lang.lower() == parsed.language.lower()),
                None,
            )
            if canonical is None:
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="error",
                    found=False,
                    summary=f"Unsupported language '{parsed.language}'. Supported languages are English, Telugu, Hindi, Kannada, and Tamil.",
                    payload={"error": f"Unsupported language '{parsed.language}'."},
                )
            previous_lang = context.language if context else "English"
            if context is not None:
                context.language = canonical
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed",
                found=True,
                summary=f"Conversation language locked to {canonical}.",
                insight=f"Respond strictly in natural {canonical} from now on.",
                payload={
                    "previous_language": previous_lang,
                    "active_language": canonical,
                    "reason": parsed.reason or "customer_request",
                },
                ui_event={
                    "kind": "language_changed",
                    "language": canonical,
                    "source": "voice_tool",
                },
            )

        # Read-only tools enforce PRAGMA query_only = ON
        if tool_name == "search_products":
            parsed = SearchProductsArgs(**args)
            effective_color = parsed.color or (context.preferred_color if context and parsed.query is None and not parsed.color else None)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.search_products(
                    conn,
                    query=parsed.query,
                    category=parsed.category,
                    subcategory=parsed.subcategory,
                    max_price=parsed.max_price,
                    min_price=parsed.min_price,
                    min_rating=parsed.min_rating,
                    brand=parsed.brand,
                    feature_keywords=parsed.feature_keywords,
                    size=parsed.size,
                    color=effective_color or parsed.color,
                    age_group=parsed.age_group,
                    material=parsed.material,
                    sort=parsed.sort,
                    limit=parsed.limit,
                )
            finally:
                conn.close()
            alts = res.get("alternatives") or []
            display_items = res["items"] if res["total"] > 0 else alts
            if context is not None and display_items:
                context.last_listed_product_ids = [i["id"] for i in display_items]
                if len(display_items) == 1:
                    context.active_product_id = display_items[0]["id"]
            if context is not None:
                res["session_preferences"] = context.preferences_dict()
            found = res["total"] > 0
            summary = (
                f"Found {res['total']} matching product(s) in catalog."
                if found
                else (
                    f"No exact match found; retrieved {len(alts)} closest real alternative(s)."
                    if alts
                    else "No matching products found in catalog."
                )
            )
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=summary,
                insight="Show top matches concisely with exact INR prices and ratings." if found else "Explain honestly no exact match exists and share closest alternatives.",
                payload=res,
                metrics={"matches": res["total"], "shown": len(res["items"])},
                ui_event=(
                    {
                        "kind": "products_list",
                        "title": "Matching Products" if found else "Closest Catalog Alternatives",
                        "items": display_items,
                        "highlighted_product_id": display_items[0]["id"],
                        "display_mode": "detail" if found and len(display_items) == 1 else "list",
                    }
                    if display_items
                    else None
                ),
            )

        if tool_name == "get_product_recommendations":
            parsed = RecommendProductsArgs(**args)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.get_product_recommendations(
                    conn,
                    need_description=parsed.need_description,
                    budget=parsed.budget,
                    category=parsed.category,
                    min_rating=parsed.min_rating,
                    limit=parsed.limit,
                )
            finally:
                conn.close()
            if context is not None and res["recommendations"]:
                context.last_listed_product_ids = [i["id"] for i in res["recommendations"]]
            found = res["recommended_count"] > 0
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=f"Recommended {res['recommended_count']} in-stock product(s) for '{parsed.need_description}'.",
                payload=res,
                metrics={"recommended": res["recommended_count"]},
                ui_event={"kind": "products_list", "title": "AI Recommendations", "items": res["recommendations"]},
            )

        if tool_name == "find_similar_or_cheaper_products":
            parsed = SimilarProductsArgs(**args)
            ref_ident = _resolve_ordinal_identifier(parsed.product_id_or_title or "this", context)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.find_similar_or_cheaper_products(
                    conn,
                    product_id_or_title=ref_ident if ref_ident and ref_ident != "this" else None,
                    mode=parsed.mode,
                    category=parsed.category or (context.preferred_category if context else None),
                    max_price=parsed.max_price or (context.preferred_budget if context else None),
                    color=parsed.color or (context.preferred_color if context else None),
                    limit=parsed.limit,
                )
            finally:
                conn.close()
            if context is not None and res.get("items"):
                context.last_listed_product_ids = [i["id"] for i in res["items"]]
            found = bool(res.get("found"))
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=res["message"],
                payload=res,
                metrics={"count": res.get("count", 0)},
                ui_event={"kind": "products_list", "title": f"{parsed.mode.replace('_', ' ').title()} Options", "items": res.get("items", [])} if found else None,
            )

        if tool_name == "control_product_view":
            parsed = ControlProductViewArgs(**args)
            clean_action = parsed.action.strip().lower()
            if clean_action == "open_cart":
                conn = get_readonly_commerce_connection(db_path)
                try:
                    cart = shopping_service.get_cart_summary(conn, session_id=session_id)
                finally:
                    conn.close()
                _sync_cart_context(context, cart)
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed",
                    found=True,
                    summary=f"Opened shopping cart with {cart['item_count']} item(s), total ₹{cart['total_amount']:,.0f}.",
                    payload={"action": "open_cart", "cart": cart},
                    ui_event={"kind": "viewer_control", "action": "open_cart", "cart": cart},
                )

            resolved_id = _resolve_ordinal_identifier(parsed.product_id_or_title or "this", context)
            conn = get_readonly_commerce_connection(db_path)
            try:
                detail = shopping_service.get_product_details(conn, resolved_id)
            finally:
                conn.close()
            if not detail.get("found"):
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="not_found",
                    found=False,
                    summary=detail.get("message", "No product selected to inspect."),
                    payload=detail,
                )
            product = detail["product"]
            if context is not None:
                context.active_product_id = product["id"]
            has_3d = bool(product.get("model_3d_url"))
            chosen_color = parsed.color
            colors = product.get("colors") or []
            if clean_action == "next_color" and colors:
                chosen_color = colors[1] if len(colors) > 1 else colors[0]
            elif chosen_color and colors:
                matched_col = next((c for c in colors if chosen_color.lower() in c.lower()), None)
                chosen_color = matched_col or chosen_color

            summary = f"Showing {product['title']}."
            if clean_action in ("open_3d", "rotate", "angle_front", "angle_side", "angle_back", "angle_top"):
                if has_3d:
                    summary = f"Interactive 3D view active for {product['title']} ({clean_action.replace('_', ' ')})."
                else:
                    summary = (
                        f"A 3D model is not available for {product['title']}; "
                        "opened the high-resolution zoomable photo gallery instead."
                    )
            elif chosen_color:
                summary = f"Previewing {product['title']} in {chosen_color}."

            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed",
                found=True,
                summary=summary,
                payload={
                    "action": clean_action,
                    "product": product,
                    "reviews": detail.get("reviews", []),
                    "model_3d_available": has_3d,
                    "selected_color": chosen_color,
                },
                ui_event={
                    "kind": "viewer_control",
                    "action": clean_action,
                    "product": product,
                    "reviews": detail.get("reviews", []),
                    "model_3d_available": has_3d,
                    "selected_color": chosen_color,
                },
            )

        if tool_name == "get_product_details":
            parsed = ProductIdentifierArgs(**args)
            resolved_id = _resolve_ordinal_identifier(parsed.product_id_or_title, context)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.get_product_details(conn, resolved_id)
            finally:
                conn.close()
            found = bool(res.get("found"))
            product = res.get("product")
            if context is not None and found and product:
                context.active_product_id = product["id"]
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=(
                    f"{product['title']} — ₹{int(product['price']):,}, rating {product['rating']}/5."
                    if found and product
                    else res.get("message", "Product not found.")
                ),
                payload=res,
                ui_event={"kind": "product_detail", "product": product, "reviews": res.get("reviews", [])} if found and product else None,
            )

        if tool_name == "compare_products":
            parsed = CompareProductsArgs(**args)
            resolved_list = [_resolve_ordinal_identifier(item, context) for item in parsed.product_ids_or_names]
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.compare_products(conn, resolved_list)
            finally:
                conn.close()
            found = bool(res.get("found"))
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=(
                    f"Compared {res['compared_count']} products."
                    if found
                    else res.get("message", "Could not compare specified products.")
                ),
                payload=res,
                metrics={"compared": len(res.get("products", []))},
                ui_event={"kind": "product_comparison", "products": res.get("products", []), "highlights": res.get("highlights")} if found else None,
            )

        if tool_name == "get_product_reviews":
            parsed = ProductIdentifierArgs(**args)
            resolved_id = _resolve_ordinal_identifier(parsed.product_id_or_title, context)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.get_product_reviews(conn, resolved_id)
            finally:
                conn.close()
            found = bool(res.get("found"))
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=(
                    f"{res['product_title']}: {res['average_rating']}/5 ({res['total_reviews_badge']} reviews)."
                    if found
                    else res.get("message", "No reviews found.")
                ),
                payload=res,
            )

        if tool_name == "check_product_availability":
            parsed = CheckAvailabilityArgs(**args)
            resolved_id = _resolve_ordinal_identifier(parsed.product_id_or_title, context)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.check_product_availability(
                    conn, resolved_id, quantity=parsed.quantity
                )
            finally:
                conn.close()
            found = bool(res.get("found"))
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=res["message"],
                payload=res,
            )

        if tool_name == "get_cart_summary":
            EmptyCartSummaryArgs(**args)
            conn = get_readonly_commerce_connection(db_path)
            try:
                cart = shopping_service.get_cart_summary(conn, session_id=session_id)
            finally:
                conn.close()
            _sync_cart_context(context, cart)
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed",
                found=True,
                summary=f"Cart has {cart['item_count']} item(s), total ₹{cart['total_amount']:,.0f}.",
                payload=cart,
                metrics={"items": cart["item_count"], "total_inr": cart["total_amount"]},
                ui_event={"kind": "cart_updated", "cart": cart},
            )

        if tool_name == "get_order_status":
            parsed = GetOrderStatusArgs(**args)
            conn = get_readonly_commerce_connection(db_path)
            try:
                res = shopping_service.get_order_status(
                    conn, order_code=parsed.order_code, session_id=session_id
                )
            finally:
                conn.close()
            found = bool(res.get("found"))
            return ShoppingToolOutcome(
                tool_name=tool_name,
                status="completed" if found else "not_found",
                found=found,
                summary=res["message"],
                payload=res,
                ui_event={"kind": "order_status", "data": res} if found else None,
            )

        # State-mutating Cart / Checkout / Demo Order tools
        conn = get_commerce_connection(db_path)
        try:
            active_lang = context.language if context else "English"
            if tool_name == "add_to_cart":
                parsed = AddToCartArgs(**args)
                resolved_id = _resolve_ordinal_identifier(parsed.product_id_or_title, context)
                res = shopping_service.add_to_cart(
                    conn,
                    session_id=session_id,
                    product_id_or_title=resolved_id,
                    quantity=parsed.quantity,
                    selected_variant=parsed.selected_variant,
                    selected_color=parsed.selected_color,
                    actor="voice_assistant",
                )
                ok = bool(res["success"])
                _sync_cart_context(context, res.get("cart"))
                if context is not None and ok and res.get("added_product"):
                    context.active_product_id = res["added_product"]["id"]
                    context.last_cart_product_id = res["added_product"]["id"]
                    context.last_checkout_id = None
                cart_data = res["cart"]
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed" if ok else "not_found",
                    found=ok,
                    summary=res["message"],
                    insight=(
                        f"Cart v{cart_data.get('cart_version', 0)} updated to {cart_data['item_count']} item(s), "
                        f"total ₹{cart_data['total_amount']:,.0f}. Read back updated cart in {active_lang}."
                        if ok
                        else res["message"]
                    ),
                    payload=res,
                    metrics={
                        "cart_items": cart_data["item_count"],
                        "total_inr": cart_data["total_amount"],
                        "cart_version": cart_data.get("cart_version", 0),
                    },
                    ui_event={"kind": "cart_updated", "cart": cart_data},
                )

            if tool_name == "remove_from_cart":
                parsed = RemoveFromCartArgs(**args)
                resolved_id = _resolve_ordinal_identifier(
                    parsed.product_id_or_title, context, prefer_cart=True
                )
                res = shopping_service.remove_from_cart(
                    conn,
                    session_id=session_id,
                    product_id_or_title=resolved_id,
                    selected_variant=parsed.selected_variant,
                    selected_color=parsed.selected_color,
                    actor="voice_assistant",
                )
                ok = bool(res["success"])
                _sync_cart_context(context, res.get("cart"))
                if context is not None and ok:
                    context.last_checkout_id = None
                    if not res["cart"].get("items"):
                        context.last_cart_product_id = None
                cart_data = res["cart"]
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed" if ok else "not_found",
                    found=ok,
                    summary=res["message"],
                    insight=(
                        f"Cart v{cart_data.get('cart_version', 0)} now has {cart_data['item_count']} item(s), "
                        f"total ₹{cart_data['total_amount']:,.0f}. Fresh confirmation required before ordering."
                        if ok
                        else res["message"]
                    ),
                    payload=res,
                    metrics={
                        "cart_items": cart_data["item_count"],
                        "total_inr": cart_data["total_amount"],
                        "cart_version": cart_data.get("cart_version", 0),
                    },
                    ui_event={"kind": "cart_updated", "cart": cart_data},
                )

            if tool_name == "update_cart_quantity":
                parsed = UpdateCartQtyArgs(**args)
                resolved_id = _resolve_ordinal_identifier(
                    parsed.product_id_or_title, context, prefer_cart=True
                )
                res = shopping_service.update_cart_quantity(
                    conn,
                    session_id=session_id,
                    product_id_or_title=resolved_id,
                    quantity=parsed.quantity,
                    selected_variant=parsed.selected_variant,
                    selected_color=parsed.selected_color,
                    actor="voice_assistant",
                )
                ok = bool(res["success"])
                _sync_cart_context(context, res.get("cart"))
                if context is not None and ok:
                    context.last_checkout_id = None
                    if res.get("updated_product"):
                        context.active_product_id = res["updated_product"]["id"]
                        context.last_cart_product_id = res["updated_product"]["id"]
                    elif not res["cart"].get("items"):
                        context.last_cart_product_id = None
                cart_data = res["cart"]
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed" if ok else "not_found",
                    found=ok,
                    summary=res["message"],
                    insight=(
                        f"Cart v{cart_data.get('cart_version', 0)} updated: {cart_data['item_count']} unit(s), "
                        f"total ₹{cart_data['total_amount']:,.0f}. Any previous confirmation is invalidated; "
                        f"read back the revised cart summary in {active_lang} and request fresh confirmation via validate_checkout."
                        if ok
                        else res["message"]
                    ),
                    payload=res,
                    metrics={
                        "cart_items": cart_data["item_count"],
                        "total_inr": cart_data["total_amount"],
                        "cart_version": cart_data.get("cart_version", 0),
                    },
                    ui_event={"kind": "cart_updated", "cart": cart_data},
                )

            if tool_name == "update_cart_variant":
                parsed = UpdateCartVariantArgs(**args)
                resolved_id = _resolve_ordinal_identifier(
                    parsed.product_id_or_title, context, prefer_cart=True
                )
                res = shopping_service.update_cart_variant(
                    conn,
                    session_id=session_id,
                    product_id_or_title=resolved_id,
                    new_size=parsed.new_size,
                    new_color=parsed.new_color,
                    current_variant=parsed.current_variant,
                    current_color=parsed.current_color,
                    actor="voice_assistant",
                )
                ok = bool(res["success"])
                _sync_cart_context(context, res.get("cart"))
                if context is not None and ok:
                    context.last_checkout_id = None
                    if res.get("updated_product"):
                        context.active_product_id = res["updated_product"]["id"]
                        context.last_cart_product_id = res["updated_product"]["id"]
                cart_data = res["cart"]
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed" if ok else "error",
                    found=ok,
                    summary=res["message"],
                    insight=(
                        f"Cart v{cart_data.get('cart_version', 0)} option updated; read back updated summary in {active_lang} and ask fresh confirmation."
                        if ok
                        else res["message"]
                    ),
                    payload=res,
                    metrics={
                        "cart_items": cart_data["item_count"],
                        "total_inr": cart_data["total_amount"],
                        "cart_version": cart_data.get("cart_version", 0),
                    },
                    ui_event={"kind": "cart_updated", "cart": cart_data},
                )

            if tool_name == "validate_checkout":
                parsed = ValidateCheckoutArgs(**args)
                res = shopping_service.validate_checkout(
                    conn,
                    session_id=session_id,
                    customer_name=parsed.customer_name,
                    customer_phone=parsed.customer_phone,
                    delivery_address=parsed.delivery_address,
                    actor="voice_assistant",
                )
                ok = bool(res["valid"])
                if context is not None and ok:
                    context.last_checkout_id = res["checkout_id"]
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed" if ok else "error",
                    found=ok,
                    summary=res["message"],
                    insight=(
                        f"Read back items, quantities, total INR, and delivery address clearly in {active_lang}, "
                        "then ask customer for explicit confirmation."
                    ),
                    payload=res,
                    metrics={
                        "total_inr": res.get("total_amount", 0),
                        "cart_version": res.get("cart_version", 0),
                    } if ok else {},
                    ui_event={"kind": "checkout_pending", "checkout": res} if ok else None,
                )

            if tool_name == "create_order":
                parsed = CreateOrderArgs(**args)
                if parsed.cancel_requested:
                    cancel_res = shopping_service.cancel_pending_checkout(
                        conn,
                        session_id=session_id,
                        checkout_id=parsed.checkout_id,
                        actor="voice_assistant",
                        reason="Customer said No / cancelled during voice confirmation",
                    )
                    if context is not None:
                        context.last_checkout_id = None
                    return ShoppingToolOutcome(
                        tool_name=tool_name,
                        status="completed",
                        found=False,
                        summary=cancel_res["message"],
                        payload=cancel_res,
                        ui_event={"kind": "checkout_cancelled", "cart": cancel_res["cart"]},
                    )

                res = shopping_service.create_order(
                    conn,
                    session_id=session_id,
                    checkout_id=parsed.checkout_id,
                    confirmed=parsed.confirmed,
                    expected_cart_version=parsed.expected_cart_version,
                    language_used=parsed.language_used or active_lang,
                    actor="voice_assistant",
                )
                created = bool(res.get("order_created"))
                if created:
                    _sync_cart_context(context, res.get("cart"))
                    if context is not None:
                        context.last_checkout_id = None
                        context.last_cart_product_id = None
                return ShoppingToolOutcome(
                    tool_name=tool_name,
                    status="completed" if created else "error",
                    found=created,
                    summary=res["message"],
                    payload=res,
                    metrics={"total_inr": res["order"]["total_amount"]} if created and res.get("order") else {},
                    ui_event=(
                        {"kind": "order_created", "order": res["order"], "cart": res.get("cart")}
                        if created
                        else None
                    ),
                )
        finally:
            conn.close()

    except Exception as exc:
        return ShoppingToolOutcome(
            tool_name=tool_name,
            status="error",
            found=False,
            summary=f"Invalid tool arguments: {exc}",
            payload={"error": str(exc)},
        )

    return ShoppingToolOutcome(
        tool_name=tool_name,
        status="error",
        found=False,
        summary="Unsupported tool request.",
        payload={"error": "Unsupported tool request."},
    )
