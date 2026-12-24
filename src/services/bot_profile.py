"""Botning Telegram profili: tavsif, qisqa tavsif, buyruqlar, menyu tugmasi. Kodda saqlanadi — qayta qo'llash oson.

Telegram chegaralari: description ≤ 512, short_description ≤ 120, buyruq tavsifi 3–256 belgi.
"""
from __future__ import annotations

import hashlib
import json

from aiogram import Bot
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from src.config import get_settings
from src.db import repo
from src.db.client import aio, db

DESCRIPTION = (
    "Assalomu alaykum! Ibratli Study — o'quvchilar bilimini test orqali baholash tizimi.\n\n"
    "O'quvchilar uchun: ustozingiz bergan kodni kiritib, testni topshiring va natijangizni darhol bilib oling. "
    "Yutuqlaringiz nishonlar va oylik reytingda aks etadi.\n\n"
    "Ustozlar uchun: testlarni qo'lda, AI/JSON yoki matn orqali tuzing, "
    "guruh jurnali va hisobotlarni bir joyda yuriting.\n\n"
    "Boshlash uchun START tugmasini bosing."
)
SHORT_DESCRIPTION = "O'quvchi va ustozlar uchun ta'lim boti: testlar, natijalar, oylik reyting va guruh jurnali."
COMMANDS = [
    BotCommand(command="start", description="Boshlash / bosh menyu"),
    BotCommand(command="help", description="Yordam va qo'llanma"),
    BotCommand(command="settings", description="Sozlamalar"),
]
MENU_TEXT = "📱 Ilova"


def problems() -> list[str]:
    """Telegram chegaralariga mosligini tekshirish (testlar uchun)."""
    out = []
    if len(DESCRIPTION) > 512:
        out.append(f"description {len(DESCRIPTION)} > 512")
    if len(SHORT_DESCRIPTION) > 120:
        out.append(f"short_description {len(SHORT_DESCRIPTION)} > 120")
    for c in COMMANDS:
        if not 3 <= len(c.description) <= 256:
            out.append(f"/{c.command} tavsifi uzunligi noto'g'ri")
    return out


async def apply_bot_profile(bot: Bot) -> dict:
    """Idempotent: istalgan vaqt qayta ishga tushirish mumkin."""
    s = get_settings()
    await bot.set_my_commands(COMMANDS)
    await bot.set_my_description(DESCRIPTION)
    await bot.set_my_short_description(SHORT_DESCRIPTION)
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text=MENU_TEXT, web_app=WebAppInfo(url=s.webapp_url)))
    return {"commands": [c.command for c in COMMANDS], "description": len(DESCRIPTION), "short": len(SHORT_DESCRIPTION)}


# ── avtomatik qo'llash: matn kodda o'zgarsa, deploydan keyin Telegram'ga o'zi yuboriladi ──
META_DOC = "bot_profile"


def fingerprint() -> str:
    data = [DESCRIPTION, SHORT_DESCRIPTION, [(c.command, c.description) for c in COMMANDS], MENU_TEXT,
            get_settings().webapp_url]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


@aio
def _applied() -> str:
    return (db().collection(repo.META).document(META_DOC).get().to_dict() or {}).get("hash", "")


@aio
def _mark_applied(value: str) -> None:
    db().collection(repo.META).document(META_DOC).set({"hash": value, "at": repo.now()})


async def sync_profile(bot: Bot) -> bool:
    """True — profil yangilandi; False — o'zgarish yo'q."""
    value = fingerprint()
    if await _applied() == value:
        return False
    await apply_bot_profile(bot)
    await _mark_applied(value)
    return True
