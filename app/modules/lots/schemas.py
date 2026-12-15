from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class LotCreate(BaseModel):
    listing_id: str
    lot_number: str = Field(min_length=1, max_length=32)
    sequence: int | None = Field(default=None, ge=1)
    opening_bid: Decimal = Field(gt=0)
    scheduled_close_at: datetime | None = None


class LotUpdate(BaseModel):
    lot_number: str | None = Field(default=None, min_length=1, max_length=32)
    sequence: int | None = Field(default=None, ge=1)
    opening_bid: Decimal | None = Field(default=None, gt=0)
    scheduled_close_at: datetime | None = None
    row_version: int = Field(ge=1)


class LotReorder(BaseModel):
    lot_ids: list[str] = Field(min_length=1)


class LotWithdraw(BaseModel):
    reason: str = Field(min_length=1)
