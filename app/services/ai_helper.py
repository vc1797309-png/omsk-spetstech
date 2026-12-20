from __future__ import annotations

import re
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Vehicle


KEYWORDS: dict[str, tuple[str, ...]] = {
    "Автокран": ("поднять", "подъем", "груз", "балка", "монтаж", "кран"),
    "Манипулятор": ("манипулятор", "поддон", "паллет", "доставить стройматериал", "перевезти"),
    "Экскаватор-погрузчик": ("котлован", "траншея", "копать", "экскаватор", "земляные работы"),
    "Самосвал": ("щебень", "песок", "грунт", "вывоз", "снег", "сыпуч"),
    "Автовышка": ("высота", "фасад", "кровля", "обрезка деревьев", "освещение", "вышка"),
}


def recommend_equipment(description: str, db: Session | None = None) -> dict[str, object]:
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

    return {
        "category": primary,
        "reason": reason,
        "alternatives": [category for category in ordered[1:3] if scores[category] > 0],
        "vehicles": [
            {
                "id": vehicle.id,
                "title": vehicle.title,
                "district": vehicle.district,
                "price_per_hour": float(vehicle.price_per_hour),
                "min_hours": vehicle.min_hours,
            }
            for vehicle in available
        ],
        "disclaimer": "Подбор демонстрационный; окончательное решение принимает заказчик.",
    }
