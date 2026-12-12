import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  ClipboardList,
  MapPin,
  MessageSquare,
  Mic,
  ScanLine,
  Sparkles,
  Store,
  Truck,
} from "lucide-react";

import type { PageId } from "../types/navigation";
import type { OverviewAnalyticsResponse } from "../types/operations";
import { formatCurrency } from "../utils/format";
import { BarChartSvg, DonutChartSvg, LineChartSvg } from "../components/charts/Charts";
import { PageErrorCard, SkeletonGrid } from "../components/ui/CommonUi";

interface OverviewPageProps {
  analytics: OverviewAnalyticsResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onNavigate: (page: PageId) => void;
}

export function OverviewPage({
  analytics,
  loading,
  error,
  onRetry,
  onNavigate,
}: OverviewPageProps) {
  if (loading && !analytics) {
    return (
      <div className="page-stack">
        <SkeletonGrid count={4} />
      </div>
    );
  }

  if (error && !analytics) {
    return <PageErrorCard message={error} onRetry={onRetry} />;
  }

  if (!analytics) {
    return null;
  }

  const { kpis } = analytics;

  return (
    <div className="page-stack">
      <section className="glass-card hero-banner">
        <div>
          <span className="eyebrow-pill">
            <Sparkles size={13} /> Live Synthetic SQLite Workspace
          </span>
          <h2 className="hero-banner__title">
            Field Operations Command Center
          </h2>
          <p className="hero-banner__subtitle">
            Monitor retailer QR coverage, distributor performance, pending demo
            orders, and ask Gemini Live directly with your voice.
          </p>
        </div>
        <div className="hero-banner__actions">
          <button
            type="button"
            className="btn-primary"
            onClick={() => onNavigate("voice")}
          >
            <Mic size={16} />
            Start Voice Assistant
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate("chat")}
          >
            <MessageSquare size={16} />
            Open AI Chat
          </button>
        </div>
      </section>

      <section className="saas-kpi-grid saas-kpi-grid--overview" aria-label="Overview KPIs">
        <article className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--blue">
              <Store size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Registered</span>
          </div>
          <div className="kpi-tile__label">Total Retailers</div>
          <div className="kpi-tile__value">{kpis.total_retailers}</div>
          <div className="kpi-tile__sub">{kpis.total_distributors} Distributors active</div>
        </article>

        <article className="glass-card kpi-tile kpi-tile--cyan">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <ScanLine size={18} />
            </span>
            <span className="kpi-delta kpi-delta--ok">
              {kpis.scan_coverage_percent}% Coverage
            </span>
          </div>
          <div className="kpi-tile__label">Scanned Retailers</div>
          <div className="kpi-tile__value">{kpis.scanned_retailers}</div>
          <div className="kpi-tile__sub">QR onboarding verified</div>
        </article>

        <article className="glass-card kpi-tile kpi-tile--purple">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--warn">
              <AlertTriangle size={18} />
            </span>
            <span className="kpi-delta kpi-delta--warn">Needs Follow-up</span>
          </div>
          <div className="kpi-tile__label">Unscanned Retailers</div>
          <div className="kpi-tile__value">{kpis.unscanned_retailers}</div>
          <div className="kpi-tile__sub">{kpis.open_tasks_count} open tasks queued</div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--purple">
              <ClipboardList size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Synthetic Orders</span>
          </div>
          <div className="kpi-tile__label">Pending Orders</div>
          <div className="kpi-tile__value">{kpis.pending_orders_count}</div>
          <div className="kpi-tile__sub">
            {kpis.pending_orders_qty.toLocaleString()} units ·{" "}
            {formatCurrency(kpis.pending_orders_amount)}
          </div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--blue">
              <Truck size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Network</span>
          </div>
          <div className="kpi-tile__label">Total Distributors</div>
          <div className="kpi-tile__value">{kpis.total_distributors}</div>
          <div className="kpi-tile__sub">Across {analytics.state_performance.length} states</div>
        </article>

        <article className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <MapPin size={18} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Activity</span>
          </div>
          <div className="kpi-tile__label">Field Visits</div>
          <div className="kpi-tile__value">{kpis.field_visits_count}</div>
          <div className="kpi-tile__sub">{kpis.low_stock_products} low-stock SKU alert</div>
        </article>
      </section>

      <div className="grid-2-1">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Scan &amp; Visit Trends</h3>
              <p className="panel-card__sub">
                Daily &amp; monthly SQLite timeline (
                {analytics.monthly_trends
                  .map((m) => `${m.month}: ${m.scans_count} scans, ${m.visits_count} visits`)
                  .join(" · ") || "No timeline data"}
                )
              </p>
            </div>
            <button
              type="button"
              className="link-btn"
              onClick={() => onNavigate("insights")}
            >
              Full Analytics <ArrowUpRight size={14} />
            </button>
          </div>
          <LineChartSvg
            data={analytics.scan_trends.map((pt) => ({
              label: pt.label,
              valueA: pt.cumulative_scans,
              valueB: pt.field_visits,
            }))}
            nameA="Cumulative Scans"
            nameB="Field Visits"
          />
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">QR Scan Coverage</h3>
              <p className="panel-card__sub">Real-time retailer breakdown</p>
            </div>
          </div>
          <DonutChartSvg
            segments={[
              {
                label: "Scanned",
                value: kpis.scanned_retailers,
                color: "#22d3ee",
              },
              {
                label: "Unscanned",
                value: kpis.unscanned_retailers,
                color: "#8b5cf6",
              },
            ]}
            centerValue={`${kpis.scan_coverage_percent}%`}
            centerLabel="Scanned"
          />
        </section>
      </div>

      <div className="grid-2-equal">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">State-Wise Performance</h3>
              <p className="panel-card__sub">Scanned vs unscanned retailers by state</p>
            </div>
          </div>
          <BarChartSvg
            data={analytics.state_performance.map((s) => ({
              label: s.state,
              primaryValue: s.scanned_retailers,
              secondaryValue: s.unscanned_retailers,
              hint: `${s.scan_rate_percent}% scanned`,
            }))}
            primaryName="Scanned"
            secondaryName="Unscanned"
          />
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Data-Backed Business Insights</h3>
              <p className="panel-card__sub">Calculated directly from SQLite records</p>
            </div>
            <Sparkles size={16} className="text-accent" />
          </div>
          <ul className="insight-bullet-list">
            {analytics.business_insights.map((line, idx) => (
              <li key={idx}>
                <CheckCircle2 size={15} className="text-cyan" />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <div className="grid-2-equal">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">District-Wise Priority Ranking</h3>
              <p className="panel-card__sub">Sorted by unscanned retailer count</p>
            </div>
            <button
              type="button"
              className="link-btn"
              onClick={() => onNavigate("insights")}
            >
              View Analytics <ArrowUpRight size={14} />
            </button>
          </div>
          <div className="mini-list">
            {analytics.district_performance.slice(0, 5).map((d, idx) => (
              <div key={`${d.state}-${d.district}`} className="mini-row">
                <div className="mini-row__left">
                  <span className="rank-chip">#{idx + 1}</span>
                  <div>
                    <strong>{d.district}</strong>
                    <span>{d.state}</span>
                  </div>
                </div>
                <div className="mini-row__right">
                  <span className="badge badge--warn">
                    {d.unscanned_retailers} unscanned
                  </span>
                  <span className="mini-sub">{d.scan_rate_percent}% rate</span>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div>
              <h3 className="panel-card__title">Recent Activity</h3>
              <p className="panel-card__sub">Latest field visits and orders</p>
            </div>
            <Activity size={16} className="text-cyan" />
          </div>
          <div className="mini-list">
            {analytics.recent_activity.slice(0, 5).map((act) => (
              <div key={act.id} className="mini-row">
                <div>
                  <strong>{act.title}</strong>
                  <span className="mini-sub">
                    {act.category} · {act.subtitle}
                  </span>
                </div>
                <div className="mini-row__right">
                  <span className="badge badge--info">{act.status}</span>
                  <span className="mini-sub">{act.date}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
