from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class TermsCreate(BaseModel):
    body_md: str = Field(min_length=10)
    summary_for_bidders: str | None = Field(default=None, max_length=1000)
    effective_from: date | None = None
    must_accept_before_bid: bool = False
    document_id: str | None = None


class TermsUpdate(BaseModel):
    body_md: str | None = Field(default=None, min_length=10)
    summary_for_bidders: str | None = Field(default=None, max_length=1000)
    effective_from: date | None = None
    must_accept_before_bid: bool | None = None
    document_id: str | None = None
    row_version: int = Field(ge=1)


class FaqCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=120)
    question: str = Field(min_length=3, max_length=500)
    answer: str = Field(min_length=3)
    sort_order: int | None = None
    status: Literal["draft", "published", "unpublished"] = "draft"


class FaqUpdate(BaseModel):
    topic: str | None = Field(default=None, min_length=2, max_length=120)
    question: str | None = Field(default=None, min_length=3, max_length=500)
    answer: str | None = Field(default=None, min_length=3)
    sort_order: int | None = None
    status: Literal["draft", "published", "unpublished"] | None = None
    row_version: int = Field(ge=1)
