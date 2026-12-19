import { formatMoney } from "../lib/format.js";

const W = 640;
const H = 220;
const PAD = { left: 8, right: 8, top: 18, bottom: 26 };
const COLORS = { revenue: "#1d1c1a", net: "#aaa498" };

export default function TrendChart({ series, currency }) {
  const values = series.flatMap((d) => [d.revenue ?? 0, d.net ?? 0]);
  const max = Math.max(...values, 1);
  const min = Math.min(0, ...values);
  const innerH = H - PAD.top - PAD.bottom;
  const y = (v) => PAD.top + ((max - v) / (max - min)) * innerH;
  const groupW = (W - PAD.left - PAD.right) / series.length;
  const barW = Math.min(36, groupW / 3.2);

  const bar = (value, x, fill, key) => {
    if (value === null) return null;
    const top = Math.min(y(value), y(0));
    const height = Math.max(1, Math.abs(y(value) - y(0)));
    return (
      <g key={key}>
        <rect x={x} y={top} width={barW} height={height} rx="2" fill={fill}>
          <title>{formatMoney(value, currency)}</title>
        </rect>
        <text x={x + barW / 2} y={top - 5} textAnchor="middle">
          {formatMoney(value, currency)}
        </text>
      </g>
    );
  };

  return (
    <>
      <div className="legend">
        <span><i style={{ background: COLORS.revenue }} />Revenue</span>
        <span><i style={{ background: COLORS.net }} />Net income</span>
      </div>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Revenue and net income by fiscal year">
        <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} stroke="#cdc9bf" />
        {series.map((d, i) => {
          const cx = PAD.left + groupW * i + groupW / 2;
          return (
            <g key={d.year}>
              {bar(d.revenue, cx - barW - 2, COLORS.revenue, "r")}
              {bar(d.net, cx + 2, COLORS.net, "n")}
              <text x={cx} y={H - 8} textAnchor="middle">FY{d.year}</text>
            </g>
          );
        })}
      </svg>
    </>
  );
}
