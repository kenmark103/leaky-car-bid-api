from typing import Literal

from pydantic import BaseModel, Field, model_validator

MOBILE_PATTERN = r"^\+[1-9]\d{7,14}$"


class RegisterRequest(BaseModel):
    kind: Literal["individual", "company"] = "individual"
    full_name: str = Field(min_length=2, max_length=200)
    email: str | None = None
    mobile_e164: str = Field(pattern=MOBILE_PATTERN)
    id_type: Literal["national_id", "passport"]
    id_number: str = Field(min_length=4, max_length=40)
    id_country: str | None = Field(default=None, min_length=2, max_length=2)
    company_name: str | None = Field(default=None, max_length=200)
    kra_pin: str | None = Field(default=None, max_length=40)
    registration_no: str | None = Field(default=None, max_length=80)
    authorised_person_role: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def company_fields(self):
        if self.kind == "company" and (not self.company_name or not self.kra_pin):
            raise ValueError("company_name and kra_pin are required for company bidders")
        return self


class OtpRequestBody(BaseModel):
    mobile_e164: str = Field(pattern=MOBILE_PATTERN)


class OtpVerifyRequest(BaseModel):
    otp_challenge_id: str
    mobile_e164: str = Field(pattern=MOBILE_PATTERN)
    code: str = Field(min_length=4, max_length=10)
    device_id: str | None = Field(default=None, max_length=200)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str | None = None
