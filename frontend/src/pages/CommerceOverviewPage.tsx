import {
  AlertTriangle,
  ArrowUpRight,
  CalendarRange,
  ClipboardList,
  Clock,
  CreditCard,
  Database,
  MessageSquare,
  Mic,
  PackageCheck,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  TrendingUp,
  Truck,
  Users,
} from "lucide-react";

import { BarChartSvg, DonutChartSvg, LineChartSvg } from "../components/charts/Charts";
import { PageErrorCard, SkeletonGrid } from "../components/ui/CommonUi";
import type { CommerceOverviewResponse } from "../types/commerce";
import type { PageId } from "../types/navigation";
import { formatBrl, formatCategoryName } from "../utils/format";

interface CommerceOverviewPageProps {
  overview: CommerceOverviewResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onNavigate: (page: PageId) => void;
}

const STATUS_COLORS: Record<string, string> = {
  delivered: "#10b981",
  shipped: "#22d3ee",
  processing: "#3b82f6",
  invoiced: "#8b5cf6",
  canceled: "#ef4444",
  unavailable: "#f59e0b",
};

export function CommerceOverviewPage({
  overview,
  loading,
  error,
  onRetry,
  onNavigate,
}: CommerceOverviewPageProps) {
  if (loading && !overview) {
    return (
      <div className="page-stack">
        <SkeletonGrid count={4} />
      </div>
    );
  }

  if (error && !overview) {
    return <PageErrorCard message={error} onRetry={onRetry} />;
  }

  if (!overview) {
    return null;
  }

  const { kpis, delivery_performance: delivery } = overview;

  return (
    <div className="page-stack">
      <section className="glass-card hero-banner">
        <div>
          <span className="eyebrow-pill">
            <Sparkles size={13} />{" "}
            {kpis.dataset_imported
              ? "Historical Kaggle Olist Commerce DB (De-duplicated SQL)"
              : "Awaiting Olist CSV Import · Ready in commerce.db"}
          </span>
          <h2 className="hero-banner__title">
            Commerce Operations Intelligence Hub
          </h2>
          <p className="hero-banner__subtitle">
            {kpis.dataset_imported ? (
              <>
                Historical Olist period:{" "}
                <strong>
                  {kpis.historical_period_start?.slice(0, 10) ?? "—"}
                </strong>{" "}
                to{" "}
                <strong>
                  {kpis.historical_period_end?.slice(0, 10) ?? "—"}
                </strong>{" "}
                · Payment-based revenue calculations prevent multi-item double
                counting.
              </>
            ) : (
              "Your 9-table commerce database schema is initialized with 0 historical records (no synthetic Kaggle rows fabricated). Browse the Shop Apparel showcase or extract Kaggle CSVs into backend/data/raw/olist/."
            )}
          </p>
        </div>
        <div className="hero-banner__actions">
          <button
            type="button"
            className="btn-primary"
            onClick={() => onNavigate("products")}
          >
            <ShoppingBag size={16} />
            Browse Shop &amp; Products
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("voice")}
          >
            <Mic size={16} />
            AI Voice Assistant
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("chat")}
          >
            <MessageSquare size={16} />
            AI Chat
          </button>
        </div>
      </section>

      {!kpis.dataset_imported && (
        <section className="glass-card empty-olist-callout">
          <Database size={22} className="text-cyan" />
          <div style={{ flex: 1 }}>
            <h3>Kaggle Olist Historical Dataset Not Imported Yet</h3>
            <p>
              To populate orders, customers, sellers, payments, and reviews,
              unzip the Olist CSV files into{" "}
              <code>C:\Users\chandu\Documents\VoiceOpsAI\backend\data\raw\olist\</code>{" "}
              and run <code>.\.venv\Scripts\python.exe -m scripts.import_olist</code>.
              Meanwhile, try <strong>Products</strong> for easy Men/Women/Kids
              apparel browsing!
            </p>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("connections")}
          >
            Check Data Connections
          </button>
        </section>
      )}

      {/* Phase 5 Real KPI Grid */}
      <section className="saas-kpi-grid" aria-label="Commerce Overview KPIs">
        <article className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <CreditCard size={18} />
            </span>
            <span className="kpi-delta kpi-delta--ok">Order Payments</span>
          </div>
          <div className="kpi-tile__label">Total Revenue (BRL)</div>
          <div className="kpi-tile__value">{formatBrl(kpis.total_revenue)}</div>
          <div className="kpi-tile__sub">
            Avg Order Value: {formatBrl(kpis.average_order_value)}
          </div>
        </article>

        <article className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--blue">
              <ClipboardList size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Historical</span>
          </div>
          <div className="kpi-tile__label">Total Orders</div>
          <div className="kpi-tile__value">{kpis.total_orders.toLocaleString()}</div>
          <div className="kpi-tile__sub">
            {delivery.on_time_rate_percent}% on-time across {delivery.delivered_orders} delivered
          </div>
        </article>

        <article className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--purple">
              <Users size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Unique Buyers</span>
          </div>
          <div className="kpi-tile__label">Total Customers</div>
          <div className="kpi-tile__value">
            {kpis.unique_customers.toLocaleString()}
          </div>
          <div className="kpi-tile__sub">
            {kpis.total_customers.toLocaleString()} order customer records
          </div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <Star size={18} />
            </span>
            <span className="kpi-delta kpi-delta--ok">Reviews</span>
          </div>
          <div className="kpi-tile__label">Avg Review Score</div>
          <div className="kpi-tile__value">
            {kpis.average_review_score.toFixed(2)} / 5
          </div>
          <div className="kpi-tile__sub">
            {kpis.total_sellers.toLocaleString()} sellers ·{" "}
            {kpis.total_products.toLocaleString()} products
          </div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--blue">
              <ShoppingBag size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Catalog</span>
          </div>
          <div className="kpi-tile__label">Total Products</div>
          <div className="kpi-tile__value">{kpis.total_products.toLocaleString()}</div>
          <div className="kpi-tile__sub">Translated English categories</div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--purple">
              <Store size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Marketplace</span>
          </div>
          <div className="kpi-tile__label">Total Sellers</div>
          <div className="kpi-tile__value">{kpis.total_sellers.toLocaleString()}</div>
          <div className="kpi-tile__sub">Active historical sellers</div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <Truck size={18} />
            </span>
            <span className="kpi-delta kpi-delta--ok">
              {delivery.on_time_rate_percent}% On Time
            </span>
          </div>
          <div className="kpi-tile__label">Avg Delivery Time</div>
          <div className="kpi-tile__value">{delivery.avg_delivery_days} days</div>
          <div className="kpi-tile__sub">
            Est avg: {delivery.avg_estimated_days}d · Late: {delivery.late_orders}
          </div>
        </article>

        <article className="glass-card kpi-tile kpi-tile--warn">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--warn">
              <AlertTriangle size={18} />
            </span>
            <span className="kpi-delta kpi-delta--warn">Simulated Stock</span>
          </div>
          <div className="kpi-tile__label">Low-Stock Alerts</div>
          <div className="kpi-tile__value">{kpis.low_stock_sku_count}</div>
          <div className="kpi-tile__sub">
            {kpis.total_simulated_units.toLocaleString()} simulated units total
          </div>
        </article>
      </section>

      {/* Historical Data Period & Delivery Callout */}
      <div className="grid-2-1">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Monthly Revenue &amp; Orders</h3>
              <p className="panel-card__sub">
                Aggregated per month without double-counting multi-item payments
              </p>
            </div>
            <button
              type="button"
              className="link-btn"
              onClick={() => onNavigate("insights")}
            >
              Business Analytics <ArrowUpRight size={14} />
            </button>
          </div>
          <LineChartSvg
            data={overview.monthly_revenue_trends.map((m) => ({
              label: m.month,
              valueA: Math.round(m.revenue),
              valueB: m.orders_count,
            }))}
            nameA="Revenue (R$)"
            nameB="Orders"
          />
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Order Status Distribution</h3>
              <p className="panel-card__sub">Fulfillment lifecycle breakdown</p>
            </div>
            <CalendarRange size={16} className="text-cyan" />
          </div>
          <DonutChartSvg
            segments={overview.order_status_distribution.map((s) => ({
              label: s.status,
              value: s.count,
              color: STATUS_COLORS[s.status] ?? "#64748b",
            }))}
            centerValue={kpis.total_orders.toLocaleString()}
            centerLabel="Orders"
          />
        </section>
      </div>

      <div className="grid-2-equal">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Top Product Categories</h3>
              <p className="panel-card__sub">Item revenue vs freight value (R$)</p>
            </div>
            <TrendingUp size={16} className="text-cyan" />
          </div>
          <BarChartSvg
            data={overview.top_categories.slice(0, 6).map((c) => ({
              label: formatCategoryName(c.category).slice(0, 12),
              primaryValue: Math.round(c.revenue),
              secondaryValue: Math.round(c.freight),
              hint: `${c.items_sold} sold`,
            }))}
            primaryName="Item Revenue"
            secondaryName="Freight"
          />
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Delivery Performance</h3>
              <p className="panel-card__sub">
                Historical purchase-to-customer carrier speed
              </p>
            </div>
            <PackageCheck size={16} className="text-cyan" />
          </div>
          <div className="mini-list">
            <div className="mini-row">
              <div className="mini-row__left">
                <Clock size={16} className="text-cyan" />
                <div>
                  <strong>Average Actual Delivery</strong>
                  <span className="mini-sub">From purchase timestamp</span>
                </div>
              </div>
              <strong>{delivery.avg_delivery_days} days</strong>
            </div>
            <div className="mini-row">
              <div className="mini-row__left">
                <PackageCheck size={16} className="text-cyan" />
                <div>
                  <strong>On-Time Delivery Rate</strong>
                  <span className="mini-sub">
                    {delivery.on_time_orders.toLocaleString()} of{" "}
                    {delivery.delivered_orders.toLocaleString()} delivered orders
                  </span>
                </div>
              </div>
              <span className="badge badge--ok">{delivery.on_time_rate_percent}%</span>
            </div>
            <div className="mini-row">
              <div className="mini-row__left">
                <AlertTriangle size={16} className="text-purple" />
                <div>
                  <strong>Late Deliveries</strong>
                  <span className="mini-sub">Delivered past estimated date</span>
                </div>
              </div>
              <span className="badge badge--warn">
                {delivery.late_orders.toLocaleString()}
              </span>
            </div>
          </div>
        </section>
      </div>

      <div className="grid-2-equal">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Top-Selling Products</h3>
              <p className="panel-card__sub">Ranked by item merchandise revenue</p>
            </div>
            <button
              type="button"
              className="link-btn"
              onClick={() => onNavigate("products")}
            >
              View Products <ArrowUpRight size={14} />
            </button>
          </div>
          <div className="mini-list">
            {overview.top_products.length === 0 ? (
              <p className="empty-hint">No imported products yet.</p>
            ) : (
              overview.top_products.slice(0, 5).map((p, idx) => (
                <div key={p.product_id} className="mini-row">
                  <div className="mini-row__left">
                    <span className="rank-chip">#{idx + 1}</span>
                    <div>
                      <strong>{formatCategoryName(p.category)}</strong>
                      <span className="mini-sub">
                        <code>{p.product_id.slice(0, 14)}...</code> · {p.items_sold} units
                      </span>
                    </div>
                  </div>
                  <div className="mini-row__right">
                    <strong>{formatBrl(p.revenue)}</strong>
                    <span className="mini-sub">
                      {p.avg_review_score !== null ? `${p.avg_review_score} ★` : "No score"}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Top Seller Performance</h3>
              <p className="panel-card__sub">Revenue, orders &amp; shipping timeliness</p>
            </div>
            <button
              type="button"
              className="link-btn"
              onClick={() => onNavigate("sellers")}
            >
              View Sellers <ArrowUpRight size={14} />
            </button>
          </div>
          <div className="mini-list">
            {overview.seller_performance.length === 0 ? (
              <p className="empty-hint">No imported sellers yet.</p>
            ) : (
              overview.seller_performance.slice(0, 5).map((s, idx) => (
                <div key={s.seller_id} className="mini-row">
                  <div className="mini-row__left">
                    <span className="rank-chip">#{idx + 1}</span>
                    <div>
                      <strong>
                        Seller {s.seller_id.slice(0, 10)}... ({s.seller_state})
                      </strong>
                      <span className="mini-sub">
                        {s.seller_city ?? "—"} · {s.orders_count} orders
                      </span>
                    </div>
                  </div>
                  <div className="mini-row__right">
                    <strong>{formatBrl(s.revenue)}</strong>
                    <span className="mini-sub">
                      {s.on_time_rate_percent !== null
                        ? `${s.on_time_rate_percent}% on-time`
                        : "—"}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
