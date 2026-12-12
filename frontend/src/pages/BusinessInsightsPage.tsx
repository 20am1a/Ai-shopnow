import { useState } from "react";
import { Calendar, CheckCircle2, Filter, RotateCcw, TrendingUp } from "lucide-react";

import type {
  OrderListResponse,
  OverviewAnalyticsResponse,
} from "../types/operations";
import { formatCurrency } from "../utils/format";
import { BarChartSvg, DonutChartSvg, LineChartSvg } from "../components/charts/Charts";
import { PageErrorCard, SkeletonGrid } from "../components/ui/CommonUi";

interface BusinessInsightsPageProps {
  analytics: OverviewAnalyticsResponse | null;
  ordersData: OrderListResponse | null;
  loading: boolean;
  error: string | null;
  onApplyDateFilter: (startDate: string, endDate: string) => void;
  onRetry: () => void;
}

export function BusinessInsightsPage({
  analytics,
  ordersData,
  loading,
  error,
  onApplyDateFilter,
  onRetry,
}: BusinessInsightsPageProps) {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  if (loading && !analytics) {
    return <SkeletonGrid count={4} />;
  }

  if (error && !analytics) {
    return <PageErrorCard message={error} onRetry={onRetry} />;
  }

  if (!analytics) {
    return null;
  }

  const { kpis } = analytics;
  const orderList = ordersData?.orders ?? [];
  const pendingCount = orderList.filter((o) => o.status === "Pending").length;
  const dispatchedCount = orderList.filter((o) => o.status === "Dispatched").length;
  const deliveredCount = orderList.filter((o) => o.status === "Delivered").length;

  function handleReset() {
    setStartDate("");
    setEndDate("");
    onApplyDateFilter("", "");
  }

  return (
    <div className="page-stack">
      <section className="glass-card panel-card">
        <div className="panel-card__header">
          <div className="title-with-icon">
            <Calendar size={17} className="text-cyan" />
            <div>
              <h2 className="panel-card__title">Analytics Date Filter</h2>
              <p className="panel-card__sub">
                Filter scan, field visit, and synthetic order metrics by SQLite dates
                (dataset spans 2026-12-06 to 2026-12-10)
              </p>
            </div>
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
              className="btn-primary"
              onClick={() => onApplyDateFilter(startDate, endDate)}
            >
              <Filter size={14} />
              Apply
            </button>
            <button type="button" className="btn-secondary" onClick={handleReset}>
              <RotateCcw size={14} />
              Reset
            </button>
          </div>
        </div>
      </section>

      <section className="saas-kpi-grid" aria-label="Insights KPIs">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__label">Registered Retailers</div>
          <div className="kpi-tile__value">{kpis.total_retailers}</div>
          <div className="kpi-tile__sub">{kpis.total_distributors} Distributors</div>
        </div>

        <div className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__label">QR Scan Coverage</div>
          <div className="kpi-tile__value">{kpis.scan_coverage_percent}%</div>
          <div className="kpi-tile__sub">
            {kpis.scanned_retailers} scanned · {kpis.unscanned_retailers} unscanned
          </div>
        </div>

        <div className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__label">Pending Orders (Filtered)</div>
          <div className="kpi-tile__value">{kpis.pending_orders_count}</div>
          <div className="kpi-tile__sub">
            {kpis.pending_orders_qty.toLocaleString()} units ·{" "}
            {formatCurrency(kpis.pending_orders_amount)}
          </div>
        </div>

        <div className="glass-card kpi-tile">
          <div className="kpi-tile__label">Field Visits (Filtered)</div>
          <div className="kpi-tile__value">{kpis.field_visits_count}</div>
          <div className="kpi-tile__sub">{kpis.open_tasks_count} open follow-ups</div>
        </div>
      </section>

      <div className="grid-2-equal">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">State Scan Comparison</h3>
              <p className="panel-card__sub">Scanned vs unscanned retailers per state</p>
            </div>
          </div>
          <BarChartSvg
            data={analytics.state_performance.map((s) => ({
              label: s.state,
              primaryValue: s.scanned_retailers,
              secondaryValue: s.unscanned_retailers,
              hint: `${s.scan_rate_percent}% rate`,
            }))}
            primaryName="Scanned"
            secondaryName="Unscanned"
          />
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Daily Activity &amp; Cumulative Scans</h3>
              <p className="panel-card__sub">Calculated from real SQLite dates</p>
            </div>
            <TrendingUp size={16} className="text-cyan" />
          </div>
          <LineChartSvg
            data={analytics.scan_trends.map((t) => ({
              label: t.label,
              valueA: t.cumulative_scans,
              valueB: t.field_visits,
            }))}
            nameA="Cumulative Scans"
            nameB="Field Visits"
          />
        </section>
      </div>

      <div className="grid-1-1">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">QR Coverage Mix</h3>
              <p className="panel-card__sub">Scanned vs unscanned distribution</p>
            </div>
          </div>
          <DonutChartSvg
            segments={[
              { label: "Scanned", value: kpis.scanned_retailers, color: "#22d3ee" },
              { label: "Unscanned", value: kpis.unscanned_retailers, color: "#8b5cf6" },
            ]}
            centerValue={`${kpis.scan_coverage_percent}%`}
            centerLabel="Coverage"
          />
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Synthetic Order Status Split</h3>
              <p className="panel-card__sub">Across all {orderList.length} demo orders</p>
            </div>
          </div>
          <DonutChartSvg
            segments={[
              { label: "Pending", value: pendingCount, color: "#f59e0b" },
              { label: "Dispatched", value: dispatchedCount, color: "#3b82f6" },
              { label: "Delivered", value: deliveredCount, color: "#10b981" },
            ]}
            centerValue={String(orderList.length)}
            centerLabel="Orders"
          />
        </section>
      </div>

      <div className="grid-2-1">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">District Rankings</h3>
              <p className="panel-card__sub">
                Ranked by unscanned retailer count and pending order exposure
              </p>
            </div>
          </div>
          <div className="table-scroll">
            <table className="saas-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>District</th>
                  <th>State</th>
                  <th>Total</th>
                  <th>Scanned</th>
                  <th>Unscanned</th>
                  <th>Scan Rate</th>
                  <th>Pending Value</th>
                </tr>
              </thead>
              <tbody>
                {analytics.district_performance.map((d, idx) => (
                  <tr key={`${d.state}-${d.district}`}>
                    <td>#{idx + 1}</td>
                    <td>
                      <strong>{d.district}</strong>
                    </td>
                    <td>{d.state}</td>
                    <td>{d.total_retailers}</td>
                    <td>{d.scanned_retailers}</td>
                    <td>
                      <span
                        className={`badge ${
                          d.unscanned_retailers > 0 ? "badge--warn" : "badge--ok"
                        }`}
                      >
                        {d.unscanned_retailers}
                      </span>
                    </td>
                    <td>{d.scan_rate_percent}%</td>
                    <td>{formatCurrency(d.total_pending_order_value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <h3 className="panel-card__title">Data Summaries</h3>
          </div>
          <ul className="insight-bullet-list">
            {analytics.business_insights.map((insight, idx) => (
              <li key={idx}>
                <CheckCircle2 size={15} className="text-cyan" />
                <span>{insight}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
