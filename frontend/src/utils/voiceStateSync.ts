import type {
  ShopCartSummary,
  ShopProduct,
  ShopReview,
  ShopValidateCheckoutResponse,
} from "../types/commerce";
import type { VoiceUiEvent } from "../types/voice";

export interface VoiceDisplayState {
  seq: number;
  mode: "list" | "detail" | "comparison";
  title: string;
  items: ShopProduct[];
  focusProduct?: ShopProduct;
  reviews?: ShopReview[];
  highlightedProductId: string | null;
}

/**
 * Reconcile incoming cart payloads using monotonic `cart_version` so slower HTTP
 * responses or stale WebSocket snapshots can never revert a newer quantity change.
 */
export function reconcileCartState(
  current: ShopCartSummary | null,
  incoming: ShopCartSummary | null,
): ShopCartSummary | null {
  if (!incoming) {
    return current;
  }
  if (!current) {
    return incoming;
  }

  const currentVersion = current.cart_version ?? 0;
  const incomingVersion = incoming.cart_version ?? 0;

  if (incomingVersion < currentVersion) {
    return current;
  }
  if (incomingVersion > currentVersion) {
    return incoming;
  }

  // Equal version: prefer incoming only if state actually differs in items or invalidation.
  if (
    incoming.cart_hash !== current.cart_hash ||
    incoming.item_count !== current.item_count ||
    incoming.total_amount !== current.total_amount ||
    Boolean(incoming.pending_checkout) !== Boolean(current.pending_checkout)
  ) {
    return incoming;
  }
  return current;
}

/**
 * Verify a pending checkout snapshot still matches the active cart version and totals.
 */
export function isCheckoutValidForCart(
  checkout: ShopValidateCheckoutResponse | null,
  cart: ShopCartSummary | null,
): boolean {
  if (!checkout || !cart || cart.items.length === 0) {
    return false;
  }
  if (
    typeof checkout.cart_version === "number" &&
    typeof cart.cart_version === "number" &&
    checkout.cart_version !== cart.cart_version
  ) {
    return false;
  }
  if (cart.confirmation_valid === false) {
    return false;
  }
  return (
    checkout.item_count === cart.item_count &&
    Math.abs(checkout.total_amount - cart.total_amount) < 0.01
  );
}

/**
 * Convert an incoming voice `ui_event` into a product display state ONLY for product
 * display/comparison/viewer events. Non-display events (chat, cart, language) return null
 * so ordinary conversation never triggers unexpected page scrolling.
 */
export function deriveVoiceDisplayAction(
  event: VoiceUiEvent,
  prevSeq: number,
): VoiceDisplayState | null {
  if (event.kind === "products_list") {
    if (!event.items || event.items.length === 0) {
      return null;
    }
    const focusSingle =
      event.display_mode === "detail" && event.items.length === 1
        ? event.items[0]
        : undefined;
    return {
      seq: prevSeq + 1,
      mode: focusSingle ? "detail" : "list",
      title: event.title || "Matching Products",
      items: event.items,
      focusProduct: focusSingle,
      highlightedProductId:
        event.highlighted_product_id ?? event.items[0]?.id ?? null,
    };
  }

  if (event.kind === "product_detail") {
    return {
      seq: prevSeq + 1,
      mode: "detail",
      title: event.product.title,
      items: [event.product],
      focusProduct: event.product,
      reviews: event.reviews,
      highlightedProductId: event.product.id,
    };
  }

  if (event.kind === "product_comparison") {
    if (!event.products || event.products.length === 0) {
      return null;
    }
    return {
      seq: prevSeq + 1,
      mode: "comparison",
      title: "Product Comparison",
      items: event.products,
      highlightedProductId:
        event.highlights?.best_value_id ?? event.products[0]?.id ?? null,
    };
  }

  if (event.kind === "viewer_control" && event.action !== "open_cart" && event.product) {
    return {
      seq: prevSeq + 1,
      mode: "detail",
      title: event.product.title,
      items: [event.product],
      focusProduct: event.product,
      reviews: event.reviews,
      highlightedProductId: event.product.id,
    };
  }

  return null;
}

/**
 * Ensure smooth auto-scroll runs once per new product display sequence,
 * never repeatedly while assistant speech transcripts stream in.
 */
export function shouldTriggerProductScroll(
  displaySeq: number,
  lastScrolledSeq: number,
): boolean {
  return displaySeq > 0 && displaySeq > lastScrolledSeq;
}

/**
 * Compute bounded silent background auto-reconnect delay (ms) while backend wakes up.
 */
export function getReconnectDelayMs(attempt: number): number {
  const safeAttempt = Math.max(0, Math.floor(attempt));
  return Math.min(12000, Math.round(2000 * Math.pow(1.4, safeAttempt)));
}

/**
 * Compute fast progressive retry intervals for initial AI Voice WebSocket handshakes.
 */
export function getVoiceConnectRetryDelayMs(attempt: number): number {
  const schedule = [600, 1200, 2000, 3000, 4500];
  const idx = Math.max(0, Math.min(schedule.length - 1, Math.floor(attempt)));
  return schedule[idx];
}
