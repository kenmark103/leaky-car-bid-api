from datetime import date as DateType
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class AuctionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    mode: Literal["onsite", "online"] = "onsite"
    auction_date: DateType
    bidding_opens_at: datetime
    first_lot_closes_at: datetime
    lot_gap_seconds: int = Field(ge=0)
    anti_snipe_window_s: int = Field(default=60, ge=0, le=32767)
    anti_snipe_extension_s: int = Field(default=60, ge=0, le=32767)
    viewing_from: DateType | None = None
    viewing_to: DateType | None = None
    bank_deposit_deadline: datetime | None = None
    mpesa_deposit_deadline: datetime | None = None
    lots_per_deposit: int = Field(ge=1, le=32767)
    description_public: str | None = None


class AuctionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    auction_date: DateType | None = None
    bidding_opens_at: datetime | None = None
    first_lot_closes_at: datetime | None = None
    lot_gap_seconds: int | None = Field(default=None, ge=0)
    viewing_from: DateType | None = None
    viewing_to: DateType | None = None
    bank_deposit_deadline: datetime | None = None
    mpesa_deposit_deadline: datetime | None = None
    lots_per_deposit: int | None = Field(default=None, ge=1, le=32767)
    description_public: str | None = None
    row_version: int = Field(ge=1)


class AuctionSchedule(BaseModel):
    auction_date: DateType
    bidding_opens_at: datetime
    first_lot_closes_at: datetime
    lot_gap_seconds: int = Field(ge=0)
    viewing_from: DateType | None = None
    viewing_to: DateType | None = None
    bank_deposit_deadline: datetime | None = None
    mpesa_deposit_deadline: datetime | None = None
    row_version: int = Field(ge=1)


class AuctionChangeCreate(BaseModel):
    kind: Literal["reschedule", "cancel"]
    new_auction_date: DateType | None = None
    new_bidding_opens_at: datetime | None = None
    new_viewing_from: DateType | None = None
    new_viewing_to: DateType | None = None
    reason: str = Field(min_length=1)
    sms_text: str | None = None


class AuctionChangeApply(BaseModel):
    approval_id: str


class AuctionChangeReject(BaseModel):
    note: str | None = None


class AuctionYardsAssign(BaseModel):
    yard_ids: list[str]
