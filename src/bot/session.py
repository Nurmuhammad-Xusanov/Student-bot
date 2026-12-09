"""Telegram'ga ulanishdagi vaqtinchalik xatolarda qayta urinadigan sessiya.

Vercel'dan api.telegram.org ga ulanish ba'zan "Connection reset by peer" bilan uziladi. Bu xato ULANISH bosqichida
bo'lgani uchun so'rov Telegram'ga yetib bormagan — qayta yuborish xavfsiz (xabar ikki marta ketmaydi).
Javob kutish paytidagi xatolarga (timeout va h.k.) tegilmaydi: ularda so'rov yetib borgan bo'lishi mumkin."""
from __future__ import annotations

import asyncio
import logging

from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramNetworkError
from aiohttp import ClientConnectorError

log = logging.getLogger(__name__)

RETRIES = 3
BACKOFF_S = (0.25, 0.7)


def _connect_failed(e: TelegramNetworkError) -> bool:
    return isinstance(e.__context__, ClientConnectorError) or "ClientConnectorError" in str(e)


class RetrySession(AiohttpSession):
    async def make_request(self, bot, method, timeout=None):
        for attempt in range(RETRIES):
            try:
                return await super().make_request(bot, method, timeout=timeout)
            except TelegramNetworkError as e:
                if attempt == RETRIES - 1 or not _connect_failed(e):
                    raise
                log.warning("telegram connect failed (%s), retry %s/%s", type(method).__name__, attempt + 1, RETRIES - 1)
                await asyncio.sleep(BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)])
