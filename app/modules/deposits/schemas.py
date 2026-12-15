from pydantic import BaseModel, Field


class DepositCreate(BaseModel):
    lot_id: str = Field(min_length=1)
    method: str = Field(min_length=1, max_length=20)
    msisdn_e164: str | None = None


class MpesaRetryRequest(BaseModel):
    msisdn_e164: str | None = None
