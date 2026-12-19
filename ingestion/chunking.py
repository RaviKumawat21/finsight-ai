"""Semantic chunking of Markdown reports.

Each paragraph is embedded once; a new chunk starts where the cosine distance between
neighbouring paragraphs jumps above a percentile threshold (a topic change), or when a
chunk reaches its size limit. Page numbers are carried along for citations.
"""

import re
from dataclasses import dataclass

import numpy as np

from ingestion.pdf_to_markdown import MarkdownPage
from vectorstore.azure_ai_search import Chunk

MIN_UNIT_CHARS = 200        # short paragraphs (headings, captions) are merged forward
MAX_UNIT_CHARS = 4000       # very long paragraphs (big tables) are split by line
MIN_CHUNK_CHARS = 500       # never cut a chunk smaller than this on a topic change
MAX_CHUNK_CHARS = 4000      # hard upper bound per chunk
BREAKPOINT_PERCENTILE = 85


@dataclass
class _Unit:
    text: str
    page: int


def _split_long(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for line in text.split("\n"):
        if current and len(current) + len(line) + 1 > limit:
            parts.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    # A single line longer than the limit is cut hard.
    return [p[i : i + limit] for p in parts for i in range(0, len(p), limit)]


def split_paragraphs(pages: list[MarkdownPage]) -> list[_Unit]:
    units: list[_Unit] = []
    pending: _Unit | None = None
    for page in pages:
        for raw in re.split(r"\n\s*\n", page.text):
            text = raw.strip()
            if not text or "intentionally omitted" in text:
                continue
            for piece in _split_long(text, MAX_UNIT_CHARS):
                if pending is not None:
                    piece = f"{pending.text}\n\n{piece}"
                    unit = _Unit(piece, pending.page)
                    pending = None
                else:
                    unit = _Unit(piece, page.number)
                if len(unit.text) < MIN_UNIT_CHARS:
                    pending = unit
                else:
                    units.append(unit)
    if pending is not None:
        if units:
            units[-1].text += f"\n\n{pending.text}"
        else:
            units.append(pending)
    return units


def _cosine_distances(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    normalized = vectors / np.clip(norms, 1e-12, None)
    similarities = np.sum(normalized[:-1] * normalized[1:], axis=1)
    return 1.0 - similarities


def semantic_chunks(units: list[_Unit], vectors: list[list[float]]) -> list[Chunk]:
    if not units:
        return []
    distances = _cosine_distances(np.asarray(vectors, dtype=float)) if len(units) > 1 else np.array([])
    threshold = float(np.percentile(distances, BREAKPOINT_PERCENTILE)) if distances.size else 1.0

    chunks: list[Chunk] = []
    current: list[_Unit] = []
    size = 0
    for index, unit in enumerate(units):
        if current and size + len(unit.text) > MAX_CHUNK_CHARS:
            chunks.append(Chunk("\n\n".join(u.text for u in current), current[0].page))
            current, size = [], 0
        current.append(unit)
        size += len(unit.text)
        topic_change = index < len(distances) and distances[index] > threshold
        if topic_change and size >= MIN_CHUNK_CHARS:
            chunks.append(Chunk("\n\n".join(u.text for u in current), current[0].page))
            current, size = [], 0
    if current:
        chunks.append(Chunk("\n\n".join(u.text for u in current), current[0].page))
    return chunks


def chunk_pages(pages: list[MarkdownPage], embeddings) -> list[Chunk]:
    """Split converted pages into semantic chunks using the embedding model."""
    units = split_paragraphs(pages)
    if not units:
        return []
    vectors = embeddings.embed_documents([u.text for u in units])
    return semantic_chunks(units, vectors)
