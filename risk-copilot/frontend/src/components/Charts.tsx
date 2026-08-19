import { fieldLabels, formatPercent, formatValue } from "./Common";

const palette = ["#4ed9b8", "#70a5ff", "#f4c76b", "#d78df2", "#ff7d83", "#83d46f"];

export type BarDatum = {
  label: string;
  value: number;
  display?: string;
};

export function HorizontalBars({ data, ariaLabel }: { data: BarDatum[]; ariaLabel: string }) {
  const maximum = Math.max(...data.map((item) => Math.abs(item.value)), 0.000001);
  return (
    <div className="bar-chart" role="img" aria-label={ariaLabel}>
      {data.map((item, index) => (
        <div className="bar-row" key={item.label}>
          <span title={item.label}>{item.label}</span>
          <div className="bar-track">
            <i style={{ width: `${Math.max(2, Math.abs(item.value) / maximum * 100)}%`, background: palette[index % palette.length] }} />
          </div>
          <b>{item.display ?? item.value.toLocaleString("zh-CN")}</b>
        </div>
      ))}
    </div>
  );
}

export function QueryResultChart({
  columns,
  rows,
}: {
  columns: string[];
  rows: Array<Record<string, unknown>>;
}) {
  const dimension = columns[0];
  const metric = columns.find((column, index) => index > 0 && typeof rows[0]?.[column] === "number");
  if (!dimension || !metric) return null;
  const data = rows.map((row) => ({
    label: String(row[dimension] ?? "—"),
    value: Number(row[metric] ?? 0),
    display: formatValue(metric, row[metric]),
  }));
  return (
    <section className="chart-card">
      <div className="chart-title">
        <span>自动图表</span>
        <small>{fieldLabels[metric] ?? metric} · 按{fieldLabels[dimension] ?? dimension}</small>
      </div>
      <HorizontalBars data={data} ariaLabel={`${fieldLabels[metric] ?? metric}条形图`} />
    </section>
  );
}

export function TrendChart({
  points,
}: {
  points: Array<{ period: string; segment: string; rate: number; anomaly: boolean }>;
}) {
  const periods = [...new Set(points.map((point) => point.period))].sort();
  const segments = [...new Set(points.map((point) => point.segment))].sort();
  const width = 760;
  const height = 270;
  const left = 48;
  const right = 18;
  const top = 24;
  const bottom = 42;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const maxRate = Math.max(0.05, ...points.map((point) => point.rate)) * 1.15;
  const x = (period: string) => left + periods.indexOf(period) / Math.max(1, periods.length - 1) * plotWidth;
  const y = (rate: number) => top + plotHeight - rate / maxRate * plotHeight;

  return (
    <div className="trend-chart" role="img" aria-label="按月和分层展示两年严重逾期率趋势">
      <svg viewBox={`0 0 ${width} ${height}`}>
        {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
          const yPosition = top + plotHeight * (1 - fraction);
          return (
            <g key={fraction}>
              <line x1={left} x2={width - right} y1={yPosition} y2={yPosition} className="chart-grid" />
              <text x={left - 8} y={yPosition + 4} textAnchor="end">{formatPercent(maxRate * fraction, 1)}</text>
            </g>
          );
        })}
        {periods.map((period) => (
          <text key={period} x={x(period)} y={height - 15} textAnchor="middle">{period.slice(5)}月</text>
        ))}
        {segments.map((segment, segmentIndex) => {
          const series = points.filter((point) => point.segment === segment);
          const coordinates = series.map((point) => `${x(point.period)},${y(point.rate)}`).join(" ");
          const color = palette[segmentIndex % palette.length];
          return (
            <g key={segment}>
              <polyline points={coordinates} className="trend-line" style={{ stroke: color }} />
              {series.map((point) => (
                <circle
                  key={`${point.period}-${point.segment}`}
                  cx={x(point.period)}
                  cy={y(point.rate)}
                  r={point.anomaly ? 5 : 3}
                  style={{ fill: point.anomaly ? "#ff7d83" : color }}
                >
                  <title>{point.period} · {segment} · {formatPercent(point.rate)}</title>
                </circle>
              ))}
            </g>
          );
        })}
      </svg>
      <div className="chart-legend">
        {segments.map((segment, index) => (
          <span key={segment}><i style={{ background: palette[index % palette.length] }} />{segment}</span>
        ))}
      </div>
    </div>
  );
}
