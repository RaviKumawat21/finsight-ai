import { useNavigate } from "react-router-dom";

import { api } from "../lib/api.js";
import {
  KPIS,
  change,
  deltaClass,
  formatMillions,
  formatMoney,
  formatPct,
  formatTimes,
  ratio,
} from "../lib/format.js";
import { useReports } from "../lib/reports.jsx";
import TrendChart from "./TrendChart.jsx";

export default function Overview({ report }) {
  const { reports, refresh, notify, chats } = useReports();
  const navigate = useNavigate();
  const metrics = report.metrics;
  const series = companySeries(reports, report.company);

  async function handleDelete() {
    const name = `${report.company} FY${report.fiscal_year}`;
    if (!window.confirm(`Delete ${name}? Its extracted KPIs and indexed text will be removed.`)) return;
    try {
      await api.deleteReport(report.id);
      chats.delete(`report-${report.id}`);
      await refresh();
      notify(`Deleted ${name}`);
      navigate("/");
    } catch (error) {
      notify(error.message);
    }
  }

  return (
    <>
      <div className="kpi-grid">
        {KPIS.map((kpi) => (
          <KpiCard key={kpi.key} kpi={kpi} data={metrics.kpis[kpi.key] ?? {}} currency={metrics.currency} year={report.fiscal_year} />
        ))}
      </div>
      <Ratios kpis={metrics.kpis} />

      <section className="section">
        <h2 className="section-title">Executive summary</h2>
        <div className="panel">
          <p className="summary-text">{metrics.executive_summary || "No summary available."}</p>
        </div>
      </section>

      <div className="two-col section">
        <section>
          <h2 className="section-title">Year over year</h2>
          <div className="panel">
            <YearOverYear metrics={metrics} year={report.fiscal_year} />
          </div>
        </section>
        <section>
          <h2 className="section-title">Key insights</h2>
          <div className="panel">
            <List items={metrics.key_insights} />
          </div>
        </section>
      </div>

      {series.length >= 2 && (
        <section className="section">
          <h2 className="section-title">Revenue and net income by year</h2>
          <div className="panel">
            <TrendChart series={series} currency={metrics.currency} />
          </div>
        </section>
      )}

      <div className="two-col section">
        <section>
          <h2 className="section-title">Top risk factors</h2>
          <div className="panel">
            <List items={metrics.risk_factors} numbered />
          </div>
        </section>
        <section>
          <h2 className="section-title">Growth drivers</h2>
          <div className="panel">
            <List items={metrics.growth_drivers} numbered />
          </div>
        </section>
      </div>

      <div className="page-foot">
        <button className="btn btn-ghost btn-sm btn-danger" type="button" onClick={handleDelete}>
          Delete report
        </button>
      </div>
    </>
  );
}

function KpiCard({ kpi, data, currency, year }) {
  const missing = data.value === null || data.value === undefined;
  const pct = change(data.value, data.prior_year_value);
  const cls = deltaClass(pct, kpi.tone);
  const arrow = cls === "up" || (kpi.tone === "neutral" && pct > 0) ? "▲" : pct < 0 ? "▼" : "";
  return (
    <div className="kpi">
      <div className="kpi-label">{kpi.label}</div>
      <div className={`kpi-value${missing ? " na" : ""}`} title={missing ? "Not found in the report" : formatMillions(data.value)}>
        {missing ? "Not reported" : formatMoney(data.value, currency)}
      </div>
      <div className="kpi-foot">
        {pct !== null && (
          <>
            <span className={`delta ${cls}`}>
              {arrow} {Math.abs(pct * 100).toFixed(1)}%
            </span>
            <span className="muted">vs FY{year - 1}</span>
          </>
        )}
      </div>
      {data.as_reported && (
        <div className="reported" title={data.as_reported}>
          As reported: {data.as_reported}
        </div>
      )}
    </div>
  );
}

function Ratios({ kpis }) {
  const v = (key) => kpis[key]?.value ?? null;
  const p = (key) => kpis[key]?.prior_year_value ?? null;
  const items = [
    ["Operating margin", ratio(v("operating_income"), v("revenue")), ratio(p("operating_income"), p("revenue")), formatPct],
    ["Net margin", ratio(v("net_income"), v("revenue")), ratio(p("net_income"), p("revenue")), formatPct],
    ["Cash conversion", ratio(v("operating_cash_flow"), v("net_income")), ratio(p("operating_cash_flow"), p("net_income")), formatTimes],
    ["Liabilities to assets", ratio(v("total_liabilities"), v("total_assets")), ratio(p("total_liabilities"), p("total_assets")), formatPct],
  ];
  return (
    <div className="ratio-strip">
      {items.map(([label, current, prior, format]) => (
        <div className="ratio" key={label}>
          <div className="ratio-label">{label}</div>
          <div className="ratio-value">{format(current)}</div>
          <div className="ratio-prior">{prior === null ? " " : `Prior year ${format(prior)}`}</div>
        </div>
      ))}
    </div>
  );
}

function YearOverYear({ metrics, year }) {
  return (
    <table className="data">
      <thead>
        <tr>
          <th>Metric</th>
          <th>FY{year - 1}</th>
          <th>FY{year}</th>
          <th>Change</th>
        </tr>
      </thead>
      <tbody>
        {KPIS.map((kpi) => {
          const d = metrics.kpis[kpi.key] ?? {};
          const pct = change(d.value, d.prior_year_value);
          return (
            <tr key={kpi.key}>
              <td>{kpi.label}</td>
              <td>{formatMoney(d.prior_year_value, metrics.currency)}</td>
              <td>{formatMoney(d.value, metrics.currency)}</td>
              <td className={`delta ${deltaClass(pct, kpi.tone)}`}>
                {pct === null ? "—" : `${pct >= 0 ? "+" : "−"}${Math.abs(pct * 100).toFixed(1)}%`}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function List({ items, numbered = false }) {
  if (!items?.length) return <p className="muted">Not found in the report.</p>;
  const Tag = numbered ? "ol" : "ul";
  return (
    <Tag className={numbered ? "numbered" : "plain-list"}>
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </Tag>
  );
}

/** Revenue and net income for every year known for a company (reports plus their prior-year columns). */
function companySeries(reports, company) {
  const years = new Map();
  for (const r of reports) {
    if (r.company !== company || r.status !== "ready" || !r.metrics) continue;
    const k = r.metrics.kpis;
    years.set(r.fiscal_year, { year: r.fiscal_year, revenue: k.revenue?.value ?? null, net: k.net_income?.value ?? null, own: true });
    const prior = r.fiscal_year - 1;
    if (!years.get(prior)?.own) {
      years.set(prior, { year: prior, revenue: k.revenue?.prior_year_value ?? null, net: k.net_income?.prior_year_value ?? null, own: false });
    }
  }
  return [...years.values()].filter((d) => d.revenue !== null || d.net !== null).sort((a, b) => a.year - b.year);
}
