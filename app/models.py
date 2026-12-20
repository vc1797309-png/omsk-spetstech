from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "spetstech_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="client", index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    inn: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    kpp: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    legal_address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("1000.00")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    vehicles: Mapped[list[Vehicle]] = relationship(back_populates="owner")
    orders: Mapped[list[Order]] = relationship(back_populates="client")
    bids: Mapped[list[Bid]] = relationship(back_populates="owner")


class Vehicle(Base):
    __tablename__ = "spetstech_vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("spetstech_users.id"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    specs_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    price_per_hour: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    min_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    district: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="free", index=True)
    photo_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    owner: Mapped[User] = relationship(back_populates="vehicles")
    bids: Mapped[list[Bid]] = relationship(back_populates="vehicle")


class Order(Base):
    __tablename__ = "spetstech_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("spetstech_users.id"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    district: Mapped[str] = mapped_column(String(80), nullable=False, default="Центральный АО", index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False, default=54.9893)
    lon: Mapped[float] = mapped_column(Float, nullable=False, default=73.3682)
    work_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    hours: Mapped[int] = mapped_column(Integer, nullable=False)
    distance_km: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open", index=True)
    selected_bid_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    inn: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    kpp: Mapped[str] = mapped_column(String(12), nullable=False, default="")
    legal_address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    client: Mapped[User] = relationship(back_populates="orders")
    bids: Mapped[list[Bid]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="Bid.created_at.desc()",
    )


class Bid(Base):
    __tablename__ = "spetstech_bids"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("spetstech_orders.id"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("spetstech_users.id"), nullable=False, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("spetstech_vehicles.id"), nullable=False, index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)

    order: Mapped[Order] = relationship(back_populates="bids")
    owner: Mapped[User] = relationship(back_populates="bids")
    vehicle: Mapped[Vehicle] = relationship(back_populates="bids")
