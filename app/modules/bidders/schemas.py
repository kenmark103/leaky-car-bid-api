from typing import Literal

from pydantic import BaseModel, Field

MOBILE_PATTERN = r"^\+[1-9]\d{7,14}$"


class SuspendRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class ReinstateRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class CloseRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class CorrectBidderRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str | None = None
    mobile_e164: str | None = Field(default=None, pattern=MOBILE_PATTERN)
    id_type: Literal["national_id", "passport"] | None = None
    id_number: str | None = Field(default=None, min_length=4, max_length=40)
    id_country: str | None = Field(default=None, min_length=2, max_length=2)
    company_name: str | None = Field(default=None, min_length=2, max_length=200)
    kra_pin: str | None = Field(default=None, min_length=4, max_length=40)
    registration_no: str | None = Field(default=None, max_length=80)
    reason: str = Field(min_length=2, max_length=500)


class DataRequestCreate(BaseModel):
    type: Literal["access", "correct", "delete", "close"]
    details: str | None = Field(default=None, max_length=2000)


class DataRequestResolve(BaseModel):
    status: Literal["done", "refused"]
    outcome_note: str = Field(min_length=2, max_length=2000)
    export_document_id: str | None = None
