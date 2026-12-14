import { useCallback, useEffect, useRef, useState } from "react";
import { Mic } from "lucide-react";

import {
  addShopCartItem,
  cancelShopCheckoutApi,
  clearShopCartApi,
  fetchCommerceConnections,
  fetchCommerceCustomers,
  fetchCommerceInventory,
  fetchCommerceOrders,
  fetchCommerceOverview,
  fetchCommercePayments,
  fetchCommerceProducts,
  fetchCommerceReviews,
  fetchCommerceSellers,
  fetchDataConnections,
  fetchHealth,
  fetchOverviewAnalytics,
  fetchShopAdminDashboard,
  fetchShopCart,
  fetchShopCategories,
  fetchShopOrders,
  fetchShopProducts,
  fetchShopProfile,
  placeShopDemoOrderApi,
  removeShopCartItem,
  updateShopCartQty,
  updateShopCartVariantApi,
  validateShopCheckoutApi,
} from "./api/client";
import { CartDrawer } from "./components/commerce/CartDrawer";
import { Footer } from "./components/layout/Footer";
import { Sidebar } from "./components/layout/Sidebar";
import { TopNav } from "./components/layout/TopNav";
import { ConfirmModal, ToastContainer } from "./components/ui/CommonUi";
import type { ViewerPresetAngle } from "./components/commerce/ProductViewer3D";
import { STOREFRONT_CATALOG } from "./data/storefrontCatalog";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { AiChatPage } from "./pages/AiChatPage";
import { CommerceOverviewPage } from "./pages/CommerceOverviewPage";
import {
  CommerceAnalyticsPage,
  CommerceCustomersPage,
  CommerceInventoryPage,
  CommerceOrdersPage,
  CommercePaymentsPage,
  CommerceReviewsPage,
  CommerceSellersPage,
} from "./pages/CommercePages";
import { CustomerHomePage } from "./pages/CustomerHomePage";
import {
  CategoriesPage,
  CheckoutPage,
  CustomerProfilePage,
  MyOrdersPage,
  OrderTrackingPage,
  ProductDetailsPage,
  ShoppingCartPage,
} from "./pages/CustomerShopPages";
import { ProductsStorefrontPage } from "./pages/ProductsStorefrontPage";
import { DataConnectionsPage, SettingsPage } from "./pages/SystemPages";
import { VoiceAssistantPage } from "./pages/VoiceAssistantPage";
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
  ShopAdminDashboardResponse,
  ShopCartSummary,
  ShopCategoriesResponse,
  ShopCustomerProfile,
  ShopDemoOrder,
  ShopProduct,
  ShopValidateCheckoutResponse,
} from "./types/commerce";
import type {
  ConfirmDialogState,
  PageId,
  ThemeMode,
  ToastItem,
} from "./types/navigation";
import type {
  DataConnectionsResponse,
  HealthResponse,
  OverviewAnalyticsResponse,
} from "./types/operations";
import type { VoiceUiEvent } from "./types/voice";
import { unlockAudioForMobileGesture } from "./audio/voiceAudio";
import {
  deriveVoiceDisplayAction,
  getReconnectDelayMs,
  isCheckoutValidForCart,
  reconcileCartState,
  shouldTriggerProductScroll,
  type VoiceDisplayState,
} from "./utils/voiceStateSync";

const THEME_STORAGE_KEY = "aishopnow_theme_v1";
const VOICE_STORAGE_KEY = "aishopnow_voice";
const LANG_STORAGE_KEY = "aishopnow_language";

const ADMIN_PAGES = new Set<PageId>([
  "admin",
  "overview",
  "orders",
  "customers",
  "sellers",
  "payments",
  "reviews",
  "inventory",
  "insights",
  "chat",
  "connections",
  "settings",
]);

function getInitialTheme(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") {
      return saved;
    }
  } catch {
    // Ignore storage read restrictions.
  }
  return "light";
}

function getStoredValue(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function createToastId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
}

const OFFLINE_CATALOG_FALLBACK: ShopProduct[] = STOREFRONT_CATALOG.map((item) => ({
  id: item.id,
  title: item.title,
  brand: item.brand,
  department: item.audience,
  category: item.category,
  subcategory: item.category,
  olist_category: item.olistCategory,
  price: item.price,
  mrp: item.mrp,
  discount_percent: item.discountPercent,
  rating: item.rating,
  review_count: item.reviewCount,
  sizes: item.sizes,
  tag: item.tag,
  fabric_or_spec: item.fabricOrSpec,
  delivery_note: item.deliveryNote,
  description: item.description,
  image_url: item.defaultImage,
  simulated_stock_qty: 20,
  reorder_level: 8,
  in_stock: true,
  low_stock: false,
  is_simulated_stock: true,
}));

export function App() {
  const [activePage, setActivePage] = useState<PageId>("home");
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [globalSearch, setGlobalSearch] = useState("");
  const [selectedTopCategory, setSelectedTopCategory] = useState("All");
  const [selectedSubcategory, setSelectedSubcategory] = useState<string | null>(null);
  const [selectedProductId, setSelectedProductId] = useState<string | null>("home-01");
  const [preferredViewMode, setPreferredViewMode] = useState<"3d" | "photos">("3d");
  const [viewerAutoRotate, setViewerAutoRotate] = useState<boolean>(true);
  const [viewerPresetSignal, setViewerPresetSignal] = useState<{
    preset: ViewerPresetAngle;
    nonce: number;
  } | null>(null);
  const [viewerZoomSignal, setViewerZoomSignal] = useState<{
    direction: "in" | "out";
    nonce: number;
  } | null>(null);
  const [voiceColorSelection, setVoiceColorSelection] = useState<{
    productId: string;
    color: string;
    nonce: number;
  } | null>(null);
  const [trackOrderCode, setTrackOrderCode] = useState<string | null>(null);
  const [initialVoicePrompt, setInitialVoicePrompt] = useState<string | null>(null);

  const [shopProducts, setShopProducts] = useState<ShopProduct[]>(OFFLINE_CATALOG_FALLBACK);
  const [shopCategories, setShopCategories] = useState<ShopCategoriesResponse | null>(null);
  const [shopCart, setShopCart] = useState<ShopCartSummary | null>(null);
  const [shopOrders, setShopOrders] = useState<ShopDemoOrder[]>([]);
  const [shopProfile, setShopProfile] = useState<ShopCustomerProfile | null>(null);
  const [adminDashboard, setAdminDashboard] =
    useState<ShopAdminDashboardResponse | null>(null);
  const [pendingCheckout, setPendingCheckout] =
    useState<ShopValidateCheckoutResponse | null>(null);
  const [lastPlacedOrder, setLastPlacedOrder] = useState<ShopDemoOrder | null>(null);
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const [voiceDockOpen, setVoiceDockOpen] = useState(false);
  const [voiceDockMinimized, setVoiceDockMinimized] = useState(false);
  const [voiceAutoStartNonce, setVoiceAutoStartNonce] = useState(0);
  const [voiceShowcase, setVoiceShowcase] = useState<VoiceDisplayState | null>(null);
  const voiceShowcaseRef = useRef<HTMLElement>(null);
  const voiceShowcaseSeqRef = useRef<number>(0);
  const lastScrolledShowcaseSeqRef = useRef<number>(0);
  const [voiceMiniState, setVoiceMiniState] = useState<{
    active: boolean;
    speaking: boolean;
    muted: boolean;
    status: string;
  }>({ active: false, speaking: false, muted: false, status: "disconnected" });

  const [selectedLanguage, setSelectedLanguage] = useState<string>(() =>
    getStoredValue(LANG_STORAGE_KEY, "English"),
  );
  const [selectedVoice, setSelectedVoice] = useState<string>(() =>
    getStoredValue(VOICE_STORAGE_KEY, "Puck"),
  );

  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [confirmDialog, setConfirmDialog] =
    useState<ConfirmDialogState | null>(null);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiConnected, setApiConnected] = useState(false);

  const [commerceOverview, setCommerceOverview] =
    useState<CommerceOverviewResponse | null>(null);
  const [commerceProducts, setCommerceProducts] =
    useState<CommerceProductsResponse | null>(null);
  const [commerceOrders, setCommerceOrders] =
    useState<CommerceOrdersResponse | null>(null);
  const [commerceCustomers, setCommerceCustomers] =
    useState<CommerceCustomersResponse | null>(null);
  const [commerceSellers, setCommerceSellers] =
    useState<CommerceSellersResponse | null>(null);
  const [commercePayments, setCommercePayments] =
    useState<CommercePaymentsResponse | null>(null);
  const [commerceReviews, setCommerceReviews] =
    useState<CommerceReviewsResponse | null>(null);
  const [commerceInventory, setCommerceInventory] =
    useState<CommerceInventoryResponse | null>(null);
  const [commerceConnections, setCommerceConnections] =
    useState<CommerceConnectionsResponse | null>(null);

  const [legacyAnalytics, setLegacyAnalytics] =
    useState<OverviewAnalyticsResponse | null>(null);
  const [legacyConnections, setLegacyConnections] =
    useState<DataConnectionsResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const retryTimerRef = useRef<number | null>(null);
  const retryAttemptRef = useRef<number>(0);
  const adminLoadedRef = useRef<boolean>(false);
  const isConnectingRef = useRef<boolean>(false);
  const activePageRef = useRef<PageId>(activePage);
  activePageRef.current = activePage;
  const apiConnectedRef = useRef<boolean>(apiConnected);
  apiConnectedRef.current = apiConnected;

  const notify = useCallback(
    (title: string, tone: "success" | "info" | "error" = "info") => {
      const id = createToastId();
      setToasts((prev) => [...prev.slice(-3), { id, title, tone }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((item) => item.id !== id));
      }, 3600);
    },
    [],
  );

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage write restrictions.
    }
  }, [theme]);

  const handleChangeLanguage = useCallback((lang: string) => {
    setSelectedLanguage(lang);
    try {
      localStorage.setItem(LANG_STORAGE_KEY, lang);
    } catch {
      // Ignore storage write restrictions.
    }
  }, []);

  const handleChangeVoice = useCallback((voice: string) => {
    setSelectedVoice(voice);
    try {
      localStorage.setItem(VOICE_STORAGE_KEY, voice);
    } catch {
      // Ignore storage write restrictions.
    }
  }, []);

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const setCartSynced = useCallback((nextCart: ShopCartSummary | null) => {
    setShopCart((prev) => reconcileCartState(prev, nextCart));
    if (nextCart && (!nextCart.pending_checkout || nextCart.confirmation_valid === false)) {
      setPendingCheckout(null);
    }
  }, []);

  const refreshShoppingState = useCallback(async () => {
    try {
      const [productsRes, catsRes, cartRes, ordersRes, profileRes] =
        await Promise.all([
          fetchShopProducts({ limit: 100 }),
          fetchShopCategories(),
          fetchShopCart("default"),
          fetchShopOrders("default"),
          fetchShopProfile("default"),
        ]);
      setShopProducts(productsRes.items);
      setShopCategories(catsRes);
      setCartSynced(cartRes);
      setShopOrders(ordersRes.orders);
      setShopProfile(profileRes);
    } catch {
      // Soft fail cleanly while server warms up.
    }
  }, [setCartSynced]);

  const loadAdminWorkspaceData = useCallback(async () => {
    setLoading(true);
    try {
      const [
        adminRes,
        overviewRes,
        productsRes,
        ordersRes,
        customersRes,
        sellersRes,
        paymentsRes,
        reviewsRes,
        inventoryRes,
        commConnRes,
        legacyAnalyticsRes,
        legacyConnRes,
      ] = await Promise.all([
        fetchShopAdminDashboard(),
        fetchCommerceOverview(),
        fetchCommerceProducts({ limit: 50 }),
        fetchCommerceOrders({ limit: 50 }),
        fetchCommerceCustomers({ limit: 50 }),
        fetchCommerceSellers({ limit: 50 }),
        fetchCommercePayments({ limit: 50 }),
        fetchCommerceReviews({ limit: 50 }),
        fetchCommerceInventory({ limit: 50 }),
        fetchCommerceConnections(),
        fetchOverviewAnalytics(),
        fetchDataConnections(),
      ]);
      adminLoadedRef.current = true;
      setAdminDashboard(adminRes);
      setCommerceOverview(overviewRes);
      setCommerceProducts(productsRes);
      setCommerceOrders(ordersRes);
      setCommerceCustomers(customersRes);
      setCommerceSellers(sellersRes);
      setCommercePayments(paymentsRes);
      setCommerceReviews(reviewsRes);
      setCommerceInventory(inventoryRes);
      setCommerceConnections(commConnRes);
      setLegacyAnalytics(legacyAnalyticsRes);
      setLegacyConnections(legacyConnRes);
    } catch {
      // Admin views allow manual retry without breaking customer browsing.
    } finally {
      setLoading(false);
    }
  }, []);

  const loadCommerceDateFilter = useCallback(
    async (startDate?: string, endDate?: string) => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchCommerceOverview(startDate, endDate);
        setCommerceOverview(res);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load commerce analytics",
        );
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const loadWorkspaceData = useCallback(async () => {
    if (isConnectingRef.current) {
      return;
    }
    if (retryTimerRef.current !== null) {
      window.clearTimeout(retryTimerRef.current);
      retryTimerRef.current = null;
    }
    isConnectingRef.current = true;
    setError(null);

    try {
      const healthRes = await fetchHealth(9000);
      setHealth(healthRes);
      setApiConnected(healthRes.status === "ok");
      retryAttemptRef.current = 0;
      setError(null);
      await refreshShoppingState();
      if (ADMIN_PAGES.has(activePageRef.current)) {
        void loadAdminWorkspaceData();
      }
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Unable to connect to the FastAPI backend";
      setApiConnected(false);
      setError(msg);
      const delayMs = getReconnectDelayMs(retryAttemptRef.current);
      retryAttemptRef.current += 1;
      retryTimerRef.current = window.setTimeout(() => {
        void loadWorkspaceData();
      }, delayMs);
    } finally {
      isConnectingRef.current = false;
      setLoading(false);
    }
  }, [loadAdminWorkspaceData, refreshShoppingState]);

  useEffect(() => {
    void loadWorkspaceData();
    const retryIfOffline = () => {
      if (!apiConnectedRef.current) {
        void loadWorkspaceData();
      }
    };
    // Keep the backend warm while the shopper tab stays active so voice connects under ~2s.
    const keepAliveTimer = window.setInterval(() => {
      if (
        document.visibilityState === "visible" &&
        apiConnectedRef.current &&
        !isConnectingRef.current
      ) {
        void fetchHealth(5000).catch(() => undefined);
      }
    }, 4 * 60 * 1000);
    window.addEventListener("focus", retryIfOffline);
    window.addEventListener("online", retryIfOffline);
    return () => {
      window.clearInterval(keepAliveTimer);
      window.removeEventListener("focus", retryIfOffline);
      window.removeEventListener("online", retryIfOffline);
      if (retryTimerRef.current !== null) {
        window.clearTimeout(retryTimerRef.current);
        retryTimerRef.current = null;
      }
    };
  }, [loadWorkspaceData]);

  useEffect(() => {
    if (ADMIN_PAGES.has(activePage) && apiConnected && !adminLoadedRef.current) {
      void loadAdminWorkspaceData();
    }
  }, [activePage, apiConnected, loadAdminWorkspaceData]);

  const handleTestHealth = useCallback(async () => {
    try {
      const nextHealth = await fetchHealth();
      setHealth(nextHealth);
      setApiConnected(nextHealth.status === "ok");
      notify(
        `Backend healthy (${shopProducts.length} catalog SKUs · ${nextHealth.tables.retailers} legacy rows)`,
        "success",
      );
    } catch (err) {
      setApiConnected(false);
      notify(
        err instanceof Error ? err.message : "Backend health check failed",
        "error",
      );
    }
  }, [notify, shopProducts.length]);

  const openVoiceOnCurrentPage = useCallback((prompt?: string) => {
    unlockAudioForMobileGesture();
    if (!apiConnectedRef.current) {
      void fetchHealth(5000).catch(() => undefined);
    }
    if (prompt) {
      setInitialVoicePrompt(prompt);
    }
    setVoiceDockOpen(true);
    setVoiceDockMinimized(false);
    setVoiceAutoStartNonce((prev) => prev + 1);
  }, []);

  const handleSelectPage = useCallback(
    (page: PageId) => {
      if (page === "voice") {
        openVoiceOnCurrentPage();
        return;
      }
      setActivePage(page);
      setGlobalSearch("");
      if (page === "cart" || page === "checkout" || page === "my_orders") {
        void refreshShoppingState();
      } else if (page === "admin") {
        void loadAdminWorkspaceData();
      }
    },
    [loadAdminWorkspaceData, openVoiceOnCurrentPage, refreshShoppingState],
  );

  const handleSelectCategoryAndBrowse = useCallback(
    (category: string, subcategory: string | null = null) => {
      setSelectedTopCategory(category);
      setSelectedSubcategory(subcategory);
      setActivePage("products");
    },
    [],
  );

  const handleOpenProduct = useCallback((productId: string) => {
    setSelectedProductId(productId);
    setActivePage("product_detail");
    setVoiceDockMinimized(true);
  }, []);

  const handleTrackOrder = useCallback((orderCode: string) => {
    setTrackOrderCode(orderCode);
    setActivePage("order_tracking");
    setVoiceDockMinimized(true);
  }, []);

  const handleStartVoicePrompt = useCallback(
    (prompt: string) => {
      openVoiceOnCurrentPage(prompt);
    },
    [openVoiceOnCurrentPage],
  );

  const handleAddProductToCart = useCallback(
    async (
      product: ShopProduct,
      variant?: string,
      quantity = 1,
      color?: string,
    ) => {
      try {
        const res = await addShopCartItem({
          session_id: "default",
          product_id: product.id,
          quantity,
          selected_variant: variant || product.sizes[0] || "Standard",
          selected_color: color || product.colors?.[0],
        });
        setCartSynced(res.cart);
        setPendingCheckout(null);
        notify(res.message, "success");
        return true;
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Could not add item to cart",
          "error",
        );
        return false;
      }
    },
    [notify, setCartSynced],
  );

  const handleBuyNow = useCallback(
    async (
      product: ShopProduct,
      variant?: string,
      quantity = 1,
      color?: string,
    ) => {
      const ok = await handleAddProductToCart(product, variant, quantity, color);
      if (ok) {
        setActivePage("checkout");
      }
    },
    [handleAddProductToCart],
  );

  const handleUpdateShopCartQty = useCallback(
    async (
      productId: string,
      quantity: number,
      variant: string,
      color?: string,
    ) => {
      try {
        const res = await updateShopCartQty({
          session_id: "default",
          product_id: productId,
          quantity,
          selected_variant: variant,
          selected_color: color,
        });
        setCartSynced(res.cart);
        setPendingCheckout(null);
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Failed to update cart quantity",
          "error",
        );
      }
    },
    [notify, setCartSynced],
  );

  const handleUpdateShopCartVariant = useCallback(
    async (
      productId: string,
      newSize: string | undefined,
      newColor: string | undefined,
      currentVariant: string,
      currentColor?: string,
    ) => {
      try {
        const res = await updateShopCartVariantApi({
          session_id: "default",
          product_id: productId,
          new_size: newSize,
          new_color: newColor,
          current_variant: currentVariant,
          current_color: currentColor,
        });
        setCartSynced(res.cart);
        setPendingCheckout(null);
        notify(res.message, "success");
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Failed to update variant",
          "error",
        );
      }
    },
    [notify, setCartSynced],
  );

  const handleRemoveShopCartItem = useCallback(
    async (productId: string, variant: string, color?: string) => {
      try {
        const res = await removeShopCartItem(productId, variant, color, "default");
        setCartSynced(res.cart);
        setPendingCheckout(null);
        notify(res.message, "info");
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Failed to remove item",
          "error",
        );
      }
    },
    [notify, setCartSynced],
  );

  const handleClearShopCart = useCallback(async () => {
    try {
      const next = await clearShopCartApi("default");
      setCartSynced(next);
      setPendingCheckout(null);
      notify("Shopping cart cleared", "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to clear cart", "error");
    }
  }, [notify, setCartSynced]);

  const handleValidateCheckout = useCallback(
    async (customerName: string, customerPhone: string, deliveryAddress: string) => {
      setCheckoutBusy(true);
      setLastPlacedOrder(null);
      try {
        const res = await validateShopCheckoutApi({
          session_id: "default",
          customer_name: customerName,
          customer_phone: customerPhone,
          delivery_address: deliveryAddress,
        });
        setPendingCheckout(res);
        notify("Order summary validated — please review and confirm below", "info");
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Checkout validation failed",
          "error",
        );
      } finally {
        setCheckoutBusy(false);
      }
    },
    [notify],
  );

  const handleConfirmDemoOrder = useCallback(
    async (checkoutId: string) => {
      if (pendingCheckout && !isCheckoutValidForCart(pendingCheckout, shopCart)) {
        setPendingCheckout(null);
        notify(
          "Your cart changed after validation. Please review the updated summary and confirm again.",
          "error",
        );
        return;
      }
      setCheckoutBusy(true);
      try {
        const res = await placeShopDemoOrderApi({
          session_id: "default",
          checkout_id: checkoutId,
          confirmed: true,
          expected_cart_version: pendingCheckout?.cart_version ?? shopCart?.cart_version,
          language_used: selectedLanguage,
        });
        setPendingCheckout(null);
        if (res.cart) {
          setCartSynced(res.cart);
        }
        setLastPlacedOrder(res.order);
        await refreshShoppingState();
        notify(res.message, "success");
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Could not place demo order",
          "error",
        );
      } finally {
        setCheckoutBusy(false);
      }
    },
    [notify, pendingCheckout, refreshShoppingState, selectedLanguage, setCartSynced, shopCart],
  );

  const handleCancelCheckout = useCallback(
    async (checkoutId?: string) => {
      setCheckoutBusy(true);
      try {
        const res = await cancelShopCheckoutApi({
          session_id: "default",
          checkout_id: checkoutId,
        });
        setPendingCheckout(null);
        setCartSynced(res.cart);
        notify(res.message, "info");
      } catch (err) {
        notify(
          err instanceof Error ? err.message : "Failed to cancel checkout",
          "error",
        );
      } finally {
        setCheckoutBusy(false);
      }
    },
    [notify, setCartSynced],
  );

  useEffect(() => {
    const seq = voiceShowcase?.seq ?? 0;
    if (!shouldTriggerProductScroll(seq, lastScrolledShowcaseSeqRef.current)) {
      return;
    }
    if (!voiceShowcaseRef.current) {
      return;
    }
    lastScrolledShowcaseSeqRef.current = seq;
    const raf = window.requestAnimationFrame(() => {
      voiceShowcaseRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return () => window.cancelAnimationFrame(raf);
  }, [voiceShowcase?.seq, activePage]);

  const handleUiControlEvent = useCallback(
    (evt: VoiceUiEvent) => {
      if (evt.kind === "language_changed") {
        handleChangeLanguage(evt.language);
        return;
      }
      if (evt.kind === "cart_updated") {
        setCartSynced(evt.cart);
        setPendingCheckout(null);
        return;
      }
      if (evt.kind === "checkout_pending") {
        if (evt.checkout.cart) {
          setCartSynced(evt.checkout.cart);
        }
        setPendingCheckout(evt.checkout);
        return;
      }
      if (evt.kind === "checkout_cancelled") {
        setPendingCheckout(null);
        setCartSynced(evt.cart);
        return;
      }
      if (evt.kind === "order_created") {
        setPendingCheckout(null);
        setLastPlacedOrder(evt.order);
        if (evt.cart) {
          setCartSynced(evt.cart);
        }
        return;
      }
      if (evt.kind === "viewer_control" && evt.action === "open_cart") {
        if (evt.cart) setCartSynced(evt.cart);
        setCartOpen(true);
        return;
      }

      const nextShowcase = deriveVoiceDisplayAction(evt, voiceShowcaseSeqRef.current);
      if (nextShowcase) {
        voiceShowcaseSeqRef.current = nextShowcase.seq;
        setVoiceShowcase(nextShowcase);
        if (nextShowcase.focusProduct) {
          setSelectedProductId(nextShowcase.focusProduct.id);
        }
        if (
          activePage !== "home" &&
          activePage !== "products" &&
          activePage !== "product_detail" &&
          activePage !== "voice"
        ) {
          setActivePage("products");
        }
      }

      if (evt.kind !== "viewer_control" || !evt.product) return;
      setSelectedProductId(evt.product.id);
      if (evt.action === "photos") {
        setPreferredViewMode("photos");
      } else if (evt.action === "open_3d" || evt.action === "rotate") {
        setPreferredViewMode(evt.product.model_3d_url ? "3d" : "photos");
        if (evt.action === "rotate") setViewerAutoRotate(true);
      } else if (evt.action === "stop_rotate") {
        setViewerAutoRotate(false);
      } else if (evt.action === "angle_front") {
        setViewerPresetSignal({ preset: "front", nonce: Date.now() });
      } else if (evt.action === "angle_side") {
        setViewerPresetSignal({ preset: "side", nonce: Date.now() });
      } else if (evt.action === "angle_back") {
        setViewerPresetSignal({ preset: "back", nonce: Date.now() });
      } else if (evt.action === "angle_top") {
        setViewerPresetSignal({ preset: "top", nonce: Date.now() });
      } else if (evt.action === "reset_view") {
        setViewerPresetSignal({ preset: "reset", nonce: Date.now() });
      } else if (evt.action === "zoom_in") {
        setViewerZoomSignal({ direction: "in", nonce: Date.now() });
      } else if (evt.action === "zoom_out") {
        setViewerZoomSignal({ direction: "out", nonce: Date.now() });
      }
      if (evt.selected_color) {
        setVoiceColorSelection({
          productId: evt.product.id,
          color: evt.selected_color,
          nonce: Date.now(),
        });
      }
    },
    [activePage, handleChangeLanguage, setCartSynced],
  );

  const cartCount = shopCart?.item_count ?? 0;
  const lowStockItems =
    commerceInventory?.items.filter((item) => item.below_reorder) ?? [];
  const combinedLowStockCount =
    adminDashboard?.storefront_metrics.low_stock_count ?? lowStockItems.length;
  const isAdminView = ADMIN_PAGES.has(activePage);

  return (
    <div className={isAdminView ? "saas-shell" : "shop-shell"}>
      {isAdminView && (
        <Sidebar
          activePage={activePage}
          onSelectPage={handleSelectPage}
          collapsed={sidebarCollapsed}
          onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
          lowStockCount={combinedLowStockCount}
          cartCount={cartCount}
        />
      )}

      <div className={isAdminView ? "saas-main" : "shop-main"}>
        <TopNav
          activePage={activePage}
          voiceActive={voiceDockOpen && !voiceDockMinimized}
          isAdminView={isAdminView}
          onSelectPage={handleSelectPage}
          theme={theme}
          onToggleTheme={handleToggleTheme}
          globalSearch={globalSearch}
          onChangeGlobalSearch={setGlobalSearch}
          selectedTopCategory={selectedTopCategory}
          onSelectCategoryAndBrowse={(cat) => handleSelectCategoryAndBrowse(cat, null)}
          selectedLanguage={selectedLanguage}
          onChangeLanguage={handleChangeLanguage}
          cartCount={cartCount}
          onOpenCart={() => setCartOpen(true)}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          customerName={shopProfile?.full_name ?? "Vijay"}
        />

        <main className={isAdminView ? "saas-content" : "shop-content"} key={activePage}>
          {isAdminView && error && (
            <div className="banner-error" role="alert" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px", marginBottom: "16px", flexWrap: "wrap" }}>
              <span>{error}</span>
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => void loadWorkspaceData()}
              >
                Retry Connection
              </button>
            </div>
          )}
          {activePage === "home" && (
            <CustomerHomePage
              products={shopProducts}
              categories={shopCategories?.categories ?? []}
              selectedLanguage={selectedLanguage}
              onChangeLanguage={handleChangeLanguage}
              onNavigate={handleSelectPage}
              onBrowseCategory={(cat) => handleSelectCategoryAndBrowse(cat, null)}
              onOpenProduct={handleOpenProduct}
              onAddToCart={(product, variant, color) =>
                void handleAddProductToCart(product, variant, 1, color)
              }
              onBuyNow={(product, variant, color) =>
                void handleBuyNow(product, variant, 1, color)
              }
              onStartVoicePrompt={handleStartVoicePrompt}
              voiceShowcase={voiceShowcase}
              voiceSectionRef={voiceShowcaseRef}
              onClearVoiceShowcase={() => setVoiceShowcase(null)}
            />
          )}

          {activePage === "products" && (
            <ProductsStorefrontPage
              products={shopProducts}
              olistData={commerceProducts}
              loading={loading}
              error={error}
              globalSearch={globalSearch}
              onChangeSearch={setGlobalSearch}
              selectedTopCategory={selectedTopCategory}
              selectedSubcategory={selectedSubcategory}
              onChangeCategory={handleSelectCategoryAndBrowse}
              onOpenProduct={handleOpenProduct}
              onAddToCart={(product, variant, color) =>
                void handleAddProductToCart(product, variant, 1, color)
              }
              onBuyNow={(product, variant, color) =>
                void handleBuyNow(product, variant, 1, color)
              }
              onRetry={() => void loadWorkspaceData()}
              onNotify={notify}
              voiceShowcase={voiceShowcase}
              voiceSectionRef={voiceShowcaseRef}
              onClearVoiceShowcase={() => setVoiceShowcase(null)}
            />
          )}

          {activePage === "categories" && (
            <CategoriesPage
              categoriesData={shopCategories}
              onSelectCategoryFilter={(cat, sub) =>
                handleSelectCategoryAndBrowse(cat, sub ?? null)
              }
            />
          )}

          {activePage === "product_detail" && (
            <ProductDetailsPage
              productId={selectedProductId}
              onBackToProducts={() => handleSelectPage("products")}
              onOpenProduct={handleOpenProduct}
              onAddToCart={(p, v, qty, clr) =>
                void handleAddProductToCart(p, v, qty, clr)
              }
              onBuyNow={(p, v, qty, clr) =>
                void handleBuyNow(p, v, qty, clr)
              }
              onNavigateVoice={() => handleSelectPage("voice")}
              preferredViewMode={preferredViewMode}
              viewerAutoRotate={viewerAutoRotate}
              viewerPresetSignal={viewerPresetSignal}
              viewerZoomSignal={viewerZoomSignal}
              voiceColorSelection={voiceColorSelection}
            />
          )}

          {activePage === "cart" && (
            <ShoppingCartPage
              cart={shopCart}
              onUpdateQty={(id, qty, variant, clr) =>
                void handleUpdateShopCartQty(id, qty, variant, clr)
              }
              onUpdateVariant={(id, newSz, newClr, curVar, curClr) =>
                void handleUpdateShopCartVariant(id, newSz, newClr, curVar, curClr)
              }
              onRemoveItem={(id, variant, clr) =>
                void handleRemoveShopCartItem(id, variant, clr)
              }
              onClearCart={() => void handleClearShopCart()}
              onProceedCheckout={() => handleSelectPage("checkout")}
              onBrowseProducts={() => handleSelectPage("products")}
              onOpenVoice={() => handleSelectPage("voice")}
            />
          )}

          {activePage === "checkout" && (
            <CheckoutPage
              cart={shopCart}
              profile={shopProfile}
              pendingCheckout={pendingCheckout}
              lastPlacedOrder={lastPlacedOrder}
              busy={checkoutBusy}
              onValidateCheckout={(name, phone, addr) =>
                void handleValidateCheckout(name, phone, addr)
              }
              onConfirmDemoOrder={(checkoutId) =>
                void handleConfirmDemoOrder(checkoutId)
              }
              onCancelPendingCheckout={(checkoutId) =>
                void handleCancelCheckout(checkoutId)
              }
              onNavigate={handleSelectPage}
              onTrackOrder={handleTrackOrder}
            />
          )}

          {activePage === "my_orders" && (
            <MyOrdersPage
              orders={shopOrders}
              onTrackOrder={handleTrackOrder}
              onBrowseProducts={() => handleSelectPage("products")}
            />
          )}

          {activePage === "order_tracking" && (
            <OrderTrackingPage
              initialOrderCode={trackOrderCode}
              recentOrders={shopOrders}
            />
          )}

          {activePage === "profile" && (
            <CustomerProfilePage
              profile={shopProfile}
              onProfileUpdated={(next) => {
                setShopProfile(next);
                handleChangeLanguage(next.preferred_language);
              }}
              onNotify={notify}
            />
          )}

          {activePage === "admin" && (
            <AdminDashboardPage
              data={adminDashboard}
              loading={loading}
              onRefresh={() => {
                void refreshShoppingState();
                void loadAdminWorkspaceData();
              }}
              onTrackOrder={handleTrackOrder}
              onNotify={notify}
            />
          )}

          {activePage === "overview" && (
            <CommerceOverviewPage
              overview={commerceOverview}
              loading={loading}
              error={error}
              onRetry={() => void loadWorkspaceData()}
              onNavigate={handleSelectPage}
            />
          )}

          {activePage === "orders" && (
            <CommerceOrdersPage
              data={commerceOrders}
              loading={loading}
              error={error}
              globalSearch={globalSearch}
              onRetry={() => void loadWorkspaceData()}
            />
          )}

          {activePage === "customers" && (
            <CommerceCustomersPage
              data={commerceCustomers}
              loading={loading}
              error={error}
              globalSearch={globalSearch}
              onRetry={() => void loadWorkspaceData()}
            />
          )}

          {activePage === "sellers" && (
            <CommerceSellersPage
              data={commerceSellers}
              loading={loading}
              error={error}
              globalSearch={globalSearch}
              onRetry={() => void loadWorkspaceData()}
            />
          )}

          {activePage === "payments" && (
            <CommercePaymentsPage
              data={commercePayments}
              loading={loading}
              error={error}
              onRetry={() => void loadWorkspaceData()}
            />
          )}

          {activePage === "reviews" && (
            <CommerceReviewsPage
              data={commerceReviews}
              loading={loading}
              error={error}
              globalSearch={globalSearch}
              onRetry={() => void loadWorkspaceData()}
            />
          )}

          {activePage === "inventory" && (
            <CommerceInventoryPage
              data={commerceInventory}
              loading={loading}
              error={error}
              globalSearch={globalSearch}
              onRetry={() => void loadWorkspaceData()}
            />
          )}

          {activePage === "insights" && (
            <CommerceAnalyticsPage
              overview={commerceOverview}
              loading={loading}
              error={error}
              onApplyDateFilter={(startDate, endDate) =>
                void loadCommerceDateFilter(startDate, endDate)
              }
              onRetry={() => void loadCommerceDateFilter()}
            />
          )}

          {activePage === "voice" && (
            <VoiceAssistantPage
              kpis={legacyAnalytics?.kpis ?? null}
              selectedLanguage={selectedLanguage}
              onChangeLanguage={handleChangeLanguage}
              selectedVoice={selectedVoice}
              onChangeVoice={handleChangeVoice}
              onNotify={notify}
              onRequestConfirm={setConfirmDialog}
              cart={shopCart}
              catalogCount={shopProducts.length}
              demoOrdersCount={shopOrders.length}
              initialVoicePrompt={initialVoicePrompt}
              onClearInitialPrompt={() => setInitialVoicePrompt(null)}
              onOpenProduct={handleOpenProduct}
              onAddProductToCart={(p, variant, clr) =>
                void handleAddProductToCart(p, variant, 1, clr)
              }
              onBuyNowProduct={(p, variant, clr) =>
                void handleBuyNow(p, variant, 1, clr)
              }
              onSyncShoppingState={() => void refreshShoppingState()}
              onTrackOrder={handleTrackOrder}
              onNavigate={handleSelectPage}
              onUiControlEvent={handleUiControlEvent}
            />
          )}

          {activePage === "chat" && (
            <AiChatPage
              analytics={legacyAnalytics}
              onNotify={notify}
              onRequestConfirm={setConfirmDialog}
            />
          )}

          {activePage === "connections" && (
            <DataConnectionsPage
              data={legacyConnections}
              commerceConnections={commerceConnections}
              loading={loading}
              error={error}
              onRetry={() => void loadWorkspaceData()}
              onNotify={notify}
            />
          )}

          {activePage === "settings" && (
            <SettingsPage
              theme={theme}
              onToggleTheme={handleToggleTheme}
              defaultLanguage={selectedLanguage}
              onChangeLanguage={handleChangeLanguage}
              defaultVoice={selectedVoice}
              onChangeVoice={handleChangeVoice}
              health={health}
              apiConnected={apiConnected}
              onTestConnection={handleTestHealth}
              onNotify={notify}
            />
          )}
        </main>

        {!isAdminView && (
          <Footer
            onSelectPage={handleSelectPage}
            onBrowseCategory={(cat) => handleSelectCategoryAndBrowse(cat, null)}
          />
        )}
      </div>

      <CartDrawer
        open={cartOpen}
        cart={shopCart}
        onClose={() => setCartOpen(false)}
        onUpdateQty={(id, qty, variant, clr) =>
          void handleUpdateShopCartQty(id, qty, variant, clr)
        }
        onRemoveItem={(id, variant, clr) =>
          void handleRemoveShopCartItem(id, variant, clr)
        }
        onClearCart={() => void handleClearShopCart()}
        onGoToCartPage={() => handleSelectPage("cart")}
        onGoToCheckout={() => handleSelectPage("checkout")}
      />

      {voiceDockOpen && activePage !== "voice" && (
        <>
          <div
            className={`modal-backdrop voice-backdrop${voiceDockMinimized ? " voice-backdrop--hidden" : ""}`}
            onClick={() =>
              voiceMiniState.active
                ? setVoiceDockMinimized(true)
                : setVoiceDockOpen(false)
            }
          >
            <aside
              className="glass-card voice-drawer"
              role="dialog"
              aria-modal="true"
              aria-label="AI Voice Assistant"
              onClick={(e) => e.stopPropagation()}
            >
              <VoiceAssistantPage
                kpis={legacyAnalytics?.kpis ?? null}
                selectedLanguage={selectedLanguage}
                onChangeLanguage={handleChangeLanguage}
                selectedVoice={selectedVoice}
                onChangeVoice={handleChangeVoice}
                onNotify={notify}
                onRequestConfirm={setConfirmDialog}
                cart={shopCart}
                catalogCount={shopProducts.length}
                demoOrdersCount={shopOrders.length}
                initialVoicePrompt={initialVoicePrompt}
                onClearInitialPrompt={() => setInitialVoicePrompt(null)}
                onOpenProduct={handleOpenProduct}
                onAddProductToCart={(p, variant, clr) =>
                  void handleAddProductToCart(p, variant, 1, clr)
                }
                onBuyNowProduct={(p, variant, clr) =>
                  void handleBuyNow(p, variant, 1, clr)
                }
                onSyncShoppingState={() => void refreshShoppingState()}
                onTrackOrder={handleTrackOrder}
                onNavigate={handleSelectPage}
                onUiControlEvent={handleUiControlEvent}
                isDrawerMode
                autoStartNonce={voiceAutoStartNonce}
                onMinimizeDrawer={() => setVoiceDockMinimized(true)}
                onCloseDrawer={() => {
                  setVoiceDockMinimized(false);
                  setVoiceDockOpen(false);
                }}
                onVoiceStateChange={setVoiceMiniState}
              />
            </aside>
          </div>

          {voiceDockMinimized && (
            <button
              type="button"
              className="voice-mini-fab"
              onClick={() => setVoiceDockMinimized(false)}
              aria-label="Open AI Voice assistant"
            >
              <span className="voice-mini-fab__dot" />
              <Mic size={16} />
              <span>
                {voiceMiniState.speaking
                  ? "AI Voice Speaking..."
                  : voiceMiniState.active
                    ? voiceMiniState.muted
                      ? "AI Voice (Muted)"
                      : "AI Voice · Listening..."
                    : "Open AI Voice"}
              </span>
            </button>
          )}
        </>
      )}

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) =>
          setToasts((prev) => prev.filter((item) => item.id !== id))
        }
      />

      <ConfirmModal
        dialog={confirmDialog}
        onCancel={() => setConfirmDialog(null)}
      />
    </div>
  );
}

export default App;
