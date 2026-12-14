import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Box,
  CheckCircle2,
  CreditCard,
  Image as ImageIcon,
  MapPin,
  Mic,
  Minus,
  PackageCheck,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Star,
  Trash2,
  Truck,
  UserCheck,
} from "lucide-react";

import {
  fetchShopProductDetail,
  saveShopProfile,
  trackShopOrderApi,
} from "../api/client";
import type { ViewerPresetAngle } from "../components/commerce/ProductViewer3D";
import { StudioImageGallery } from "../components/commerce/StudioImageGallery";

const ProductViewer3D = lazy(() =>
  import("../components/commerce/ProductViewer3D").then((m) => ({
    default: m.ProductViewer3D,
  })),
);
import type {
  ShopCartSummary,
  ShopCategoriesResponse,
  ShopCustomerProfile,
  ShopDemoOrder,
  ShopOrderTrackResponse,
  ShopProduct,
  ShopProductDetailResponse,
  ShopValidateCheckoutResponse,
} from "../types/commerce";
import type { PageId } from "../types/navigation";
import { formatCurrency } from "../utils/format";
import { isCheckoutValidForCart } from "../utils/voiceStateSync";

/* ===================== 1. CATEGORIES PAGE ===================== */

export function CategoriesPage({
  categoriesData,
  onSelectCategoryFilter,
}: {
  categoriesData: ShopCategoriesResponse | null;
  onSelectCategoryFilter: (category: string, subcategory?: string) => void;
}) {
  const categories = categoriesData?.categories ?? [];

  return (
    <div className="page-stack">
      <section className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>Marketplace Departments &amp; Subcategories</h3>
            <p className="card-subtitle">
              Select any category or specialized collection across 100 SQLite catalog items
            </p>
          </div>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => onSelectCategoryFilter("All")}
          >
            Browse All 100 Products
          </button>
        </div>

        <div className="categories-directory-grid">
          {categories.map((cat) => (
            <div key={cat.category} className="glass-inset category-directory-card">
              <div className="category-directory-card__top">
                {cat.hero_image_url && (
                  <img
                    src={cat.hero_image_url}
                    alt={cat.category}
                    className="category-directory-card__thumb"
                    loading="lazy"
                  />
                )}
                <div style={{ flex: 1 }}>
                  <div className="title-row">
                    <h4>{cat.category}</h4>
                    <span className="pill-badge pill-badge--cyan">{cat.product_count} SKUs</span>
                  </div>
                  <p className="mini-sub">
                    Price range: {formatCurrency(cat.min_price)} – {formatCurrency(cat.max_price)} ·{" "}
                    {cat.total_simulated_units} simulated units
                  </p>
                  <button
                    type="button"
                    className="btn-link"
                    onClick={() => onSelectCategoryFilter(cat.category)}
                  >
                    Shop All {cat.category} <ArrowRight size={13} />
                  </button>
                </div>
              </div>

              <div className="subcategory-chip-grid">
                {cat.subcategories.map((sub) => (
                  <button
                    key={sub.subcategory}
                    type="button"
                    className="subcategory-chip-btn"
                    onClick={() => onSelectCategoryFilter(cat.category, sub.subcategory)}
                  >
                    <strong>{sub.subcategory}</strong>
                    <span className="mini-sub">
                      {sub.product_count} items · from {formatCurrency(sub.min_price)}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

/* ===================== 2. PRODUCT DETAILS PAGE ===================== */

export function ProductDetailsPage({
  productId,
  onBackToProducts,
  onOpenProduct,
  onAddToCart,
  onBuyNow,
  onNavigateVoice,
  preferredViewMode = "3d",
  viewerAutoRotate = true,
  viewerPresetSignal = null,
  viewerZoomSignal = null,
  voiceColorSelection = null,
}: {
  productId: string | null;
  onBackToProducts: () => void;
  onOpenProduct: (id: string) => void;
  onAddToCart: (product: ShopProduct, variant: string, quantity: number, color?: string) => void;
  onBuyNow: (product: ShopProduct, variant: string, quantity: number, color?: string) => void;
  onNavigateVoice: () => void;
  preferredViewMode?: "3d" | "photos";
  viewerAutoRotate?: boolean;
  viewerPresetSignal?: { preset: ViewerPresetAngle; nonce: number } | null;
  viewerZoomSignal?: { direction: "in" | "out"; nonce: number } | null;
  voiceColorSelection?: { productId: string; color: string; nonce: number } | null;
}) {
  const [detail, setDetail] = useState<ShopProductDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedVariant, setSelectedVariant] = useState<string>("");
  const [selectedColor, setSelectedColor] = useState<string>("");
  const [viewMode, setViewMode] = useState<"3d" | "photos">(preferredViewMode);
  const [quantity, setQuantity] = useState<number>(1);
  const [retryNonce, setRetryNonce] = useState<number>(0);
  const detailHeroRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!productId) return;
    const raf = window.requestAnimationFrame(() => {
      detailHeroRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return () => window.cancelAnimationFrame(raf);
  }, [productId]);

  useEffect(() => {
    setViewMode(preferredViewMode);
  }, [preferredViewMode, viewerPresetSignal]);

  useEffect(() => {
    if (!voiceColorSelection || !detail || voiceColorSelection.productId !== detail.product.id) {
      return;
    }
    setSelectedColor(voiceColorSelection.color);
  }, [voiceColorSelection, detail]);

  useEffect(() => {
    if (!productId) return;
    let active = true;
    setLoading(true);
    setError(null);
    setQuantity(1);
    void fetchShopProductDetail(productId)
      .then((res) => {
        if (!active) return;
        setDetail(res);
        setSelectedVariant(res.product.sizes[0] ?? "Standard");
        setSelectedColor(res.product.colors?.[0] ?? "");
        setViewMode(res.product.model_3d_url ? preferredViewMode : "photos");
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load product details");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [productId, preferredViewMode, retryNonce]);

  if (!productId) {
    return (
      <div className="glass-card section-card">
        <h3>No Product Selected</h3>
        <p className="mini-sub">Select any product card to view details, options, and customer reviews.</p>
        <button type="button" className="btn-primary" onClick={onBackToProducts}>
          Browse Products
        </button>
      </div>
    );
  }

  if (loading) {
    return <div className="glass-card section-card"><p className="mini-sub">Loading product details...</p></div>;
  }

  if (error || !detail) {
    return (
      <div className="glass-card section-card">
        <p className="banner-error">{error ?? "Product not found."}</p>
        <div className="btn-row">
          <button
            type="button"
            className="btn-primary"
            onClick={() => setRetryNonce((prev) => prev + 1)}
          >
            Retry
          </button>
          <button type="button" className="btn-secondary" onClick={onBackToProducts}>
            Back to Catalog
          </button>
        </div>
      </div>
    );
  }

  const { product, reviews, related_products } = detail;
  const galleryImages =
    product.images && product.images.length > 0 ? product.images : [product.image_url];
  const has3dModel = Boolean(product.model_3d_url);

  const specEntries: Array<[string, string]> = [
    ["Brand", product.brand],
    ["Highlights", product.fabric_or_spec],
  ];
  if (product.warranty) specEntries.push(["Warranty", product.warranty]);
  if (product.fit) specEntries.push(["Fit", product.fit]);
  if (product.style) specEntries.push(["Style", product.style]);
  if (product.age_group) specEntries.push(["Age Group", product.age_group]);
  if (product.dimensions) specEntries.push(["Dimensions", product.dimensions]);
  if (product.material) specEntries.push(["Material", product.material]);

  return (
    <div ref={detailHeroRef} className="page-stack">
      <div className="detail-breadcrumb-row">
        <button type="button" className="btn-secondary btn-sm" onClick={onBackToProducts}>
          <ArrowLeft size={14} /> Back to Products
        </button>
        <span className="mini-sub">
          {product.category} / {product.subcategory} / SKU: <strong>{product.id}</strong>
        </span>
      </div>

      <section className="glass-card product-detail-grid">
        <div className="product-detail-gallery">
          {has3dModel && (
            <div className="viewer-mode-tabs" role="tablist" aria-label="Product viewer mode">
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "3d"}
                className={`viewer-mode-tab${viewMode === "3d" ? " viewer-mode-tab--active" : ""}`}
                onClick={() => setViewMode("3d")}
              >
                <Box size={15} />
                <span>3D Interactive View</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === "photos"}
                className={`viewer-mode-tab${viewMode === "photos" ? " viewer-mode-tab--active" : ""}`}
                onClick={() => setViewMode("photos")}
              >
                <ImageIcon size={15} />
                <span>Product Photos</span>
              </button>
            </div>
          )}

          {has3dModel && viewMode === "3d" && product.model_3d_url ? (
            <Suspense
              fallback={
                <div className="viewer3d-stage">
                  <div className="viewer3d-overlay">
                    <div className="viewer3d-spinner" />
                    <span>Preparing 3D Viewer...</span>
                  </div>
                </div>
              }
            >
              <ProductViewer3D
                modelUrl={product.model_3d_url}
                productTitle={product.title}
                autoRotate={viewerAutoRotate}
                presetSignal={viewerPresetSignal}
                zoomSignal={viewerZoomSignal}
              />
            </Suspense>
          ) : (
            <StudioImageGallery
              images={galleryImages}
              productTitle={product.title}
              has3dUnavailableNotice={!has3dModel}
            />
          )}
        </div>

        <div className="product-detail-info">
          <div className="detail-tag-row">
            <span className="pill-badge pill-badge--cyan">{product.brand}</span>
            <span className="pill-badge pill-badge--purple">{product.tag}</span>
            <span
              className={`badge ${
                !product.in_stock
                  ? "badge--danger"
                  : product.low_stock
                  ? "badge--warn"
                  : "badge--ok"
              }`}
            >
              Simulated Stock: {product.simulated_stock_qty} units
            </span>
          </div>

          <h2 className="product-detail-title">{product.title}</h2>

          <div className="detail-rating-row">
            <span className="flipkart-rating-pill">
              {product.rating.toFixed(1)} <Star size={12} fill="currentColor" />
            </span>
            <span className="mini-sub">
              {product.review_count.toLocaleString()} verified ratings
            </span>
          </div>

          <div className="price-stack-row">
            <strong className="quickview-price">{formatCurrency(product.price)}</strong>
            <span className="mrp-strike">{formatCurrency(product.mrp)}</span>
            <span className="save-green">{product.discount_percent}% off</span>
          </div>

          <p className="detail-description">{product.description}</p>

          <div className="glass-inset detail-specs-box">
            {specEntries.map(([label, val]) => (
              <div key={label}>
                <strong>{label}:</strong> <span>{val}</span>
              </div>
            ))}
            <div className="delivery-micro-row">
              <Truck size={14} className="text-cyan" />
              <span>{product.delivery_note} · Simulated Prototype Inventory</span>
            </div>
          </div>

          <div>
            <span className="mini-sub" style={{ display: "block", marginBottom: "8px" }}>
              Select Size / Option:
            </span>
            <div className="size-chip-row">
              {product.sizes.map((sz) => (
                <button
                  key={sz}
                  type="button"
                  className={`size-chip${selectedVariant === sz ? " size-chip--active" : ""}`}
                  onClick={() => setSelectedVariant(sz)}
                >
                  {sz}
                </button>
              ))}
            </div>
          </div>

          {product.colors && product.colors.length > 0 && (
            <div>
              <span className="mini-sub" style={{ display: "block", marginBottom: "8px" }}>
                Select Colour:
              </span>
              <div className="size-chip-row">
                {product.colors.map((clr) => (
                  <button
                    key={clr}
                    type="button"
                    className={`size-chip${selectedColor === clr ? " size-chip--active" : ""}`}
                    onClick={() => setSelectedColor(clr)}
                  >
                    {clr}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="detail-action-row">
            <div className="qty-stepper">
              <button
                type="button"
                className="icon-chip-btn"
                onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                aria-label="Decrease quantity"
              >
                <Minus size={14} />
              </button>
              <span>{quantity}</span>
              <button
                type="button"
                className="icon-chip-btn"
                onClick={() =>
                  setQuantity((q) => Math.min(product.simulated_stock_qty || 1, q + 1))
                }
                aria-label="Increase quantity"
              >
                <Plus size={14} />
              </button>
            </div>

            <button
              type="button"
              className="btn-secondary"
              disabled={!product.in_stock}
              onClick={() =>
                onAddToCart(
                  product,
                  selectedVariant || product.sizes[0],
                  quantity,
                  selectedColor || product.colors?.[0],
                )
              }
            >
              <ShoppingCart size={16} /> Add to Cart
            </button>
            <button
              type="button"
              className="btn-primary"
              disabled={!product.in_stock}
              onClick={() =>
                onBuyNow(
                  product,
                  selectedVariant || product.sizes[0],
                  quantity,
                  selectedColor || product.colors?.[0],
                )
              }
            >
              Buy Now
            </button>
            <button type="button" className="btn-secondary" onClick={onNavigateVoice}>
              <Mic size={15} /> Ask AI_ShopNow
            </button>
          </div>
        </div>
      </section>

      {/* Verified Customer Reviews */}
      <section className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>Verified Customer Reviews ({reviews.length})</h3>
            <p className="card-subtitle">Real customer feedback and ratings for this product</p>
          </div>
        </div>

        <div className="reviews-card-grid">
          {reviews.map((rev, idx) => (
            <article key={`${rev.reviewer_name}-${idx}`} className="glass-inset review-mini-card">
              <div className="review-mini-card__head">
                <strong>{rev.reviewer_name}</strong>
                <span className="flipkart-rating-pill">
                  {rev.rating}.0 <Star size={10} fill="currentColor" />
                </span>
              </div>
              <div className="review-mini-card__title">{rev.title}</div>
              <p className="mini-sub">{rev.comment}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Related Products */}
      {related_products.length > 0 && (
        <section className="glass-card section-card">
          <div className="card-header">
            <h3>Similar Products</h3>
          </div>
          <div className="home-featured-grid">
            {related_products.map((rel) => (
              <button
                key={rel.id}
                type="button"
                className="glass-inset related-mini-card"
                onClick={() => onOpenProduct(rel.id)}
              >
                <img src={rel.image_url} alt={rel.title} loading="lazy" />
                <strong>{rel.title}</strong>
                <span className="storefront-price">{formatCurrency(rel.price)}</span>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

/* ===================== 3. SHOPPING CART PAGE ===================== */

export function ShoppingCartPage({
  cart,
  onUpdateQty,
  onUpdateVariant,
  onRemoveItem,
  onClearCart,
  onProceedCheckout,
  onBrowseProducts,
  onOpenVoice,
}: {
  cart: ShopCartSummary | null;
  onUpdateQty: (
    productId: string,
    quantity: number,
    variant: string,
    color?: string,
  ) => void;
  onUpdateVariant: (
    productId: string,
    newSize: string | undefined,
    newColor: string | undefined,
    currentVariant: string,
    currentColor?: string,
  ) => void;
  onRemoveItem: (productId: string, variant: string, color?: string) => void;
  onClearCart: () => void;
  onProceedCheckout: () => void;
  onBrowseProducts: () => void;
  onOpenVoice: () => void;
}) {
  const items = cart?.items ?? [];

  return (
    <div className="page-stack">
      <section className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>Your Shopping Cart ({cart?.item_count ?? 0} item(s))</h3>
            <p className="card-subtitle">
              All prices, variants, and availability are verified live before checkout
            </p>
          </div>
          {items.length > 0 && (
            <button type="button" className="btn-secondary btn-sm" onClick={onClearCart}>
              <Trash2 size={14} /> Clear Cart
            </button>
          )}
        </div>

        {items.length === 0 ? (
          <div className="empty-panel">
            <ShoppingBag size={36} className="text-muted" />
            <h4>Your cart is currently empty</h4>
            <p className="mini-sub">
              Browse products or ask AI_ShopNow: &ldquo;Add the second headphone to my cart&rdquo;.
            </p>
            <div className="btn-row">
              <button type="button" className="btn-primary" onClick={onBrowseProducts}>
                Browse Products
              </button>
              <button type="button" className="btn-secondary" onClick={onOpenVoice}>
                <Mic size={15} /> Shop by Voice
              </button>
            </div>
          </div>
        ) : (
          <div className="cart-page-grid">
            <div className="cart-lines-stack">
              {items.map((line) => (
                <article
                  key={`${line.product_id}-${line.selected_variant}-${line.selected_color ?? ""}`}
                  className="glass-inset cart-page-line"
                >
                  <img
                    src={line.image_url}
                    alt={line.title}
                    className="cart-page-line__img"
                  />
                  <div className="cart-page-line__info">
                    <strong>{line.title}</strong>
                    <div className="mini-sub">
                      {line.brand} · {line.category} · {line.simulated_stock_qty} simulated in stock
                    </div>
                    <div className="cart-variant-editors">
                      {line.available_sizes && line.available_sizes.length > 0 && (
                        <label className="cart-inline-select">
                          <span className="mini-sub">Size:</span>
                          <select
                            className="select-control"
                            value={line.selected_variant}
                            onChange={(e) =>
                              onUpdateVariant(
                                line.product_id,
                                e.target.value,
                                line.selected_color,
                                line.selected_variant,
                                line.selected_color,
                              )
                            }
                            aria-label={`Select size for ${line.title}`}
                          >
                            {line.available_sizes.map((sz) => (
                              <option key={sz} value={sz}>
                                {sz}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      {line.available_colors && line.available_colors.length > 0 && (
                        <label className="cart-inline-select">
                          <span className="mini-sub">Colour:</span>
                          <select
                            className="select-control"
                            value={line.selected_color || line.available_colors[0]}
                            onChange={(e) =>
                              onUpdateVariant(
                                line.product_id,
                                line.selected_variant,
                                e.target.value,
                                line.selected_variant,
                                line.selected_color,
                              )
                            }
                            aria-label={`Select colour for ${line.title}`}
                          >
                            {line.available_colors.map((clr) => (
                              <option key={clr} value={clr}>
                                {clr}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                    </div>
                    <div className="price-stack-row">
                      <strong>{formatCurrency(line.unit_price)}</strong>
                      <span className="mrp-strike">{formatCurrency(line.mrp)}</span>
                      <span className="mini-sub">× {line.quantity} = </span>
                      <strong className="text-cyan">{formatCurrency(line.line_total)}</strong>
                    </div>
                  </div>
                  <div className="cart-page-line__actions">
                    <div className="qty-stepper">
                      <button
                        type="button"
                        className="icon-chip-btn"
                        onClick={() =>
                          onUpdateQty(
                            line.product_id,
                            line.quantity - 1,
                            line.selected_variant,
                            line.selected_color,
                          )
                        }
                        aria-label="Decrease quantity"
                      >
                        <Minus size={13} />
                      </button>
                      <span>{line.quantity}</span>
                      <button
                        type="button"
                        className="icon-chip-btn"
                        disabled={line.quantity >= line.simulated_stock_qty}
                        onClick={() =>
                          onUpdateQty(
                            line.product_id,
                            line.quantity + 1,
                            line.selected_variant,
                            line.selected_color,
                          )
                        }
                        aria-label="Increase quantity"
                      >
                        <Plus size={13} />
                      </button>
                    </div>
                    <button
                      type="button"
                      className="icon-btn"
                      onClick={() =>
                        onRemoveItem(line.product_id, line.selected_variant, line.selected_color)
                      }
                      aria-label={`Remove ${line.title}`}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </article>
              ))}
            </div>

            <aside className="glass-inset cart-summary-box">
              <h4>Order Summary</h4>
              <div className="summary-kv-list">
                <div>
                  <span>Total MRP</span>
                  <span>{formatCurrency(cart?.total_mrp ?? 0)}</span>
                </div>
                <div>
                  <span>Total Savings</span>
                  <span className="save-green">-{formatCurrency(cart?.total_savings ?? 0)}</span>
                </div>
                <div>
                  <span>Subtotal</span>
                  <span>{formatCurrency(cart?.subtotal ?? 0)}</span>
                </div>
                <div>
                  <span>
                    Delivery Fee{" "}
                    {(cart?.delivery_fee ?? 0) === 0 ? "(Free ≥ ₹999)" : ""}
                  </span>
                  <span>
                    {(cart?.delivery_fee ?? 0) === 0
                      ? "FREE"
                      : formatCurrency(cart?.delivery_fee ?? 0)}
                  </span>
                </div>
                <div className="summary-kv-total">
                  <strong>Final Total</strong>
                  <strong>{formatCurrency(cart?.total_amount ?? 0)}</strong>
                </div>
              </div>

              <button
                type="button"
                className="btn-primary"
                style={{ width: "100%" }}
                onClick={onProceedCheckout}
              >
                <ShieldCheck size={16} /> Proceed to Demo Checkout
              </button>
              <button
                type="button"
                className="btn-secondary"
                style={{ width: "100%" }}
                onClick={onOpenVoice}
              >
                <Mic size={15} /> Say &ldquo;Place My Order&rdquo; via Voice
              </button>
            </aside>
          </div>
        )}
      </section>
    </div>
  );
}

/* ===================== 4. CHECKOUT PAGE (DEMO ONLY) ===================== */

export function CheckoutPage({
  cart,
  profile,
  pendingCheckout,
  lastPlacedOrder,
  busy,
  onValidateCheckout,
  onConfirmDemoOrder,
  onCancelPendingCheckout,
  onNavigate,
  onTrackOrder,
}: {
  cart: ShopCartSummary | null;
  profile: ShopCustomerProfile | null;
  pendingCheckout: ShopValidateCheckoutResponse | null;
  lastPlacedOrder: ShopDemoOrder | null;
  busy: boolean;
  onValidateCheckout: (name: string, phone: string, address: string) => void;
  onConfirmDemoOrder: (checkoutId: string) => void;
  onCancelPendingCheckout: (checkoutId?: string) => void;
  onNavigate: (page: PageId) => void;
  onTrackOrder: (orderCode: string) => void;
}) {
  const [recipientName, setRecipientName] = useState(profile?.full_name ?? "Vijay");
  const [recipientPhone, setRecipientPhone] = useState(profile?.phone ?? "+91 98450 12345");
  const [addressText, setAddressText] = useState(
    profile?.formatted_address ?? "42, 12th Main Road, Indiranagar, Bengaluru, Karnataka - 560038",
  );
  const [confirmChecked, setConfirmChecked] = useState(false);

  useEffect(() => {
    setConfirmChecked(false);
  }, [pendingCheckout?.checkout_id, cart?.cart_version]);

  useEffect(() => {
    if (profile) {
      setRecipientName(profile.full_name);
      setRecipientPhone(profile.phone);
      setAddressText(profile.formatted_address);
    }
  }, [profile]);

  const items = cart?.items ?? [];
  const validPendingCheckout = isCheckoutValidForCart(pendingCheckout, cart)
    ? pendingCheckout
    : null;

  return (
    <div className="page-stack">
      <section className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>Demo Checkout (No Real Payment Collected)</h3>
            <p className="card-subtitle">
              Two-step confirmation lock: validate totals first, then explicitly confirm demo order placement.
            </p>
          </div>
          <span className="pill-badge pill-badge--purple">
            <CreditCard size={13} /> Demo Order Mode · Zero Charge
          </span>
        </div>

        {lastPlacedOrder && (
          <div className="glass-inset checkout-receipt-banner">
            <CheckCircle2 size={24} className="text-green" />
            <div style={{ flex: 1 }}>
              <strong>AI_ShopNow Order Receipt · Created by Vijay</strong>
              <p className="mini-sub">
                Order <strong>{lastPlacedOrder.order_code}</strong> · Total{" "}
                {formatCurrency(lastPlacedOrder.total_amount)} · Delivery to{" "}
                {lastPlacedOrder.customer_name} expected {lastPlacedOrder.estimated_delivery} (Demo
                Order).
              </p>
            </div>
            <div className="btn-row">
              <button
                type="button"
                className="btn-primary btn-sm"
                onClick={() => onTrackOrder(lastPlacedOrder.order_code)}
              >
                Track Demo Order
              </button>
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => onNavigate("my_orders")}
              >
                View My Orders
              </button>
            </div>
          </div>
        )}

        {items.length === 0 ? (
          <div className="empty-panel">
            <p className="mini-sub">Add products to your cart before starting demo checkout.</p>
            <button type="button" className="btn-primary" onClick={() => onNavigate("products")}>
              Browse Storefront
            </button>
          </div>
        ) : (
          <div className="cart-page-grid">
            <div className="page-stack">
              <div className="glass-inset checkout-step-card">
                <div className="title-row">
                  <MapPin size={16} className="text-cyan" />
                  <h4>Step 1: Delivery Details &amp; Validation</h4>
                </div>
                <div className="form-grid-2">
                  <label className="field-group">
                    <span>Recipient Name</span>
                    <input
                      type="text"
                      value={recipientName}
                      onChange={(e) => setRecipientName(e.target.value)}
                      className="text-input"
                    />
                  </label>
                  <label className="field-group">
                    <span>Demo Mobile Number</span>
                    <input
                      type="tel"
                      value={recipientPhone}
                      onChange={(e) => setRecipientPhone(e.target.value)}
                      className="text-input"
                      placeholder="+91 98450 12345"
                    />
                  </label>
                  <label className="field-group" style={{ gridColumn: "1 / -1" }}>
                    <span>Delivery Address</span>
                    <input
                      type="text"
                      value={addressText}
                      onChange={(e) => setAddressText(e.target.value)}
                      className="text-input"
                    />
                  </label>
                </div>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={busy}
                  onClick={() => onValidateCheckout(recipientName, recipientPhone, addressText)}
                >
                  {busy ? "Validating..." : "Validate Cart & Prepare Order Read-Back"}
                </button>
              </div>

              {cart?.requires_fresh_confirmation && !validPendingCheckout && (
                <div className="glass-inset" style={{ padding: "12px 14px", borderRadius: "12px", border: "1px solid var(--accent-amber, #f59e0b)" }}>
                  <strong>Cart Updated (v{cart.cart_version ?? 0}) — Fresh Confirmation Required</strong>
                  <p className="mini-sub" style={{ marginTop: "4px" }}>
                    Your cart items or quantities changed. Click Step 1 above to validate the revised order summary before confirming.
                  </p>
                </div>
              )}

              {validPendingCheckout && (
                <div className="glass-inset checkout-step-card checkout-confirm-card">
                  <div className="title-row">
                    <ShieldCheck size={18} className="text-green" />
                    <h4>
                      Step 2: Explicit Confirmation Required ({validPendingCheckout.checkout_id} · Cart v{validPendingCheckout.cart_version ?? cart?.cart_version ?? 0})
                    </h4>
                  </div>
                  <p className="mini-sub">{validPendingCheckout.message}</p>
                  <label className="confirm-checkbox-row">
                    <input
                      type="checkbox"
                      checked={confirmChecked}
                      onChange={(e) => setConfirmChecked(e.target.checked)}
                    />
                    <span>
                      I confirm this is a <strong>Demo Order</strong> for{" "}
                      <strong>{formatCurrency(validPendingCheckout.total_amount)}</strong> and no real payment
                      is charged.
                    </span>
                  </label>
                  <div className="btn-row">
                    <button
                      type="button"
                      className="btn-primary"
                      disabled={busy || !confirmChecked}
                      onClick={() => onConfirmDemoOrder(validPendingCheckout.checkout_id)}
                    >
                      Yes, Confirm &amp; Place Demo Order
                    </button>
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={busy}
                      onClick={() => {
                        setConfirmChecked(false);
                        onCancelPendingCheckout(validPendingCheckout.checkout_id);
                      }}
                    >
                      No, Cancel Checkout
                    </button>
                  </div>
                </div>
              )}
            </div>

            <aside className="glass-inset cart-summary-box">
              <h4>Order Summary</h4>
              <div className="mini-items-list">
                {items.map((i) => (
                  <div
                    key={`${i.product_id}-${i.selected_variant}-${i.selected_color ?? ""}`}
                    className="mini-line-row"
                  >
                    <span>
                      {i.quantity} × {i.title} ({i.selected_variant}
                      {i.selected_color ? `, ${i.selected_color}` : ""})
                    </span>
                    <strong>{formatCurrency(i.line_total)}</strong>
                  </div>
                ))}
              </div>
              <div className="summary-kv-list">
                <div>
                  <span>Total Savings</span>
                  <span className="save-green">-{formatCurrency(cart?.total_savings ?? 0)}</span>
                </div>
                <div>
                  <span>Subtotal</span>
                  <span>{formatCurrency(cart?.subtotal ?? 0)}</span>
                </div>
                <div>
                  <span>Delivery</span>
                  <span>
                    {(cart?.delivery_fee ?? 0) === 0
                      ? "FREE"
                      : formatCurrency(cart?.delivery_fee ?? 0)}
                  </span>
                </div>
                <div className="summary-kv-total">
                  <strong>Payable (Demo)</strong>
                  <strong>{formatCurrency(cart?.total_amount ?? 0)}</strong>
                </div>
              </div>
            </aside>
          </div>
        )}
      </section>
    </div>
  );
}

/* ===================== 5. MY ORDERS PAGE ===================== */

export function MyOrdersPage({
  orders,
  onTrackOrder,
  onBrowseProducts,
}: {
  orders: ShopDemoOrder[];
  onTrackOrder: (orderCode: string) => void;
  onBrowseProducts: () => void;
}) {
  return (
    <div className="page-stack">
      <section className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>My Orders ({orders.length})</h3>
            <p className="card-subtitle">
              AI_ShopNow order receipts · Created by Vijay (Demo Order mode)
            </p>
          </div>
          <span className="pill-badge pill-badge--purple">Simulated Demo Orders</span>
        </div>

        {orders.length === 0 ? (
          <div className="empty-panel">
            <PackageCheck size={36} className="text-muted" />
            <h4>No demo orders placed yet</h4>
            <p className="mini-sub">
              Add items to your cart or place a voice order to see your demo receipts and audit logs here.
            </p>
            <button type="button" className="btn-primary" onClick={onBrowseProducts}>
              Start Shopping
            </button>
          </div>
        ) : (
          <div className="orders-stack">
            {orders.map((order) => (
              <article key={order.order_code} className="glass-inset demo-order-card">
                <div className="demo-order-card__head">
                  <div>
                    <div className="title-row">
                      <strong>{order.order_code}</strong>
                      <span className="badge badge--ok">{order.status}</span>
                      <span className="badge badge--info">Demo Order</span>
                      <span className="pill-badge pill-badge--cyan">{order.language_used}</span>
                    </div>
                    <p className="mini-sub">
                      {order.customer_name}
                      {order.customer_phone ? ` (${order.customer_phone})` : ""} ·{" "}
                      {order.delivery_address} · Est. Delivery: {order.estimated_delivery}
                    </p>
                  </div>
                  <div className="demo-order-card__right">
                    <strong className="quickview-price">{formatCurrency(order.total_amount)}</strong>
                    <button
                      type="button"
                      className="btn-secondary btn-sm"
                      onClick={() => onTrackOrder(order.order_code)}
                    >
                      <Truck size={14} /> Track Order
                    </button>
                  </div>
                </div>

                <div className="mini-items-list">
                  {order.items.map((item) => (
                    <div key={item.id} className="mini-line-row">
                      <span>
                        {item.quantity} × {item.product_title} ({item.selected_variant}
                        {item.selected_color ? `, ${item.selected_color}` : ""})
                      </span>
                      <span>{formatCurrency(item.line_total)}</span>
                    </div>
                  ))}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

/* ===================== 6. ORDER TRACKING PAGE ===================== */

export function OrderTrackingPage({
  initialOrderCode,
  recentOrders,
}: {
  initialOrderCode: string | null;
  recentOrders: ShopDemoOrder[];
}) {
  const [queryCode, setQueryCode] = useState(
    initialOrderCode || recentOrders[0]?.order_code || "",
  );
  const [result, setResult] = useState<ShopOrderTrackResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function runTrack(code: string) {
    const clean = code.trim();
    if (!clean) return;
    setLoading(true);
    setError(null);
    try {
      const res = await trackShopOrderApi(clean);
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "Order lookup failed");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const nextCode = initialOrderCode || recentOrders[0]?.order_code;
    if (nextCode) {
      setQueryCode(nextCode);
      void runTrack(nextCode);
    }
  }, [initialOrderCode, recentOrders]);

  return (
    <div className="page-stack">
      <section className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>Order Tracking &amp; Fulfillment Status</h3>
            <p className="card-subtitle">
              Track simulated demo orders (DEMO-ORD-*) or inspect historical Olist archive records honestly
            </p>
          </div>
        </div>

        <form
          className="track-search-row"
          onSubmit={(e) => {
            e.preventDefault();
            void runTrack(queryCode);
          }}
        >
          <input
            type="text"
            value={queryCode}
            onChange={(e) => setQueryCode(e.target.value)}
            placeholder="Enter Demo Order Code (e.g. DEMO-ORD-...) or Olist Order ID..."
            className="text-input"
            style={{ flex: 1 }}
          />
          <button type="submit" className="btn-primary" disabled={loading}>
            <Search size={15} /> {loading ? "Searching..." : "Track Order"}
          </button>
        </form>

        {recentOrders.length > 0 && (
          <div className="quick-order-pills">
            <span className="mini-sub">Recent Demo Orders:</span>
            {recentOrders.slice(0, 5).map((o) => (
              <button
                key={o.order_code}
                type="button"
                className="chip-btn"
                onClick={() => {
                  setQueryCode(o.order_code);
                  void runTrack(o.order_code);
                }}
              >
                {o.order_code}
              </button>
            ))}
          </div>
        )}

        {error && <p className="banner-error">{error}</p>}

        {result?.order && (
          <div className="glass-inset tracking-result-card">
            <div className="title-row">
              <Truck size={18} className="text-cyan" />
              <h4>{result.order.order_code}</h4>
              <span className="badge badge--ok">{result.order.status}</span>
              <span className="badge badge--purple">Simulated Demo Shipment</span>
            </div>
            <p className="mini-sub">{result.message}</p>

            <div className="tracking-steps-grid">
              {result.order.tracking_steps.map((step, i) => (
                <div
                  key={step.label}
                  className={`tracking-step${step.done ? " tracking-step--done" : ""}`}
                >
                  <span className="tracking-step__dot">{i + 1}</span>
                  <div>
                    <strong>{step.label}</strong>
                    <div className="mini-sub">{step.timestamp}</div>
                  </div>
                </div>
              ))}
            </div>

            {result.order.audit_trail.length > 0 && (
              <div className="audit-trail-box">
                <strong>Order Audit Trail (`order_audit_logs`):</strong>
                {result.order.audit_trail.map((log, i) => (
                  <div key={`${log.action}-${i}`} className="mini-line-row">
                    <span>
                      <code>{log.action}</code> by {log.actor}
                    </span>
                    <span className="mini-sub">{new Date(log.created_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {result?.is_historical_archive && result.historical_order && (
          <div className="glass-inset tracking-result-card">
            <div className="title-row">
              <ShieldAlert size={18} className="text-amber" />
              <h4>Historical Kaggle Olist Archive Record</h4>
              <span className="badge badge--warn">Not Live Tracking</span>
            </div>
            <p className="mini-sub">{result.message}</p>
          </div>
        )}
      </section>
    </div>
  );
}

/* ===================== 7. CUSTOMER PROFILE PAGE ===================== */

export function CustomerProfilePage({
  profile,
  onProfileUpdated,
  onNotify,
}: {
  profile: ShopCustomerProfile | null;
  onProfileUpdated: (next: ShopCustomerProfile) => void;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
}) {
  const [form, setForm] = useState({
    full_name: profile?.full_name ?? "Vijay",
    email: profile?.email ?? "vijay@aishopnow-demo.in",
    phone: profile?.phone ?? "+91 98450 12345",
    address_line: profile?.address_line ?? "42, 12th Main Road, Indiranagar",
    city: profile?.city ?? "Bengaluru",
    state: profile?.state ?? "Karnataka",
    pincode: profile?.pincode ?? "560038",
    preferred_language: profile?.preferred_language ?? "English",
  });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (profile) {
      setForm({
        full_name: profile.full_name,
        email: profile.email,
        phone: profile.phone,
        address_line: profile.address_line,
        city: profile.city,
        state: profile.state,
        pincode: profile.pincode,
        preferred_language: profile.preferred_language,
      });
    }
  }, [profile]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await saveShopProfile({
        session_id: profile?.session_id ?? "default",
        ...form,
      });
      onProfileUpdated(updated);
      onNotify("Customer profile & delivery address saved to SQLite", "success");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to save profile", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-stack">
      <form className="glass-card section-card" onSubmit={(e) => void handleSave(e)}>
        <div className="card-header">
          <div>
            <h3>Customer Profile &amp; Voice Preferences</h3>
            <p className="card-subtitle">
              Saved in `customer_profiles` (SQLite) and read automatically during voice checkout read-back
            </p>
          </div>
          <span className="pill-badge pill-badge--cyan">
            <UserCheck size={13} /> Demo Account
          </span>
        </div>

        <div className="form-grid-2">
          <label className="field-group">
            <span>Full Name</span>
            <input
              className="text-input"
              value={form.full_name}
              onChange={(e) => setForm((p) => ({ ...p, full_name: e.target.value }))}
              required
            />
          </label>
          <label className="field-group">
            <span>Email</span>
            <input
              type="email"
              className="text-input"
              value={form.email}
              onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
              required
            />
          </label>
          <label className="field-group">
            <span>Phone Number</span>
            <input
              className="text-input"
              value={form.phone}
              onChange={(e) => setForm((p) => ({ ...p, phone: e.target.value }))}
              required
            />
          </label>
          <label className="field-group">
            <span>Preferred Voice Language</span>
            <select
              className="select-control"
              value={form.preferred_language}
              onChange={(e) => setForm((p) => ({ ...p, preferred_language: e.target.value }))}
            >
              <option value="English">English</option>
              <option value="Telugu">Telugu (తెలుగు)</option>
              <option value="Hindi">Hindi (हिन्दी)</option>
              <option value="Kannada">Kannada (ಕನ್ನಡ)</option>
              <option value="Tamil">Tamil (தமிழ்)</option>
            </select>
          </label>
          <label className="field-group">
            <span>Street / Address Line</span>
            <input
              className="text-input"
              value={form.address_line}
              onChange={(e) => setForm((p) => ({ ...p, address_line: e.target.value }))}
              required
            />
          </label>
          <label className="field-group">
            <span>City</span>
            <input
              className="text-input"
              value={form.city}
              onChange={(e) => setForm((p) => ({ ...p, city: e.target.value }))}
              required
            />
          </label>
          <label className="field-group">
            <span>State</span>
            <input
              className="text-input"
              value={form.state}
              onChange={(e) => setForm((p) => ({ ...p, state: e.target.value }))}
              required
            />
          </label>
          <label className="field-group">
            <span>PIN Code</span>
            <input
              className="text-input"
              value={form.pincode}
              onChange={(e) => setForm((p) => ({ ...p, pincode: e.target.value }))}
              required
            />
          </label>
        </div>

        <div className="btn-row">
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? "Saving..." : "Save Profile to SQLite"}
          </button>
        </div>
      </form>
    </div>
  );
}
