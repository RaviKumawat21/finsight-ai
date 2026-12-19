"""Azure OpenAI clients: chat (GPT), structured extraction and embeddings."""

import json
import logging
import re
from collections.abc import Iterator
from functools import lru_cache
from typing import TypeVar

import openai
from langchain_openai import AzureOpenAIEmbeddings
from openai import AzureOpenAI
from pydantic import BaseModel

from core.config import get_settings

logger = logging.getLogger(__name__)

ModelT = TypeVar("ModelT", bound=BaseModel)

SYSTEM_PROMPT = "You are an expert financial analyst."


@lru_cache
def get_openai_client() -> AzureOpenAI:
    settings = get_settings()
    return AzureOpenAI(
        api_key=settings.openai_api_key,
        api_version=settings.openai_api_version,
        azure_endpoint=settings.openai_endpoint,
    )


@lru_cache
def get_embeddings() -> AzureOpenAIEmbeddings:
    """Embedding model used for semantic chunking, indexing and query vectors."""
    settings = get_settings()
    return AzureOpenAIEmbeddings(
        azure_deployment=settings.embedding_deployment,
        azure_endpoint=settings.openai_endpoint,
        api_key=settings.openai_api_key,
        api_version=settings.embedding_api_version,
        chunk_size=256,
    )


def _reasoning_kwargs(effort: str) -> dict:
    return {"reasoning_effort": effort} if effort else {}


def get_structured_completion(
    prompt: str,
    response_model: type[ModelT],
    system_prompt: str = SYSTEM_PROMPT,
) -> ModelT:
    """Ask the chat model for output matching `response_model`.

    Uses native structured outputs when the deployment supports them and falls back
    to a JSON-only prompt otherwise.
    """
    settings = get_settings()
    client = get_openai_client()
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    extra = _reasoning_kwargs(settings.extraction_reasoning_effort)

    try:
        response = client.chat.completions.parse(
            model=settings.chat_deployment,
            messages=messages,
            response_format=response_model,
            **extra,
        )
        parsed = response.choices[0].message.parsed
        if parsed is not None:
            return parsed
        logger.warning("Structured output was empty; retrying with JSON fallback")
    except openai.BadRequestError as exc:
        message = str(exc)
        if not any(s in message for s in ("response_format", "json_schema", "Structured Outputs", "reasoning_effort")):
            raise
        logger.warning("Structured outputs not supported by deployment, using JSON fallback")

    schema = json.dumps(response_model.model_json_schema())
    fallback = client.chat.completions.create(
        model=settings.chat_deployment,
        messages=[
            messages[0],
            {
                "role": "user",
                "content": f"{prompt}\n\nReturn only a JSON object matching this JSON schema:\n{schema}",
            },
        ],
    )
    text = fallback.choices[0].message.content or ""
    match = re.search(r"\{.*\}", text, re.S)
    return response_model.model_validate_json(match.group(0) if match else text)


def stream_chat_completion(messages: list[dict]) -> Iterator[str]:
    """Stream text deltas from the chat model."""
    settings = get_settings()
    client = get_openai_client()
    stream = client.chat.completions.create(
        model=settings.chat_deployment,
        messages=messages,
        stream=True,
        **_reasoning_kwargs(settings.chat_reasoning_effort),
    )
    for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
