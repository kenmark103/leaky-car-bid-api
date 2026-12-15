from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class BankTransferClaim(BaseModel):
    payment_intent_id: str
    amount: Decimal | None = None
    reference_quoted: str | None = Field(default=None, max_length=200)
    payer_name: str | None = Field(default=None, max_length=200)
    payer_account_masked: str | None = Field(default=None, max_length=64)
    value_date: date | None = None
    slip_document_id: str | None = None


class BankTransferMatchRequest(BaseModel):
    statement_line_id: str


class BankTransferConfirmRequest(BaseModel):
    approval_id: str | None = None


class QueryNoteUpdate(BaseModel):
    query_note: str = Field(max_length=2000)


class StatementLineIn(BaseModel):
    value_date: Any = None
    amount: Any = None
    reference: Any = None
    narrative: Any = None
    bank_txn_id: Any = None
    occurrence: Any = None


class StatementBatchIn(BaseModel):
    statement_file_id: str
    account_last4: str
    lines: list[StatementLineIn] = Field(default_factory=list)
