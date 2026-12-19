"""Azure AI Search vector store: upload chunks, delete them and run hybrid search."""

import logging
import uuid
from dataclasses import dataclass
from functools import lru_cache

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from core.config import get_settings

logger = logging.getLogger(__name__)

UPLOAD_BATCH_SIZE = 500


@dataclass
class Chunk:
    text: str
    page: int | None = None


@dataclass
class SearchHit:
    id: str
    content: str
    company: str | None
    year: str | None
    source_file: str | None
    page: int | None
    score: float


def odata_str(value: str) -> str:
    """Quote a value for an OData filter (single quotes are doubled)."""
    return "'" + str(value).replace("'", "''") + "'"


def build_filter(
    report_id: int | None = None,
    company: str | None = None,
    year: int | str | None = None,
    source_file: str | None = None,
) -> str | None:
    parts = []
    if report_id is not None:
        parts.append(f"report_id eq {odata_str(str(report_id))}")
    if company:
        parts.append(f"company eq {odata_str(company)}")
    if year is not None and str(year):
        parts.append(f"year eq {odata_str(str(year))}")
    if source_file:
        parts.append(f"source_file eq {odata_str(source_file)}")
    return " and ".join(parts) or None


class AzureAISearchVectorStore:
    def __init__(self, endpoint: str, api_key: str, index_name: str) -> None:
        self.client = SearchClient(
            endpoint=endpoint,
            index_name=index_name,
            credential=AzureKeyCredential(api_key),
        )

    # ---- writes -------------------------------------------------------------

    def upload_chunks(
        self,
        chunks: list[Chunk],
        vectors: list[list[float]],
        report_id: int,
        company: str,
        year: int | str,
        source_file: str,
    ) -> int:
        documents = [
            {
                "id": str(uuid.uuid4()),
                "report_id": str(report_id),
                "company": company,
                "year": str(year),
                "source_file": source_file,
                "page": chunk.page,
                "chunk_index": index,
                "content": chunk.text,
                "content_vector": vector,
            }
            for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]
        uploaded = 0
        for start in range(0, len(documents), UPLOAD_BATCH_SIZE):
            result = self.client.upload_documents(documents[start : start + UPLOAD_BATCH_SIZE])
            uploaded += sum(1 for item in result if item.succeeded)
        logger.info("Uploaded %d/%d chunks for report %s", uploaded, len(documents), report_id)
        return uploaded

    def _ids(self, filter_expr: str) -> list[str]:
        results = self.client.search(search_text="*", filter=filter_expr, select=["id"], top=100000)
        return [doc["id"] for doc in results]

    def count(self, filter_expr: str) -> int:
        return len(self._ids(filter_expr))

    def delete_where(self, filter_expr: str) -> int:
        ids = self._ids(filter_expr)
        for start in range(0, len(ids), UPLOAD_BATCH_SIZE):
            self.client.delete_documents([{"id": i} for i in ids[start : start + UPLOAD_BATCH_SIZE]])
        return len(ids)

    def assign_report_id(self, filter_expr: str, report_id: int) -> int:
        """Tag already-indexed chunks with a report id (no re-embedding needed)."""
        ids = self._ids(filter_expr)
        for start in range(0, len(ids), UPLOAD_BATCH_SIZE):
            self.client.merge_documents(
                [{"id": i, "report_id": str(report_id)} for i in ids[start : start + UPLOAD_BATCH_SIZE]]
            )
        return len(ids)

    # ---- reads --------------------------------------------------------------

    def search(
        self,
        query: str,
        filter_expr: str | None = None,
        top_k: int = 8,
        vector: list[float] | None = None,
    ) -> list[SearchHit]:
        """Keyword (BM25) search, or hybrid keyword + vector search when `vector` is given."""
        kwargs: dict = {
            "search_text": query,
            "top": top_k,
            "filter": filter_expr,
            "select": ["id", "content", "company", "year", "source_file", "page"],
        }
        if vector is not None:
            kwargs["vector_queries"] = [
                VectorizedQuery(vector=vector, k_nearest_neighbors=top_k, fields="content_vector")
            ]
        hits = []
        seen_content: set[int] = set()
        for doc in self.client.search(**kwargs):
            # The same text can be indexed twice (e.g. a file ingested twice); keep one copy.
            fingerprint = hash((doc.get("content") or "").strip())
            if fingerprint in seen_content:
                continue
            seen_content.add(fingerprint)
            hits.append(
                SearchHit(
                    id=doc["id"],
                    content=doc.get("content") or "",
                    company=doc.get("company"),
                    year=doc.get("year"),
                    source_file=doc.get("source_file"),
                    page=doc.get("page"),
                    score=float(doc.get("@search.score") or 0.0),
                )
            )
        return hits


@lru_cache
def get_vector_store() -> AzureAISearchVectorStore:
    settings = get_settings()
    return AzureAISearchVectorStore(
        endpoint=settings.search_endpoint,
        api_key=settings.search_api_key,
        index_name=settings.search_index_name,
    )
