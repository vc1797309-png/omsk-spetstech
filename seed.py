from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.database import SessionLocal, ensure_schema_extensions
from app.demo_data import DEMO_ACCOUNTS, VEHICLE_SEEDS, order_seeds
from app.models import Order, User, Vehicle
from app.security import hash_password


def seed_demo_data() -> None:
    """Create the schema and refresh demo rows; run manually, never at app startup."""
    truck_photos = {
        data["title"]: data["photo_url"]
        for data in VEHICLE_SEEDS
        if data["category"] == "Самосвал"
    }
    maz_photo = next(
        (photo for title, photo in truck_photos.items() if " МАЗ," in title),
        None,
    )
    kamaz_photo = next(
        (photo for title, photo in truck_photos.items() if "КАМАЗ-6520" in title),
        None,
    )
    if maz_photo and kamaz_photo and maz_photo == kamaz_photo:
        raise ValueError("У самосвалов МАЗ и КАМАЗ должны быть разные фотографии.")

    ensure_schema_extensions()
    with SessionLocal.begin() as db:
        users: dict[str, User] = {}
        for account in DEMO_ACCOUNTS:
            user = db.scalar(select(User).where(User.email == account["email"]))
            if user is None:
                user = User(
                    role=account["role"],
                    full_name=account["full_name"],
                    phone=account["phone"],
                    email=account["email"],
                    password_hash=hash_password(account["password"]),
                    company_name=account["company_name"],
                    inn=account["inn"],
                    balance=Decimal("1000.00"),
                    is_active=True,
                )
                db.add(user)
                db.flush()
            users[account["role"]] = user

        owner = users["owner"]
        client = users["client"]

        for data in VEHICLE_SEEDS:
            vehicle = db.scalar(select(Vehicle).where(Vehicle.title == data["title"]))
            if vehicle is None:
                vehicle = Vehicle(owner_id=owner.id, title=data["title"])
                db.add(vehicle)
            vehicle.category = data["category"]
            vehicle.specs_json = data["specs_json"]
            vehicle.price_per_hour = data["price_per_hour"]
            vehicle.min_hours = 4
            vehicle.district = data["district"]
            vehicle.lat = data["lat"]
            vehicle.lon = data["lon"]
            vehicle.status = data["status"]
            vehicle.photo_url = data["photo_url"]
            vehicle.is_approved = True

        db.flush()
        for data in order_seeds():
            order = db.scalar(
                select(Order).where(
                    Order.client_id == client.id,
                    Order.description == data["description"],
                )
            )
            if order is None:
                order = Order(
                    client_id=client.id,
                    description=data["description"],
                    status="open",
                )
                db.add(order)
            order.category = data["category"]
            order.district = data["district"]
            order.address = data["address"]
            order.lat = data["lat"]
            order.lon = data["lon"]
            order.work_date = data["work_date"]
            order.hours = data["hours"]
            order.distance_km = data["distance_km"]
            order.estimated_price = data["estimated_price"]
    print("ОмскСпецТех: демонстрационные карточки и заявки обновлены.")


if __name__ == "__main__":
    seed_demo_data()
