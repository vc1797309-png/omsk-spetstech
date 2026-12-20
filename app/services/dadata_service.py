from __future__ import annotations

import os
import re
from typing import Any

import httpx


def _mock_company(inn: str) -> dict[str, Any]:
    return {
        "inn": inn,
        "name": "ООО «ОмскСпецТех — демо»",
        "kpp": "550001001",
        "address": "644050, г. Омск, ул. Нефтезаводская, 30",
        "status": "Учебная организация — данные для демонстрации",
        "source": "mock",
    }


def find_company_by_inn(inn: str) -> dict[str, Any]:
    normalized = re.sub(r"\D", "", inn)
    if len(normalized) not in (10, 12):
        raise ValueError("ИНН должен содержать 10 или 12 цифр.")

    token = os.getenv("DADATA_API_KEY", "").strip()
    if not token:
        return _mock_company(normalized)

    try:
        response = httpx.post(
            "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party",
            headers={
                "Authorization": f"Token {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={"query": normalized, "count": 1},
            timeout=8.0,
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPError as exc:
        raise RuntimeError("Сервис DaData временно недоступен.") from exc

    suggestions = payload.get("suggestions") or []
    if not suggestions:
        raise LookupError("Организация с таким ИНН не найдена.")
    item = suggestions[0]
    data = item.get("data") or {}
    return {
        "inn": data.get("inn", normalized),
        "name": item.get("value", ""),
        "kpp": data.get("kpp", ""),
        "address": (data.get("address") or {}).get("value", ""),
        "status": ((data.get("state") or {}).get("status") or "unknown"),
        "source": "dadata",
    }
