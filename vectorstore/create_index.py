"""Azure AI Search index schema (vector + keyword fields)."""

import logging

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)

from core.config import get_settings

logger = logging.getLogger(__name__)


def build_fields(embedding_dimensions: int) -> list[SearchField]:
    return [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SimpleField(name="report_id", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="company", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="year", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="source_file", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="page", type=SearchFieldDataType.Int32, filterable=True),
        SimpleField(name="chunk_index", type=SearchFieldDataType.Int32, filterable=True),
        SearchField(name="content", type=SearchFieldDataType.String, searchable=True),
        SearchField(
            name="content_vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=embedding_dimensions,
            vector_search_profile_name="vector-profile",
        ),
    ]


def ensure_index() -> None:
    """Create the index, or add any fields that an older index is missing.

    Adding fields is non-destructive: documents already in the index are kept.
    """
    settings = get_settings()
    client = SearchIndexClient(
        endpoint=settings.search_endpoint,
        credential=AzureKeyCredential(settings.search_api_key),
    )
    fields = build_fields(settings.embedding_dimensions)

    try:
        index = client.get_index(settings.search_index_name)
    except ResourceNotFoundError:
        index = SearchIndex(
            name=settings.search_index_name,
            fields=fields,
            vector_search=VectorSearch(
                algorithms=[HnswAlgorithmConfiguration(name="hnsw-config")],
                profiles=[
                    VectorSearchProfile(name="vector-profile", algorithm_configuration_name="hnsw-config")
                ],
            ),
        )
        client.create_or_update_index(index)
        logger.info("Created search index %r", settings.search_index_name)
        return

    existing = {f.name for f in index.fields}
    missing = [f for f in fields if f.name not in existing]
    if missing:
        index.fields.extend(missing)
        client.create_or_update_index(index)
        logger.info("Added fields %s to index %r", [f.name for f in missing], settings.search_index_name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ensure_index()
