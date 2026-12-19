import { NavLink } from "react-router-dom";

import { IN_PROGRESS, STATUS_LABEL } from "../lib/format.js";
import { useReports } from "../lib/reports.jsx";

export default function Sidebar({ onUpload }) {
  const { reports, readyReports, status } = useReports();

  const companies = new Map();
  for (const report of reports) {
    if (!companies.has(report.company)) companies.set(report.company, []);
    companies.get(report.company).push(report);
  }

  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
        FinSight
      </div>

      <button className="btn btn-primary btn-block" type="button" onClick={onUpload}>
        Upload report
      </button>

      <nav className="report-nav" aria-label="Reports">
        {status === "ready" && reports.length === 0 && <p className="nav-empty">No reports yet</p>}
        {companies.size > 0 && <div className="nav-label">Companies</div>}
        {[...companies.entries()].map(([company, items]) => (
          <div className="nav-company" key={company}>
            <div className="nav-company-name" title={company}>
              {company}
            </div>
            {items.map((report) => (
              <NavLink
                key={report.id}
                to={`/reports/${report.id}`}
                className="nav-item"
              >
                <span className="num">FY{report.fiscal_year}</span>
                <ReportStatus status={report.status} />
              </NavLink>
            ))}
          </div>
        ))}
        {readyReports.length > 1 && (
          <NavLink to="/ask" className="nav-all" end>
            Ask across all reports
          </NavLink>
        )}
      </nav>
    </aside>
  );
}

function ReportStatus({ status }) {
  if (IN_PROGRESS.has(status)) {
    return (
      <span className="nav-status">
        <span className="spinner" />
        {STATUS_LABEL[status]}
      </span>
    );
  }
  if (status === "failed") return <span className="nav-status failed">Failed</span>;
  return null;
}
