"""Botning Telegram profili: tavsif, qisqa tavsif, buyruqlar, menyu tugmasi. Kodda saqlanadi — qayta qo'llash oson.

Telegram chegaralari: description ≤ 512, short_description ≤ 120, buyruq tavsifi 3–256 belgi.
"""
from __future__ import annotations

from aiogram import Bot
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from src.config import get_settings

DESCRIPTION = (
    "Ibratli Study — test va uyga vazifalarni tashkil etishga mo'ljallangan ta'lim boti.\n\n"
    "O'quvchilar uchun: ustoz tomonidan berilgan kod orqali test topshirish, natijani darhol bilish, "
    "nishonlar va oylik reyting.\n\n"
    "Ustozlar uchun: test tuzish (qo'lda, AI/JSON yoki matn orqali), "
    "guruh jurnali va hisobotlarni yuritish.\n\n"
    "Boshlash uchun START tugmasini bosing."
)
SHORT_DESCRIPTION = "Test va uyga vazifalarni tashkil etish uchun ta'lim boti. O'quvchilar va ustozlar uchun."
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
