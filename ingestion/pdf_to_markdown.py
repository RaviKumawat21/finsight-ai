"""Convert PDF annual reports to Markdown, keeping track of page numbers."""

from dataclasses import dataclass
from pathlib import Path

import pymupdf4llm


@dataclass
class MarkdownPage:
    number: int
    text: str


class PDFToMarkdownConverter:
    """Convert PDF documents to Markdown (tables and headings are preserved)."""

    def convert_pages(self, pdf_path: str) -> list[MarkdownPage]:
        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        chunks = pymupdf4llm.to_markdown(str(pdf_file), page_chunks=True, show_progress=False)
        pages = []
        for index, chunk in enumerate(chunks, start=1):
            metadata = chunk.get("metadata") or {}
            number = metadata.get("page_number") or metadata.get("page") or index
            pages.append(MarkdownPage(number=int(number), text=chunk.get("text") or ""))
        return pages

    def convert_pdf(self, pdf_path: str, output_dir: str) -> tuple[str, list[MarkdownPage]]:
        """Convert a PDF and save the Markdown next to other converted reports.

        Returns the Markdown file path and the per-page Markdown.
        """
        pages = self.convert_pages(pdf_path)
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        markdown_file = output_path / f"{Path(pdf_path).stem}.md"
        markdown_file.write_text("\n\n".join(page.text for page in pages), encoding="utf-8")
        return str(markdown_file), pages


if __name__ == "__main__":
    import sys

    repo_root = Path(__file__).resolve().parents[1]
    source = sys.argv[1] if len(sys.argv) > 1 else str(repo_root / "data" / "raw pdfs" / "2024_Apple.pdf")
    path, converted = PDFToMarkdownConverter().convert_pdf(source, str(repo_root / "data" / "markdown"))
    print(f"Converted {len(converted)} pages -> {path}")
