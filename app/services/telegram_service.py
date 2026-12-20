from __future__ import annotations

import os

import httpx

from ..models import Order, User


def notify_new_order(order: Order, client: User) -> dict[str, str | bool]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return {"sent": False, "status": "not_configured"}

    message = (
        f"Новая заявка №{order.id} — ОмскСпецТех\\n"
        f"Техника: {order.category}\\n"
        f"Адрес: {order.address}\\n"
        f"Дата: {order.work_date:%d.%m.%Y %H:%M}\\n"
        f"Смена: {order.hours} ч.\\n"
        f"Ориентир: {order.estimated_price:,.0f} ₽\\n"
        f"Заказчик: {client.full_name}, {client.phone}"
    )
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
            timeout=8.0,
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            return {"sent": False, "status": "failed"}
        return {"sent": True, "status": "sent"}
    except httpx.HTTPError:
        return {"sent": False, "status": "failed"}
