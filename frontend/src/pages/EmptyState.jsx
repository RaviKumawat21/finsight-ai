export default function EmptyState({ onUpload }) {
  return (
    <div className="state">
      <h2>Upload an annual report to get started</h2>
      <p>
        FinSight reads the report once, pulls out the key figures and lets you ask questions about it in plain
        language.
      </p>
      <ul className="state-list">
        <li>
          <b>Key metrics</b>
          <span>Revenue, net income, operating income, cash flow, assets and liabilities, with year-over-year change.</span>
        </li>
        <li>
          <b>Insights</b>
          <span>An executive summary, top risk factors and growth drivers.</span>
        </li>
        <li>
          <b>Questions</b>
          <span>"Why did revenue increase?" Answers cite the pages they come from.</span>
        </li>
      </ul>
      <button className="btn btn-primary" type="button" onClick={onUpload}>
        Upload report
      </button>
    </div>
  );
}
