import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../lib/api.js";
import { STEPS } from "../lib/format.js";
import { useReports } from "../lib/reports.jsx";

export default function Processing({ report }) {
  const { refresh, notify } = useReports();
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const failed = report.status === "failed" || report.status === "ready";
  const activeIndex = STEPS.findIndex((s) => s.status === report.status);

  async function run(action) {
    setPending(true);
    try {
      await action();
    } catch (error) {
      notify(error.message);
    } finally {
      setPending(false);
    }
  }

  const retry = () =>
    run(async () => {
      await api.retryReport(report.id);
      await refresh();
    });

  const remove = () => {
    if (!window.confirm(`Delete ${report.company} FY${report.fiscal_year}?`)) return;
    run(async () => {
      await api.deleteReport(report.id);
      await refresh();
      navigate("/");
    });
  };

  return (
    <div className="state">
      <h2>
        {report.company} FY{report.fiscal_year}
      </h2>
      {failed ? (
        <>
          <p>Processing stopped before the report was ready.</p>
          <div className="error-box">{report.error || "No metrics were extracted for this report."}</div>
          <div className="row-actions">
            <button className="btn btn-primary" type="button" onClick={retry} disabled={pending}>
              Retry
            </button>
            <button className="btn btn-danger" type="button" onClick={remove} disabled={pending}>
              Delete
            </button>
          </div>
        </>
      ) : (
        <>
          <p>
            Analyzing <strong>{report.filename}</strong>. This usually takes a minute or two; you can keep using the app.
          </p>
          <ol className="steps">
            {STEPS.map((step, i) => (
              <li key={step.status} className={`step ${i < activeIndex ? "done" : i === activeIndex ? "active" : ""}`}>
                <span className="dot" />
                {step.label}
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
