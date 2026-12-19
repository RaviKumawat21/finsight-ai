import { useState } from "react";
import { Navigate, Route, Routes, useParams } from "react-router-dom";

import Chat from "./components/Chat.jsx";
import Overview from "./components/Overview.jsx";
import PageHeader from "./components/PageHeader.jsx";
import Processing from "./components/Processing.jsx";
import Sidebar from "./components/Sidebar.jsx";
import UploadDialog from "./components/UploadDialog.jsx";
import { ReportsProvider, useReports } from "./lib/reports.jsx";
import EmptyState from "./pages/EmptyState.jsx";

export default function App() {
  const [uploadOpen, setUploadOpen] = useState(false);
  const openUpload = () => setUploadOpen(true);

  return (
    <ReportsProvider>
      <div className="layout">
        <Sidebar onUpload={openUpload} />
        <main className="main">
          <Routes>
            <Route path="/" element={<Home onUpload={openUpload} />} />
            <Route path="/reports/:id" element={<ReportPage view="overview" />} />
            <Route path="/reports/:id/ask" element={<ReportPage view="ask" />} />
            <Route path="/ask" element={<AskAll />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} />
    </ReportsProvider>
  );
}

function Home({ onUpload }) {
  const { status, reports, readyReports } = useReports();
  if (status === "loading") return null;
  if (status === "error") {
    return (
      <div className="state">
        <h2>Can't reach the server</h2>
        <p>Make sure the FinSight API is running, then reload the page.</p>
      </div>
    );
  }
  const first = readyReports[0] ?? reports[0];
  if (first) return <Navigate to={`/reports/${first.id}`} replace />;
  return <EmptyState onUpload={onUpload} />;
}

function ReportPage({ view }) {
  const { id } = useParams();
  const { status, findReport } = useReports();
  const report = findReport(id);

  if (status === "loading") return null;
  if (!report) {
    return (
      <div className="state">
        <h2>Report not found</h2>
        <p>It may have been deleted.</p>
      </div>
    );
  }
  if (report.status !== "ready" || !report.metrics) return <Processing report={report} />;

  return (
    <div className="page">
      <PageHeader report={report} view={view} />
      {view === "ask" ? <Chat key={report.id} report={report} /> : <Overview report={report} />}
    </div>
  );
}

function AskAll() {
  const { status, readyReports } = useReports();
  if (status === "loading") return null;
  if (readyReports.length < 2) return <Navigate to="/" replace />;
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">All reports</h1>
          <div className="page-meta">
            <span>{readyReports.length} reports</span>
            <span>Answers can draw on any uploaded report</span>
          </div>
        </div>
      </header>
      <Chat key="all" report={null} />
    </div>
  );
}
