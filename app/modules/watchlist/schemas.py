from typing import Literal

from pydantic import BaseModel


class WatchlistAdd(BaseModel):
    listing_id: str | None = None
    lot_id: str | None = None
    source: Literal["web", "phone"] = "web"
