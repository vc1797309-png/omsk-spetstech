from __future__ import annotations

import re
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Vehicle
from .assets import static_asset_version
from .estimator import CATEGORY_FALLBACK_RATE
from .vehicle_catalog import vehicle_photo_url


KEYWORDS: dict[str, tuple[str, ...]] = {
    "Автокран": ("подъем", "балка", "монтаж", "автокран", "кран", "перекрытие"),
    "Манипулятор": (
        "манипулятор",
        "поддон",
        "паллет",
        "доставить стройматериал",
        "перевезти",
        "разгрузить",
        "разгрузка",
        "кирпич",
        "фура",
    ),
    "Экскаватор-погрузчик": ("котлован", "траншея", "копать", "экскаватор", "земляные работы"),
    "Самосвал": (
        "щебень",
        "песок",
        "грунт",
        "вывоз",
        "вывезти",
        "мусор",
        "отходы",
        "снег",
        "сыпуч",
    ),
    "Автовышка": (
        "высота",
        "фасад",
        "кровля",
        "обрезка деревьев",
        "освещение",
        "вышка",
        "этаж",
        "бригад",
    ),
}


def recommend_equipment(
    description: str,
    db: Session | None = None,
    hours: int = 4,
    base_path: str = "",
    asset_version: str = "",
) -> dict[str, object]:
    text = re.sub(r"\s+", " ", description.lower()).strip()
    scores = {
        category: sum(1 for word in words if word in text)
        for category, words in KEYWORDS.items()
    }
    ordered = sorted(scores, key=lambda category: scores[category], reverse=True)
    primary = ordered[0]
    if scores[primary] == 0:
        primary = "Экскаватор-погрузчик"
        reason = "По описанию не найдено точного совпадения. Начните с универсальной машины и уточните задачу в заявке."
    else:
        reason = f"В описании есть признаки работ для категории «{primary.lower()}»."

    available: Iterable[Vehicle] = ()
    hourly_rate = CATEGORY_FALLBACK_RATE[primary]
    minimum_hours = 4
    if db is not None:
        available = db.scalars(
            select(Vehicle)
            .where(
                Vehicle.category == primary,
                Vehicle.status == "free",
                Vehicle.is_approved.is_(True),
            )
            .order_by(Vehicle.price_per_hour.asc())
            .limit(4)
        ).all()
        if available:
            hourly_rate = available[0].price_per_hour
            minimum_hours = available[0].min_hours

    billable_hours = max(hours, minimum_hours)
    estimated_budget = hourly_rate * billable_hours

    return {
        "category": primary,
        "reason": reason,
        "alternatives": [category for category in ordered[1:3] if scores[category] > 0],
        "hours": hours,
        "minimum_hours": minimum_hours,
        "hourly_rate": float(hourly_rate),
        "estimated_budget": float(estimated_budget),
        "vehicles": [
            {
                "id": vehicle.id,
                "title": vehicle.title,
                "district": vehicle.district,
                "price_per_hour": float(vehicle.price_per_hour),
                "min_hours": vehicle.min_hours,
                "photo_url": vehicle_photo_url(
                    vehicle,
                    base_path,
                    asset_version or static_asset_version(),
                ),
            }
            for vehicle in available
        ],
        "disclaimer": "Подбор демонстрационный; окончательное решение принимает заказчик.",
    }
