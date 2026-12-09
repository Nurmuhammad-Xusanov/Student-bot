"""PDF hisobotni yig'ish va ustozga yuborish (bot va Mini App uchun umumiy)."""
from __future__ import annotations

import asyncio
import re

from aiogram import Bot
from aiogram.types import BufferedInputFile

from src.config import get_settings
from src.db import repo


async def build_pdf(test: dict) -> tuple[bytes, str]:
    from src.services.report import build_report, render_pdf   # kech import: reportlab sovuq ishga tushishni sekinlashtirmasin
    s = get_settings()
    subs, group, owner = await asyncio.gather(
        repo.list_test_submissions(test["id"]),
        repo.get_group(test["group_id"]) if test.get("group_id") else asyncio.sleep(0, None),
        repo.get_user(test["owner_id"]))
    rep = build_report(test, group, subs, teacher=(owner or {}).get("full_name") or "—", bot_username=s.bot_username,
                       tz=s.tz, now=repo.now())
    data = await asyncio.to_thread(render_pdf, rep)     # CPU: event-loop'ni to'smaslik uchun alohida oqimda
    safe = re.sub(r"[^\w\-]+", "_", test["title"]).strip("_") or "test"
    return data, f"{safe}_{test['code']}_natijalar.pdf"


async def send_report(bot: Bot, test: dict, chat_id: int) -> int:
    """PDF'ni chatga yuboradi; qatnashchilar sonini qaytaradi."""
    data, name = await build_pdf(test)
    n = (test.get("stats") or {}).get("submissions", 0)
    await bot.send_document(chat_id, BufferedInputFile(data, filename=name), parse_mode=None,
                            caption=f"📄 {test['title']} — natijalar hisoboti (#{test['code']}) · {n} ta qatnashchi")
    return n
