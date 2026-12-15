from pydantic import BaseModel, Field


class StaffLoginRequest(BaseModel):
    email: str


class StaffLoginVerifyRequest(BaseModel):
    challenge_token: str
    code: str = Field(min_length=4, max_length=10)
    totp_code: str | None = Field(default=None, min_length=6, max_length=8)


class ActivateRequest(BaseModel):
    invite_token: str = Field(min_length=8, max_length=500)


class RefreshRequest(BaseModel):
    refresh_token: str


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)
