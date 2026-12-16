from datetime import date, datetime, time
from decimal import Decimal
from typing import Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base for public DTOs; unknown database columns are never serialized."""

    model_config = ConfigDict(
        extra="ignore",
        json_encoders={Decimal: lambda value: format(value, "f")},
    )


T = TypeVar("T")


class ApiResponse(ApiModel, Generic[T]):
    data: T


class Page(ApiModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None


class IdVersioned(ApiModel):
    id: UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None
    row_version: int | None = None


__all__ = ["ApiModel", "ApiResponse", "Page", "IdVersioned", "Decimal", "UUID", "date", "datetime", "time"]
