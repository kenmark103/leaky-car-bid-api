from datetime import datetime
from pydantic import BaseModel
class BookingCreate(BaseModel):
    yard_id: str; kind: str = "visit"; starts_at: datetime; listing_ids: list[str] = []

