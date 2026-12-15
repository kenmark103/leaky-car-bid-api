from datetime import datetime

from pydantic import BaseModel, Field


class PauseRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class ResumeRequest(BaseModel):
    approval_id: str


class ReserveDecisionRequest(BaseModel):
    accept: bool
    consignor_contact: str = Field(min_length=1, max_length=200)
    evidence_document_id: str | None = None


class IncidentUpdate(BaseModel):
    notes: str | None = Field(default=None, max_length=4000)
    planned_restart_at: datetime | None = None
