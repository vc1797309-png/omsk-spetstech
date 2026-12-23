from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

from ..models import Vehicle
from .assets import versioned_asset_url

VEHICLE_DEFAULT_IMAGES = {
    "Автокран": "autocrane.jpg",
    "Манипулятор": "manipulator.jpg",
    "Экскаватор-погрузчик": "backhoe.jpg",
    "Самосвал": "dumptruck.jpg",
    "Автовышка": "aerial.jpg",
}


def vehicle_photo_url(
    vehicle: Vehicle,
    base_path: str = "",
    asset_version: str = "",
) -> str:
    photo_url = (vehicle.photo_url or "").strip()
    if photo_url.startswith("https://"):
        return photo_url
    if photo_url.startswith("/static/"):
        local_url = f"{base_path.rstrip('/')}{photo_url}"
    else:
        filename = VEHICLE_DEFAULT_IMAGES.get(vehicle.category, "hero-omsk-equipment.jpg")
        local_url = f"{base_path.rstrip('/')}/static/images/{filename}"
    return versioned_asset_url(local_url, asset_version)


def vehicle_map_data(vehicles: list[Vehicle], base_path: str = "") -> list[dict[str, Any]]:
    prefix = base_path.rstrip("/")
    return [
        {
            "id": vehicle.id,
            "title": vehicle.title,
            "category": vehicle.category,
            "district": vehicle.district,
            "lat": vehicle.lat,
            "lon": vehicle.lon,
            "price_per_hour": float(vehicle.price_per_hour),
            "status": vehicle.status,
            "photo_url": vehicle_photo_url(vehicle, base_path),
            "order_url": (
                f"{prefix}/orders/new?category={quote_plus(vehicle.category)}"
            ),
        }
        for vehicle in vehicles
    ]
