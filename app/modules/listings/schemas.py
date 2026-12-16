from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

SaleReason = Literal["repossession", "insurance_write_off", "disposal"]
Runs = Literal["starts_drives", "starts_not_drives", "no_start", "not_tested"]
WithdrawReason = Literal["consignor_withdrew", "owner_paid", "wrong_details", "damaged_or_missing"]


class ListingCreate(BaseModel):
    vehicle_id: str
    consignor_id: str
    yard_id: str
    consignor_reference: str | None = Field(default=None, max_length=120)
    planned_auction_id: str | None = None
    sale_reason: SaleReason | None = None
    runs: Runs | None = None
    keys_count: int | None = Field(default=None, ge=0, le=20)
    logbook_status: str | None = Field(default=None, max_length=120)
    mileage_km: int | None = Field(default=None, ge=0)
    mileage_verified: bool = False
    notes_public: str | None = None
    valuation_amount: Decimal | None = Field(default=None, ge=0)
    reserve_amount: Decimal | None = Field(default=None, ge=0)
    price_guide_min: Decimal | None = Field(default=None, ge=0)
    price_guide_max: Decimal | None = Field(default=None, ge=0)
    deposit_tier_id: str | None = None
    open_for_viewings: bool = False


class ListingUpdate(BaseModel):
    consignor_reference: str | None = Field(default=None, max_length=120)
    planned_auction_id: str | None = None
    sale_reason: SaleReason | None = None
    runs: Runs | None = None
    keys_count: int | None = Field(default=None, ge=0, le=20)
    logbook_status: str | None = Field(default=None, max_length=120)
    mileage_km: int | None = Field(default=None, ge=0)
    mileage_verified: bool | None = None
    notes_public: str | None = None
    valuation_amount: Decimal | None = Field(default=None, ge=0)
    reserve_amount: Decimal | None = Field(default=None, ge=0)
    price_guide_min: Decimal | None = Field(default=None, ge=0)
    price_guide_max: Decimal | None = Field(default=None, ge=0)
    deposit_tier_id: str | None = None
    open_for_viewings: bool | None = None
    yard_id: str | None = None
    row_version: int = Field(ge=1)


class ReviewRequest(BaseModel):
    outcome: Literal["approved", "sent_back"]
    note: str | None = Field(default=None, max_length=2000)
    row_version: int = Field(ge=1)


class PublishRequest(BaseModel):
    missing_shots_approval_id: str | None = None
    row_version: int = Field(ge=1)


class ListingTransition(BaseModel):
    row_version: int = Field(ge=1)


class WithdrawRequest(BaseModel):
    reason: WithdrawReason
    note: str | None = Field(default=None, max_length=1000)
    document_id: str | None = None
    row_version: int = Field(ge=1)


class ReserveChangeCreate(BaseModel):
    new_amount: Decimal = Field(gt=0)
    reason: str = Field(min_length=3, max_length=1000)
    document_id: str


class ReserveChangeApply(BaseModel):
    approval_id: str


class ReserveChangeReject(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    row_version: int = Field(ge=1)
