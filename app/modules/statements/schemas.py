from pydantic import BaseModel, Field


class StatementCreate(BaseModel):
    auction_id: str
    message: str | None = None

class StatementSend(BaseModel):
    sent_to: str | None = None
    sent_cc: str | None = None
    message: str | None = None

