import type { RetailerSummary } from "../types/operations";
import { formatCurrency } from "../utils/format";

export type RetailerViewMode = "all" | "unscanned";

interface RetailerListProps {
  retailers: RetailerSummary[];
  viewMode: RetailerViewMode;
  onChangeViewMode: (mode: RetailerViewMode) => void;
  searchQuery: string;
  onChangeSearch: (value: string) => void;
  selectedDistrict: string;
  onClearDistrict: () => void;
}

export function RetailerList({
  retailers,
  viewMode,
  onChangeViewMode,
  searchQuery,
  onChangeSearch,
  selectedDistrict,
  onClearDistrict,
}: RetailerListProps) {
  const normalizedQuery = searchQuery.trim().toLowerCase();
  const visibleRetailers = normalizedQuery
    ? retailers.filter(
        (item) =>
          item.name.toLowerCase().includes(normalizedQuery) ||
          item.code.toLowerCase().includes(normalizedQuery) ||
          item.distributor_name.toLowerCase().includes(normalizedQuery) ||
          item.district.toLowerCase().includes(normalizedQuery),
      )
    : retailers;

  return (
    <section className="panel" aria-labelledby="retailer-heading">
      <div className="panel__header">
        <div>
          <h2 id="retailer-heading" className="panel__title">
            Retailer Directory
          </h2>
          <p className="panel__hint">
            Showing {visibleRetailers.length} of {retailers.length} retailers
          </p>
        </div>

        <div className="segmented-control" role="tablist" aria-label="QR status filter">
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === "all"}
            className={`segment-btn${viewMode === "all" ? " segment-btn--active" : ""}`}
            onClick={() => onChangeViewMode("all")}
          >
            All
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={viewMode === "unscanned"}
            className={`segment-btn${viewMode === "unscanned" ? " segment-btn--active" : ""}`}
            onClick={() => onChangeViewMode("unscanned")}
          >
            Unscanned
          </button>
        </div>
      </div>

      <div className="retailer-toolbar">
        <input
          type="search"
          className="search-input"
          placeholder="Search retailer, code, or distributor..."
          value={searchQuery}
          onChange={(event) => onChangeSearch(event.target.value)}
          aria-label="Search retailers"
        />
        {selectedDistrict && (
          <div className="active-chip">
            <span>District: {selectedDistrict}</span>
            <button
              type="button"
              className="active-chip__clear"
              onClick={onClearDistrict}
              aria-label={`Remove ${selectedDistrict} filter`}
            >
              ×
            </button>
          </div>
        )}
      </div>

      {visibleRetailers.length === 0 ? (
        <p className="empty-state">
          No retailers match the current filter criteria.
        </p>
      ) : (
        <div className="retailer-list">
          {visibleRetailers.map((retailer) => (
            <article key={retailer.id} className="retailer-card">
              <div className="retailer-card__header">
                <div>
                  <div className="retailer-code-row">
                    <span className="code-badge">{retailer.code}</span>
                    <span className="tier-badge">{retailer.tier}</span>
                  </div>
                  <h3 className="retailer-name">{retailer.name}</h3>
                </div>
                <span
                  className={`qr-badge${
                    retailer.qr_scanned ? " qr-badge--scanned" : " qr-badge--pending"
                  }`}
                >
                  {retailer.qr_scanned ? "QR Scanned" : "QR Unscanned"}
                </span>
              </div>

              <div className="retailer-meta-grid">
                <div>
                  <span className="meta-label">Location</span>
                  <span className="meta-value">
                    {retailer.district}, {retailer.state}
                  </span>
                </div>
                <div>
                  <span className="meta-label">Distributor</span>
                  <span className="meta-value">{retailer.distributor_name}</span>
                </div>
                <div>
                  <span className="meta-label">Pending Order</span>
                  <span className="meta-value">
                    {formatCurrency(retailer.pending_order_value)}
                  </span>
                </div>
                <div>
                  <span className="meta-label">Open Tasks / Visit</span>
                  <span className="meta-value">
                    {retailer.open_tasks} tasks ·{" "}
                    {retailer.last_visit_date ?? "No visit"}
                  </span>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
