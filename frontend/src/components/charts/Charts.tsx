import { useState } from "react";

export interface BarDatum {
  label: string;
  primaryValue: number;
  secondaryValue?: number;
  primaryLabel?: string;
  secondaryLabel?: string;
  hint?: string;
}

export function BarChartSvg({
  data,
  primaryName = "Scanned",
  secondaryName = "Unscanned",
}: {
  data: BarDatum[];
  primaryName?: string;
  secondaryName?: string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return <p className="empty-hint">No chart records in selected filter.</p>;
  }

  const maxVal = Math.max(
    1,
    ...data.map((d) => Math.max(d.primaryValue, d.secondaryValue ?? 0)),
  );
  const width = 560;
  const height = 220;
  const padLeft = 34;
  const padBottom = 36;
  const padTop = 16;
  const plotH = height - padTop - padBottom;
  const groupW = (width - padLeft - 16) / data.length;

  return (
    <div className="chart-wrap">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="chart-svg"
        role="img"
        aria-label="Bar chart"
      >
        <defs>
          <linearGradient id="barCyan" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#22d3ee" />
            <stop offset="100%" stopColor="#2563eb" />
          </linearGradient>
          <linearGradient id="barPurple" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#c084fc" />
            <stop offset="100%" stopColor="#7c3aed" />
          </linearGradient>
        </defs>

        {[0, 0.5, 1].map((step) => {
          const y = padTop + plotH * (1 - step);
          const tickVal = Math.round(maxVal * step);
          return (
            <g key={step}>
              <line
                x1={padLeft}
                x2={width - 12}
                y1={y}
                y2={y}
                className="chart-grid"
              />
              <text x={padLeft - 6} y={y + 4} textAnchor="end" className="chart-axis">
                {tickVal}
              </text>
            </g>
          );
        })}

        {data.map((d, idx) => {
          const cx = padLeft + idx * groupW + groupW / 2;
          const hasSecond = d.secondaryValue !== undefined;
          const barW = hasSecond ? Math.min(24, groupW * 0.28) : Math.min(34, groupW * 0.45);
          const h1 = (d.primaryValue / maxVal) * plotH;
          const h2 = hasSecond ? ((d.secondaryValue ?? 0) / maxVal) * plotH : 0;
          const x1 = hasSecond ? cx - barW - 3 : cx - barW / 2;
          const x2 = cx + 3;

          return (
            <g
              key={d.label}
              onMouseEnter={() => setHoveredIdx(idx)}
              onMouseLeave={() => setHoveredIdx(null)}
              className="chart-bar-group"
            >
              <rect
                x={x1}
                y={padTop + plotH - h1}
                width={barW}
                height={Math.max(2, h1)}
                rx={6}
                fill="url(#barCyan)"
              />
              {hasSecond && (
                <rect
                  x={x2}
                  y={padTop + plotH - h2}
                  width={barW}
                  height={Math.max(2, h2)}
                  rx={6}
                  fill="url(#barPurple)"
                />
              )}
              <text
                x={cx}
                y={height - 12}
                textAnchor="middle"
                className="chart-axis"
              >
                {d.label.length > 12 ? `${d.label.slice(0, 11)}…` : d.label}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="chart-footer">
        <div className="chart-legend">
          <span className="legend-item">
            <span className="legend-dot legend-dot--cyan" />
            {primaryName}
          </span>
          {data.some((d) => d.secondaryValue !== undefined) && (
            <span className="legend-item">
              <span className="legend-dot legend-dot--purple" />
              {secondaryName}
            </span>
          )}
        </div>
        {hoveredIdx !== null && data[hoveredIdx] && (
          <span className="chart-tooltip-inline">
            {data[hoveredIdx].label}: {data[hoveredIdx].primaryValue} {primaryName}
            {data[hoveredIdx].secondaryValue !== undefined
              ? ` · ${data[hoveredIdx].secondaryValue} ${secondaryName}`
              : ""}
            {data[hoveredIdx].hint ? ` (${data[hoveredIdx].hint})` : ""}
          </span>
        )}
      </div>
    </div>
  );
}

export interface LineDatum {
  label: string;
  valueA: number;
  valueB?: number;
}

export function LineChartSvg({
  data,
  nameA = "Cumulative Scans",
  nameB = "Field Visits",
}: {
  data: LineDatum[];
  nameA?: string;
  nameB?: string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (data.length === 0) {
    return <p className="empty-hint">No trend records in this date range.</p>;
  }

  const maxVal = Math.max(
    1,
    ...data.map((d) => Math.max(d.valueA, d.valueB ?? 0)),
  );
  const width = 560;
  const height = 210;
  const padLeft = 34;
  const padRight = 18;
  const padTop = 18;
  const padBottom = 34;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const getX = (idx: number) =>
    data.length === 1
      ? padLeft + plotW / 2
      : padLeft + (idx / (data.length - 1)) * plotW;
  const getY = (val: number) => padTop + plotH - (val / maxVal) * plotH;

  const pathA = data
    .map((d, idx) => `${idx === 0 ? "M" : "L"} ${getX(idx)} ${getY(d.valueA)}`)
    .join(" ");
  const areaA = `${pathA} L ${getX(data.length - 1)} ${padTop + plotH} L ${getX(0)} ${padTop + plotH} Z`;

  const hasB = data.some((d) => d.valueB !== undefined);
  const pathB = hasB
    ? data
        .map(
          (d, idx) =>
            `${idx === 0 ? "M" : "L"} ${getX(idx)} ${getY(d.valueB ?? 0)}`,
        )
        .join(" ")
    : "";

  return (
    <div className="chart-wrap">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="chart-svg"
        role="img"
        aria-label="Trend line chart"
      >
        <defs>
          <linearGradient id="lineAreaCyan" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgba(34, 211, 238, 0.35)" />
            <stop offset="100%" stopColor="rgba(34, 211, 238, 0.0)" />
          </linearGradient>
        </defs>

        {[0, 0.5, 1].map((step) => {
          const y = padTop + plotH * (1 - step);
          return (
            <g key={step}>
              <line x1={padLeft} x2={width - padRight} y1={y} y2={y} className="chart-grid" />
              <text x={padLeft - 6} y={y + 4} textAnchor="end" className="chart-axis">
                {Math.round(maxVal * step)}
              </text>
            </g>
          );
        })}

        <path d={areaA} fill="url(#lineAreaCyan)" />
        <path d={pathA} fill="none" stroke="#22d3ee" strokeWidth={2.8} strokeLinecap="round" />
        {hasB && (
          <path
            d={pathB}
            fill="none"
            stroke="#a855f7"
            strokeWidth={2.4}
            strokeDasharray="5 4"
            strokeLinecap="round"
          />
        )}

        {data.map((d, idx) => {
          const cx = getX(idx);
          return (
            <g
              key={d.label}
              onMouseEnter={() => setHoveredIdx(idx)}
              onMouseLeave={() => setHoveredIdx(null)}
            >
              <circle cx={cx} cy={getY(d.valueA)} r={4.5} fill="#22d3ee" />
              {hasB && (
                <circle cx={cx} cy={getY(d.valueB ?? 0)} r={4} fill="#a855f7" />
              )}
              <text x={cx} y={height - 10} textAnchor="middle" className="chart-axis">
                {d.label}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="chart-footer">
        <div className="chart-legend">
          <span className="legend-item">
            <span className="legend-dot legend-dot--cyan" />
            {nameA}
          </span>
          {hasB && (
            <span className="legend-item">
              <span className="legend-dot legend-dot--purple" />
              {nameB}
            </span>
          )}
        </div>
        {hoveredIdx !== null && data[hoveredIdx] && (
          <span className="chart-tooltip-inline">
            {data[hoveredIdx].label}: {data[hoveredIdx].valueA} {nameA}
            {hasB ? ` · ${data[hoveredIdx].valueB ?? 0} ${nameB}` : ""}
          </span>
        )}
      </div>
    </div>
  );
}

export interface DonutSegment {
  label: string;
  value: number;
  color: string;
}

export function DonutChartSvg({
  segments,
  centerValue,
  centerLabel,
}: {
  segments: DonutSegment[];
  centerValue: string;
  centerLabel: string;
}) {
  const total = segments.reduce((acc, s) => acc + s.value, 0);
  const radius = 58;
  const circumference = 2 * Math.PI * radius;
  let accumulated = 0;

  return (
    <div className="donut-wrap">
      <svg viewBox="0 0 160 160" className="donut-svg" role="img" aria-label={centerLabel}>
        <circle
          cx="80"
          cy="80"
          r={radius}
          fill="none"
          stroke="var(--border-subtle)"
          strokeWidth="16"
        />
        {total > 0 &&
          segments.map((seg) => {
            const frac = seg.value / total;
            const dash = frac * circumference;
            const offset = -accumulated * circumference;
            accumulated += frac;
            return (
              <circle
                key={seg.label}
                cx="80"
                cy="80"
                r={radius}
                fill="none"
                stroke={seg.color}
                strokeWidth="16"
                strokeDasharray={`${dash} ${circumference}`}
                strokeDashoffset={offset}
                transform="rotate(-90 80 80)"
                strokeLinecap="butt"
              />
            );
          })}
        <text x="80" y="77" textAnchor="middle" className="donut-center-val">
          {centerValue}
        </text>
        <text x="80" y="96" textAnchor="middle" className="donut-center-lbl">
          {centerLabel}
        </text>
      </svg>

      <div className="donut-legend">
        {segments.map((seg) => (
          <div key={seg.label} className="donut-legend__row">
            <span className="legend-item">
              <span className="legend-dot" style={{ background: seg.color }} />
              {seg.label}
            </span>
            <strong>{seg.value}</strong>
          </div>
        ))}
      </div>
    </div>
  );
}
