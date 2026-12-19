import { NavLink } from "react-router-dom";

import { formatDate } from "../lib/format.js";

export default function PageHeader({ report }) {
  const meta = [
    `FY${report.fiscal_year}`,
    report.filename,
    report.page_count ? `${report.page_count} pages` : null,
    report.metrics?.extracted_at ? `Analyzed ${formatDate(report.metrics.extracted_at)}` : null,
  ].filter(Boolean);

  return (
    <header className="page-head">
      <div>
        <h1 className="page-title">{report.company}</h1>
        <div className="page-meta">
          {meta.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </div>
      </div>
      <div className="tabs" role="tablist">
        <NavLink className="tab" role="tab" to={`/reports/${report.id}`} end>
          Overview
        </NavLink>
        <NavLink className="tab" role="tab" to={`/reports/${report.id}/ask`}>
          Ask
        </NavLink>
      </div>
    </header>
  );
}
