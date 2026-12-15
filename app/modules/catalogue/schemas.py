from typing import Literal

from pydantic import BaseModel, Field


class MakeCreate(BaseModel):
    id: int | None = Field(default=None, ge=1, le=32767)
    name: str = Field(min_length=1, max_length=100)


class MakeUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    row_version: int = Field(ge=1)


class ModelCreate(BaseModel):
    id: int | None = None
    make_id: int
    name: str = Field(min_length=1, max_length=120)
    body_type: str | None = Field(default=None, max_length=60)


class ModelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    body_type: str | None = Field(default=None, max_length=60)
    row_version: int = Field(ge=1)


class VehicleCreate(BaseModel):
    chassis_number: str = Field(min_length=4, max_length=80)
    registration_number: str | None = Field(default=None, max_length=40)
    make_id: int
    model_id: int
    year_of_manufacture: int | None = Field(default=None, ge=1900, le=2100)
    first_registration_year: int | None = Field(default=None, ge=1900, le=2100)
    body_type: str | None = Field(default=None, max_length=60)
    doors: int | None = Field(default=None, ge=1, le=10)
    seats: int | None = Field(default=None, ge=1, le=100)
    engine_cc: int | None = Field(default=None, ge=1)
    fuel: Literal["petrol", "diesel", "hybrid", "electric", "other"] | None = None
    transmission: Literal["automatic", "manual"] | None = None
    drive: Literal["2wd", "4wd", "awd"] | None = None
    steering: Literal["right", "left"] | None = None
    colour: str | None = Field(default=None, max_length=60)


class VehicleUpdate(BaseModel):
    chassis_number: str | None = Field(default=None, min_length=4, max_length=80)
    registration_number: str | None = Field(default=None, max_length=40)
    make_id: int | None = None
    model_id: int | None = None
    year_of_manufacture: int | None = Field(default=None, ge=1900, le=2100)
    first_registration_year: int | None = Field(default=None, ge=1900, le=2100)
    body_type: str | None = Field(default=None, max_length=60)
    doors: int | None = Field(default=None, ge=1, le=10)
    seats: int | None = Field(default=None, ge=1, le=100)
    engine_cc: int | None = Field(default=None, ge=1)
    fuel: Literal["petrol", "diesel", "hybrid", "electric", "other"] | None = None
    transmission: Literal["automatic", "manual"] | None = None
    drive: Literal["2wd", "4wd", "awd"] | None = None
    steering: Literal["right", "left"] | None = None
    colour: str | None = Field(default=None, max_length=60)
    row_version: int = Field(ge=1)
