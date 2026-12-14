import type { ChatResponse } from "../types/chat";
import type {
  CommerceConnectionsResponse,
  CommerceCustomersResponse,
  CommerceInventoryResponse,
  CommerceOrdersResponse,
  CommerceOverviewResponse,
  CommercePaymentsResponse,
  CommerceProductsResponse,
  CommerceReviewsResponse,
  CommerceSellersResponse,
  ProductMediaResolveResponse,
  ShopAdminDashboardResponse,
  ShopCartSummary,
  ShopCategoriesResponse,
  ShopCompareResponse,
  ShopCustomerProfile,
  ShopDemoOrder,
  ShopOrderListResponse,
  ShopOrderTrackResponse,
  ShopProductDetailResponse,
  ShopProductsResponse,
  ShopValidateCheckoutResponse,
} from "../types/commerce";
import type {
  DataConnectionsResponse,
  DistrictPerformanceResponse,
  DistributorListResponse,
  FieldVisitListResponse,
  FollowUpTaskListResponse,
  HealthResponse,
  OrderListResponse,
  OverviewAnalyticsResponse,
  ProductListResponse,
  RetailerListResponse,
  UnscannedRetailersResponse,
} from "../types/operations";

export function resolveApiBaseUrl(): string {
  const raw = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");
  if (!raw) {
    return "http://localhost:8000";
  }
  if (/^https?:\/\//i.test(raw)) {
    return raw;
  }
  const scheme = /^(localhost|127\.0\.0\.1)(:|\/|$)/i.test(raw) ? "http" : "https";
  return `${scheme}://${raw}`;
}

export const API_BASE_URL = resolveApiBaseUrl();

export function getVoiceWebSocketUrl(options?: {
  voice?: string;
  language?: string;
  mode?: "shopping" | "legacy";
  sessionId?: string;
}): string {
  const explicitWs = (import.meta.env.VITE_WS_BASE_URL || "")
    .trim()
    .replace(/\/+$/, "");
  const wsBase =
    explicitWs ||
    API_BASE_URL.replace(/^http:\/\//i, "ws://").replace(/^https:\/\//i, "wss://");
  const url = new URL(`${wsBase}/ws/voice`);
  if (options?.voice) {
    url.searchParams.set("voice", options.voice);
  }
  if (options?.language) {
    url.searchParams.set("language", options.language);
  }
  if (options?.mode) {
    url.searchParams.set("mode", options.mode);
  }
  if (options?.sessionId) {
    url.searchParams.set("session_id", options.sessionId);
  }
  return url.toString();
}

async function extractErrorMessage(
  response: Response,
  fallback: string,
): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown; message?: unknown };
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (typeof data.message === "string" && data.message.trim()) {
      return data.message;
    }
  } catch {
    // Ignore non-JSON error responses and fall back to status message.
  }
  return fallback;
}

function buildHelpfulNetworkError(path: string, err: unknown): Error {
  const browserHost =
    typeof window !== "undefined" ? window.location.hostname : "localhost";
  const browserOrigin =
    typeof window !== "undefined" ? window.location.origin : "browser";
  const isBrowserLocal =
    browserHost === "localhost" || browserHost === "127.0.0.1";
  const pointsToLocalApi = /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(
    API_BASE_URL,
  );

  if (!isBrowserLocal && pointsToLocalApi) {
    return new Error(
      `API configuration error: frontend is calling ${API_BASE_URL}${path} instead of your deployed backend. Set VITE_API_BASE_URL in Vercel and redeploy.`,
    );
  }

  const rawMsg = err instanceof Error ? err.message : "";
  if (!rawMsg || /failed to fetch|networkerror|load failed/i.test(rawMsg)) {
    return new Error(
      `Unable to reach backend API at ${API_BASE_URL}${path}. Check that the Render server is running and allows CORS from ${browserOrigin} (ALLOWED_ORIGINS / ALLOWED_ORIGIN_REGEX).`,
    );
  }
  return err instanceof Error ? err : new Error(String(err));
}

async function requestJson<T>(
  path: string,
  options: {
    method: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
    params?: Record<string, string | number | undefined>;
    fallbackError: string;
    timeoutMs?: number;
  },
): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = new URL(`${API_BASE_URL}${normalizedPath}`);
  if (options.params) {
    Object.entries(options.params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, String(value));
      }
    });
  }

  const controller =
    options.timeoutMs && typeof AbortController !== "undefined"
      ? new AbortController()
      : null;
  const timerId =
    controller && options.timeoutMs
      ? window.setTimeout(() => controller.abort(), options.timeoutMs)
      : null;

  let response: Response;
  try {
    response = await fetch(url.toString(), {
      method: options.method,
      headers: {
        Accept: "application/json",
        ...(options.body !== undefined
          ? { "Content-Type": "application/json" }
          : {}),
      },
      ...(options.body !== undefined
        ? { body: JSON.stringify(options.body) }
        : {}),
      ...(controller ? { signal: controller.signal } : {}),
    });
  } catch (err) {
    throw buildHelpfulNetworkError(normalizedPath, err);
  } finally {
    if (timerId !== null) {
      window.clearTimeout(timerId);
    }
  }

  if (!response.ok) {
    const detail = await extractErrorMessage(
      response,
      `${options.fallbackError} (${response.status}).`,
    );
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

function fetchJson<T>(
  path: string,
  params?: Record<string, string | number | undefined>,
  timeoutMs?: number,
): Promise<T> {
  return requestJson<T>(path, {
    method: "GET",
    params,
    fallbackError: `Request failed for ${path}`,
    timeoutMs,
  });
}

export function fetchHealth(timeoutMs = 10000): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/health", undefined, timeoutMs);
}

export function fetchRetailers(
  state?: string,
  district?: string,
): Promise<RetailerListResponse> {
  return fetchJson<RetailerListResponse>("/retailers", { state, district });
}

export function fetchUnscannedRetailers(
  state?: string,
  district?: string,
): Promise<UnscannedRetailersResponse> {
  return fetchJson<UnscannedRetailersResponse>("/retailers/unscanned", {
    state,
    district,
  });
}

export function fetchDistrictPerformance(
  state?: string,
  limit = 10,
): Promise<DistrictPerformanceResponse> {
  return fetchJson<DistrictPerformanceResponse>("/district-performance", {
    state,
    limit,
  });
}

export function sendChatMessage(message: string): Promise<ChatResponse> {
  return requestJson<ChatResponse>("/chat", {
    method: "POST",
    body: { message },
    fallbackError: "Chat request failed",
  });
}

export function fetchDistributors(
  state?: string,
): Promise<DistributorListResponse> {
  return fetchJson<DistributorListResponse>("/distributors", { state });
}

export function fetchOrders(status?: string): Promise<OrderListResponse> {
  return fetchJson<OrderListResponse>("/orders", { status });
}

export function fetchProducts(category?: string): Promise<ProductListResponse> {
  return fetchJson<ProductListResponse>("/products", { category });
}

export function fetchFieldVisits(): Promise<FieldVisitListResponse> {
  return fetchJson<FieldVisitListResponse>("/field-visits");
}

export function fetchFollowUpTasks(
  status?: string,
): Promise<FollowUpTaskListResponse> {
  return fetchJson<FollowUpTaskListResponse>("/follow-up-tasks", { status });
}

export function fetchOverviewAnalytics(
  startDate?: string,
  endDate?: string,
): Promise<OverviewAnalyticsResponse> {
  return fetchJson<OverviewAnalyticsResponse>("/analytics/overview", {
    start_date: startDate,
    end_date: endDate,
  });
}

export function fetchDataConnections(): Promise<DataConnectionsResponse> {
  return fetchJson<DataConnectionsResponse>("/data-connections");
}

export function fetchCommerceOverview(
  startDate?: string,
  endDate?: string,
): Promise<CommerceOverviewResponse> {
  return fetchJson<CommerceOverviewResponse>("/commerce/overview", {
    start_date: startDate,
    end_date: endDate,
  });
}

export function fetchCommerceProducts(params?: {
  category?: string;
  search?: string;
  sort?: string;
  limit?: number;
  offset?: number;
}): Promise<CommerceProductsResponse> {
  return fetchJson<CommerceProductsResponse>("/commerce/products", params);
}

export function fetchCommerceOrders(params?: {
  status?: string;
  search?: string;
  start_date?: string;
  end_date?: string;
  limit?: number;
  offset?: number;
}): Promise<CommerceOrdersResponse> {
  return fetchJson<CommerceOrdersResponse>("/commerce/orders", params);
}

export function fetchCommerceCustomers(params?: {
  state?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<CommerceCustomersResponse> {
  return fetchJson<CommerceCustomersResponse>("/commerce/customers", params);
}

export function fetchCommerceSellers(params?: {
  state?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<CommerceSellersResponse> {
  return fetchJson<CommerceSellersResponse>("/commerce/sellers", params);
}

export function fetchCommercePayments(params?: {
  payment_type?: string;
  limit?: number;
  offset?: number;
}): Promise<CommercePaymentsResponse> {
  return fetchJson<CommercePaymentsResponse>("/commerce/payments", params);
}

export function fetchCommerceReviews(params?: {
  score?: number;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<CommerceReviewsResponse> {
  return fetchJson<CommerceReviewsResponse>("/commerce/reviews", params);
}

export function fetchCommerceInventory(params?: {
  low_stock_only?: boolean;
  category?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<CommerceInventoryResponse> {
  return fetchJson<CommerceInventoryResponse>("/commerce/inventory", {
    low_stock_only: params?.low_stock_only ? "true" : undefined,
    category: params?.category,
    search: params?.search,
    limit: params?.limit,
    offset: params?.offset,
  });
}

export function fetchCommerceConnections(): Promise<CommerceConnectionsResponse> {
  return fetchJson<CommerceConnectionsResponse>("/commerce/data-connections");
}

export function getMediaAssetUrl(relativePath: string | null | undefined): string | null {
  if (!relativePath) return null;
  if (/^https?:\/\//i.test(relativePath)) return relativePath;
  const normalized = relativePath.startsWith("/") ? relativePath : `/${relativePath}`;
  return `${API_BASE_URL}${normalized}`;
}

export function resolveProductMedia(
  products: Array<{
    id: string;
    title: string;
    category: string;
    department: string;
  }>,
): Promise<ProductMediaResolveResponse> {
  return requestJson<ProductMediaResolveResponse>("/commerce/media/resolve", {
    method: "POST",
    body: { products },
    fallbackError: "Failed to resolve product photos",
  });
}

function sendShopJson<T>(
  path: string,
  method: "POST" | "PATCH" | "PUT" | "DELETE",
  body?: unknown,
  params?: Record<string, string | number | undefined>,
): Promise<T> {
  return requestJson<T>(path, {
    method,
    body,
    params,
    fallbackError: "Shopping request failed",
  });
}

export function fetchShopProducts(params?: {
  query?: string;
  category?: string;
  subcategory?: string;
  max_price?: number;
  min_price?: number;
  min_rating?: number;
  brand?: string;
  in_stock_only?: boolean;
  sort?: string;
  limit?: number;
  offset?: number;
}): Promise<ShopProductsResponse> {
  return fetchJson<ShopProductsResponse>("/shop/products", {
    query: params?.query,
    category: params?.category,
    subcategory: params?.subcategory,
    max_price: params?.max_price,
    min_price: params?.min_price,
    min_rating: params?.min_rating,
    brand: params?.brand,
    in_stock_only: params?.in_stock_only ? "true" : undefined,
    sort: params?.sort,
    limit: params?.limit,
    offset: params?.offset,
  });
}

export function fetchShopProductDetail(
  productId: string,
): Promise<ShopProductDetailResponse> {
  return fetchJson<ShopProductDetailResponse>(
    `/shop/products/${encodeURIComponent(productId)}`,
  );
}

export function compareShopProductsApi(
  productIds: string[],
): Promise<ShopCompareResponse> {
  return sendShopJson<ShopCompareResponse>("/shop/products/compare", "POST", {
    product_ids: productIds,
  });
}

export function fetchShopCategories(): Promise<ShopCategoriesResponse> {
  return fetchJson<ShopCategoriesResponse>("/shop/categories");
}

export function fetchShopCart(sessionId = "default"): Promise<ShopCartSummary> {
  return fetchJson<ShopCartSummary>("/shop/cart", { session_id: sessionId });
}

export function addShopCartItem(payload: {
  session_id?: string;
  product_id: string;
  quantity?: number;
  selected_variant?: string;
  selected_color?: string;
}): Promise<{ success: boolean; message: string; cart: ShopCartSummary }> {
  return sendShopJson("/shop/cart", "POST", {
    session_id: payload.session_id ?? "default",
    product_id: payload.product_id,
    quantity: payload.quantity ?? 1,
    selected_variant: payload.selected_variant,
    selected_color: payload.selected_color,
  });
}

export function updateShopCartQty(payload: {
  session_id?: string;
  product_id: string;
  quantity: number;
  selected_variant?: string;
  selected_color?: string;
}): Promise<{ success: boolean; message: string; cart: ShopCartSummary }> {
  return sendShopJson("/shop/cart", "PATCH", {
    session_id: payload.session_id ?? "default",
    product_id: payload.product_id,
    quantity: payload.quantity,
    selected_variant: payload.selected_variant,
    selected_color: payload.selected_color,
  });
}

export function updateShopCartVariantApi(payload: {
  session_id?: string;
  product_id: string;
  new_size?: string;
  new_color?: string;
  current_variant?: string;
  current_color?: string;
}): Promise<{ success: boolean; message: string; cart: ShopCartSummary }> {
  return sendShopJson("/shop/cart/variant", "PATCH", {
    session_id: payload.session_id ?? "default",
    product_id: payload.product_id,
    new_size: payload.new_size,
    new_color: payload.new_color,
    current_variant: payload.current_variant,
    current_color: payload.current_color,
  });
}

export function removeShopCartItem(
  productId: string,
  selectedVariant?: string,
  selectedColor?: string,
  sessionId = "default",
): Promise<{ success: boolean; message: string; cart: ShopCartSummary }> {
  return sendShopJson(
    `/shop/cart/${encodeURIComponent(productId)}`,
    "DELETE",
    undefined,
    {
      session_id: sessionId,
      selected_variant: selectedVariant,
      selected_color: selectedColor,
    },
  );
}

export function clearShopCartApi(sessionId = "default"): Promise<ShopCartSummary> {
  return sendShopJson("/shop/cart/clear", "POST", undefined, {
    session_id: sessionId,
  });
}

export function validateShopCheckoutApi(payload: {
  session_id?: string;
  customer_name?: string;
  customer_phone?: string;
  delivery_address?: string;
}): Promise<ShopValidateCheckoutResponse> {
  return sendShopJson("/shop/checkout/validate", "POST", {
    session_id: payload.session_id ?? "default",
    customer_name: payload.customer_name,
    customer_phone: payload.customer_phone,
    delivery_address: payload.delivery_address,
  });
}

export function cancelShopCheckoutApi(payload: {
  session_id?: string;
  checkout_id?: string;
  reason?: string;
}): Promise<{ order_created: boolean; cancelled: boolean; message: string; cart: ShopCartSummary }> {
  return sendShopJson("/shop/checkout/cancel", "POST", {
    session_id: payload.session_id ?? "default",
    checkout_id: payload.checkout_id,
    reason: payload.reason,
  });
}

export function placeShopDemoOrderApi(payload: {
  session_id?: string;
  checkout_id?: string;
  confirmed: boolean;
  expected_cart_version?: number;
  language_used?: string;
}): Promise<{
  order_created: boolean;
  is_demo: boolean;
  payment_notice: string;
  order: ShopDemoOrder;
  cart?: ShopCartSummary;
  message: string;
}> {
  return sendShopJson("/shop/orders", "POST", {
    session_id: payload.session_id ?? "default",
    checkout_id: payload.checkout_id,
    confirmed: payload.confirmed,
    expected_cart_version: payload.expected_cart_version,
    language_used: payload.language_used ?? "English",
  });
}

export function fetchShopOrders(sessionId = "default"): Promise<ShopOrderListResponse> {
  return fetchJson<ShopOrderListResponse>("/shop/orders", { session_id: sessionId });
}

export function trackShopOrderApi(
  orderCode: string,
  sessionId = "default",
): Promise<ShopOrderTrackResponse> {
  return fetchJson<ShopOrderTrackResponse>(
    `/shop/orders/${encodeURIComponent(orderCode.trim())}`,
    { session_id: sessionId },
  );
}

export function fetchShopProfile(sessionId = "default"): Promise<ShopCustomerProfile> {
  return fetchJson<ShopCustomerProfile>("/shop/profile", { session_id: sessionId });
}

export function saveShopProfile(
  payload: Omit<ShopCustomerProfile, "formatted_address" | "updated_at">,
): Promise<ShopCustomerProfile> {
  return sendShopJson("/shop/profile", "PUT", payload);
}

export function fetchShopAdminDashboard(): Promise<ShopAdminDashboardResponse> {
  return fetchJson<ShopAdminDashboardResponse>("/shop/admin/dashboard");
}

export function adjustShopAdminStock(
  productId: string,
  newStockQty: number,
): Promise<{ updated: boolean; message: string }> {
  return sendShopJson(
    `/shop/admin/inventory/${encodeURIComponent(productId)}`,
    "PATCH",
    { new_stock_qty: newStockQty },
  );
}
