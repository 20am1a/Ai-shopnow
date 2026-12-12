import { useState } from "react";

import type {
  DistributorListResponse,
  FieldVisitListResponse,
  FollowUpTaskListResponse,
  OrderListResponse,
  ProductListResponse,
  RetailerListResponse,
} from "../types/operations";
import { formatCurrency } from "../utils/format";
import { PageErrorCard, SkeletonGrid } from "../components/ui/CommonUi";

function matchesQuery(fields: Array<string | null | undefined>, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) {
    return true;
  }
  return fields.some((val) => (val ?? "").toLowerCase().includes(q));
}

export function RetailersPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: RetailerListResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [selectedState, setSelectedState] = useState("");
  const [scanFilter, setScanFilter] = useState<"all" | "unscanned" | "scanned">("all");
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={4} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.retailers.filter((r) => {
    if (selectedState && r.state !== selectedState) return false;
    if (scanFilter === "unscanned" && r.qr_scanned) return false;
    if (scanFilter === "scanned" && !r.qr_scanned) return false;
    return matchesQuery(
      [r.name, r.code, r.district, r.state, r.distributor_name],
      query,
    );
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Total Retailers</div>
          <div className="kpi-tile__value">{data.total}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">QR Scanned</div>
          <div className="kpi-tile__value">{data.scanned_count}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">QR Unscanned</div>
          <div className="kpi-tile__value">{data.unscanned_count}</div>
        </div>
        <div className="glass-card kpi-tile">
          <div className="kpi-tile__label">States Covered</div>
          <div className="kpi-tile__value">{data.available_states.length}</div>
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
            {data.available_states.map((st) => (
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

          <div className="filter-bar__right">
            <div className="segmented">
              {(["all", "unscanned", "scanned"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={`seg-btn${scanFilter === mode ? " seg-btn--active" : ""}`}
                  onClick={() => setScanFilter(mode)}
                >
                  {mode === "all" ? "All" : mode === "unscanned" ? "Unscanned" : "Scanned"}
                </button>
              ))}
            </div>
            <input
              type="search"
              className="table-search"
              placeholder="Search retailer, code, district..."
              value={localSearch}
              onChange={(e) => setLocalSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Code</th>
                <th>Retailer</th>
                <th>Location</th>
                <th>Distributor</th>
                <th>Tier</th>
                <th>QR Status</th>
                <th>Pending Value</th>
                <th>Open Tasks</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr key={r.id}>
                  <td>
                    <code>{r.code}</code>
                  </td>
                  <td>
                    <strong>{r.name}</strong>
                  </td>
                  <td>
                    {r.district}, {r.state}
                  </td>
                  <td>{r.distributor_name}</td>
                  <td>
                    <span className="badge badge--neutral">{r.tier}</span>
                  </td>
                  <td>
                    <span
                      className={`badge ${r.qr_scanned ? "badge--ok" : "badge--warn"}`}
                    >
                      {r.qr_scanned ? "Scanned" : "Unscanned"}
                    </span>
                  </td>
                  <td>{formatCurrency(r.pending_order_value)}</td>
                  <td>{r.open_tasks}</td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={8} className="empty-cell">
                    No retailers match the active filters.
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

export function DistributorsPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: DistributorListResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.distributors.filter((d) =>
    matchesQuery([d.name, d.code, d.contact_name, d.district, d.state], query),
  );

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Total Distributors</div>
          <div className="kpi-tile__value">{data.total}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Active Partners</div>
          <div className="kpi-tile__value">{data.active_count}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <h3 className="panel-card__title">Distributor Directory</h3>
          <input
            type="search"
            className="table-search"
            placeholder="Search DIST-001, name, contact..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Code</th>
                <th>Distributor</th>
                <th>Contact</th>
                <th>Region</th>
                <th>Assigned Stores</th>
                <th>Scanned / Unscanned</th>
                <th>Pending Balance</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((d) => (
                <tr key={d.id}>
                  <td>
                    <code>{d.code}</code>
                  </td>
                  <td>
                    <strong>{d.name}</strong>
                  </td>
                  <td>{d.contact_name}</td>
                  <td>
                    {d.district}, {d.state}
                  </td>
                  <td>{d.retailer_count}</td>
                  <td>
                    {d.scanned_retailers} scanned · {d.unscanned_retailers} unscanned
                  </td>
                  <td>{formatCurrency(d.total_pending_order_value)}</td>
                  <td>
                    <span className={`badge ${d.active ? "badge--ok" : "badge--warn"}`}>
                      {d.active ? "Active" : "Inactive"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function OrdersPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: OrderListResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [statusFilter, setStatusFilter] = useState("all");
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={4} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.orders.filter((o) => {
    if (statusFilter !== "all" && o.status.toLowerCase() !== statusFilter) {
      return false;
    }
    return matchesQuery(
      [o.order_code, o.retailer_name, o.distributor_name, o.product_name, o.district],
      query,
    );
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Total Orders (Synthetic)</div>
          <div className="kpi-tile__value">{data.total}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Pending Orders</div>
          <div className="kpi-tile__value">{data.pending_count}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Pending Amount</div>
          <div className="kpi-tile__value">{formatCurrency(data.pending_amount)}</div>
        </div>
        <div className="glass-card kpi-tile">
          <div className="kpi-tile__label">Total Units Ordered</div>
          <div className="kpi-tile__value">{data.total_quantity.toLocaleString()}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="segmented">
            {["all", "pending", "dispatched", "delivered"].map((st) => (
              <button
                key={st}
                type="button"
                className={`seg-btn${statusFilter === st ? " seg-btn--active" : ""}`}
                onClick={() => setStatusFilter(st)}
              >
                {st.charAt(0).toUpperCase() + st.slice(1)}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search order ID, store, product..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Order ID</th>
                <th>Date</th>
                <th>Retailer</th>
                <th>Product</th>
                <th>Quantity</th>
                <th>Amount</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((o) => (
                <tr key={o.id}>
                  <td>
                    <code>{o.order_code}</code>
                  </td>
                  <td>{o.order_date}</td>
                  <td>
                    <strong>{o.retailer_name}</strong>
                    <div className="mini-sub">
                      {o.district} · {o.distributor_name}
                    </div>
                  </td>
                  <td>{o.product_name}</td>
                  <td>{o.quantity}</td>
                  <td>{formatCurrency(o.amount)}</td>
                  <td>
                    <span
                      className={`badge ${
                        o.status === "Pending"
                          ? "badge--warn"
                          : o.status === "Delivered"
                            ? "badge--ok"
                            : "badge--info"
                      }`}
                    >
                      {o.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function ProductsPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: ProductListResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [category, setCategory] = useState("");
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={3} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.products.filter((p) => {
    if (category && p.category !== category) return false;
    return matchesQuery([p.name, p.sku, p.category], query);
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Total SKUs</div>
          <div className="kpi-tile__value">{data.total}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Total Units Available</div>
          <div className="kpi-tile__value">{data.total_units.toLocaleString()}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Below Reorder Level</div>
          <div className="kpi-tile__value">{data.low_stock_count}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="pill-row">
            <button
              type="button"
              className={`filter-pill${category === "" ? " filter-pill--active" : ""}`}
              onClick={() => setCategory("")}
            >
              All Categories
            </button>
            {data.categories.map((cat) => (
              <button
                key={cat}
                type="button"
                className={`filter-pill${category === cat ? " filter-pill--active" : ""}`}
                onClick={() => setCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search SKU or product..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Product</th>
                <th>Category</th>
                <th>Unit Price</th>
                <th>Stock Qty</th>
                <th>Reorder Level</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((p) => (
                <tr key={p.id}>
                  <td>
                    <code>{p.sku}</code>
                  </td>
                  <td>
                    <strong>{p.name}</strong>
                  </td>
                  <td>{p.category}</td>
                  <td>{formatCurrency(p.unit_price)}</td>
                  <td>{p.stock_qty}</td>
                  <td>{p.reorder_level}</td>
                  <td>
                    <span
                      className={`badge ${p.below_reorder ? "badge--warn" : "badge--ok"}`}
                    >
                      {p.below_reorder ? "Low Stock" : "Healthy"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function FieldVisitsPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: FieldVisitListResponse | null;
  loading: boolean;
  error: string | null;
  globalSearch: string;
  onRetry: () => void;
}) {
  const [localSearch, setLocalSearch] = useState("");

  if (loading && !data) return <SkeletonGrid count={2} />;
  if (error && !data) return <PageErrorCard message={error} onRetry={onRetry} />;
  if (!data) return null;

  const query = localSearch || globalSearch;
  const filtered = data.visits.filter((v) =>
    matchesQuery(
      [v.retailer_name, v.retailer_code, v.rep_name, v.purpose, v.district],
      query,
    ),
  );

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Logged Field Visits</div>
          <div className="kpi-tile__value">{data.total}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">QR Verified On Visit</div>
          <div className="kpi-tile__value">{data.verified_count}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <h3 className="panel-card__title">Field Visit Logs (Read-Only)</h3>
          <input
            type="search"
            className="table-search"
            placeholder="Search rep, retailer, purpose..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Field Rep</th>
                <th>Retailer</th>
                <th>Purpose</th>
                <th>Notes</th>
                <th>QR Verified</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((v) => (
                <tr key={v.id}>
                  <td>{v.visit_date}</td>
                  <td>
                    <strong>{v.rep_name}</strong>
                  </td>
                  <td>
                    {v.retailer_name}
                    <div className="mini-sub">
                      {v.retailer_code} · {v.district}
                    </div>
                  </td>
                  <td>{v.purpose}</td>
                  <td>{v.notes}</td>
                  <td>
                    <span
                      className={`badge ${v.qr_verified ? "badge--ok" : "badge--warn"}`}
                    >
                      {v.qr_verified ? "Verified" : "Unverified"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function FollowUpTasksPage({
  data,
  loading,
  error,
  globalSearch,
  onRetry,
}: {
  data: FollowUpTaskListResponse | null;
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
  const filtered = data.tasks.filter((t) => {
    if (statusFilter !== "all" && t.status.toLowerCase() !== statusFilter) {
      return false;
    }
    return matchesQuery([t.title, t.retailer_name, t.assigned_to, t.district], query);
  });

  return (
    <div className="page-stack">
      <div className="saas-kpi-grid">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Total Tasks</div>
          <div className="kpi-tile__value">{data.total}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Open / In Progress</div>
          <div className="kpi-tile__value">{data.open_count}</div>
        </div>
        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">Completed</div>
          <div className="kpi-tile__value">{data.completed_count}</div>
        </div>
      </div>

      <section className="glass-card panel-card">
        <div className="filter-bar">
          <div className="segmented">
            {["all", "open", "in progress", "completed"].map((st) => (
              <button
                key={st}
                type="button"
                className={`seg-btn${statusFilter === st ? " seg-btn--active" : ""}`}
                onClick={() => setStatusFilter(st)}
              >
                {st === "all"
                  ? "All"
                  : st === "in progress"
                    ? "In Progress"
                    : st.charAt(0).toUpperCase() + st.slice(1)}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="table-search"
            placeholder="Search task, assignee, retailer..."
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
          />
        </div>

        <div className="table-scroll">
          <table className="saas-table">
            <thead>
              <tr>
                <th>Task</th>
                <th>Retailer</th>
                <th>Assigned To</th>
                <th>Due Date</th>
                <th>Priority</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((t) => (
                <tr key={t.id}>
                  <td>
                    <strong>{t.title}</strong>
                  </td>
                  <td>
                    {t.retailer_name}
                    <div className="mini-sub">
                      {t.retailer_code} · {t.district}
                    </div>
                  </td>
                  <td>{t.assigned_to}</td>
                  <td>{t.due_date}</td>
                  <td>
                    <span
                      className={`badge ${
                        t.priority === "High"
                          ? "badge--warn"
                          : t.priority === "Medium"
                            ? "badge--info"
                            : "badge--neutral"
                      }`}
                    >
                      {t.priority}
                    </span>
                  </td>
                  <td>
                    <span
                      className={`badge ${
                        t.status === "Completed" ? "badge--ok" : "badge--info"
                      }`}
                    >
                      {t.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
