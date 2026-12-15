from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class SettingsVersionCreate(BaseModel):
    effective_from: date | None = None
    lots_per_deposit: int = Field(ge=1, le=100)
    mpesa_limit: Decimal = Field(ge=0)
    premium_rate: Decimal = Field(ge=0, le=100)
    vat_rate: Decimal = Field(ge=0, le=100)
    first_payment_pct: Decimal = Field(gt=0, le=100)
    first_payment_hours: int = Field(ge=1, le=720)
    balance_days: int = Field(ge=1, le=365)
    reminder_offsets_h: list[int] | None = None
    bank_deposit_lead_days: int | None = Field(default=None, ge=0, le=60)
    bidder_retention_years: int | None = Field(default=None, ge=1, le=50)


class SettingsVersionUpdate(BaseModel):
    effective_from: date | None = None
    lots_per_deposit: int | None = Field(default=None, ge=1, le=100)
    mpesa_limit: Decimal | None = Field(default=None, ge=0)
    premium_rate: Decimal | None = Field(default=None, ge=0, le=100)
    vat_rate: Decimal | None = Field(default=None, ge=0, le=100)
    first_payment_pct: Decimal | None = Field(default=None, gt=0, le=100)
    first_payment_hours: int | None = Field(default=None, ge=1, le=720)
    balance_days: int | None = Field(default=None, ge=1, le=365)
    reminder_offsets_h: list[int] | None = None
    bank_deposit_lead_days: int | None = Field(default=None, ge=0, le=60)
    bidder_retention_years: int | None = Field(default=None, ge=1, le=50)
    row_version: int = Field(ge=1)


class PublishSettingsRequest(BaseModel):
    approval_id: str
    reason: str | None = Field(default=None, max_length=500)


class DepositTierCreate(BaseModel):
    tier_no: int = Field(ge=1, le=20)
    valuation_max: Decimal | None = Field(default=None, ge=0)
    deposit_amount: Decimal = Field(ge=0)
    methods: list[str]


class DepositTierUpdate(BaseModel):
    valuation_max: Decimal | None = Field(default=None, ge=0)
    deposit_amount: Decimal | None = Field(default=None, ge=0)
    methods: list[str] | None = None
    row_version: int = Field(ge=1)


class IncrementBandCreate(BaseModel):
    from_amount: Decimal = Field(ge=0)
    to_amount: Decimal | None = Field(default=None, ge=0)
    increment: Decimal = Field(gt=0)


class IncrementBandUpdate(BaseModel):
    from_amount: Decimal | None = Field(default=None, ge=0)
    to_amount: Decimal | None = Field(default=None, ge=0)
    increment: Decimal | None = Field(default=None, gt=0)
    row_version: int = Field(ge=1)
