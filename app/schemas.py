from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    report_id: int | None = Field(None, description="Limit answers to one report; omit to search all reports.")
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
