from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str | None = None


class OnboardingRequest(BaseModel):
    kind: Literal["individual", "company"]
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    email: str | None = None
    id_type: Literal["national_id", "passport"] | None = None
    id_number: str | None = Field(default=None, min_length=4, max_length=80)
    id_country: str | None = Field(default=None, min_length=2, max_length=2)
    company_name: str | None = None
    kra_pin: str | None = None
    registration_no: str | None = None
    authorised_person_role: str | None = None
    displayed_terms_version_id: UUID | None = None
    accept_terms_version_id: UUID | None = None
