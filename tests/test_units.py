from pathlib import Path

import numpy as np

from ingestion.chunking import MAX_CHUNK_CHARS, semantic_chunks, split_paragraphs
from ingestion.ingest_document import parse_company_year
from ingestion.pdf_to_markdown import MarkdownPage
from vectorstore.azure_ai_search import build_filter, odata_str


def test_parse_company_year():
    assert parse_company_year(Path("2024_Apple.pdf")) == ("Apple", 2024)
    assert parse_company_year(Path("Tesla_2023.pdf")) == ("Tesla", 2023)
    assert parse_company_year(Path("2024_AnnualReport_Apple.pdf")) == ("Apple", 2024)


def test_odata_filter_escapes_quotes():
    assert odata_str("O'Reilly") == "'O''Reilly'"
    assert build_filter(company="O'Reilly", year=2024) == "company eq 'O''Reilly' and year eq '2024'"
    assert build_filter(report_id=7) == "report_id eq '7'"
    assert build_filter() is None


def test_short_paragraphs_merge_forward_and_keep_page():
    pages = [
        MarkdownPage(1, "## Revenue\n\n" + "Net sales grew. " * 20),
        MarkdownPage(2, "Risk factors. " * 30),
    ]
    units = split_paragraphs(pages)
    assert units[0].text.startswith("## Revenue")
    assert units[0].page == 1
    assert units[-1].page == 2


def test_semantic_chunks_split_on_topic_change():
    pages = [MarkdownPage(i, f"Paragraph {i}. " + "word " * 120) for i in range(1, 7)]
    units = split_paragraphs(pages)
    # Two clear topics: first three paragraphs similar, last three similar.
    vectors = [[1.0, 0.0]] * 3 + [[0.0, 1.0]] * 3
    chunks = semantic_chunks(units, vectors)
    assert len(chunks) == 2
    assert [c.page for c in chunks] == [1, 4]


def test_chunks_respect_max_size():
    pages = [MarkdownPage(i, "x " * 1500) for i in range(1, 6)]
    units = split_paragraphs(pages)
    chunks = semantic_chunks(units, np.ones((len(units), 3)).tolist())
    assert all(len(c.text) <= MAX_CHUNK_CHARS + 10 for c in chunks)


def test_search_drops_duplicate_chunks():
    from vectorstore.azure_ai_search import AzureAISearchVectorStore

    class FakeClient:
        def search(self, **_):
            return [
                {"id": "a", "content": "Revenue grew.", "@search.score": 2.0},
                {"id": "b", "content": "Revenue grew. ", "@search.score": 1.9},
                {"id": "c", "content": "Risks.", "@search.score": 1.0},
            ]

    store = AzureAISearchVectorStore.__new__(AzureAISearchVectorStore)
    store.client = FakeClient()
    assert [h.id for h in store.search("revenue")] == ["a", "c"]
