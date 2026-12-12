import { Minus, Plus, ShieldCheck, ShoppingCart, Trash2, X } from "lucide-react";

import type { ShopCartSummary } from "../../types/commerce";
import { formatCurrency } from "../../utils/format";

interface CartDrawerProps {
  open: boolean;
  cart: ShopCartSummary | null;
  onClose: () => void;
  onUpdateQty: (
    productId: string,
    quantity: number,
    variant: string,
    color?: string,
  ) => void;
  onRemoveItem: (productId: string, variant: string, color?: string) => void;
  onClearCart: () => void;
  onGoToCartPage: () => void;
  onGoToCheckout: () => void;
}

export function CartDrawer({
  open,
  cart,
  onClose,
  onUpdateQty,
  onRemoveItem,
  onClearCart,
  onGoToCartPage,
  onGoToCheckout,
}: CartDrawerProps) {
  if (!open) return null;

  const items = cart?.items ?? [];
  const totalCount = cart?.item_count ?? 0;
  const subtotal = cart?.subtotal ?? 0;

  return (
    <div className="modal-backdrop cart-backdrop" onClick={onClose}>
      <aside
        className="glass-card cart-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Shopping Cart"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="cart-drawer__header">
          <div className="title-with-icon">
            <ShoppingCart size={18} className="text-cyan" />
            <h3>Shopping Cart ({totalCount})</h3>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close shopping cart"
          >
            <X size={16} />
          </button>
        </div>

        <div className="badge badge--info" style={{ alignSelf: "flex-start" }}>
          AI_ShopNow · Demo Checkout Mode
        </div>

        <div className="cart-drawer__list">
          {items.length === 0 ? (
            <p className="empty-state-text">
              Your cart is empty. Browse our categories or ask AI_ShopNow to add items!
            </p>
          ) : (
            items.map((line) => (
              <div
                key={`${line.product_id}-${line.selected_variant}-${line.selected_color ?? ""}`}
                className="glass-inset cart-item"
              >
                <div className="cart-item__top">
                  <div>
                    <strong>{line.title}</strong>
                    <div className="mini-sub">
                      {line.brand} · Option: <strong>{line.selected_variant}</strong>
                      {line.selected_color ? (
                        <>
                          {" "}
                          · Colour: <strong>{line.selected_color}</strong>
                        </>
                      ) : null}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() =>
                      onRemoveItem(line.product_id, line.selected_variant, line.selected_color)
                    }
                    aria-label={`Remove ${line.title}`}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>

                <div className="cart-item__bottom">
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
                  <strong>{formatCurrency(line.line_total)}</strong>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="cart-drawer__footer">
          <div className="cart-summary-row">
            <span>Total ({totalCount} items)</span>
            <strong>{formatCurrency(cart?.total_amount ?? subtotal)}</strong>
          </div>
          <p className="mini-sub">
            Demo checkout requires explicit confirmation and collects zero real card payment.
          </p>
          <div className="btn-row">
            <button
              type="button"
              className="btn-primary"
              style={{ flex: 1 }}
              disabled={items.length === 0}
              onClick={() => {
                onClose();
                onGoToCheckout();
              }}
            >
              <ShieldCheck size={15} /> Demo Checkout
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => {
                onClose();
                onGoToCartPage();
              }}
            >
              Full Cart
            </button>
            {items.length > 0 && (
              <button
                type="button"
                className="btn-secondary"
                onClick={onClearCart}
              >
                Clear
              </button>
            )}
          </div>
        </div>
      </aside>
    </div>
  );
}
