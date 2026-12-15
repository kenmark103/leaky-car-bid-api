from pydantic import BaseModel, Field

MOBILE_PATTERN = r"^\+[1-9]\d{7,14}$"


class InviteStaffRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: str
    mobile_e164: str = Field(pattern=MOBILE_PATTERN)


class ChangeRoleRequest(BaseModel):
    role_code: str = Field(min_length=2, max_length=60)
    reason: str | None = Field(default=None, max_length=500)
    approval_id: str | None = None
    staff_role_id: str | None = None


class RevokeRoleRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class AssignYardsRequest(BaseModel):
    yard_ids: list[str] = Field(default_factory=list)


class DeactivateRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)
