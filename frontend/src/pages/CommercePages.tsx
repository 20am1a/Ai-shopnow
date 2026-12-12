import { useState } from "react";
import {
  AlertTriangle,
  Boxes,
  Calendar,
  RotateCcw,
  Star,
} from "lucide-react";

import { BarChartSvg, DonutChartSvg, LineChartSvg } from "../components/charts/Charts";
import { PageErrorCard, SkeletonGrid } from "../components/ui/CommonUi";
import type {
  CommerceCustomersResponse,
  CommerceInventoryResponse,
  CommerceOrdersResponse,
  CommerceOverviewResponse,
  CommercePaymentsResponse,
  CommerceReviewsResponse,
  CommerceSellersResponse,
} from "../types/commerce";
import { formatBrl, formatCategoryName } from "../utils/format";

function matchesQuery(
  fields: Array<string | null | undefined>,
  query: string,
): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return fields.some((f) => (f ?? "").toLowerCase().includes(q));
}

export function CommerceOrdersPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: CommerceOrdersResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [statusFilter, setStatusFilter] = useState("all");
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.orders.filter((o) => {
    if (statusFilter !== "all" && o.order_status !== statusFilter) return false;
    return matchesQuery(
      [o.order_id, o.customer_city, o.customer_state, o.order_status],
      query,
    );
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Orders in View</div>
          <div className="kpi-tile__value">{data.total.toLocaleString()}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Distinct Statuses</div>
          <div className="kpi-tile__value">{data.statuses.length}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Data Source</div>
          <div className="kpi-tile__value">
            {data.dataset_imported ? "Kaggle Olist" : "Not Imported"}
          </div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="pill-row">
            <button
              type="button"
              className={`filter-pill${
                statusFilter === "all" ? " filter-pill--active" : ""
              }`}
              onClick={() => setStatusFilter("all")}
            >
              All Statuses
            </button>
            {data.statuses.map((st) => (
              <button
                key={st}
                type="button"
                className={`filter-pill${
                  statusFilter === st ? " filter-pill--active" : ""
                }`}
                onClick={() => setStatusFilter(st)}
              >
                {st}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search order ID, city, state..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Order ID</th>
                <th>Purchased</th>
                <th>Customer</th>
                <th>Items</th>
                <th>Payment Total</th>
                <th>Review</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((o) => (
                <tr key={o.order_id}>
                  <td>
                    <code>{o.order_id.slice(0, 14)}...</code>
                  </td>
                  <td>{o.order_purchase_timestamp.slice(0, 16)}</td>
                  <td>
                    <strong>{o.customer_state}</strong>
                    <div className="mini-sub">{o.customer_city ?? "—"}</div>
                  </td>
                  <td>{o.item_count}</td>
                  <td>{formatBrl(o.payment_total)}</td>
                  <td>
                    {o.review_score !== null ? `${o.review_score} ★` : "—"}
                  </td>
                  <td>
                    <span
                      className={`badge ${
                        o.order_status === "delivered"
                          ? "badge--ok"
                          : o.order_status === "canceled"
                            ? "badge--warn"
                            : "badge--info"
                      }`}
                    >
                      {o.order_status}
                    </span>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-cell">
                    {data.dataset_imported
                      ? "No orders match your filter."
                      : "Import Kaggle Olist CSVs to inspect historical orders."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function CommerceCustomersPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: CommerceCustomersResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [selectedState, setSelectedState] = useState("");
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={4} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.customers.filter((c) => {
    if (selectedState && c.customer_state !== selectedState) return false;
    return matchesQuery([c.customer_unique_id, c.customer_city, c.customer_state], query);
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Unique Customers</div>
          <div className="kpi-tile__value">
            {data.total_unique_customers.toLocaleString()}
          </div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Customer Order IDs</div>
          <div className="kpi-tile__value">
            {data.total_customer_records.toLocaleString()}
          </div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Repeat Buyers</div>
          <div className="kpi-tile__value">
            {data.repeat_buyers_count.toLocaleString()}
          </div>
          <div className="kpi-tile__sub">{data.repeat_rate_percent}% repeat rate</div>
        </div>
      </div>

      {data.state_breakdown.length > 0 && (
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Customer Geography by State</h3>
              <p className="panel-card__sub">Orders vs unique buyers across states</p>
            </div>
          </div>
          <BarChartSvg
            data={data.state_breakdown.slice(0, 8).map((s) => ({
              label: s.state,
              primaryValue: s.orders_count,
              secondaryValue: s.unique_customers,
              hint: formatBrl(s.revenue),
            }))}
            primaryName="Orders"
            secondaryName="Unique Buyers"
          />
        </section>
      )}

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="pill-row">
            <button
              type="button"
              className={`filter-pill${selectedState === "" ? " filter-pill--active" : ""}`}
              onClick={() => setSelectedState("")}
            >
              All States ({data.states.length})
            </button>
            {data.states.slice(0, 8).map((st) => (
              <button
                key={st}
                type="button"
                className={`filter-pill${selectedState === st ? " filter-pill--active" : ""}`}
                onClick={() => setSelectedState(st)}
              >
                {st}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search customer ID, city..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Unique Buyer ID</th>
                <th>City</th>
                <th>State</th>
                <th>Orders</th>
                <th>Total Spend</th>
                <th>Last Order</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((c) => (
                <tr key={c.customer_unique_id}>
                  <td>
                    <code>{c.customer_unique_id.slice(0, 14)}...</code>
                  </td>
                  <td>{c.customer_city ?? "—"}</td>
                  <td>
                    <span className="badge badge--info">{c.customer_state}</span>
                  </td>
                  <td>{c.orders_count}</td>
                  <td>{formatBrl(c.total_spent)}</td>
                  <td>{c.last_order_date ? c.last_order_date.slice(0, 10) : "—"}</td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={6} className="empty-cell">
                    No customer records imported yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function CommerceSellersPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: CommerceSellersResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [selectedState, setSelectedState] = useState("");
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.sellers.filter((s) => {
    if (selectedState && s.seller_state !== selectedState) return false;
    return matchesQuery([s.seller_id, s.seller_city, s.seller_state], query);
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Registered Sellers</div>
          <div className="kpi-tile__value">{data.total.toLocaleString()}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">States Represented</div>
          <div className="kpi-tile__value">{data.states.length}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="pill-row">
            <button
              type="button"
              className={`filter-pill${selectedState === "" ? " filter-pill--active" : ""}`}
              onClick={() => setSelectedState("")}
            >
              All States
            </button>
            {data.states.slice(0, 8).map((st) => (
              <button
                key={st}
                type="button"
                className={`filter-pill${selectedState === st ? " filter-pill--active" : ""}`}
                onClick={() => setSelectedState(st)}
              >
                {st}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search seller ID, city..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Seller ID</th>
                <th>Location</th>
                <th>Orders</th>
                <th>Items Sold</th>
                <th>Item Revenue</th>
                <th>Avg Review</th>
                <th>On-Time Rate</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => (
                <tr key={s.seller_id}>
                  <td>
                    <code>{s.seller_id.slice(0, 14)}...</code>
                  </td>
                  <td>
                    <strong>{s.seller_city ?? "—"}</strong>
                    <div className="mini-sub">{s.seller_state}</div>
                  </td>
                  <td>{s.orders_count}</td>
                  <td>{s.items_sold}</td>
                  <td>{formatBrl(s.revenue)}</td>
                  <td>
                    {s.avg_review_score !== null
                      ? `${s.avg_review_score.toFixed(2)} ★`
                      : "—"}
                  </td>
                  <td>
                    {s.on_time_rate_percent !== null ? (
                      <span
                        className={`badge ${
                          s.on_time_rate_percent >= 90 ? "badge--ok" : "badge--warn"
                        }`}
                      >
                        {s.on_time_rate_percent}%
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-cell">
                    No seller data imported yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

const PAYMENT_COLORS = ["#22d3ee", "#8b5cf6", "#3b82f6", "#10b981", "#f59e0b"];

export function CommercePaymentsPage({
  data,
  loading,
  error,
  onRetry,
}: {
  data: CommercePaymentsResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  const [selectedType, setSelectedType] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const filtered = data.payments.filter(
    (p) => !selectedType || p.payment_type === selectedType,
  );

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Payment Transactions</div>
          <div className="kpi-tile__value">
            {data.total_transactions.toLocaleString()}
          </div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Total Volume</div>
          <div className="kpi-tile__value">
            {formatBrl(data.total_payment_volume)}
          </div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Payment Channels</div>
          <div className="kpi-tile__value">{data.payment_types.length}</div>
        </div>
      </div>

      {data.payment_types.length > 0 && (
        <div className="grid-1-1">
          <section className="glass-card panel-card">
            <h3 className="panel-card__title">Payment Method Volume Share</h3>
            <DonutChartSvg
              segments={data.payment_types.map((pt, idx) => ({
                label: pt.payment_type,
                value: Math.round(pt.total_value),
                color: PAYMENT_COLORS[idx % PAYMENT_COLORS.length],
              }))}
              centerValue={formatBrl(data.total_payment_volume)}
              centerLabel="Total"
            />
          </section>

          <section className="glass-card panel-card">
            <h3 className="panel-card__title">Channel Installment Breakdown</h3>
            <div className="mini-list">
              {data.payment_types.map((pt) => (
                <div key={pt.payment_type} className="mini-row">
                  <div>
                    <strong>{formatCategoryName(pt.payment_type)}</strong>
                    <span className="mini-sub">
                      {pt.transactions.toLocaleString()} tx · avg{" "}
                      {pt.avg_installments} installments
                    </span>
                  </div>
                  <strong>{formatBrl(pt.total_value)}</strong>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="pill-row">
            <button
              type="button"
              className={`filter-pill${selectedType === "" ? " filter-pill--active" : ""}`}
              onClick={() => setSelectedType("")}
            >
              All Payment Types
            </button>
            {data.payment_types.map((pt) => (
              <button
                key={pt.payment_type}
                type="button"
                className={`filter-pill${
                  selectedType === pt.payment_type ? " filter-pill--active" : ""
                }`}
                onClick={() => setSelectedType(pt.payment_type)}
              >
                {pt.payment_type}
              </button>
            ))}
          </div>
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Order ID</th>
                <th>Seq #</th>
                <th>Method</th>
                <th>Installments</th>
                <th>Amount</th>
                <th>Order Status</th>
                <th>Purchased</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((p) => (
                <tr key={`${p.order_id}-${p.payment_sequential}`}>
                  <td>
                    <code>{p.order_id.slice(0, 14)}...</code>
                  </td>
                  <td>{p.payment_sequential}</td>
                  <td>
                    <span className="badge badge--info">{p.payment_type}</span>
                  </td>
                  <td>{p.payment_installments}x</td>
                  <td>{formatBrl(p.payment_value)}</td>
                  <td>{p.order_status}</td>
                  <td>{p.order_purchase_timestamp.slice(0, 10)}</td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-cell">
                    No payment records imported yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function CommerceReviewsPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: CommerceReviewsResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [scoreFilter, setScoreFilter] = useState<number | null>(null);
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.reviews.filter((r) => {
    if (scoreFilter !== null && r.review_score !== scoreFilter) return false;
    return matchesQuery(
      [r.review_comment_title, r.review_comment_message, r.order_id, r.primary_category],
      query,
    );
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Total Customer Reviews</div>
          <div className="kpi-tile__value">{data.total_reviews.toLocaleString()}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Average Rating</div>
          <div className="kpi-tile__value">{data.average_score.toFixed(2)} ★</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="pill-row">
            <button
              type="button"
              className={`filter-pill${scoreFilter === null ? " filter-pill--active" : ""}`}
              onClick={() => setScoreFilter(null)}
            >
              All Stars
            </button>
            {data.score_distribution.map((b) => (
              <button
                key={b.score}
                type="button"
                className={`filter-pill${
                  scoreFilter === b.score ? " filter-pill--active" : ""
                }`}
                onClick={() => setScoreFilter(b.score)}
              >
                <Star size={12} fill="currentColor" /> {b.score} ({b.count})
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search comment or category..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Score</th>
                <th>Category</th>
                <th>Title &amp; Comment</th>
                <th>Order Status</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr key={`${r.review_id}-${r.order_id}`}>
                  <td>
                    <span
                      className={`badge ${
                        r.review_score >= 4
                          ? "badge--ok"
                          : r.review_score <= 2
                            ? "badge--warn"
                            : "badge--info"
                      }`}
                    >
                      {r.review_score} ★
                    </span>
                  </td>
                  <td>{formatCategoryName(r.primary_category)}</td>
                  <td>
                    <strong>{r.review_comment_title ?? "Customer Rating"}</strong>
                    <div className="mini-sub">
                      {r.review_comment_message ?? "(Score submitted without text)"}
                    </div>
                  </td>
                  <td>{r.order_status ?? "—"}</td>
                  <td>{r.review_creation_date ? r.review_creation_date.slice(0, 10) : "—"}</td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={5} className="empty-cell">
                    No customer reviews imported yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function CommerceInventoryPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: CommerceInventoryResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.items.filter((item) => {
    if (lowStockOnly && !item.below_reorder) return false;
    return matchesQuery([item.sku, item.product_id, item.category, item.warehouse_code], query);
  });

  return (
    <div className="page-stack">
      <div className="glass-card phase-banner">
        <div className="phase-banner__left">
          <AlertTriangle size={18} className="text-purple" />
          <span>
            <strong>Simulated Prototype Data:</strong> {data.disclaimer}
          </span>
        </div>
        <span className="badge badge--soon">Simulated Prototype</span>
      </div>

      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Simulated SKUs</div>
          <div className="kpi-tile__value">{data.total_skus.toLocaleString()}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Total Stock Units (Sim)</div>
          <div className="kpi-tile__value">{data.total_units.toLocaleString()}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--warn">
          <div className="kpi-tile__label">Below Reorder Threshold</div>
          <div className="kpi-tile__value">{data.low_stock_count.toLocaleString()}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="segmented">
            <button
              type="button"
              className={`seg-btn${!lowStockOnly ? " seg-btn--active" : ""}`}
              onClick={() => setLowStockOnly(false)}
            >
              All SKUs
            </button>
            <button
              type="button"
              className={`seg-btn${lowStockOnly ? " seg-btn--active" : ""}`}
              onClick={() => setLowStockOnly(true)}
            >
              Low Stock Only
            </button>
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search SKU, warehouse, category..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Category</th>
                <th>Warehouse</th>
                <th>Stock (Sim)</th>
                <th>Reorder Level</th>
                <th>Unit Cost</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => (
                <tr key={item.product_id}>
                  <td>
                    <code>{item.sku}</code>
                  </td>
                  <td>{formatCategoryName(item.category)}</td>
                  <td>{item.warehouse_code}</td>
                  <td>{item.stock_qty}</td>
                  <td>{item.reorder_level}</td>
                  <td>{formatBrl(item.unit_cost)}</td>
                  <td>
                    <span
                      className={`badge ${
                        item.below_reorder ? "badge--warn" : "badge--ok"
                      }`}
                    >
                      {item.below_reorder ? "Reorder Soon" : "Healthy (Sim)"}
                    </span>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-cell">
                    No simulated inventory rows initialized yet (run ETL import first).
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="glass-card panel-card">
        <div className="panel-card__header">
          <div className="title-with-icon">
            <Boxes size={17} className="text-cyan" />
            <h3 className="panel-card__title">Simulated Stock Movements Log</h3>
          </div>
          <span className="badge badge--neutral">Prototype Feed</span>
        </div>
        <div className="mini-list">
          {data.recent_movements.map((m) => (
            <div key={m.id} className="mini-row">
              <div>
                <strong>
                  <code>{m.sku ?? m.product_id.slice(0, 12)}</code> · {m.movement_type}
                </strong>
                <span className="mini-sub">{m.reason}</span>
              </div>
              <div className="mini-row__right">
                <span className="badge badge--info">
                  {m.qty_delta >= 0 ? `+${m.qty_delta}` : m.qty_delta} ({m.new_qty} units)
                </span>
                <span className="mini-sub">{m.created_at.slice(0, 10)}</span>
              </div>
            </div>
          ))}
          {data.recent_movements.length === 0 && (
            <p className="empty-hint">No stock movement entries recorded yet.</p>
          )}
        </div>
      </section>
    </div>
  );
}

export function CommerceAnalyticsPage({
  overview,
  loading,
  error,
  onApplyDateFilter,
  onRetry,
}: {
  overview: CommerceOverviewResponse | null;
  loading: boolean;
  error: string | null;
  onApplyDateFilter: (startDate: string, endDate: string) => void;
  onRetry: () => void;
}) {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  if (loading && !overview) return <SkeletonGrid count={4} />;
  if (error && !overview) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!overview) return null;

  return (
    <div className="page-stack">
      <section className="glass-card panel-card">
        <div className="panel-card__header">
          <div>
            <h2 className="panel-card__title title-with-icon">
              <Calendar size={18} className="text-cyan" /> Historical Date Filters
            </h2>
            <p className="panel-card__sub">
              Recalculates all Kaggle revenue, orders, category, and seller KPIs from
              SQLite
            </p>
          </div>
          <div className="date-filter-row">
            <label className="date-input-wrap">
              <span>From</span>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
              />
            </label>
            <label className="date-input-wrap">
              <span>To</span>
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
              />
            </label>
            <button
              type="button"
              className="btn-primary btn-sm"
              onClick={() => onApplyDateFilter(startDate, endDate)}
            >
              Apply Filter
            </button>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => {
                setStartDate("");
                setEndDate("");
                onApplyDateFilter("", "");
              }}
            >
              <RotateCcw size={13} /> Reset
            </button>
          </div>
        </div>
      </section>

      <div className="grid-1-1">
        <section className="glass-card panel-card">
          <h3 className="panel-card__title">Monthly Revenue vs Order Count</h3>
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
          <h3 className="panel-card__title">Top Categories Revenue &amp; Freight</h3>
          <BarChartSvg
            data={overview.top_categories.slice(0, 6).map((c) => ({
              label: formatCategoryName(c.category).slice(0, 12),
              primaryValue: Math.round(c.revenue),
              secondaryValue: Math.round(c.freight),
              hint: `${c.avg_review_score ?? "—"} ★`,
            }))}
            primaryName="Item Revenue"
            secondaryName="Freight"
          />
        </section>
      </div>

      <section className="glass-card panel-card">
        <h3 className="panel-card__title">Category Performance Table</h3>
        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Products</th>
                <th>Items Sold</th>
                <th>Merchandise Revenue</th>
                <th>Freight</th>
                <th>Avg Review</th>
              </tr>
            </thead>
            <tbody>
              {overview.top_categories.map((c) => (
                <tr key={c.category}>
                  <td>
                    <strong>{formatCategoryName(c.category)}</strong>
                  </td>
                  <td>{c.products_count}</td>
                  <td>{c.items_sold.toLocaleString()}</td>
                  <td>{formatBrl(c.revenue)}</td>
                  <td>{formatBrl(c.freight)}</td>
                  <td>
                    {c.avg_review_score !== null
                      ? `${c.avg_review_score.toFixed(2)} ★`
                      : "—"}
                  </td>
                </tr>
              ))}
              {overview.top_categories.length === 0 && (
                <tr>
                  <td colSpan={6} className="empty-cell">
                    Import Kaggle Olist CSVs to inspect category analytics.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
