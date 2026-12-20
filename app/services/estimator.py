from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Vehicle


CATEGORY_FALLBACK_RATE = {
    "Автокран": Decimal("4200"),
    "Манипулятор": Decimal("2800"),
    "Экскаватор-погрузчик": Decimal("3200"),
    "Самосвал": Decimal("2300"),
    "Автовышка": Decimal("2500"),
}
OUT_OF_CITY_RATE_PER_KM = Decimal("75")


def estimate_price(
    db: Session,
    category: str,
    hours: int,
    distance_km: int = 0,
) -> tuple[Decimal, Decimal]:
    rate = db.scalar(
        select(func.min(Vehicle.price_per_hour)).where(
            Vehicle.category == category,
            Vehicle.status == "free",
            Vehicle.is_approved.is_(True),
        )
    )
    hourly_rate = Decimal(str(rate)) if rate is not None else CATEGORY_FALLBACK_RATE[category]
    minimum_hours = db.scalar(
        select(func.min(Vehicle.min_hours)).where(
            Vehicle.category == category,
            Vehicle.status == "free",
            Vehicle.is_approved.is_(True),
        )
    )
    billable_hours = max(hours, int(minimum_hours or 4))
    total = hourly_rate * billable_hours + OUT_OF_CITY_RATE_PER_KM * max(distance_km, 0)
    return hourly_rate, total.quantize(Decimal("0.01"))
