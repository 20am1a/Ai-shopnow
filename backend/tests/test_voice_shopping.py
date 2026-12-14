"""End-to-end backend, API, security, and multilingual Gemini Live voice tests for customer shopping."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from app.commerce_database import get_commerce_connection, init_commerce_db
from app.config import Settings, get_settings
from app.database import init_db
from app.main import app
from app.services import live_voice_service
from app.services.voice_shopping_tools import (
    ALLOWED_SHOPPING_TOOL_NAMES,
    ShoppingVoiceSessionContext,
    execute_shopping_voice_tool,
)


def _init_isolated_dbs(tmp_path: Path) -> Settings:
    legacy_db = tmp_path / "legacy_test.db"
    commerce_db = tmp_path / "commerce_test.db"
    init_db(legacy_db)
    init_commerce_db(commerce_db)
    return replace(
        get_settings(),
        database_path=legacy_db,
        commerce_database_path=commerce_db,
        gemini_api_key="fake-voice-shopping-test-key",
        gemini_live_model="gemini-2.5-flash-native-audio-preview-12-2025",
    )


def test_catalog_seed_has_100_unique_products_20_per_section(tmp_path: Path) -> None:
    """Verify all 5 categories contain 20 genuinely non-repeated products with unique images."""
    settings = _init_isolated_dbs(tmp_path)
    conn = get_commerce_connection(settings.commerce_database_path)
    try:
        counts = conn.execute(
            "SELECT category, COUNT(*) AS cnt FROM catalog_products GROUP BY category ORDER BY category"
        ).fetchall()
        by_cat = {r["category"]: r["cnt"] for r in counts}
        assert by_cat == {
            "Electronics": 20,
            "Home & Living": 20,
            "Kids Clothing": 20,
            "Men's Shirts": 20,
            "Women's Dresses": 20,
        }
        images = [r["image_url"] for r in conn.execute("SELECT image_url FROM catalog_products").fetchall()]
        assert len(images) == 100
        assert len(set(images)) == 100
    finally:
        conn.close()


def test_smart_discovery_headphones_under_3000_and_laptop_under_60000(tmp_path: Path) -> None:
    """Verify Example 1 & programming laptop budget + feature filtering using SQLite only."""
    settings = _init_isolated_dbs(tmp_path)
    ctx = ShoppingVoiceSessionContext(session_id="discover-1")

    headphones = execute_shopping_voice_tool(
        "search_products",
        {"query": "headphones", "category": "Electronics", "max_price": 3000},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert headphones.found is True
    assert headphones.payload["total"] >= 3
    ids = [p["id"] for p in headphones.payload["items"]]
    assert "elec-14" in ids  # Studio ANC Over-Ear Bluetooth Headphones ₹2,799
    assert "elec-17" not in ids  # ₹14,999 headphones excluded by <= 3000 budget
    assert all(p["price"] <= 3000 for p in headphones.payload["items"])

    laptops = execute_shopping_voice_tool(
        "get_product_recommendations",
        {"need_description": "I need a laptop under 60,000 for programming"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert laptops.found is True
    laptop_ids = [p["id"] for p in laptops.payload["recommendations"]]
    assert "elec-01" in laptop_ids or "elec-03" in laptop_ids
    assert "elec-02" not in laptop_ids  # ₹84,990 excluded
    assert all(p["price"] <= 60000 for p in laptops.payload["recommendations"])


def test_complete_shopping_journey_confirm_vs_cancel_and_security_guards(tmp_path: Path) -> None:
    """Verify discovery -> compare -> add -> validate -> cancel -> validate -> confirm flow + safety locks."""
    settings = _init_isolated_dbs(tmp_path)
    ctx = ShoppingVoiceSessionContext(session_id="journey-1", language="English")

    # 1. Search headphones under 3,000
    search_res = execute_shopping_voice_tool(
        "search_products",
        {"query": "headphones", "max_price": 3000},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert len(ctx.last_listed_product_ids) >= 2
    second_id = ctx.last_listed_product_ids[1]

    # 2. Example 2: Compare first two products using ordinal identifiers
    cmp_res = execute_shopping_voice_tool(
        "compare_products",
        {"product_ids_or_names": ["first", "second"]},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert cmp_res.found is True
    assert cmp_res.payload["compared_count"] == 2
    assert cmp_res.ui_event is not None and cmp_res.ui_event["kind"] == "product_comparison"

    # Security: LLM cannot inject price or SQL
    injected_price = execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": second_id, "quantity": 1, "price": 1.0},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert injected_price.status == "error"
    assert "extra inputs are not permitted" in injected_price.summary.lower()

    bad_sql = execute_shopping_voice_tool(
        "execute_sql",
        {"sql": "DELETE FROM demo_orders"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert bad_sql.status == "error"

    # Insufficient stock guard (`kids-19` only has 2 simulated units)
    over_stock = execute_shopping_voice_tool(
        "check_product_availability",
        {"product_id_or_title": "kids-19", "quantity": 5},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert over_stock.found is True
    assert over_stock.payload["available"] is False

    # 3. Example 3: Add second product to cart via ordinal
    add_res = execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "second", "quantity": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert add_res.status == "completed"
    assert add_res.payload["added_product"]["id"] == second_id
    initial_stock = add_res.payload["added_product"]["simulated_stock_qty"]

    # Order cannot be created before validate_checkout
    premature = execute_shopping_voice_tool(
        "create_order",
        {"confirmed": True},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert premature.payload["order_created"] is False
    assert premature.payload["error_code"] == "NO_ACTIVE_CHECKOUT"

    # 4. Example 4: Validate checkout -> creates awaiting read-back snapshot
    val_res = execute_shopping_voice_tool(
        "validate_checkout",
        {},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert val_res.status == "completed"
    assert val_res.payload["confirmation_required"] is True
    checkout_id = val_res.payload["checkout_id"]

    # Confirm=False must NOT place an order
    unconfirmed = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": checkout_id, "confirmed": False},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert unconfirmed.payload["order_created"] is False

    # 5. Example 6: Customer says "No, cancel" -> cancels checkout, zero orders created
    cancel_res = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": checkout_id, "confirmed": False, "cancel_requested": True},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert cancel_res.payload["order_created"] is False
    assert cancel_res.payload["cancelled"] is True

    # Safety rule: Changing cart quantity invalidates old checkout ID
    val_res_2 = execute_shopping_voice_tool(
        "validate_checkout",
        {},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    stale_checkout_id = val_res_2.payload["checkout_id"]
    qty_upd = execute_shopping_voice_tool(
        "update_cart_quantity",
        {"product_id_or_title": second_id, "quantity": 2},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert qty_upd.status == "completed"
    stale_attempt = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": stale_checkout_id, "confirmed": True},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert stale_attempt.payload["order_created"] is False
    assert stale_attempt.payload["error_code"] == "NO_ACTIVE_CHECKOUT"

    # Re-validate after modification, then Example 5: "Yes, confirm"
    val_final = execute_shopping_voice_tool(
        "validate_checkout",
        {},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    final_checkout_id = val_final.payload["checkout_id"]

    confirm_res = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": final_checkout_id, "confirmed": True, "language_used": "Telugu"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert confirm_res.status == "completed"
    assert confirm_res.payload["order_created"] is True
    order_code = confirm_res.payload["order"]["order_code"]
    assert order_code.startswith("DEMO-ORD-")
    assert confirm_res.payload["order"]["language_used"] == "Telugu"
    assert confirm_res.payload["order"]["is_demo"] is True

    # Simulated stock decremented by 2 & cart cleared
    conn = get_commerce_connection(settings.commerce_database_path)
    try:
        new_stock = conn.execute(
            "SELECT simulated_stock_qty FROM catalog_products WHERE id = ?",
            (second_id,),
        ).fetchone()[0]
        assert new_stock == initial_stock - 2
        cart_rows = conn.execute(
            "SELECT COUNT(*) FROM shopping_cart WHERE session_id = ?",
            (ctx.session_id,),
        ).fetchone()[0]
        assert cart_rows == 0
    finally:
        conn.close()

    # 6. Track demo order cleanly via voice tool
    track = execute_shopping_voice_tool(
        "get_order_status",
        {"order_code": order_code},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert track.found is True
    assert track.payload["is_demo"] is True
    assert track.payload["is_historical_archive"] is False


def test_shop_rest_endpoints_end_to_end_and_admin_dashboard(tmp_path: Path) -> None:
    """Verify REST endpoints for storefront, details, cart, demo checkout, profile, and admin."""
    settings = _init_isolated_dbs(tmp_path)
    app.dependency_overrides[get_settings] = lambda: settings
    from app.commerce_database import get_commerce_db

    def _override_db():
        conn = get_commerce_connection(settings.commerce_database_path)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_commerce_db] = _override_db
    try:
        with TestClient(app) as client:
            cats = client.get("/shop/categories")
            assert cats.status_code == 200
            assert cats.json()["total_categories"] == 5

            search = client.get("/shop/products", params={"category": "Electronics", "max_price": 3000})
            assert search.status_code == 200
            assert all(i["price"] <= 3000 for i in search.json()["items"])

            detail = client.get("/shop/products/elec-14")
            assert detail.status_code == 200
            assert len(detail.json()["reviews"]) >= 1

            add = client.post(
                "/shop/cart",
                json={"session_id": "rest-user", "product_id": "elec-14", "quantity": 1},
            )
            assert add.status_code == 200
            assert add.json()["cart"]["item_count"] == 1

            bad_order = client.post(
                "/shop/orders",
                json={"session_id": "rest-user", "confirmed": False},
            )
            assert bad_order.status_code == 400

            val = client.post("/shop/checkout/validate", json={"session_id": "rest-user"})
            assert val.status_code == 200
            chk_id = val.json()["checkout_id"]

            placed = client.post(
                "/shop/orders",
                json={
                    "session_id": "rest-user",
                    "checkout_id": chk_id,
                    "confirmed": True,
                    "language_used": "Hindi",
                },
            )
            assert placed.status_code == 200
            order_code = placed.json()["order"]["order_code"]

            tracked = client.get(f"/shop/orders/{order_code}", params={"session_id": "rest-user"})
            assert tracked.status_code == 200
            assert tracked.json()["order"]["order_code"] == order_code

            admin = client.get("/shop/admin/dashboard")
            assert admin.status_code == 200
            assert admin.json()["storefront_metrics"]["demo_orders_count"] == 1

            restock = client.patch("/shop/admin/inventory/kids-19", json={"new_stock_qty": 25})
            assert restock.status_code == 200
            assert restock.json()["product"]["simulated_stock_qty"] == 25
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("language", ["English", "Telugu", "Hindi", "Kannada", "Tamil"])
def test_multilingual_voice_ws_shopping_flow_all_five_languages(
    tmp_path: Path, language: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify WebSocket shopping mode configures all 5 languages & 13 tools and emits ui_events."""
    settings = _init_isolated_dbs(tmp_path)
    monkeypatch.setattr(live_voice_service, "get_settings", lambda: settings)

    captured: dict[str, Any] = {}

    class _FakeShoppingLiveSession:
        def __init__(self) -> None:
            self.tool_responses: list[Any] = []
            self.client_contents: list[Any] = []
            self.lang_switched = asyncio.Event()
            self.turn_emitted = False

        async def send_realtime_input(self, **kwargs: Any) -> None:
            _ = kwargs

        async def send_client_content(self, **kwargs: Any) -> None:
            self.client_contents.append(kwargs)
            self.lang_switched.set()

        async def send_tool_response(self, *, function_responses: list[Any]) -> None:
            self.tool_responses.extend(function_responses)

        async def receive(self) -> AsyncIterator[Any]:
            if self.turn_emitted:
                await asyncio.sleep(0.05)
                return
            self.turn_emitted = True
            yield SimpleNamespace(
                tool_call=SimpleNamespace(
                    function_calls=[
                        SimpleNamespace(
                            id="call-search",
                            name="search_products",
                            args={"query": "headphones", "max_price": 3000},
                        )
                    ]
                ),
                tool_call_cancellation=None,
                server_content=None,
                go_away=None,
            )
            yield SimpleNamespace(
                tool_call=None,
                tool_call_cancellation=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    interim_input_transcription=None,
                    input_transcription=SimpleNamespace(text=f"Query in {language}", finished=True),
                    output_transcription=SimpleNamespace(text=f"Reply in {language}", finished=True),
                    model_turn=SimpleNamespace(parts=[SimpleNamespace(inline_data=SimpleNamespace(data=b"\x01\x02"))]),
                    turn_complete=True,
                ),
                go_away=None,
            )
            await self.lang_switched.wait()

    class _FakeClient:
        def __init__(self) -> None:
            @asynccontextmanager
            async def _connect(*, model: str, config: types.LiveConnectConfig):
                captured["model"] = model
                captured["config"] = config
                sess = _FakeShoppingLiveSession()
                captured["session"] = sess
                yield sess

            self.aio = SimpleNamespace(live=SimpleNamespace(connect=_connect))

    monkeypatch.setattr(
        live_voice_service,
        "_create_live_genai_client",
        lambda *_args, **_kwargs: _FakeClient(),
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/ws/voice?mode=shopping&language={language}&session_id=ws-{language.lower()}"
        ) as ws:
            assert ws.receive_json()["status"] == "connecting"
            assert ws.receive_json()["status"] == "connected"

            running = ws.receive_json()
            assert running["type"] == "tool_status"
            assert running["tool_name"] == "search_products"
            assert running["status"] == "running"

            done_tool = ws.receive_json()
            assert done_tool["status"] == "completed"

            ui_evt = ws.receive_json()
            assert ui_evt["type"] == "ui_event"
            assert ui_evt["event"]["kind"] == "products_list"
            assert all(i["price"] <= 3000 for i in ui_evt["event"]["items"])

            assert ws.receive_json()["type"] == "input_transcript"
            assert ws.receive_json()["type"] == "output_transcript"
            assert ws.receive_bytes() == b"\x01\x02"
            assert ws.receive_json() == {"type": "turn_complete"}

            ws.send_text(json.dumps({"type": "set_language", "language": "English"}))
            ws.send_text(json.dumps({"type": "stop"}))
            assert ws.receive_json() == {"type": "status", "status": "closed"}

    cfg = captured["config"]
    declared = {
        decl.name for tool in cfg.tools for decl in (tool.function_declarations or [])
    }
    assert declared == set(ALLOWED_SHOPPING_TOOL_NAMES)
    assert len(declared) == 18
    if language != "English":
        assert f"natural {language}" in cfg.system_instruction


def test_all_five_categories_queries_specs_and_invalid_variants(tmp_path: Path) -> None:
    """Verify multi-category discovery across Electronics, Men, Women, Kids, Home & strict variant guards."""
    settings = _init_isolated_dbs(tmp_path)
    ctx = ShoppingVoiceSessionContext(session_id="multi-cat-1")

    # 1. Electronics laptop under 60,000 + authentic specs (warranty present, fit absent)
    laptops = execute_shopping_voice_tool(
        "search_products",
        {"query": "I need a laptop under 60,000."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert laptops.found is True
    assert all(p["price"] <= 60000 and p["category"] == "Electronics" for p in laptops.payload["items"])
    assert laptops.payload["items"][0]["warranty"] is not None
    assert laptops.payload["items"][0]["fit"] is None

    # 2. Men's shirts under 1,000 (excludes sunglasses mens-20)
    shirts = execute_shopping_voice_tool(
        "search_products",
        {"query": "Show me men's shirts under 1,000."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert shirts.found is True
    shirt_ids = [p["id"] for p in shirts.payload["items"]]
    assert "mens-03" in shirt_ids and "mens-06" in shirt_ids
    assert "mens-20" not in shirt_ids
    assert shirts.payload["items"][0]["fit"] is not None

    # 3. Red dress in medium size (exact color + size + Women's Dress style)
    dresses = execute_shopping_voice_tool(
        "search_products",
        {"query": "I need a red dress in medium size."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert dresses.found is True
    dress_ids = [p["id"] for p in dresses.payload["items"]]
    assert "women-03" in dress_ids or "women-09" in dress_ids
    assert all("M" in p["sizes"] for p in dresses.payload["items"])
    assert dresses.payload["items"][0]["style"] is not None

    # 4. Clothes for a 5-year-old child (age mapping 4-5Y / 5-6Y)
    kids = execute_shopping_voice_tool(
        "search_products",
        {"query": "Find clothes for a 5-year-old child."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert kids.found is True
    assert all(p["category"] == "Kids Clothing" for p in kids.payload["items"])
    assert kids.payload["items"][0]["age_group"] is not None

    # 5. Kitchen products under 2,000 (dimensions & material present)
    kitchen = execute_shopping_voice_tool(
        "search_products",
        {"query": "Show me kitchen products under 2,000."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert kitchen.found is True
    assert all(p["price"] <= 2000 and p["category"] == "Home & Living" for p in kitchen.payload["items"])
    assert kitchen.payload["items"][0]["dimensions"] is not None
    assert kitchen.payload["items"][0]["material"] is not None

    # Invalid size & invalid colour strictly rejected
    bad_size = execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "mens-01", "quantity": 1, "selected_variant": "XXXL"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert bad_size.found is False
    assert "invalid option/size" in bad_size.summary.lower()

    bad_color = execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "mens-01", "quantity": 1, "selected_variant": "M", "selected_color": "Neon Pink"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert bad_color.found is False
    assert "invalid colour" in bad_color.summary.lower()


def test_multi_category_cart_variant_edit_phone_and_multiple_orders_persistence(tmp_path: Path) -> None:
    """Verify mixed 5-category cart, variant editing, removal, checkout mobile, and multiple orders."""
    settings = _init_isolated_dbs(tmp_path)
    ctx = ShoppingVoiceSessionContext(session_id="multi-order-cust", language="English")

    # Add items across all 5 categories
    assert execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "mens-01", "quantity": 1, "selected_variant": "M", "selected_color": "Sky Blue"},
        db_path=settings.commerce_database_path,
        context=ctx,
    ).found
    assert execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "elec-14", "quantity": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    ).found
    assert execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "women-03", "quantity": 1, "selected_variant": "M", "selected_color": "Red"},
        db_path=settings.commerce_database_path,
        context=ctx,
    ).found
    assert execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "kids-01", "quantity": 1, "selected_variant": "4-5Y"},
        db_path=settings.commerce_database_path,
        context=ctx,
    ).found
    assert execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "home-18", "quantity": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    ).found

    # Change shirt size from M to "large" (-> L)
    upd_var = execute_shopping_voice_tool(
        "update_cart_variant",
        {"product_id_or_title": "mens-01", "new_size": "large"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert upd_var.found is True
    shirt_line = next(i for i in upd_var.payload["cart"]["items"] if i["product_id"] == "mens-01")
    assert shirt_line["selected_variant"] == "L"

    # Remove headphones
    rem = execute_shopping_voice_tool(
        "remove_from_cart",
        {"product_id_or_title": "elec-14"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert rem.found is True
    assert rem.payload["cart"]["distinct_items"] == 4

    # Validate checkout with explicit mobile number + confirm Order #1
    val1 = execute_shopping_voice_tool(
        "validate_checkout",
        {"customer_phone": "+91 99887 76655", "delivery_address": "101 MG Road, Bengaluru - 560001"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert val1.found is True
    assert val1.payload["customer_phone"] == "+91 99887 76655"

    ord1 = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": val1.payload["checkout_id"], "confirmed": True, "language_used": "Hindi"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert ord1.payload["order_created"] is True
    assert ord1.payload["order"]["customer_phone"] == "+91 99887 76655"
    assert len(ord1.payload["order"]["items"]) == 4

    # Place Order #2 for the same customer
    assert execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "home-20", "quantity": 2},
        db_path=settings.commerce_database_path,
        context=ctx,
    ).found
    val2 = execute_shopping_voice_tool(
        "validate_checkout",
        {"customer_phone": "+91 99887 76655"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    ord2 = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": val2.payload["checkout_id"], "confirmed": True, "language_used": "English"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert ord2.payload["order_created"] is True

    # Verify both orders saved in SQLite cleanly with exact variants & audit logs
    conn = get_commerce_connection(settings.commerce_database_path)
    try:
        rows = conn.execute(
            "SELECT order_code FROM demo_orders WHERE session_id = ?",
            ("multi-order-cust",),
        ).fetchall()
        assert len(rows) == 2
        mens_stock = conn.execute(
            "SELECT simulated_stock_qty FROM catalog_products WHERE id = 'mens-01'"
        ).fetchone()[0]
        home20_stock = conn.execute(
            "SELECT simulated_stock_qty FROM catalog_products WHERE id = 'home-20'"
        ).fetchone()[0]
        assert mens_stock == 33  # started 34, ordered 1
        assert home20_stock == 36  # started 38, ordered 2
    finally:
        conn.close()


def test_ai_shopnow_material_search_alternatives_preferences_3d_honesty_and_cart_ordinals(
    tmp_path: Path,
) -> None:
    """Verify AI_ShopNow Phase 4: cotton+blue filter, closest alternatives, session prefs, 3D vs 2D honesty & cart removal."""
    settings = _init_isolated_dbs(tmp_path)
    ctx = ShoppingVoiceSessionContext(session_id="aishopnow-p4")

    # 1. Exact query: Men's cotton shirts under ₹1,000 in blue colour -> mens-03
    cotton_blue = execute_shopping_voice_tool(
        "search_products",
        {"query": "Show me men's cotton shirts under ₹1,000 in blue colour."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert cotton_blue.found is True
    assert any(p["id"] == "mens-03" for p in cotton_blue.payload["items"])

    # 2. Honest empty result + real closest alternatives (under ₹400 in Electronics -> 0 exact, closest returned)
    missed = execute_shopping_voice_tool(
        "search_products",
        {"category": "Electronics", "max_price": 400},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert missed.found is False
    assert missed.payload["total"] == 0
    assert len(missed.payload["alternatives"]) > 0
    assert missed.payload["alternatives_note"] is not None

    # 3. In-session preferences only (no false permanent claims)
    pref = execute_shopping_voice_tool(
        "remember_shopping_preference",
        {"preferred_color": "Black", "preferred_budget": 2000},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert pref.found is True
    assert pref.payload["preferences"]["preferred_color"] == "Black"
    assert "session only" in pref.payload["preferences"]["scope"].lower()

    # 4. 3D Model honesty check: home-01 HAS .glb, mens-01 does NOT have .glb
    lamp_3d = execute_shopping_voice_tool(
        "control_product_view",
        {"action": "open_3d", "product_id_or_title": "home-01"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert lamp_3d.found is True
    assert lamp_3d.payload["model_3d_available"] is True
    assert lamp_3d.payload["product"]["model_3d_url"] == "/models/home-01.glb"

    # Follow-up "Rotate it" resolves active_product_id cleanly
    rotate_res = execute_shopping_voice_tool(
        "control_product_view",
        {"action": "rotate", "product_id_or_title": "it"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert rotate_res.found is True
    assert rotate_res.payload["product"]["id"] == "home-01"

    shirt_3d = execute_shopping_voice_tool(
        "control_product_view",
        {"action": "open_3d", "product_id_or_title": "mens-01"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert shirt_3d.found is True
    assert shirt_3d.payload["model_3d_available"] is False
    assert "not available" in shirt_3d.summary.lower()

    # 5. Similar / cheaper alternative lookup
    cheaper = execute_shopping_voice_tool(
        "find_similar_or_cheaper_products",
        {"product_id_or_title": "elec-01", "mode": "cheaper"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert cheaper.found is True
    assert all(it["price"] < 58990 for it in cheaper.payload["items"])

    # 6. Cart ordinal removal: "Remove the second product" after viewing cart
    execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "mens-01", "selected_variant": "M", "quantity": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": "elec-14", "quantity": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    execute_shopping_voice_tool(
        "control_product_view",
        {"action": "open_cart"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    removed = execute_shopping_voice_tool(
        "remove_from_cart",
        {"product_id_or_title": "second"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert removed.found is True
    remaining_ids = [i["product_id"] for i in removed.payload["cart"]["items"]]
    assert remaining_ids == ["mens-01"]


def test_live_voice_tool_call_routes_to_postgres_when_database_url_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When DATABASE_URL is configured, live voice tools must pass db_path=None so Postgres is queried."""
    settings = replace(
        _init_isolated_dbs(tmp_path),
        database_url="postgresql://postgres.demo:pass@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres?sslmode=require",
        commerce_database_path=tmp_path / "does_not_exist_on_render.db",
        database_path=tmp_path / "does_not_exist_ops.db",
    )

    seen_db_paths: list[Any] = []

    def _fake_shopping_exec(tool_name, raw_args, *, db_path=None, context=None):
        seen_db_paths.append(("shopping", tool_name, db_path))
        return SimpleNamespace(
            tool_name=tool_name,
            status="completed",
            found=True,
            summary="Found 4 laptops",
            insight="4 laptops found",
            metrics={"matches": 4},
            payload={"items": [{"id": "elec-01"}], "total": 4},
            ui_event=None,
        )

    def _fake_legacy_exec(tool_name, raw_args, db_path=None):
        seen_db_paths.append(("legacy", tool_name, db_path))
        return SimpleNamespace(
            tool_name=tool_name,
            status="completed",
            found=True,
            summary="Legacy ok",
            insight="Legacy ok",
            metrics={},
            payload={"ok": True},
        )

    monkeypatch.setattr(live_voice_service, "execute_shopping_voice_tool", _fake_shopping_exec)
    monkeypatch.setattr(live_voice_service, "execute_voice_tool", _fake_legacy_exec)

    class _FakeWS:
        client_state = live_voice_service.WebSocketState.CONNECTED

        async def send_json(self, _data: dict[str, Any]) -> None:
            return None

    class _FakeSession:
        async def send_tool_response(self, **_kwargs: Any) -> None:
            return None

    tool_call = SimpleNamespace(
        function_calls=[
            SimpleNamespace(id="c1", name="search_products", args={"query": "laptop", "max_price": 60000})
        ]
    )

    async def _run() -> None:
        gate = asyncio.Event()
        gate.set()
        lock = asyncio.Lock()
        await live_voice_service._handle_tool_call(
            _FakeWS(),
            _FakeSession(),
            tool_call,
            settings,
            gate,
            lock,
            mode="shopping",
            shopping_context=ShoppingVoiceSessionContext(session_id="pg-test"),
        )
        legacy_call = SimpleNamespace(
            function_calls=[SimpleNamespace(id="c2", name="get_district_performance", args={})]
        )
        await live_voice_service._handle_tool_call(
            _FakeWS(),
            _FakeSession(),
            legacy_call,
            settings,
            gate,
            lock,
            mode="legacy",
        )

    asyncio.run(_run())
    assert seen_db_paths == [
        ("shopping", "search_products", None),
        ("legacy", "get_district_performance", None),
    ]


def test_default_customer_profile_is_vijay_and_upgrades_legacy_default(tmp_path: Path) -> None:
    """Verify default customer account uses Vijay and upgrades legacy default safely."""
    from app.catalog_seed import seed_catalog_data
    from app.commerce_database import get_commerce_db

    settings = _init_isolated_dbs(tmp_path)
    app.dependency_overrides[get_settings] = lambda: settings

    def _override_db():
        conn = get_commerce_connection(settings.commerce_database_path)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_commerce_db] = _override_db
    try:
        with TestClient(app) as client:
            profile_resp = client.get("/shop/profile")
            assert profile_resp.status_code == 200
            assert profile_resp.json()["full_name"] == "Vijay"

            new_session_resp = client.get("/shop/profile", params={"session_id": "fresh-user-99"})
            assert new_session_resp.status_code == 200
            assert new_session_resp.json()["full_name"] == "Vijay"

        conn = get_commerce_connection(settings.commerce_database_path)
        try:
            conn.execute(
                "UPDATE customer_profiles SET full_name = ?, email = ? WHERE session_id = 'default'",
                ("Aarav Sharma", "aarav.sharma@voiceops-demo.in"),
            )
            conn.commit()
            seed_catalog_data(conn)
            upgraded = conn.execute(
                "SELECT full_name, email FROM customer_profiles WHERE session_id = 'default'"
            ).fetchone()
            assert upgraded["full_name"] == "Vijay"
            assert upgraded["email"] == "vijay@aishopnow-demo.in"

            conn.execute(
                "UPDATE customer_profiles SET full_name = ? WHERE session_id = 'default'",
                ("Custom Shopper",),
            )
            conn.commit()
            seed_catalog_data(conn)
            preserved = conn.execute(
                "SELECT full_name FROM customer_profiles WHERE session_id = 'default'"
            ).fetchone()
            assert preserved["full_name"] == "Custom Shopper"
        finally:
            conn.close()
    finally:
        app.dependency_overrides.clear()


def test_linkedin_cart_qty_modification_sync_and_fresh_confirmation(tmp_path: Path) -> None:
    """LinkedIn feedback: 'Add two laptops' -> 'Make that one' syncs cart version & blocks stale/duplicate confirm."""
    settings = _init_isolated_dbs(tmp_path)
    ctx = ShoppingVoiceSessionContext(session_id="linkedin-sync", language="English")

    # Scenario A/B: Show laptops -> list with highlighted product; Show this product -> detail
    shown = execute_shopping_voice_tool(
        "search_products",
        {"query": "Show me laptops."},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert shown.found is True
    assert shown.ui_event is not None
    assert shown.ui_event["kind"] == "products_list"
    assert shown.ui_event["highlighted_product_id"] == shown.ui_event["items"][0]["id"]

    # Pick non-first laptop too, to verify cart-first resolution beats generic catalog sorting
    second_laptop = shown.payload["items"][1]
    ctx.active_product_id = second_laptop["id"]
    detail = execute_shopping_voice_tool(
        "get_product_details",
        {"product_id_or_title": "this"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert detail.found is True
    assert detail.ui_event is not None
    assert detail.ui_event["kind"] == "product_detail"
    assert detail.ui_event["product"]["id"] == second_laptop["id"]

    # Step 1-3: Add two laptops -> cart v1, qty 2 -> validate_checkout v1
    added = execute_shopping_voice_tool(
        "add_to_cart",
        {"product_id_or_title": second_laptop["id"], "quantity": 2},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert added.found is True
    assert added.payload["cart_version"] == 1
    assert added.payload["cart"]["item_count"] == 2
    assert added.payload["cart"]["requires_fresh_confirmation"] is True

    val_v1 = execute_shopping_voice_tool(
        "validate_checkout",
        {},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert val_v1.found is True
    chk_v1 = val_v1.payload["checkout_id"]
    assert val_v1.payload["cart_version"] == 1
    assert val_v1.payload["item_count"] == 2

    # Step 4-6: Customer says "Make that one." -> update_cart_quantity("that", 1)
    updated = execute_shopping_voice_tool(
        "update_cart_quantity",
        {"product_id_or_title": "that", "quantity": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert updated.found is True
    assert updated.payload["cart_version"] == 2
    assert updated.payload["invalidated_previous_checkout"] is True
    assert updated.payload["cart"]["cart_version"] == 2
    assert updated.payload["cart"]["item_count"] == 1
    assert updated.payload["cart"]["items"][0]["product_id"] == second_laptop["id"]
    assert updated.payload["cart"]["items"][0]["quantity"] == 1
    assert updated.payload["cart"]["pending_checkout"] is None
    assert updated.payload["cart"]["requires_fresh_confirmation"] is True
    assert "fresh confirmation" in updated.insight.lower()

    # Step 9 guard: Old checkout v1 or stale expected_cart_version=1 MUST be rejected
    stale_try = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": chk_v1, "confirmed": True, "expected_cart_version": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert stale_try.found is False
    assert stale_try.payload["order_created"] is False

    # Re-validate updated cart (v2, qty 1) -> wrong expected_cart_version must ALSO be blocked!
    val_v2 = execute_shopping_voice_tool(
        "validate_checkout",
        {},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert val_v2.found is True
    chk_v2 = val_v2.payload["checkout_id"]
    assert val_v2.payload["cart_version"] == 2
    assert val_v2.payload["item_count"] == 1
    assert val_v2.payload["total_amount"] == second_laptop["price"]

    wrong_ver_try = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": chk_v2, "confirmed": True, "expected_cart_version": 1},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert wrong_ver_try.payload["order_created"] is False
    assert wrong_ver_try.payload["error_code"] == "STALE_CART_VERSION"

    # Re-validate after stale rejection & confirm latest cart v2 -> demo order placed with qty 1
    val_v2_fresh = execute_shopping_voice_tool(
        "validate_checkout",
        {},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    chk_v2_fresh = val_v2_fresh.payload["checkout_id"]

    placed = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": chk_v2_fresh, "confirmed": True, "expected_cart_version": 2},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert placed.found is True
    assert placed.payload["order_created"] is True
    assert placed.payload["order"]["items"][0]["quantity"] == 1
    assert placed.payload["cart"]["item_count"] == 0
    assert placed.payload["cart"]["cart_version"] == 3

    # Duplicate repeated confirmation for the same checkout MUST be rejected (zero duplicate orders)
    dup_try = execute_shopping_voice_tool(
        "create_order",
        {"checkout_id": chk_v2_fresh, "confirmed": True, "expected_cart_version": 2},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert dup_try.found is False
    assert dup_try.payload["order_created"] is False
    assert dup_try.payload["error_code"] == "DUPLICATE_CONFIRMATION_BLOCKED"


def test_voice_language_stability_noise_immunity_and_explicit_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Telugu/English consistency, noise & English-loanword immunity, and explicit switch sync."""
    from app.services.live_voice_service import analyze_transcript_language_switch

    # 1. Noise / filler / short product names never switch active language
    assert analyze_transcript_language_switch("ok", "English") == (None, None)
    assert analyze_transcript_language_switch("NovaBook Pro", "English") == (None, None)
    assert analyze_transcript_language_switch("Make that one", "Telugu") == (None, None)
    assert analyze_transcript_language_switch("Yes confirm", "Hindi") == (None, None)
    assert analyze_transcript_language_switch("అ", "English") == (None, None)

    # 2. Clear full Telugu phrase switches to Telugu cleanly
    assert analyze_transcript_language_switch("నమస్కారం, నాకు ల్యాప్‌టాప్ కావాలి", "English") == (
        "Telugu",
        "detected_speech",
    )

    # 3. Explicit switch requests work regardless of previous language
    assert analyze_transcript_language_switch("Switch to Hindi.", "Telugu") == (
        "Hindi",
        "explicit_request",
    )
    assert analyze_transcript_language_switch("Speak in Kannada please", "Hindi") == (
        "Kannada",
        "explicit_request",
    )
    assert analyze_transcript_language_switch("Switch to English", "Tamil") == (
        "English",
        "explicit_request",
    )

    # 4. Registered voice tool updates context & emits language_changed event
    ctx = ShoppingVoiceSessionContext(session_id="lang-tool-test", language="English")
    settings = _init_isolated_dbs(tmp_path)
    lang_res = execute_shopping_voice_tool(
        "set_conversation_language",
        {"language": "hindi", "reason": "Customer requested Hindi"},
        db_path=settings.commerce_database_path,
        context=ctx,
    )
    assert lang_res.found is True
    assert ctx.language == "Hindi"
    assert lang_res.ui_event == {
        "kind": "language_changed",
        "language": "Hindi",
        "source": "voice_tool",
    }

    # 5. Live WebSocket propagates spoken switch -> language_changed UI event + FunctionResponse lock
    monkeypatch.setattr(live_voice_service, "get_settings", lambda: settings)

    class _FakeLangLiveSession:
        def __init__(self) -> None:
            self.tool_responses: list[Any] = []
            self.client_contents: list[Any] = []
            self.turn_num = 0
            self.tool_done = asyncio.Event()

        async def send_realtime_input(self, **kwargs: Any) -> None:
            _ = kwargs

        async def send_client_content(self, **kwargs: Any) -> None:
            self.client_contents.append(kwargs)

        async def send_tool_response(self, *, function_responses: list[Any]) -> None:
            self.tool_responses.extend(function_responses)
            self.tool_done.set()

        async def receive(self) -> AsyncIterator[Any]:
            if self.turn_num > 0:
                await asyncio.sleep(0.05)
                return
            self.turn_num += 1
            # Customer explicitly says "Switch to Hindi."
            yield SimpleNamespace(
                tool_call=None,
                tool_call_cancellation=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    interim_input_transcription=None,
                    input_transcription=SimpleNamespace(text="Switch to Hindi.", finished=True),
                    output_transcription=SimpleNamespace(text="ज़रूर, अब मैं हिंदी में बात करूंगा।", finished=True),
                    model_turn=None,
                    turn_complete=True,
                ),
                go_away=None,
            )
            # Customer follows up with mixed English shopping phrase; stays locked in Hindi!
            yield SimpleNamespace(
                tool_call=SimpleNamespace(
                    function_calls=[
                        SimpleNamespace(id="c-hindi", name="search_products", args={"query": "laptop"})
                    ]
                ),
                tool_call_cancellation=None,
                server_content=SimpleNamespace(
                    interrupted=False,
                    interim_input_transcription=None,
                    input_transcription=SimpleNamespace(text="Show laptops.", finished=True),
                    output_transcription=None,
                    model_turn=None,
                    turn_complete=False,
                ),
                go_away=None,
            )
            await self.tool_done.wait()

    class _FakeClient:
        def __init__(self) -> None:
            self.session: _FakeLangLiveSession | None = None

            @asynccontextmanager
            async def _connect(*, model: str, config: types.LiveConnectConfig):
                _ = (model, config)
                self.session = _FakeLangLiveSession()
                yield self.session

            self.aio = SimpleNamespace(live=SimpleNamespace(connect=_connect))

    fake_client = _FakeClient()
    monkeypatch.setattr(
        live_voice_service,
        "_create_live_genai_client",
        lambda *_args, **_kwargs: fake_client,
    )

    events: list[dict[str, Any]] = []
    with TestClient(app) as client:
        with client.websocket_connect("/ws/voice?mode=shopping&language=English&session_id=lang-ws") as ws:
            for _ in range(15):
                msg = ws.receive_json()
                events.append(msg)
                if msg.get("type") == "ui_event" and msg["event"].get("kind") == "products_list":
                    break
            ws.send_text(json.dumps({"type": "stop"}))

    lang_events = [
        e["event"] for e in events if e.get("type") == "ui_event" and e["event"].get("kind") == "language_changed"
    ]
    assert len(lang_events) == 1
    assert lang_events[0]["language"] == "Hindi"
    assert fake_client.session is not None
    assert fake_client.session.tool_responses[0].response["result"]["active_conversation_language"] == "Hindi"
