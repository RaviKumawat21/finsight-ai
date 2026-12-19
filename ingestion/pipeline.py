"""End-to-end ingestion for one report:
PDF -> Markdown -> semantic chunks -> embeddings in Azure AI Search -> KPI extraction -> database.
"""

import logging
from pathlib import Path

from core.config import get_settings
from database import repository
from database.models import ReportStatus
from ingestion.chunking import chunk_pages
from ingestion.pdf_to_markdown import PDFToMarkdownConverter
from llm.azure_openai import get_embeddings
from rag.kpi_extractor_rag import extract_financial_metrics
from vectorstore.azure_ai_search import build_filter, get_vector_store

logger = logging.getLogger(__name__)


def _index_report(report_id: int) -> None:
    """Make sure the report's chunks are in the search index, reusing anything already there."""
    report = repository.get_report(report_id)
    store = get_vector_store()

    existing = store.count(build_filter(report_id=report_id))
    if existing:
        logger.info("Report %s already has %d indexed chunks; skipping embedding", report_id, existing)
        repository.update_report(report_id, chunk_count=existing)
        return

    # Chunks indexed before reports were tracked (same company/year/file) are adopted as-is.
    legacy_filter = build_filter(company=report.company, year=report.fiscal_year, source_file=report.filename)
    adopted = store.assign_report_id(f"{legacy_filter} and report_id eq null", report_id)
    if adopted:
        logger.info("Adopted %d previously indexed chunks for report %s", adopted, report_id)
        repository.update_report(report_id, chunk_count=adopted)
        return

    settings = get_settings()
    repository.update_report(report_id, status=ReportStatus.CONVERTING, error=None)
    markdown_path, pages = PDFToMarkdownConverter().convert_pdf(report.pdf_path, str(settings.markdown_dir))
    repository.update_report(report_id, markdown_path=markdown_path, page_count=len(pages))

    repository.update_report(report_id, status=ReportStatus.CHUNKING)
    embeddings = get_embeddings()
    chunks = chunk_pages(pages, embeddings)
    if not chunks:
        raise RuntimeError("No text could be extracted from this PDF. Is it a scanned image?")

    repository.update_report(report_id, status=ReportStatus.INDEXING)
    vectors = embeddings.embed_documents([chunk.text for chunk in chunks])
    uploaded = store.upload_chunks(
        chunks=chunks,
        vectors=vectors,
        report_id=report_id,
        company=report.company,
        year=report.fiscal_year,
        source_file=report.filename,
    )
    repository.update_report(report_id, chunk_count=uploaded)


def run_ingestion(report_id: int) -> None:
    report = repository.get_report(report_id)
    if report is None:
        return
    try:
        _index_report(report_id)

        repository.update_report(report_id, status=ReportStatus.EXTRACTING, error=None)
        extracted = extract_financial_metrics(
            store=get_vector_store(),
            report_id=report_id,
            company=report.company,
            year=report.fiscal_year,
        )
        repository.save_metrics(report_id, extracted)
        repository.update_report(report_id, status=ReportStatus.READY, error=None)
        logger.info("Report %s (%s FY%s) is ready", report_id, report.company, report.fiscal_year)
    except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
        logger.exception("Ingestion failed for report %s", report_id)
        repository.update_report(report_id, status=ReportStatus.FAILED, error=str(exc)[:1000])


def delete_report_data(report_id: int) -> None:
    """Remove a report's chunks from the index and its files from disk."""
    report = repository.get_report(report_id)
    if report is None:
        return
    get_vector_store().delete_where(build_filter(report_id=report_id))
    for path in (report.pdf_path, report.markdown_path):
        if path:
            Path(path).unlink(missing_ok=True)
    repository.delete_report(report_id)
