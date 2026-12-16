from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class BookingCreate(BaseModel):
    yard_id: str
    kind: Literal["yard_visit", "video_tour"] = "yard_visit"
    starts_at: datetime
    listing_ids: list[str] = []
    video_platform: Literal["whatsapp", "teams", "meet"] | None = None

class StaffBookingCreate(BookingCreate):
    bidder_id: str

class BookingCancel(BaseModel):
    reason: str | None = None

class BookingMove(BaseModel):
    yard_id: str
    starts_at: datetime
    row_version: int

class BookingAction(BaseModel):
    row_version: int

class BookingUndoNoShow(BaseModel):
    row_version: int

class BookingAssign(BaseModel):
    clerk_id: str
    row_version: int

class BookingAvailabilityQuery(BaseModel):
    yard_id: str
    from_at: datetime
    to_at: datetime
    kind: Literal["yard_visit", "video_tour"] = "yard_visit"

