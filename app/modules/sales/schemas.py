from pydantic import BaseModel


class SalePaymentRequest(BaseModel):
    instalment_id: str
    method: str = "mpesa"
    msisdn_e164: str | None = None

