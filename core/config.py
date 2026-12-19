"""Application settings loaded from environment variables (.env)."""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]


def _clean_endpoint(endpoint: str | None) -> str | None:
    """Strip suffixes like `/openai/v1` so the Azure SDK gets the bare resource URL."""
    if not endpoint:
        return endpoint
    return endpoint.rstrip("/").removesuffix("/openai/v1")


@dataclass(frozen=True)
class Settings:
    # Azure OpenAI
    openai_endpoint: str | None = field(
        default_factory=lambda: _clean_endpoint(os.getenv("AZURE_OPENAI_ENDPOINT"))
    )
    openai_api_key: str | None = field(default_factory=lambda: os.getenv("AZURE_OPENAI_API_KEY"))
    openai_api_version: str = field(
        default_factory=lambda: os.getenv("AZURE_OPENAI_API_VERSION", "2024-08-01-preview")
    )
    embedding_api_version: str = field(
        default_factory=lambda: os.getenv(
            "AZURE_OPENAI_API_EMBEDDING_VERSION",
            os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
        )
    )
    embedding_deployment: str = field(
        default_factory=lambda: os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")
    )
    embedding_dimensions: int = field(
        default_factory=lambda: int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))
    )
    chat_deployment: str = field(
        default_factory=lambda: os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-5")
    )
    # Reasoning effort for GPT-5 style models. Leave empty for models that do not support it.
    extraction_reasoning_effort: str = field(
        default_factory=lambda: os.getenv("EXTRACTION_REASONING_EFFORT", "low")
    )
    chat_reasoning_effort: str = field(
        default_factory=lambda: os.getenv("CHAT_REASONING_EFFORT", "low")
    )

    # Azure AI Search
    search_endpoint: str | None = field(default_factory=lambda: os.getenv("AZURE_SEARCH_ENDPOINT"))
    search_api_key: str | None = field(default_factory=lambda: os.getenv("AZURE_SEARCH_API_KEY"))
    search_index_name: str = field(
        default_factory=lambda: os.getenv("AZURE_SEARCH_INDEX_NAME", "finsight-reports")
    )

    # Storage. SQLite by default (no managed database needed); any SQLAlchemy URL works,
    # e.g. postgresql+psycopg2://user:pass@localhost:5432/finsight
    database_url_override: str | None = field(default_factory=lambda: os.getenv("DATABASE_URL") or None)
    data_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
    )
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "50")))

    @property
    def database_url(self) -> str:
        return self.database_url_override or f"sqlite:///{(self.data_dir / 'finsight.db').as_posix()}"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def markdown_dir(self) -> Path:
        return self.data_dir / "markdown"


@lru_cache
def get_settings() -> Settings:
    return Settings()
