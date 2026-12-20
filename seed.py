from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.database import SessionLocal, ensure_schema_extensions
from app.demo_data import DEMO_ACCOUNTS, VEHICLE_SEEDS, order_seeds
from app.models import Order, User, Vehicle
from app.security import hash_password


def seed_demo_data() -> None:
    """Create the schema and insert demo rows once; run manually, never at app startup."""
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
            existing = db.scalar(select(Vehicle.id).where(Vehicle.title == data["title"]))
            if existing is None:
                db.add(
                    Vehicle(
                        owner_id=owner.id,
                        category=data["category"],
                        title=data["title"],
                        specs_json=data["specs_json"],
                        price_per_hour=data["price_per_hour"],
                        min_hours=4,
                        district=data["district"],
                        lat=data["lat"],
                        lon=data["lon"],
                        status=data["status"],
                        photo_url="",
                        is_approved=True,
                    )
                )

        db.flush()
        for data in order_seeds():
            existing = db.scalar(
                select(Order.id).where(
                    Order.client_id == client.id,
                    Order.description == data["description"],
                )
            )
            if existing is None:
                db.add(
                    Order(
                        client_id=client.id,
                        category=data["category"],
                        district=data["district"],
                        description=data["description"],
                        address=data["address"],
                        lat=data["lat"],
                        lon=data["lon"],
                        work_date=data["work_date"],
                        hours=data["hours"],
                        distance_km=data["distance_km"],
                        estimated_price=data["estimated_price"],
                        status="open",
                    )
                )
    print("ОмскСпецТех: демо-данные добавлены или уже присутствуют.")


if __name__ == "__main__":
    seed_demo_data()
