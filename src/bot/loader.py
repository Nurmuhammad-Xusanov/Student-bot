"""Dispatcher global (handlerlar import paytida ro'yxatdan o'tadi), Bot esa har so'rovda yangi
(aiohttp sessiyasi event-loop'ga bog'liq — serverless'da qayta ishlatish xavfli)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from src.bot.fsm_storage import FirestoreStorage
from src.bot.handlers import admin, groups, settings, start, student, teacher_tests
from src.bot.middlewares import UserMiddleware
from src.config import get_settings


def _build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=FirestoreStorage())
    mw = UserMiddleware()
    dp.message.outer_middleware(mw)
    dp.callback_query.outer_middleware(mw)
    # Tartib muhim: aniq holat/tugma handlerlari oldin, umumiy (fallback) — eng oxirida
    dp.include_routers(start.router, admin.router, settings.router, groups.router, teacher_tests.router,
                       student.router)
    return dp


dp = _build_dispatcher()


def make_bot() -> Bot:
    return Bot(get_settings().bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML,
                                                                      link_preview_is_disabled=True))


@asynccontextmanager
async def bot_session() -> AsyncIterator[Bot]:
    bot = make_bot()
    try:
        yield bot
    finally:
        await bot.session.close()
