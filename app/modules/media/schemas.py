from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class MediaUpdate(BaseModel):
    shot_type_code: str | None = Field(default=None, max_length=60)
    sort_order: int | None = Field(default=None, ge=0, le=32767)
    status: Literal["uploaded", "processed", "rejected"] | None = None
    rejected_reason: str | None = Field(default=None, max_length=500)
    row_version: int = Field(ge=1)


class DamagePointCreate(BaseModel):
    number: int = Field(ge=1, le=999)
    view: Literal["top", "front", "rear", "left", "right"]
    x_pct: Decimal = Field(ge=0, le=100)
    y_pct: Decimal = Field(ge=0, le=100)
    label: str = Field(min_length=1, max_length=200)
    note: str | None = None


class DamagePointUpdate(BaseModel):
    number: int | None = Field(default=None, ge=1, le=999)
    view: Literal["top", "front", "rear", "left", "right"] | None = None
    x_pct: Decimal | None = Field(default=None, ge=0, le=100)
    y_pct: Decimal | None = Field(default=None, ge=0, le=100)
    label: str | None = Field(default=None, min_length=1, max_length=200)
    note: str | None = None
    row_version: int = Field(ge=1)


class ConditionItemCreate(BaseModel):
    kind: Literal["warning", "missing", "feature"]
    text: str = Field(min_length=1, max_length=500)
    sort_order: int | None = Field(default=None, ge=0, le=32767)


class ConditionItemUpdate(BaseModel):
    kind: Literal["warning", "missing", "feature"] | None = None
    text: str | None = Field(default=None, min_length=1, max_length=500)
    sort_order: int | None = Field(default=None, ge=0, le=32767)
    row_version: int = Field(ge=1)
