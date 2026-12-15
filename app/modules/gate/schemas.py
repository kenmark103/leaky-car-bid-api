from pydantic import BaseModel, Field

class GatePassCreate(BaseModel):
    sale_id: str
    yard_id: str
    collector_name: str = Field(min_length=1)
    collector_id_last4: str = Field(min_length=4, max_length=4)
    collector_id_number: str = Field(min_length=4)

class GateScan(BaseModel):
    token: str
    yard_id: str
    device_id: str | None = None
    collector_id_number: str | None = None
    plate_seen: str | None = None

