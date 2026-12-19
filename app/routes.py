import hashlib
import json
import logging
import re
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.schemas import ChatRequest
from core.config import get_settings
from database import repository
from database.models import ReportStatus
from ingestion.pipeline import delete_report_data, run_ingestion
from rag.chat_rag import answer_stream
from vectorstore.azure_ai_search import build_filter, get_vector_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def _safe_filename(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .") or "report.pdf"
    return stem if stem.lower().endswith(".pdf") else f"{stem}.pdf"


def _get_or_404(report_id: int):
    report = repository.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return report


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/reports")
def list_reports() -> list[dict]:
    return [repository.report_to_dict(r) for r in repository.list_reports()]


@router.get("/reports/{report_id}")
def get_report(report_id: int) -> dict:
    return repository.report_to_dict(_get_or_404(report_id))


@router.post("/reports", status_code=201)
async def upload_report(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    company: str = Form(..., min_length=1, max_length=200),
    fiscal_year: int = Form(...),
) -> dict:
    settings = get_settings()
    company = " ".join(company.split())
    current_year = datetime.now().year
    if not 1990 <= fiscal_year <= current_year + 1:
        raise HTTPException(status_code=422, detail=f"Fiscal year must be between 1990 and {current_year + 1}.")

    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=422, detail="Please upload a PDF file.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"PDF is larger than {settings.max_upload_mb} MB.")

    existing = repository.find_report(company, fiscal_year)
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"{existing.company} FY{fiscal_year} is already uploaded. Delete it first to replace it.",
        )
    sha = hashlib.sha256(data).hexdigest()
    duplicate = repository.find_by_hash(sha)
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"This file was already uploaded as {duplicate.company} FY{duplicate.fiscal_year}.",
        )

    filename = _safe_filename(file.filename or "report.pdf")
    report = repository.create_report(company, fiscal_year, filename, sha)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = settings.upload_dir / f"{report.id}_{filename}"
    pdf_path.write_bytes(data)
    repository.update_report(report.id, pdf_path=str(pdf_path))

    background_tasks.add_task(run_ingestion, report.id)
    return repository.report_to_dict(repository.get_report(report.id))


@router.post("/reports/{report_id}/retry", status_code=202)
def retry_report(report_id: int, background_tasks: BackgroundTasks) -> dict:
    report = _get_or_404(report_id)
    if report.status in ReportStatus.IN_PROGRESS:
        raise HTTPException(status_code=409, detail="This report is still being processed.")
    if report.status == ReportStatus.READY and report.metrics is not None:
        raise HTTPException(status_code=409, detail="This report is already processed.")
    repository.update_report(report_id, status=ReportStatus.QUEUED, error=None)
    background_tasks.add_task(run_ingestion, report_id)
    return repository.report_to_dict(repository.get_report(report_id))


@router.delete("/reports/{report_id}", status_code=204)
def delete_report(report_id: int) -> None:
    report = _get_or_404(report_id)
    if report.status in ReportStatus.IN_PROGRESS and report.status != ReportStatus.QUEUED:
        raise HTTPException(status_code=409, detail="Wait for processing to finish before deleting.")
    delete_report_data(report_id)


@router.post("/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    kpi_summary = None
    filter_expr = None
    if request.report_id is not None:
        report = _get_or_404(request.report_id)
        if report.status != ReportStatus.READY:
            raise HTTPException(status_code=409, detail="This report is still being processed.")
        filter_expr = build_filter(report_id=report.id)
        kpi_summary = repository.kpi_summary_text(report)
    elif not any(r.status == ReportStatus.READY for r in repository.list_reports()):
        raise HTTPException(status_code=409, detail="Upload a report first.")

    def events():
        try:
            for event in answer_stream(
                store=get_vector_store(),
                question=request.question,
                filter_expr=filter_expr,
                history=[m.model_dump() for m in request.history],
                kpi_summary=kpi_summary,
            ):
                yield json.dumps(event) + "\n"
            yield json.dumps({"type": "done"}) + "\n"
        except Exception:  # noqa: BLE001
            logger.exception("Chat failed")
            yield json.dumps({"type": "error", "message": "Something went wrong while answering. Please try again."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")
