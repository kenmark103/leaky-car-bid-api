from datetime import date as DateType
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ConsignorType = Literal["bank", "insurer", "receiver", "liquidator", "company", "government"]


class ConsignorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: ConsignorType
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    statement_email: str | None = Field(default=None, max_length=254)
    reference_format: str | None = Field(default=None, max_length=120)

    @field_validator("statement_email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if value and ("@" not in value or " " in value or value.startswith("@") or value.endswith("@")):
            raise ValueError("statement_email must be a valid email address")
        return value or None


class ConsignorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    type: ConsignorType | None = None
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    statement_email: str | None = Field(default=None, max_length=254)
    reference_format: str | None = Field(default=None, max_length=120)
    row_version: int = Field(ge=1)

    @field_validator("statement_email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if value and ("@" not in value or " " in value or value.startswith("@") or value.endswith("@")):
            raise ValueError("statement_email must be a valid email address")
        return value or None


class ConsignorDeactivate(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class CommissionTermCreate(BaseModel):
    rate_pct: Decimal = Field(ge=0, le=100)
    effective_from: DateType
    effective_to: DateType | None = None
    agreement_document_id: str | None = None
    reason: str = Field(min_length=3, max_length=500)


class BankAccountCreate(BaseModel):
    bank_name: str = Field(min_length=1, max_length=120)
    branch: str | None = Field(default=None, max_length=120)
    account_name: str = Field(min_length=1, max_length=120)
    account_number: str = Field(min_length=4, max_length=64)
    letter_document_id: str
    effective_from: DateType | None = None
    reason: str = Field(min_length=3, max_length=500)


class ApprovalAction(BaseModel):
    approval_id: str
