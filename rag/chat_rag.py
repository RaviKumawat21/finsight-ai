"""Conversational Q&A over indexed reports (retrieve -> combine with prompt -> LLM)."""

from collections.abc import Iterator
from dataclasses import asdict, dataclass

from llm.azure_openai import get_embeddings, stream_chat_completion
from vectorstore.azure_ai_search import AzureAISearchVectorStore, SearchHit

TOP_K = 8
MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CHARS = 2000

SYSTEM_PROMPT = """You are FinSight, an assistant for investors and financial analysts.
Answer questions about company annual reports using only the numbered sources provided.

Rules:
- Cite sources inline with their number in square brackets, e.g. [2]. Cite every factual claim.
- If the sources do not contain the answer, say so plainly. Do not use outside knowledge.
- Be concise: lead with the direct answer, then supporting detail. Use short bullet lists when helpful.
- Quote figures exactly as reported and state the fiscal year they belong to."""


@dataclass
class Source:
    number: int
    company: str | None
    year: str | None
    source_file: str | None
    page: int | None
    snippet: str


def retrieve(
    store: AzureAISearchVectorStore,
    question: str,
    filter_expr: str | None,
    top_k: int = TOP_K,
) -> list[SearchHit]:
    vector = get_embeddings().embed_query(question)
    # Over-fetch a little so de-duplicated results still fill top_k.
    return store.search(question, filter_expr=filter_expr, top_k=top_k + 4, vector=vector)[:top_k]


def to_sources(hits: list[SearchHit]) -> list[Source]:
    return [
        Source(
            number=i,
            company=hit.company,
            year=hit.year,
            source_file=hit.source_file,
            page=hit.page,
            snippet=hit.content[:600],
        )
        for i, hit in enumerate(hits, start=1)
    ]


def build_messages(
    question: str,
    hits: list[SearchHit],
    history: list[dict],
    kpi_summary: str | None = None,
) -> list[dict]:
    context = "\n\n".join(
        f"[{i}] ({hit.company} FY{hit.year}, page {hit.page or '?'})\n{hit.content}"
        for i, hit in enumerate(hits, start=1)
    )
    system = SYSTEM_PROMPT
    if kpi_summary:
        system += f"\n\nKPIs already extracted from this report (amounts in millions):\n{kpi_summary}"

    messages = [{"role": "system", "content": system}]
    for message in history[-MAX_HISTORY_MESSAGES:]:
        if message.get("role") in ("user", "assistant") and message.get("content"):
            messages.append({"role": message["role"], "content": message["content"][:MAX_HISTORY_CHARS]})
    messages.append(
        {
            "role": "user",
            "content": f"Sources:\n{context or '(no matching sources)'}\n\nQuestion: {question}",
        }
    )
    return messages


def answer_stream(
    store: AzureAISearchVectorStore,
    question: str,
    filter_expr: str | None,
    history: list[dict],
    kpi_summary: str | None = None,
) -> Iterator[dict]:
    """Yield `{"type": "sources"}` first, then `{"type": "delta"}` events with answer text."""
    hits = retrieve(store, question, filter_expr)
    yield {"type": "sources", "sources": [asdict(s) for s in to_sources(hits)]}
    if not hits:
        yield {
            "type": "delta",
            "text": "I couldn't find anything about that in the uploaded reports.",
        }
        return
    for text in stream_chat_completion(build_messages(question, hits, history, kpi_summary)):
        yield {"type": "delta", "text": text}
