from __future__ import annotations

import secrets
from typing import Any

from fastapi import HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from .models import User


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return password_hash.verify(password, hashed)
    except Exception:
        return False


def ensure_csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def require_csrf(request: Request, submitted: str | None) -> None:
    expected = request.session.get("csrf_token")
    if not expected or not submitted or not secrets.compare_digest(expected, submitted):
        raise HTTPException(status_code=403, detail="Форма устарела. Обновите страницу и попробуйте снова.")


def get_current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    try:
        user = db.get(User, int(user_id))
    except (TypeError, ValueError):
        request.session.clear()
        return None
    if not user or not user.is_active:
        request.session.clear()
        return None
    return user


def require_user(request: Request, db: Session, role: str | None = None) -> User:
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Для продолжения войдите в аккаунт.")
    if role and user.role != role:
        raise HTTPException(status_code=403, detail="У этой учётной записи нет нужных прав.")
    return user


def safe_form_value(form: Any, key: str, default: str = "") -> str:
    value = form.get(key, default)
    return str(value).strip() if value is not None else default
