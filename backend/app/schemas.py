from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)
    article_filter: str | None = None


class Quote(BaseModel):
    chunk_id: str
    text: str


class SourceArticle(BaseModel):
    article_number: str
    article_label: str
    source_title: str = "Code de la Presse du Sénégal"
    pages: list[int] = Field(default_factory=list)
    quotes: list[Quote]


class ArticleReference(BaseModel):
    article_number: str
    article_label: str
    source_title: str = "Code de la Presse du Sénégal"
    pages: list[int] = Field(default_factory=list)


class ChatResponse(BaseModel):
    status: Literal["answered", "refused", "insufficient_evidence"]
    answer: str
    articles: list[ArticleReference] = Field(default_factory=list)
    request_id: str
    index_version: str | None = None


class HealthResponse(BaseModel):
    status: str
    service: str
    index_loaded: bool
    index_version: str
