import type { DistrictPerformanceItem } from "../types/operations";

interface SummaryCardsProps {
  totalRetailers: number;
  unscannedCount: number;
  scannedCount: number;
  selectedState: string;
  topDistrict: DistrictPerformanceItem | undefined;
}

export function SummaryCards({
  totalRetailers,
  unscannedCount,
  scannedCount,
  selectedState,
  topDistrict,
}: SummaryCardsProps) {
  const scanRate =
    totalRetailers > 0 ? Math.round((scannedCount / totalRetailers) * 100) : 0;
  const scopeLabel = selectedState ? selectedState : "All States";

  return (
    <section className="kpi-grid" aria-label="Operations summary">
      <article className="kpi-card">
        <span className="kpi-label">Total Retailers</span>
        <strong className="kpi-value">{totalRetailers}</strong>
        <span className="kpi-meta">{scopeLabel}</span>
      </article>

      <article className="kpi-card kpi-card--alert">
        <span className="kpi-label">Unscanned QR</span>
        <strong className="kpi-value">{unscannedCount}</strong>
        <span className="kpi-meta">Need QR verification</span>
      </article>

      <article className="kpi-card kpi-card--success">
        <span className="kpi-label">QR Scan Rate</span>
        <strong className="kpi-value">{scanRate}%</strong>
        <span className="kpi-meta">{scannedCount} scanned</span>
      </article>

      <article className="kpi-card">
        <span className="kpi-label">Top Attention District</span>
        <strong className="kpi-value kpi-value--sm">
          {topDistrict ? topDistrict.district : "—"}
        </strong>
        <span className="kpi-meta">
          {topDistrict
            ? `${topDistrict.unscanned_retailers} unscanned`
            : "No data"}
        </span>
      </article>
    </section>
  );
}
