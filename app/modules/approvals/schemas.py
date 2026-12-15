from pydantic import BaseModel, Field


class ApprovalCreate(BaseModel):
    type: str = Field(min_length=2, max_length=80)
    subject_type: str | None = Field(default=None, max_length=80)
    subject_id: str
    reason: str = Field(min_length=3, max_length=1000)
    payload_after: dict | None = None
    evidence_document_id: str | None = None


class ApprovalDecision(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class ApprovalWithdraw(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
