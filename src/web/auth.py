"""Telegram Mini App initData tekshiruvi (HMAC-SHA256).
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

from fastapi import Header, HTTPException

from src.config import get_settings
from src.db import repo
from src.services.roles import SUPER_ADMIN, effective_role, is_teacher

MAX_AGE_S = 24 * 3600


class InitDataError(ValueError):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE_S, now: float | None = None) -> dict:
    if not init_data:
        raise InitDataError("initData yo'q")
    fields = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received = fields.pop("hash", "")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not received or not hmac.compare_digest(expected, received):
        raise InitDataError("imzo noto'g'ri")
    auth_date = int(fields.get("auth_date", "0") or 0)
    if (now or time.time()) - auth_date > max_age:
        raise InitDataError("initData eskirgan")
    try:
        user = json.loads(fields.get("user", "{}"))
    except json.JSONDecodeError as e:
        raise InitDataError("user maydoni noto'g'ri") from e
    if not user.get("id"):
        raise InitDataError("user yo'q")
    return user


@dataclass
class Actor:
    uid: int
    user: dict
    role: str

    @property
    def is_teacher(self) -> bool:
        return is_teacher(self.role)


async def current_actor(x_telegram_init_data: str = Header(default="")) -> Actor:
    try:
        tg_user = validate_init_data(x_telegram_init_data, get_settings().bot_token)
    except InitDataError as e:
        raise HTTPException(401, f"Avtorizatsiya xatosi: {e}. Mini App'ni bot orqali qayta oching.")
    uid = int(tg_user["id"])
    user = await repo.get_user(uid)
    if not user or not user.get("full_name"):
        raise HTTPException(403, "Avval botda /start bosib ro'yxatdan o'ting.")
    return Actor(uid=uid, user=user, role=effective_role(uid, user))


async def teacher_actor(x_telegram_init_data: str = Header(default="")) -> Actor:
    actor = await current_actor(x_telegram_init_data)
    if not actor.is_teacher:
        raise HTTPException(403, "Bu bo'lim faqat ustozlar uchun.")
    return actor


async def super_actor(x_telegram_init_data: str = Header(default="")) -> Actor:
    actor = await current_actor(x_telegram_init_data)
    if actor.role != SUPER_ADMIN:
        raise HTTPException(403, "Bu bo'lim faqat super-admin uchun.")
    return actor


async def parent_actor(x_telegram_init_data: str = Header(default="")) -> Actor:
    actor = await current_actor(x_telegram_init_data)
    if not actor.user.get("children"):
        raise HTTPException(403, "Bu bo'lim faqat ota-onalar uchun.")
    return actor
