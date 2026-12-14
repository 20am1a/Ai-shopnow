import { useMemo, useState, type RefObject } from "react";
import {
  Baby,
  GitCompareArrows,
  Home,
  Laptop,
  Search,
  Shirt,
  ShoppingBag,
  Sparkles,
  X,
} from "lucide-react";

import { compareShopProductsApi } from "../api/client";
import { ProductCard } from "../components/commerce/ProductCard";
import { VoiceShowcaseSection } from "../components/commerce/VoiceShowcaseSection";
import type {
  CommerceProductsResponse,
  ShopCompareResponse,
  ShopProduct,
} from "../types/commerce";
import { formatCurrency } from "../utils/format";
import type { VoiceDisplayState } from "../utils/voiceStateSync";

interface ProductsStorefrontPageProps {
  products: ShopProduct[];
  olistData: CommerceProductsResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onChangeSearch: (value: string) => void;
  selectedTopCategory: string;
  selectedSubcategory: string | null;
  onChangeCategory: (category: string, subcategory?: string | null) => void;
  onOpenProduct: (productId: string) => void;
  onAddToCart: (product: ShopProduct, variant?: string, color?: string) => void;
  onBuyNow: (product: ShopProduct, variant?: string, color?: string) => void;
  onRetry: () => void;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
  voiceShowcase?: VoiceDisplayState | null;
  voiceSectionRef?: RefObject<HTMLElement>;
  onClearVoiceShowcase?: () => void;
}

const DEPARTMENT_TABS = [
  { id: "All", label: "All Products", icon: ShoppingBag },
  { id: "Electronics", label: "Electronics", icon: Laptop },
  { id: "Men's Shirts", label: "Men's Fashion", icon: Shirt },
  { id: "Women's Dresses", label: "Women's Fashion", icon: Sparkles },
  { id: "Kids Clothing", label: "Kids Clothing", icon: Baby },
  { id: "Home & Living", label: "Home & Living", icon: Home },
] as const;

type PriceRangeId = "all" | "under_1000" | "under_3000" | "3000_15000" | "under_60000";

export function ProductsStorefrontPage({
  products,
  loading,
  globalSearch,
  onChangeSearch,
  selectedTopCategory,
  selectedSubcategory,
  onChangeCategory,
  onOpenProduct,
  onAddToCart,
  onBuyNow,
  onNotify,
  voiceShowcase = null,
  voiceSectionRef,
  onClearVoiceShowcase,
}: ProductsStorefrontPageProps) {
  const [priceRange, setPriceRange] = useState<PriceRangeId>("all");
  const [minRating, setMinRating] = useState<number>(0);
  const [sortBy, setSortBy] = useState<
    "featured" | "price_asc" | "price_desc" | "rating" | "discount"
  >("featured");
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareResult, setCompareResult] = useState<ShopCompareResponse | null>(null);
  const [comparing, setComparing] = useState(false);

  const filteredProducts = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    const normalizedCat =
      selectedTopCategory === "Kids' Wear" ? "Kids Clothing" : selectedTopCategory;

    const list = products.filter((item) => {
      if (normalizedCat !== "All" && item.category !== normalizedCat) {
        return false;
      }
      if (selectedSubcategory && item.subcategory !== selectedSubcategory) {
        return false;
      }
      if (priceRange === "under_1000" && item.price > 1000) return false;
      if (priceRange === "under_3000" && item.price > 3000) return false;
      if (priceRange === "3000_15000" && (item.price < 3000 || item.price > 15000)) {
        return false;
      }
      if (priceRange === "under_60000" && item.price > 60000) return false;
      if (minRating > 0 && item.rating < minRating) return false;
      if (!q) return true;
      return (
        item.title.toLowerCase().includes(q) ||
        item.brand.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.subcategory.toLowerCase().includes(q) ||
        item.fabric_or_spec.toLowerCase().includes(q) ||
        (item.material ?? "").toLowerCase().includes(q) ||
        (item.colors ?? []).some((c) => c.toLowerCase().includes(q)) ||
        item.description.toLowerCase().includes(q)
      );
    });

    if (sortBy === "price_asc") {
      return [...list].sort((a, b) => a.price - b.price);
    }
    if (sortBy === "price_desc") {
      return [...list].sort((a, b) => b.price - a.price);
    }
    if (sortBy === "rating") {
      return [...list].sort((a, b) => b.rating - a.rating || b.review_count - a.review_count);
    }
    if (sortBy === "discount") {
      return [...list].sort((a, b) => b.discount_percent - a.discount_percent);
    }
    return list;
  }, [products, globalSearch, selectedTopCategory, selectedSubcategory, priceRange, minRating, sortBy]);

  function toggleCompare(id: string) {
    setCompareIds((prev) => {
      if (prev.includes(id)) {
        return prev.filter((x) => x !== id);
      }
      if (prev.length >= 4) {
        onNotify("Select up to 4 products to compare side by side", "info");
        return prev;
      }
      return [...prev, id];
    });
  }

  async function handleRunCompare() {
    if (compareIds.length < 2) {
      onNotify("Choose at least 2 products to compare", "info");
      return;
    }
    setComparing(true);
    try {
      const res = await compareShopProductsApi(compareIds);
      setCompareResult(res);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Comparison failed", "error");
    } finally {
      setComparing(false);
    }
  }

  return (
    <div className="page-stack">
      {voiceShowcase && voiceSectionRef && onClearVoiceShowcase && (
        <VoiceShowcaseSection
          showcase={voiceShowcase}
          sectionRef={voiceSectionRef}
          onOpenProduct={onOpenProduct}
          onAddToCart={onAddToCart}
          onBuyNow={onBuyNow}
          onClear={onClearVoiceShowcase}
        />
      )}

      {/* Category Tabs & Filters */}
      <div className="glass-card section-card">
        <div className="storefront-controls-top">
          <div className="storefront-tabs" role="tablist" aria-label="Shop categories">
            {DEPARTMENT_TABS.map((tab) => {
              const Icon = tab.icon;
              const active =
                selectedTopCategory === tab.id ||
                (tab.id === "Kids Clothing" && selectedTopCategory === "Kids' Wear");
              const count =
                tab.id === "All"
                  ? products.length
                  : products.filter((p) => p.category === tab.id).length;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  className={`cat-tab-btn${active ? " cat-tab-btn--active" : ""}`}
                  onClick={() => onChangeCategory(tab.id, null)}
                >
                  <Icon size={14} />
                  <span>{tab.label}</span>
                  <span className="cat-tab-count">{count}</span>
                </button>
              );
            })}
          </div>

          <div className="storefront-filters-row">
            <div className="inline-search-box">
              <Search size={14} className="text-muted" />
              <input
                type="text"
                value={globalSearch}
                onChange={(e) => onChangeSearch(e.target.value)}
                placeholder="Search laptops, headphones, shirts, dresses..."
                aria-label="Filter catalog products"
              />
            </div>

            <select
              className="select-control"
              value={priceRange}
              onChange={(e) => setPriceRange(e.target.value as PriceRangeId)}
              aria-label="Filter by price range"
            >
              <option value="all">All Prices</option>
              <option value="under_1000">Under ₹1,000</option>
              <option value="under_3000">Under ₹3,000</option>
              <option value="3000_15000">₹3,000 – ₹15,000</option>
              <option value="under_60000">Under ₹60,000</option>
            </select>

            <select
              className="select-control"
              value={minRating}
              onChange={(e) => setMinRating(Number(e.target.value))}
              aria-label="Filter by minimum rating"
            >
              <option value={0}>All Ratings</option>
              <option value={4.5}>4.5★ &amp; Above</option>
              <option value={4.7}>4.7★ &amp; Above</option>
            </select>

            <select
              className="select-control"
              value={sortBy}
              onChange={(e) =>
                setSortBy(
                  e.target.value as
                    | "featured"
                    | "price_asc"
                    | "price_desc"
                    | "rating"
                    | "discount",
                )
              }
              aria-label="Sort products"
            >
              <option value="featured">Sort: Featured</option>
              <option value="price_asc">Price: Low to High</option>
              <option value="price_desc">Price: High to Low</option>
              <option value="rating">Highest Rated</option>
              <option value="discount">Biggest Discount</option>
            </select>
          </div>
        </div>

        <div className="catalog-meta-strip">
          <span className="mini-sub">
            Showing <strong>{filteredProducts.length}</strong> products
            {selectedSubcategory ? ` · ${selectedSubcategory}` : ""}
          </span>
          {selectedSubcategory && (
            <button
              type="button"
              className="chip-btn"
              onClick={() => onChangeCategory(selectedTopCategory, null)}
            >
              Clear Filter ({selectedSubcategory}) <X size={12} />
            </button>
          )}
          {compareIds.length > 0 && (
            <div className="btn-row">
              <span className="pill-badge pill-badge--cyan">
                {compareIds.length} selected for comparison
              </span>
              <button
                type="button"
                className="btn-primary btn-sm"
                disabled={compareIds.length < 2 || comparing}
                onClick={() => void handleRunCompare()}
              >
                <GitCompareArrows size={14} />{" "}
                {comparing ? "Comparing..." : `Compare (${compareIds.length})`}
              </button>
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => {
                  setCompareIds([]);
                  setCompareResult(null);
                }}
              >
                Reset
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Side-by-Side Comparison */}
      {compareResult?.found && (
        <section className="glass-card section-card comparison-banner">
          <div className="card-header">
            <div className="title-with-icon">
              <GitCompareArrows size={18} className="text-cyan" />
              <div>
                <h3>Product Comparison ({compareResult.products.length} Items)</h3>
                {compareResult.highlights && (
                  <p className="card-subtitle">
                    Best Value: <strong>{compareResult.highlights.best_value_title}</strong> (
                    {formatCurrency(compareResult.highlights.best_value_price)}) · Highest Rated:{" "}
                    <strong>{compareResult.highlights.highest_rated_title}</strong> (
                    {compareResult.highlights.highest_rated_score.toFixed(1)}★)
                  </p>
                )}
              </div>
            </div>
            <button
              type="button"
              className="icon-btn"
              onClick={() => setCompareResult(null)}
              aria-label="Close comparison"
            >
              <X size={16} />
            </button>
          </div>

          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Brand</th>
                  <th>Price</th>
                  <th>Rating</th>
                  <th>Highlights</th>
                  <th>Availability</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {compareResult.products.map((p) => (
                  <tr key={p.id}>
                    <td>
                      <button
                        type="button"
                        className="btn-link"
                        onClick={() => onOpenProduct(p.id)}
                      >
                        {p.title}
                      </button>
                    </td>
                    <td>{p.brand}</td>
                    <td>
                      <strong>{formatCurrency(p.price)}</strong>{" "}
                      <span className="save-green">({p.discount_percent}% off)</span>
                    </td>
                    <td>
                      {p.rating.toFixed(1)} ★ ({p.review_count})
                    </td>
                    <td>{p.fabric_or_spec}</td>
                    <td>{p.in_stock ? `${p.simulated_stock_qty} available` : "Out of Stock"}</td>
                    <td>
                      <button
                        type="button"
                        className="btn-primary btn-sm"
                        onClick={() => onAddToCart(p, p.sizes[0], p.colors?.[0])}
                      >
                        Add to Cart
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Clean Uniform Product Grid */}
      {loading && products.length === 0 ? (
        <div className="glass-card section-card">
          <p className="mini-sub">Loading products...</p>
        </div>
      ) : filteredProducts.length === 0 ? (
        <div className="glass-card section-card empty-panel">
          <h4>No matching products found</h4>
          <p className="mini-sub">
            Try clearing your filters or ask AI_ShopNow by voice to find close alternatives.
          </p>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => {
              onChangeSearch("");
              onChangeCategory("All", null);
              setPriceRange("all");
              setMinRating(0);
            }}
          >
            Reset All Filters
          </button>
        </div>
      ) : (
        <div className="storefront-grid">
          {filteredProducts.map((item) => (
            <ProductCard
              key={item.id}
              product={item}
              highlighted={voiceShowcase?.highlightedProductId === item.id}
              onOpenProduct={onOpenProduct}
              onAddToCart={onAddToCart}
              isCompared={compareIds.includes(item.id)}
              onToggleCompare={toggleCompare}
            />
          ))}
        </div>
      )}
    </div>
  );
}
