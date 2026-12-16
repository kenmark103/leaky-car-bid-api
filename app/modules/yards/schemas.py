from datetime import date as DateType
from datetime import time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class YardCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    address: str | None = None
    gate_pass_address: str | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    phone: str | None = Field(default=None, max_length=40)
    status: Literal["active", "closed"] = "active"


class YardUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=40)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    address: str | None = None
    gate_pass_address: str | None = None
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    phone: str | None = Field(default=None, max_length=40)
    status: Literal["active", "closed"] | None = None
    row_version: int = Field(ge=1)


class YardDay(BaseModel):
    weekday: int = Field(ge=0, le=6)
    open: bool = False
    opens_at: time | None = None
    closes_at: time | None = None
    row_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _check_times(self):
        if self.open:
            if self.opens_at is None or self.closes_at is None:
                raise ValueError("opens_at and closes_at are required when open is true")
            if self.closes_at <= self.opens_at:
                raise ValueError("closes_at must be after opens_at")
        return self


class YardHoursUpdate(BaseModel):
    days: list[YardDay] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def _unique_days(self):
        days = [d.weekday for d in self.days]
        if len(days) != len(set(days)):
            raise ValueError("Each weekday may appear only once")
        return self


class BookingRulesUpsert(BaseModel):
    visit_minutes: int = Field(ge=5, le=600)
    people_per_visit: int = Field(ge=1, le=100)
    video_minutes: int = Field(ge=5, le=600)
    video_clerks: int = Field(ge=1, le=100)
    cutoff_hours: int = Field(ge=0, le=720)
    no_show_limit: int = Field(ge=0, le=100)
    row_version: int | None = Field(default=None, ge=1)


class ClosureCreate(BaseModel):
    yard_id: str | None = None
    date: DateType
    reason: str = Field(min_length=2, max_length=300)


class ClosureUpdate(BaseModel):
    date: DateType | None = None
    reason: str | None = Field(default=None, min_length=2, max_length=300)
    bookings_moved: int | None = Field(default=None, ge=0)
    row_version: int = Field(ge=1)
