from datetime import date
from pydantic import BaseModel, Field


class SourceDocument(BaseModel):
    source_id: str
    title: str
    body: str
    source_type: str
    owner: str
    classification: str
    allowed_groups: list[str]
    updated_at: date


class Chunk(BaseModel):
    chunk_id: str
    text: str
    metadata: dict


class AskRequest(BaseModel):
    question: str = Field(min_length=4, max_length=1000)
    user_groups: list[str] = Field(default_factory=lambda: ["all_employees"])


class Citation(BaseModel):
    source_id: str
    title: str
    excerpt: str
    classification: str


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    retrieval_count: int
    model: str
