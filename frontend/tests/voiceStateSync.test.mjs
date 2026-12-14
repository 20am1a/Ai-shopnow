import assert from "node:assert/strict";
import test from "node:test";

import {
  getOutputGainTarget,
} from "../src/audio/voiceAudio.ts";
import {
  deriveVoiceDisplayAction,
  getReconnectDelayMs,
  getVoiceConnectRetryDelayMs,
  isCheckoutValidForCart,
  reconcileCartState,
  shouldTriggerProductScroll,
} from "../src/utils/voiceStateSync.ts";

const sampleProduct = {
  id: "elec-01",
  title: "NovaBook Air 14",
  brand: "NovaTech",
  department: "Electronics",
  category: "Electronics",
  subcategory: "Laptops",
  olist_category: "computers",
  price: 54990,
  mrp: 69990,
  discount_percent: 21,
  rating: 4.8,
  review_count: 142,
  sizes: ["Standard"],
  tag: "Top Pick",
  fabric_or_spec: "16GB RAM · 512GB SSD",
  delivery_note: "Free 2-day demo delivery",
  description: "Lightweight programming laptop",
  image_url: "/products/elec-01.jpg",
  simulated_stock_qty: 12,
  reorder_level: 4,
  in_stock: true,
  low_stock: false,
  is_simulated_stock: true,
};

test("Scenario A & B: product display events trigger one smooth scroll while normal conversation does not", () => {
  // Ordinary chat / cart / language events must NOT trigger product scrolling
  assert.equal(
    deriveVoiceDisplayAction({ kind: "language_changed", language: "Hindi" }, 0),
    null,
  );
  assert.equal(
    deriveVoiceDisplayAction(
      {
        kind: "viewer_control",
        action: "open_cart",
      },
      0,
    ),
    null,
  );
  assert.equal(shouldTriggerProductScroll(0, 0), false);

  // "Show me laptops." -> products_list
  const listDisplay = deriveVoiceDisplayAction(
    {
      kind: "products_list",
      title: "Matching Products",
      items: [sampleProduct],
      highlighted_product_id: "elec-01",
    },
    0,
  );
  assert.ok(listDisplay);
  assert.equal(listDisplay.mode, "list");
  assert.equal(listDisplay.highlightedProductId, "elec-01");
  assert.equal(shouldTriggerProductScroll(listDisplay.seq, 0), true);
  // Repeating check (e.g., while AI speech chunks stream) must NOT re-scroll
  assert.equal(shouldTriggerProductScroll(listDisplay.seq, listDisplay.seq), false);

  // "Show me this product." -> product_detail
  const detailDisplay = deriveVoiceDisplayAction(
    {
      kind: "product_detail",
      product: sampleProduct,
      reviews: [],
    },
    listDisplay.seq,
  );
  assert.ok(detailDisplay);
  assert.equal(detailDisplay.mode, "detail");
  assert.equal(detailDisplay.focusProduct?.id, "elec-01");
  assert.equal(shouldTriggerProductScroll(detailDisplay.seq, listDisplay.seq), true);
  assert.equal(shouldTriggerProductScroll(detailDisplay.seq, detailDisplay.seq), false);
});

test("Scenario D & E: cart_version prevents stale React state and invalidates old confirmation", () => {
  const makeCart = (version, qty, pendingCheckout = null) => ({
    session_id: "default",
    cart_version: version,
    cart_hash: `hash-v${version}-q${qty}`,
    confirmation_valid: Boolean(pendingCheckout),
    requires_fresh_confirmation: !pendingCheckout,
    items: [
      {
        cart_item_id: 1,
        product_id: "elec-01",
        title: "NovaBook Air 14",
        brand: "NovaTech",
        category: "Electronics",
        subcategory: "Laptops",
        selected_variant: "Standard",
        quantity: qty,
        unit_price: 54990,
        mrp: 69990,
        line_total: 54990 * qty,
        image_url: "/products/elec-01.jpg",
        delivery_note: "2-day",
        simulated_stock_qty: 12,
      },
    ],
    item_count: qty,
    distinct_items: 1,
    subtotal: 54990 * qty,
    total_mrp: 69990 * qty,
    total_savings: (69990 - 54990) * qty,
    delivery_fee: 0,
    free_delivery_threshold: 999,
    total_amount: 54990 * qty,
    currency: "INR",
    stock_issues: [],
    pending_checkout: pendingCheckout,
  });

  // Step 1-2: Two laptops added (v1) + checkout validated (chk-1)
  const checkoutV1 = {
    valid: true,
    confirmation_required: true,
    is_demo: true,
    checkout_id: "CHK-V1",
    cart_version: 1,
    cart_hash: "h1",
    customer_name: "Vijay",
    delivery_address: "Bengaluru",
    estimated_delivery: "Thu",
    items: [],
    item_count: 2,
    subtotal: 109980,
    delivery_fee: 0,
    total_amount: 109980,
    message: "2 laptops",
  };
  const cartV1 = makeCart(1, 2, {
    checkout_id: "CHK-V1",
    cart_version: 1,
    cart_hash: "h1",
    total_amount: 109980,
    customer_name: "Vijay",
    delivery_address: "Bengaluru",
    status: "AWAITING_CONFIRMATION",
    created_at: "2026-12-14T00:00:00Z",
  });
  assert.equal(isCheckoutValidForCart(checkoutV1, cartV1), true);

  // Step 4-6: "Make that one" -> cart shifts to v2, qty 1 immediately
  const cartV2 = makeCart(2, 1, null);
  const reconciled = reconcileCartState(cartV1, cartV2);
  assert.equal(reconciled?.item_count, 1);
  assert.equal(reconciled?.cart_version, 2);

  // Late HTTP response carrying stale v1 (qty 2) must NEVER overwrite v2 (qty 1)
  const afterLateHttp = reconcileCartState(reconciled, cartV1);
  assert.equal(afterLateHttp?.item_count, 1);
  assert.equal(afterLateHttp?.cart_version, 2);

  // Scenario E: Old CHK-V1 confirmation is now invalid against v2 cart
  assert.equal(isCheckoutValidForCart(checkoutV1, afterLateHttp), false);

  // Fresh validation for v2 -> valid again for qty 1
  const checkoutV2 = {
    ...checkoutV1,
    checkout_id: "CHK-V2",
    cart_version: 2,
    item_count: 1,
    subtotal: 54990,
    total_amount: 54990,
    message: "1 laptop",
  };
  const cartV2Pending = makeCart(2, 1, {
    checkout_id: "CHK-V2",
    cart_version: 2,
    cart_hash: "h2",
    total_amount: 54990,
    customer_name: "Vijay",
    delivery_address: "Bengaluru",
    status: "AWAITING_CONFIRMATION",
    created_at: "2026-12-14T00:01:00Z",
  });
  assert.equal(isCheckoutValidForCart(checkoutV2, cartV2Pending), true);
});

test("Background auto-reconnect backoff stays fast and bounded during cold wake-up", () => {
  assert.equal(getReconnectDelayMs(0), 2000);
  assert.equal(getReconnectDelayMs(1), 2800);
  assert.equal(getReconnectDelayMs(2), 3920);
  assert.ok(getReconnectDelayMs(10) <= 12000);

  assert.equal(getVoiceConnectRetryDelayMs(0), 600);
  assert.equal(getVoiceConnectRetryDelayMs(1), 1200);
  assert.ok(getOutputGainTarget(true, true) > getOutputGainTarget(true, false));
  assert.ok(getOutputGainTarget(true, true) > getOutputGainTarget(false, false));
});
