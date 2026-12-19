"""Data access helpers for reports and their extracted metrics."""

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from database.db import session_scope
from database.models import FinancialMetrics, Report, ReportStatus
from rag.kpi_extractor_rag import KPI_FIELDS, ExtractedReport


def create_report(company: str, fiscal_year: int, filename: str, file_sha256: str | None) -> Report:
    with session_scope() as session:
        report = Report(
            company=company,
            fiscal_year=fiscal_year,
            filename=filename,
            file_sha256=file_sha256,
            status=ReportStatus.QUEUED,
        )
        session.add(report)
        session.flush()
        return report


def get_report(report_id: int) -> Report | None:
    with session_scope() as session:
        return session.scalar(
            select(Report).options(selectinload(Report.metrics)).where(Report.id == report_id)
        )


def find_report(company: str, fiscal_year: int) -> Report | None:
    with session_scope() as session:
        return session.scalar(
            select(Report).where(Report.company == company, Report.fiscal_year == fiscal_year)
        )


def find_by_hash(file_sha256: str) -> Report | None:
    with session_scope() as session:
        return session.scalar(select(Report).where(Report.file_sha256 == file_sha256))


def list_reports() -> list[Report]:
    with session_scope() as session:
        return list(
            session.scalars(
                select(Report)
                .options(selectinload(Report.metrics))
                .order_by(Report.company, Report.fiscal_year.desc())
            )
        )


def update_report(report_id: int, **fields) -> None:
    with session_scope() as session:
        report = session.get(Report, report_id)
        if report is None:
            return
        for key, value in fields.items():
            setattr(report, key, value)


def delete_report(report_id: int) -> None:
    with session_scope() as session:
        report = session.get(Report, report_id)
        if report is not None:
            session.delete(report)


def fail_interrupted_reports() -> int:
    """Reports left mid-pipeline by a server restart are marked as failed (they can be retried)."""
    with session_scope() as session:
        reports = session.scalars(select(Report).where(Report.status.in_(ReportStatus.IN_PROGRESS)))
        count = 0
        for report in reports:
            report.status = ReportStatus.FAILED
            report.error = "Processing was interrupted. Retry to continue."
            count += 1
        return count


def save_metrics(report_id: int, extracted: ExtractedReport) -> None:
    with session_scope() as session:
        metrics = session.scalar(select(FinancialMetrics).where(FinancialMetrics.report_id == report_id))
        if metrics is None:
            metrics = FinancialMetrics(report_id=report_id)
            session.add(metrics)

        metrics.currency = extracted.currency
        prior, reported = {}, {}
        for name in KPI_FIELDS:
            kpi = getattr(extracted, name)
            setattr(metrics, name, kpi.value)
            prior[name] = kpi.prior_year_value
            reported[name] = kpi.as_reported
        metrics.prior_year = prior
        metrics.as_reported = reported
        metrics.executive_summary = extracted.executive_summary
        metrics.key_insights = extracted.key_insights
        metrics.risk_factors = extracted.risk_factors
        metrics.growth_drivers = extracted.growth_drivers


def metrics_to_dict(metrics: FinancialMetrics | None) -> dict | None:
    if metrics is None:
        return None
    return {
        "currency": metrics.currency or "USD",
        "kpis": {
            name: {
                "value": getattr(metrics, name),
                "prior_year_value": (metrics.prior_year or {}).get(name),
                "as_reported": (metrics.as_reported or {}).get(name),
            }
            for name in KPI_FIELDS
        },
        "executive_summary": metrics.executive_summary,
        "key_insights": metrics.key_insights or [],
        "risk_factors": metrics.risk_factors or [],
        "growth_drivers": metrics.growth_drivers or [],
        "extracted_at": metrics.extracted_at.isoformat() if metrics.extracted_at else None,
    }


def report_to_dict(report: Report, include_metrics: bool = True) -> dict:
    data = {
        "id": report.id,
        "company": report.company,
        "fiscal_year": report.fiscal_year,
        "filename": report.filename,
        "status": report.status,
        "error": report.error,
        "page_count": report.page_count,
        "chunk_count": report.chunk_count,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "updated_at": report.updated_at.isoformat() if report.updated_at else None,
    }
    if include_metrics:
        data["metrics"] = metrics_to_dict(report.metrics)
    return data


def kpi_summary_text(report: Report) -> str | None:
    """Compact KPI lines given to the chat model as extra context."""
    if report.metrics is None:
        return None
    lines = []
    for name in KPI_FIELDS:
        value = getattr(report.metrics, name)
        prior = (report.metrics.prior_year or {}).get(name)
        if value is not None:
            label = name.replace("_", " ").capitalize()
            line = f"- {label}: {value:,.0f} (FY{report.fiscal_year})"
            if prior is not None:
                line += f", {prior:,.0f} (FY{report.fiscal_year - 1})"
            lines.append(line)
    return "\n".join(lines) or None
