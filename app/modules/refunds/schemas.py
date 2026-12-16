from pydantic import BaseModel


class RefundCreate(BaseModel): deposit_id: str
class PayoutResult(BaseModel): result: str; code: str | None = None; confirmed: bool = False

