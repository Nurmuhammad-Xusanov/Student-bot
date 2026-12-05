from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter

log = logging.getLogger(__name__)

BROADCAST_DELAY = 0.05  # Telegram flood-limit: har xabar orasida kichik pauza


async def send_safe(bot: Bot, chat_id: int, text: str, **kw) -> bool:
    """Xabar yuborish; foydalanuvchi botni bloklagan bo'lsa yoki xato bo'lsa — False (istisno otilmaydi)."""
    for attempt in range(2):
        try:
            await bot.send_message(chat_id, text, **kw)
            return True
        except TelegramRetryAfter as e:
            if attempt == 0 and e.retry_after <= 5:
                await asyncio.sleep(e.retry_after)
                continue
            log.warning("flood limit for %s: %s", chat_id, e)
            return False
        except TelegramAPIError as e:
            log.info("send to %s failed: %s", chat_id, e)
            return False
    return False


async def send_chunks(bot: Bot, chat_id: int, chunks: list[str], **kw) -> bool:
    ok = True
    for i, part in enumerate(chunks):
        # Tugmalar faqat oxirgi bo'lakka
        extra = kw if i == len(chunks) - 1 else {k: v for k, v in kw.items() if k != "reply_markup"}
        ok = await send_safe(bot, chat_id, part, **extra) and ok
        if len(chunks) > 1:
            await asyncio.sleep(BROADCAST_DELAY)
    return ok
