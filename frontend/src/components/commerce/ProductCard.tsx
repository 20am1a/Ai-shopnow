import { useState } from "react";
import { Box, Check, GitCompareArrows, ShoppingCart, Star } from "lucide-react";

import type { ShopProduct } from "../../types/commerce";
import { formatCurrency } from "../../utils/format";

interface ProductCardProps {
  product: ShopProduct;
  onOpenProduct: (productId: string) => void;
  onAddToCart: (product: ShopProduct, variant?: string, color?: string) => void;
  isCompared?: boolean;
  onToggleCompare?: (productId: string) => void;
  highlighted?: boolean;
}

export function ProductCard({
  product,
  onOpenProduct,
  onAddToCart,
  isCompared = false,
  onToggleCompare,
  highlighted = false,
}: ProductCardProps) {
  const [selectedSize, setSelectedSize] = useState<string>(
    product.sizes[0] ?? "Standard",
  );
  const [selectedColor, setSelectedColor] = useState<string | undefined>(
    product.colors?.[0],
  );

  const showSizeChips =
    product.sizes.length > 1 ||
    (product.sizes.length === 1 &&
      product.sizes[0] !== "Standard" &&
      product.sizes[0] !== "Free Size");

  const variantHint =
    product.warranty ||
    product.fit ||
    product.style ||
    product.age_group ||
    product.material ||
    product.fabric_or_spec;

  return (
    <article
      className={`aishop-card${highlighted ? " aishop-card--highlighted" : ""}`}
      data-highlighted={highlighted ? "true" : undefined}
    >
      <div className="aishop-card__top-row">
        {highlighted ? (
          <span className="aishop-card__pill aishop-card__pill--voice">
            AI Voice Match
          </span>
        ) : product.model_3d_url ? (
          <span className="aishop-card__pill aishop-card__pill--3d">
            <Box size={11} /> 3D View
          </span>
        ) : (
          <span className="aishop-card__pill">{product.subcategory}</span>
        )}

        {onToggleCompare && (
          <button
            type="button"
            className={`compare-toggle-btn${
              isCompared ? " compare-toggle-btn--active" : ""
            }`}
            onClick={() => onToggleCompare(product.id)}
            aria-label={`Compare ${product.title}`}
          >
            {isCompared ? <Check size={12} /> : <GitCompareArrows size={12} />}
            <span>Compare</span>
          </button>
        )}
      </div>

      <button
        type="button"
        className="aishop-card__media"
        onClick={() => onOpenProduct(product.id)}
        aria-label={`View ${product.title}`}
      >
        <img
          src={product.image_url}
          alt={product.title}
          className="aishop-card__img"
          loading="lazy"
        />
      </button>

      <div className="aishop-card__body">
        <div className="aishop-card__meta">
          <span className="aishop-card__brand">{product.brand}</span>
          <span className="aishop-rating">
            <Star size={11} fill="currentColor" />
            <span>{product.rating.toFixed(1)}</span>
          </span>
        </div>

        <button
          type="button"
          className="aishop-card__title"
          onClick={() => onOpenProduct(product.id)}
        >
          {product.title}
        </button>

        <p className="aishop-card__spec" title={variantHint}>
          {variantHint}
        </p>

        {(showSizeChips || (product.colors && product.colors.length > 0)) && (
          <div className="aishop-card__variants">
            {showSizeChips &&
              product.sizes.slice(0, 4).map((sz) => (
                <button
                  key={sz}
                  type="button"
                  className={`size-chip${
                    selectedSize === sz ? " size-chip--active" : ""
                  }`}
                  onClick={() => setSelectedSize(sz)}
                >
                  {sz}
                </button>
              ))}
            {product.colors && product.colors.length > 0 && (
              <span className="aishop-card__color-note">
                {product.colors.slice(0, 2).map((clr) => (
                  <button
                    key={clr}
                    type="button"
                    className={`size-chip size-chip--color${
                      selectedColor === clr ? " size-chip--active" : ""
                    }`}
                    onClick={() => setSelectedColor(clr)}
                  >
                    {clr}
                  </button>
                ))}
              </span>
            )}
          </div>
        )}

        <div className="aishop-card__price-row">
          <strong className="aishop-card__price">
            {formatCurrency(product.price)}
          </strong>
          {product.mrp > product.price && (
            <>
              <span className="mrp-strike">{formatCurrency(product.mrp)}</span>
              <span className="save-green">{product.discount_percent}% off</span>
            </>
          )}
        </div>

        <div className="aishop-card__actions">
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => onOpenProduct(product.id)}
          >
            View Product
          </button>
          <button
            type="button"
            className="btn-primary btn-sm"
            disabled={!product.in_stock}
            onClick={() => onAddToCart(product, selectedSize, selectedColor)}
          >
            <ShoppingCart size={14} />
            <span>{product.in_stock ? "Add to Cart" : "Out of Stock"}</span>
          </button>
        </div>
      </div>
    </article>
  );
}
