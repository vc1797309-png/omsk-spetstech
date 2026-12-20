from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


VehicleCategory = Literal[
    "Автокран",
    "Манипулятор",
    "Экскаватор-погрузчик",
    "Самосвал",
    "Автовышка",
]
District = Literal[
    "Кировский АО",
    "Советский АО",
    "Центральный АО",
    "Октябрьский АО",
    "Ленинский АО",
    "Омский район",
]


class OrderInput(BaseModel):
    category: VehicleCategory
    district: District = "Центральный АО"
    description: str = Field(min_length=10, max_length=2000)
    address: str = Field(min_length=5, max_length=255)
    lat: float = Field(default=54.9893, ge=54.2, le=55.8)
    lon: float = Field(default=73.3682, ge=72.2, le=74.5)
    work_date: datetime
    hours: int = Field(ge=1, le=24)
    distance_km: int = Field(default=0, ge=0, le=500)

    @field_validator("work_date")
    @classmethod
    def work_date_must_be_in_future(cls, value: datetime) -> datetime:
        omsk_now = datetime.now(timezone(timedelta(hours=6)))
        if value.tzinfo is None:
            value = value.replace(tzinfo=omsk_now.tzinfo)
        if value <= omsk_now:
            raise ValueError("Дата работ должна быть в будущем.")
        return value


class VehicleInput(BaseModel):
    category: VehicleCategory
    title: str = Field(min_length=4, max_length=180)
    specs_json: dict[str, str | int | float] = Field(default_factory=dict)
    price_per_hour: Decimal = Field(gt=0, le=1_000_000)
    min_hours: int = Field(default=4, ge=1, le=24)
    district: District
    lat: float = Field(ge=54.2, le=55.8)
    lon: float = Field(ge=72.2, le=74.5)
    photo_url: str = Field(default="", max_length=1000)

    @field_validator("photo_url")
    @classmethod
    def validate_photo_url(cls, value: str) -> str:
        if value and not value.startswith(("https://", "/static/")):
            raise ValueError("Фото должно быть HTTPS-ссылкой или локальным путём /static/.")
        return value


class BidInput(BaseModel):
    order_id: int = Field(gt=0)
    vehicle_id: int = Field(gt=0)
    price: Decimal = Field(gt=0, le=100_000_000)
    comment: str = Field(default="", max_length=1000)


class AIRecommendInput(BaseModel):
    description: str = Field(min_length=5, max_length=2000)
    hours: int = Field(default=4, ge=1, le=24)


class CompanyLookupInput(BaseModel):
    inn: str = Field(min_length=10, max_length=12)


class VehiclePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    category: str
    district: str
    price_per_hour: Decimal
    min_hours: int
    status: str

