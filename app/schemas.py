from datetime import datetime

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=20)


class Source(BaseModel):
    filename: str
    chunk_index: int
    score: float
    content: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[Source]


class IngestResponse(BaseModel):
    id: int
    filename: str
    chunks: int


class DocumentOut(BaseModel):
    id: int
    filename: str
    created_at: datetime
    chunks: int
