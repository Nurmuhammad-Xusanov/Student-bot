"""Dispatcher global (handlerlar import paytida ro'yxatdan o'tadi), Bot esa har so'rovda yangi
(aiohttp sessiyasi event-loop'ga bog'liq — serverless'da qayta ishlatish xavfli)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import ErrorEvent

from src.bot.fsm_storage import FirestoreStorage
from src.bot.handlers import admin, groups, help as help_handlers, parent, settings, start, student, teacher_tests
from src.bot.middlewares import UserMiddleware
from src.bot.session import RetrySession
from src.config import get_settings
from src.services.alerts import alert_admin

log = logging.getLogger(__name__)


def _build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=FirestoreStorage())
    mw = UserMiddleware()
    dp.message.outer_middleware(mw)
    dp.callback_query.outer_middleware(mw)
    # Tartib muhim: aniq holat/tugma handlerlari oldin, umumiy (fallback) — eng oxirida
    dp.include_routers(start.router, help_handlers.router, admin.router, settings.router, parent.router, groups.router,
                       teacher_tests.router, student.router)
    dp.errors.register(_on_error)
    return dp


BENIGN = ("message is not modified", "query is too old", "message to edit not found", "message can't be edited",
          "message to delete not found")


def is_benign(exc: BaseException | None) -> bool:
    """Zararsiz Telegram xatolari: bir xil matnni qayta tahrirlash, eskirgan tugma, botni bloklagan foydalanuvchi.
    Bular uchun «Kutilmagan xatolik» xabari va admin ogohlantirishi kerak emas."""
    if isinstance(exc, TelegramForbiddenError):
        return True
    return isinstance(exc, TelegramBadRequest) and any(b in str(exc).lower() for b in BENIGN)


async def _on_error(event: ErrorEvent, bot: Bot) -> bool:
    """Handler xatosi: logga yozish va foydalanuvchiga jim qolmasdan xabar berish."""
    if is_benign(event.exception):
        log.info("update %s: benign telegram error: %s", event.update.update_id, event.exception)
        cq = event.update.callback_query
        if cq:
            try:
                await cq.answer()
            except Exception:  # noqa: BLE001
                pass
        return True
    log.error("update %s failed", event.update.update_id, exc_info=event.exception)
    await alert_admin(bot, "bot handler", event.exception)
    text = "⚠️ Kutilmagan xatolik yuz berdi. Birozdan keyin qayta urinib ko'ring."
    try:
        if event.update.message:
            await event.update.message.answer(text)
        elif event.update.callback_query:
            await event.update.callback_query.answer(text, show_alert=True)
    except Exception:  # noqa: BLE001
        pass
    return True


dp = _build_dispatcher()


def make_bot() -> Bot:
    return Bot(get_settings().bot_token, session=RetrySession(),
               default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))


@asynccontextmanager
async def bot_session() -> AsyncIterator[Bot]:
    bot = make_bot()
    try:
        yield bot
    finally:
        await bot.session.close()
