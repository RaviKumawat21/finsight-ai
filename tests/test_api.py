import json

import pytest
from fastapi.testclient import TestClient

from rag.kpi_extractor_rag import ExtractedReport, KPIValue

PDF_BYTES = b"%PDF-1.4\n% test file\n"


def fake_extraction() -> ExtractedReport:
    def kpi(value, prior):
        return KPIValue(value=value, prior_year_value=prior, as_reported=f"${value:,.0f} million")

    return ExtractedReport(
        currency="USD",
        revenue=kpi(391035, 383285),
        net_income=kpi(93736, 96995),
        operating_income=kpi(123216, 114301),
        operating_cash_flow=kpi(118254, 110543),
        total_assets=kpi(364980, 352583),
        total_liabilities=kpi(308030, 290437),
        executive_summary="Revenue grew 2%.",
        key_insights=["Services grew 13%."],
        risk_factors=["Competition."],
        growth_drivers=["Services."],
    )


class FakeStore:
    def __init__(self):
        self.deleted = []

    def count(self, _filter):
        return 0

    def assign_report_id(self, _filter, _report_id):
        return 42  # pretend chunks were already indexed: nothing gets embedded

    def delete_where(self, filter_expr):
        self.deleted.append(filter_expr)
        return 0


@pytest.fixture()
def client(env, monkeypatch):
    import ingestion.pipeline as pipeline

    store = FakeStore()
    monkeypatch.setattr(pipeline, "get_vector_store", lambda: store)
    monkeypatch.setattr(pipeline, "extract_financial_metrics", lambda **_: fake_extraction())

    from app.main import app

    with TestClient(app) as test_client:
        test_client.store = store
        yield test_client


def upload(client, company="Apple", year=2024, data=PDF_BYTES):
    return client.post(
        "/api/reports",
        data={"company": company, "fiscal_year": str(year)},
        files={"file": ("2024_Apple.pdf", data, "application/pdf")},
    )


def test_index_page_served(client):
    for path in ("/", "/reports/1/ask"):
        response = client.get(path)
        assert response.status_code == 200
        assert "FinSight" in response.text
    assert client.get("/api/unknown").status_code == 404


def test_upload_runs_pipeline_and_stores_metrics(client):
    response = upload(client)
    assert response.status_code == 201, response.text
    report_id = response.json()["id"]

    report = client.get(f"/api/reports/{report_id}").json()
    assert report["status"] == "ready"
    assert report["chunk_count"] == 42
    kpis = report["metrics"]["kpis"]
    assert kpis["revenue"]["value"] == 391035
    assert kpis["revenue"]["prior_year_value"] == 383285
    assert report["metrics"]["risk_factors"] == ["Competition."]


def test_upload_rejects_non_pdf_and_duplicates(client):
    assert upload(client, data=b"hello").status_code == 422
    assert upload(client).status_code == 201
    assert upload(client).status_code == 409  # same company + year
    assert upload(client, year=2023).status_code == 409  # same file contents


def test_delete_removes_report_and_chunks(client):
    report_id = upload(client).json()["id"]
    assert client.delete(f"/api/reports/{report_id}").status_code == 204
    assert client.get(f"/api/reports/{report_id}").status_code == 404
    assert client.store.deleted == [f"report_id eq '{report_id}'"]


def test_chat_streams_sources_and_answer(client, monkeypatch):
    import app.routes as routes

    captured = {}

    def fake_answer_stream(store, question, filter_expr, history, kpi_summary=None):
        captured.update(filter_expr=filter_expr, kpi_summary=kpi_summary, history=history)
        yield {"type": "sources", "sources": [{"number": 1, "page": 3}]}
        yield {"type": "delta", "text": "Revenue rose [1]."}

    monkeypatch.setattr(routes, "answer_stream", fake_answer_stream)
    report_id = upload(client).json()["id"]

    response = client.post(
        "/api/chat",
        json={"question": "Why did revenue rise?", "report_id": report_id, "history": [{"role": "user", "content": "hi"}]},
    )
    events = [json.loads(line) for line in response.text.splitlines()]
    assert [e["type"] for e in events] == ["sources", "delta", "done"]
    assert captured["filter_expr"] == f"report_id eq '{report_id}'"
    assert "Revenue: 391,035" in captured["kpi_summary"]


def test_chat_requires_a_ready_report(client):
    response = client.post("/api/chat", json={"question": "Anything?"})
    assert response.status_code == 409
