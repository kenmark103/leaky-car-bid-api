from pydantic import BaseModel


class SalePaymentRequest(BaseModel):
    method: str = "mpesa_stk"
    msisdn_e164: str | None = None

