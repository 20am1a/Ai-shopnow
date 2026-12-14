import { useEffect, useState, type RefObject } from "react";
import { ShoppingCart, Sparkles, Star, Truck, X } from "lucide-react";

import type { ShopProduct } from "../../types/commerce";
import { formatCurrency } from "../../utils/format";
import type { VoiceDisplayState } from "../../utils/voiceStateSync";
import { ProductCard } from "./ProductCard";

interface VoiceShowcaseSectionProps {
  showcase: VoiceDisplayState | null;
  sectionRef: RefObject<HTMLElement>;
  onOpenProduct: (productId: string) => void;
  onAddToCart: (product: ShopProduct, variant?: string, color?: string) => void;
  onBuyNow?: (product: ShopProduct, variant?: string, color?: string) => void;
  onClear: () => void;
}

export function VoiceShowcaseSection({
  showcase,
  sectionRef,
  onOpenProduct,
  onAddToCart,
  onBuyNow,
  onClear,
}: VoiceShowcaseSectionProps) {
  const focus = showcase?.mode === "detail" ? showcase.focusProduct : undefined;
  const [selectedSize, setSelectedSize] = useState<string>("");
  const [selectedColor, setSelectedColor] = useState<string>("");

  useEffect(() => {
    if (focus) {
      setSelectedSize(focus.sizes[0] ?? "Standard");
      setSelectedColor(focus.colors?.[0] ?? "");
    }
  }, [focus?.id]);

  if (!showcase || showcase.items.length === 0) {
    return null;
  }

  return (
    <section
      ref={sectionRef}
      className="glass-card section-card voice-showcase-banner"
      aria-label="Voice Assistant Product Results"
    >
      <div className="card-header">
        <div className="title-with-icon">
          <Sparkles size={18} className="text-cyan" />
          <div>
            <h3>{showcase.title}</h3>
            <p className="card-subtitle">
              Updated live from your AI Voice request ({showcase.items.length}{" "}
              {showcase.items.length === 1 ? "product" : "products"})
            </p>
          </div>
        </div>
        <button
          type="button"
          className="icon-btn"
          onClick={onClear}
          aria-label="Clear voice product results"
          title="Clear voice product results"
        >
          <X size={16} />
        </button>
      </div>

      {focus ? (
        <div className="voice-product-spotlight voice-spotlight--highlighted">
          <div className="voice-product-spotlight__viewer">
            <img
              src={focus.image_url}
              alt={focus.title}
              className="voice-showcase-focus-img"
            />
          </div>

          <div className="voice-product-spotlight__info">
            <div className="detail-tag-row">
              <span className="pill-badge pill-badge--cyan">{focus.brand}</span>
              <span className="pill-badge pill-badge--purple">Requested Product</span>
              <span className="flipkart-rating-pill">
                {focus.rating.toFixed(1)} <Star size={11} fill="currentColor" />
              </span>
            </div>

            <h3>{focus.title}</h3>

            <div className="price-stack-row">
              <strong className="quickview-price">{formatCurrency(focus.price)}</strong>
              {focus.mrp > focus.price && (
                <>
                  <span className="mrp-strike">{formatCurrency(focus.mrp)}</span>
                  <span className="save-green">{focus.discount_percent}% off</span>
                </>
              )}
            </div>

            <p className="mini-sub">{focus.description}</p>

            <div className="glass-inset detail-specs-box">
              <div>
                <strong>Highlights:</strong> <span>{focus.fabric_or_spec}</span>
              </div>
              {focus.warranty && (
                <div>
                  <strong>Warranty:</strong> <span>{focus.warranty}</span>
                </div>
              )}
              {focus.fit && (
                <div>
                  <strong>Fit:</strong> <span>{focus.fit}</span>
                </div>
              )}
              {focus.material && (
                <div>
                  <strong>Material:</strong> <span>{focus.material}</span>
                </div>
              )}
              {focus.dimensions && (
                <div>
                  <strong>Dimensions:</strong> <span>{focus.dimensions}</span>
                </div>
              )}
              <div className="delivery-micro-row">
                <Truck size={14} className="text-cyan" />
                <span>
                  {focus.delivery_note} · {focus.simulated_stock_qty} simulated units available
                </span>
              </div>
            </div>

            {focus.sizes.length > 0 && (
              <div className="size-chip-row">
                {focus.sizes.map((sz) => (
                  <button
                    key={sz}
                    type="button"
                    className={`size-chip${selectedSize === sz ? " size-chip--active" : ""}`}
                    onClick={() => setSelectedSize(sz)}
                  >
                    {sz}
                  </button>
                ))}
              </div>
            )}

            {focus.colors && focus.colors.length > 0 && (
              <div className="size-chip-row">
                {focus.colors.map((clr) => (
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
            )}

            <div className="btn-row">
              <button
                type="button"
                className="btn-secondary btn-sm"
                disabled={!focus.in_stock}
                onClick={() =>
                  onAddToCart(
                    focus,
                    selectedSize || focus.sizes[0],
                    selectedColor || focus.colors?.[0],
                  )
                }
              >
                <ShoppingCart size={14} /> Add to Cart
              </button>
              {onBuyNow && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  disabled={!focus.in_stock}
                  onClick={() =>
                    onBuyNow(
                      focus,
                      selectedSize || focus.sizes[0],
                      selectedColor || focus.colors?.[0],
                    )
                  }
                >
                  Buy Now
                </button>
              )}
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => onOpenProduct(focus.id)}
              >
                Open Full Details
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="aishop-grid-4">
          {showcase.items.slice(0, 8).map((item) => (
            <ProductCard
              key={item.id}
              product={item}
              highlighted={item.id === showcase.highlightedProductId}
              onOpenProduct={onOpenProduct}
              onAddToCart={onAddToCart}
            />
          ))}
        </div>
      )}
    </section>
  );
}
