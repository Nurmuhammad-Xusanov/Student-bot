"""Xatolar haqida super-admin'ga ogohlantirish (bir xil xato uchun 5 daqiqada 1 marta)."""
from __future__ import annotations

import time
from html import escape as esc

from aiogram import Bot

from src.config import get_settings
from src.services.messaging import send_safe

_last: dict[str, float] = {}
MIN_INTERVAL = 300


async def alert_admin(bot: Bot, where: str, exc: BaseException | None = None, note: str = "") -> bool:
    """Foydalanuvchi matni yuborilmaydi — faqat joy, xato turi va qisqa xabar."""
    admin = get_settings().super_admin_id
    if not admin:
        return False
    kind = f"{where}:{type(exc).__name__ if exc else note[:30]}"
    now = time.monotonic()
    if now - _last.get(kind, -1e9) < MIN_INTERVAL:
        return False
    _last[kind] = now
    detail = f"{type(exc).__name__}: {str(exc)[:240]}" if exc else note[:240]
    return await send_safe(bot, admin, f"🚨 <b>Bot xatoligi</b>\n📍 {esc(where)}\n<code>{esc(detail)}</code>\n"
                                        "<i>Vercel loglarini tekshiring. Bir xil xato 5 daqiqada 1 marta yuboriladi.</i>")
