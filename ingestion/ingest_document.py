"""Command-line ingestion of PDF annual reports.

    python -m ingestion.ingest_document "data/raw pdfs/2024_Apple.pdf"
    python -m ingestion.ingest_document "data/raw pdfs"            # every PDF in a folder

Company and fiscal year are read from file names like `2024_Apple.pdf` unless given
with --company / --year. Chunks already in the index for the same company, year and file
are reused instead of being embedded again.
"""

import argparse
import hashlib
import logging
import shutil
from pathlib import Path

from core.config import get_settings
from database import repository
from database.db import init_db
from ingestion.pipeline import run_ingestion
from vectorstore.create_index import ensure_index


def parse_company_year(pdf_file: Path) -> tuple[str, int | None]:
    """Parse names like `2024_Apple.pdf`, `Apple_2024.pdf` or `2024_AnnualReport_Apple.pdf`."""
    parts = [p for p in pdf_file.stem.replace("-", "_").split("_") if p]
    years = [p for p in parts if p.isdigit() and len(p) == 4]
    year = int(years[0]) if years else None
    names = [p for p in parts if p not in years and p.lower() not in {"annualreport", "annual", "report", "10k"}]
    company = names[-1] if names else pdf_file.stem
    return company, year


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_file(pdf_file: Path, company: str | None = None, year: int | None = None) -> None:
    parsed_company, parsed_year = parse_company_year(pdf_file)
    company = company or parsed_company
    year = year or parsed_year
    if not year:
        raise SystemExit(f"Could not read a fiscal year from {pdf_file.name}; pass --year.")

    existing = repository.find_report(company, year)
    if existing:
        print(f"{company} FY{year} already exists (report {existing.id}, status {existing.status}).")
        if existing.status == "ready":
            return
        report_id = existing.id
    else:
        settings = get_settings()
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        report = repository.create_report(company, year, pdf_file.name, file_sha256(pdf_file))
        stored = settings.upload_dir / f"{report.id}_{pdf_file.name}"
        shutil.copyfile(pdf_file, stored)
        repository.update_report(report.id, pdf_path=str(stored))
        report_id = report.id

    print(f"Ingesting {pdf_file.name} as {company} FY{year} (report {report_id})")
    run_ingestion(report_id)
    final = repository.get_report(report_id)
    print(f"-> {final.status}" + (f": {final.error}" if final.error else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="PDF file or folder of PDFs")
    parser.add_argument("--company")
    parser.add_argument("--year", type=int)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("azure").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    init_db()
    ensure_index()

    path = Path(args.path)
    files = sorted(path.glob("*.pdf")) if path.is_dir() else [path]
    for pdf_file in files:
        ingest_file(pdf_file, args.company, args.year)


if __name__ == "__main__":
    main()
