from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DocKind = Literal[
    "valuation_report", "inspection_report", "instruction_letter", "bank_slip", "agreement", "sale_confirmation",
    "bill_of_sale", "release_letter", "statement", "terms", "spreadsheet", "data_export", "national_id", "passport", "incorporation_certificate", "company_evidence", "other",
]
OwnerType = Literal["listing", "sale", "statement", "bidder", "consignor", "import_batch", "terms", "gate_pass", "approval_request", "other"]


class DocumentUpdate(BaseModel):
    signed: bool | None = None
    signed_at: datetime | None = None
    row_version: int = Field(ge=1)
