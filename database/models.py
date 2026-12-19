"""ORM models: uploaded reports and the KPIs extracted from them."""

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ReportStatus:
    QUEUED = "queued"
    CONVERTING = "converting"
    CHUNKING = "chunking"
    INDEXING = "indexing"
    EXTRACTING = "extracting"
    READY = "ready"
    FAILED = "failed"

    IN_PROGRESS = (QUEUED, CONVERTING, CHUNKING, INDEXING, EXTRACTING)


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("company", "fiscal_year", name="uq_report_company_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company: Mapped[str] = mapped_column(String(200), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    filename: Mapped[str] = mapped_column(String(500))
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    pdf_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    markdown_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=ReportStatus.QUEUED)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    metrics: Mapped["FinancialMetrics | None"] = relationship(
        back_populates="report", cascade="all, delete-orphan", uselist=False
    )


class FinancialMetrics(Base):
    """KPIs extracted once per report (amounts stored in millions of `currency`)."""

    __tablename__ = "financial_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), unique=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)

    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_cash_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_assets: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_liabilities: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Prior-year values and the figures exactly as printed in the report, keyed by KPI name.
    prior_year: Mapped[dict] = mapped_column(JSON, default=dict)
    as_reported: Mapped[dict] = mapped_column(JSON, default=dict)

    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_insights: Mapped[list] = mapped_column(JSON, default=list)
    risk_factors: Mapped[list] = mapped_column(JSON, default=list)
    growth_drivers: Mapped[list] = mapped_column(JSON, default=list)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    report: Mapped[Report] = relationship(back_populates="metrics")
