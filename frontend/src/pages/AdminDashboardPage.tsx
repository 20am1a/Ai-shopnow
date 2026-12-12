import { useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Boxes,
  ClipboardList,
  Database,
  RefreshCw,
  ShoppingBag,
  Star,
  TrendingUp,
  Users,
} from "lucide-react";

import { adjustShopAdminStock } from "../api/client";
import type { ShopAdminDashboardResponse } from "../types/commerce";
import { formatCurrency } from "../utils/format";

interface AdminDashboardPageProps {
  data: ShopAdminDashboardResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onTrackOrder: (orderCode: string) => void;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
}

export function AdminDashboardPage({
  data,
  loading,
  onRefresh,
  onTrackOrder,
  onNotify,
}: AdminDashboardPageProps) {
  const [restockingId, setRestockingId] = useState<string | null>(null);

  async function handleQuickRestock(productId: string, nextQty: number) {
    setRestockingId(productId);
    try {
      const res = await adjustShopAdminStock(productId, nextQty);
      onNotify(res.message, "success");
      onRefresh();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to restock SKU", "error");
    } finally {
      setRestockingId(null);
    }
  }

  if (loading && !data) {
    return (
      <div className="glass-card section-card">
        <p className="mini-sub">Loading Admin Operations Dashboard from SQLite...</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-card section-card">
        <p className="banner-error">Unable to load admin metrics from backend.</p>
        <button type="button" className="btn-secondary" onClick={onRefresh}>
          Retry
        </button>
      </div>
    );
  }

  const m = data.storefront_metrics;
  const olist = data.historical_olist_status;

  return (
    <div className="page-stack">
      {/* Header & Truthfulness Legend */}
      <div className="glass-card section-card">
        <div className="card-header">
          <div>
            <h3>Storefront Admin &amp; Operations Console</h3>
            <p className="card-subtitle">
              Real SQLite catalog metrics, demo order revenue, simulated low-stock alerts, audit trail &amp; Olist status
            </p>
          </div>
          <div className="btn-row">
            <span className="pill-badge pill-badge--purple">Simulated Stock + Demo Orders</span>
            <button type="button" className="btn-secondary btn-sm" onClick={onRefresh}>
              <RefreshCw size={14} /> Refresh Metrics
            </button>
          </div>
        </div>

        <div className="saas-kpi-grid">
          <div className="glass-inset saas-kpi-card">
            <div className="saas-kpi-card__top">
              <ShoppingBag size={18} className="text-cyan" />
              <span className="badge badge--info">SQLite Catalog</span>
            </div>
            <div className="saas-kpi-value">{m.total_products}</div>
            <div className="saas-kpi-label">Active Storefront Products (20 × 5 sections)</div>
          </div>

          <div className="glass-inset saas-kpi-card">
            <div className="saas-kpi-card__top">
              <ClipboardList size={18} className="text-green" />
              <span className="badge badge--purple">Demo Orders</span>
            </div>
            <div className="saas-kpi-value">{m.demo_orders_count}</div>
            <div className="saas-kpi-label">
              Confirmed Demo Revenue: {formatCurrency(m.demo_revenue)}
            </div>
          </div>

          <div className="glass-inset saas-kpi-card">
            <div className="saas-kpi-card__top">
              <Boxes size={18} className="text-blue" />
              <span className="badge badge--warn">Simulated Stock</span>
            </div>
            <div className="saas-kpi-value">{m.total_simulated_units.toLocaleString()}</div>
            <div className="saas-kpi-label">
              Simulated Units · Avg Price {formatCurrency(m.avg_price)}
            </div>
          </div>

          <div className="glass-inset saas-kpi-card">
            <div className="saas-kpi-card__top">
              <AlertTriangle size={18} className="text-danger" />
              <span className="badge badge--danger">Alerts</span>
            </div>
            <div className="saas-kpi-value">{m.low_stock_count}</div>
            <div className="saas-kpi-label">SKUs At / Below Reorder Threshold</div>
          </div>

          <div className="glass-inset saas-kpi-card">
            <div className="saas-kpi-card__top">
              <Star size={18} className="text-amber" />
              <span className="badge badge--ok">Reviews</span>
            </div>
            <div className="saas-kpi-value">{m.avg_rating.toFixed(2)} ★</div>
            <div className="saas-kpi-label">
              {m.total_catalog_reviews.toLocaleString()} Verified Catalog Ratings
            </div>
          </div>

          <div className="glass-inset saas-kpi-card">
            <div className="saas-kpi-card__top">
              <Users size={18} className="text-purple" />
              <span className="badge badge--info">Activity</span>
            </div>
            <div className="saas-kpi-value">{m.active_sessions}</div>
            <div className="saas-kpi-label">Customer Ordering Sessions Logged</div>
          </div>
        </div>
      </div>

      {/* Category Breakdown & Historical Olist Status */}
      <div className="admin-two-col">
        <section className="glass-card section-card">
          <div className="card-header">
            <div className="title-with-icon">
              <BarChart3 size={18} className="text-cyan" />
              <h3>Category Performance &amp; Simulated Stock</h3>
            </div>
          </div>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Department</th>
                  <th>SKUs</th>
                  <th>Sim. Units</th>
                  <th>Avg Price</th>
                  <th>Avg Rating</th>
                </tr>
              </thead>
              <tbody>
                {data.category_breakdown.map((row) => (
                  <tr key={row.category}>
                    <td><strong>{row.category}</strong></td>
                    <td>{row.sku_count}</td>
                    <td>{row.total_stock}</td>
                    <td>{formatCurrency(row.avg_price)}</td>
                    <td>{row.avg_rating.toFixed(2)} ★</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="glass-card section-card">
          <div className="card-header">
            <div className="title-with-icon">
              <Database size={18} className="text-purple" />
              <h3>Kaggle Olist Historical Dataset Status</h3>
            </div>
            <span className={`badge ${olist.dataset_imported ? "badge--ok" : "badge--warn"}`}>
              {olist.dataset_imported ? "Imported" : "Awaiting CSVs"}
            </span>
          </div>
          <p className="mini-sub">
            Strictly separated archival dataset (`CC BY-NC-SA 4.0`). Historical orders are never mixed with
            demo storefront totals or falsely displayed as live courier shipments.
          </p>
          <div className="summary-kv-list" style={{ marginTop: "12px" }}>
            <div>
              <span>Historical Olist Orders</span>
              <strong>{olist.olist_orders_count.toLocaleString()}</strong>
            </div>
            <div>
              <span>Historical Olist Products</span>
              <strong>{olist.olist_products_count.toLocaleString()}</strong>
            </div>
            <div>
              <span>Historical Olist Customers</span>
              <strong>{olist.olist_customers_count.toLocaleString()}</strong>
            </div>
          </div>
        </section>
      </div>

      {/* Low Stock Alerts Table with Simulated Restock */}
      <section className="glass-card section-card">
        <div className="card-header">
          <div className="title-with-icon">
            <AlertTriangle size={18} className="text-danger" />
            <div>
              <h3>Low-Stock Simulated Inventory Alerts ({data.low_stock_alerts.length})</h3>
              <p className="card-subtitle">
                Prototype inventory simulation — click Restock to replenish simulated units safely
              </p>
            </div>
          </div>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Product</th>
                <th>Category</th>
                <th>Price</th>
                <th>Sim. Stock</th>
                <th>Reorder</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {data.low_stock_alerts.map((item) => (
                <tr key={item.id}>
                  <td><code>{item.id}</code></td>
                  <td><strong>{item.title}</strong></td>
                  <td>{item.category}</td>
                  <td>{formatCurrency(item.price)}</td>
                  <td>
                    <span className="badge badge--danger">{item.simulated_stock_qty} left</span>
                  </td>
                  <td>{item.reorder_level}</td>
                  <td>
                    <button
                      type="button"
                      className="btn-secondary btn-sm"
                      disabled={restockingId === item.id}
                      onClick={() => void handleQuickRestock(item.id, 25)}
                    >
                      {restockingId === item.id ? "Updating..." : "Restock +25 (Sim)"}
                    </button>
                  </td>
                </tr>
              ))}
              {data.low_stock_alerts.length === 0 && (
                <tr>
                  <td colSpan={7}>
                    <span className="mini-sub">All SKUs are above reorder thresholds.</span>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Recent Demo Orders & Audit Trail */}
      <div className="admin-two-col">
        <section className="glass-card section-card">
          <div className="card-header">
            <div className="title-with-icon">
              <TrendingUp size={18} className="text-green" />
              <h3>Recent Customer Demo Orders</h3>
            </div>
          </div>
          <div className="orders-stack">
            {data.recent_demo_orders.slice(0, 6).map((ord) => (
              <div key={ord.order_code} className="glass-inset mini-order-row">
                <div>
                  <strong>{ord.order_code}</strong>{" "}
                  <span className="badge badge--purple">{ord.language_used}</span>
                  <div className="mini-sub">
                    {ord.customer_name} · {ord.items.length} line(s) · {formatCurrency(ord.total_amount)}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  onClick={() => onTrackOrder(ord.order_code)}
                >
                  Inspect
                </button>
              </div>
            ))}
            {data.recent_demo_orders.length === 0 && (
              <p className="mini-sub">No customer demo orders placed yet.</p>
            )}
          </div>
        </section>

        <section className="glass-card section-card">
          <div className="card-header">
            <h3>Customer Reviews &amp; Audit Activity</h3>
          </div>
          <div className="orders-stack">
            {data.recent_audit_logs.slice(0, 6).map((log) => (
              <div key={log.id} className="glass-inset mini-order-row">
                <div>
                  <code>{log.action}</code>{" "}
                  <span className="mini-sub">by {log.actor}</span>
                  <div className="mini-sub">
                    Session: {log.session_id}
                    {log.order_code ? ` · ${log.order_code}` : ""}
                  </div>
                </div>
                <span className="mini-sub">{new Date(log.created_at).toLocaleTimeString()}</span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
