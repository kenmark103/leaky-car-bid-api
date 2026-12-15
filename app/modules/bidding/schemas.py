from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class BidCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    client_sent_at: datetime | None = None
    fast_bid: bool = False
    device_id: str | None = None
