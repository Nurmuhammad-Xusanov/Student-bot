"""/api/webhook, /api/set-webhook, /api/health, /api/cron/close-expired"""
from __future__ import annotations

import hmac
import logging

from aiogram.types import BotCommand, MenuButtonWebApp, Update, WebAppInfo
from fastapi import APIRouter, Header, HTTPException, Request

from src.bot.loader import bot_session, dp
from src.config import get_settings
from src.db import repo
from src.services.test_flow import finish_test, run_broadcast

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def _eq(a: str, b: str) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a.encode(), b.encode())


@router.get("/health")
async def health() -> dict:
    return {"ok": True}


@router.post("/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")) -> dict:
    if not _eq(x_telegram_bot_api_secret_token, get_settings().webhook_secret):
        raise HTTPException(403, "forbidden")
    data = await request.json()
    async with bot_session() as bot:
        try:
            update = Update.model_validate(data, context={"bot": bot})
            # To'liq await qilinadi — Vercel javobdan keyin funksiyani muzlatadi
            await dp.feed_update(bot, update)
        except Exception:  # noqa: BLE001 — Telegram qayta-qayta yubormasligi uchun har doim 200
            log.exception("update %s failed", data.get("update_id"))
    return {"ok": True}


@router.get("/set-webhook")
async def set_webhook(key: str = "") -> dict:
    s = get_settings()
    if not _eq(key, s.setup_key):
        raise HTTPException(403, "forbidden")
    async with bot_session() as bot:
        url = f"{s.public_url}/api/webhook"
        await bot.set_webhook(url, secret_token=s.webhook_secret, drop_pending_updates=True,
                              allowed_updates=["message", "callback_query"])
        await bot.set_my_commands([
            BotCommand(command="start", description="Bosh menyu"),
            BotCommand(command="settings", description="Sozlamalar"),
        ])
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="📱 Ilova", web_app=WebAppInfo(url=s.webapp_url)))
        info = await bot.get_webhook_info()
        me = await bot.get_me()
    return {"ok": True, "bot": me.username, "webhook": info.url, "pending": info.pending_update_count}


@router.get("/cron/close-expired")
async def cron_close_expired(authorization: str = Header(default="")) -> dict:
    """Vercel Cron (kuniga 1 marta): muddati o'tgan testlarni yakunlash + to'xtab qolgan xabarlarni davom ettirish."""
    if not _eq(authorization, f"Bearer {get_settings().cron_secret}"):
        raise HTTPException(401, "unauthorized")
    finished, resumed = [], []
    async with bot_session() as bot:
        for t in await repo.list_expired_active(repo.now()):
            if t.get("accept_late"):
                continue  # kechikkanlar qabul qilinadi — ustoz o'zi yakunlaydi
            await finish_test(bot, t)
            finished.append(t["code"])
        for t in await repo.list_partial_broadcasts():
            await run_broadcast(bot, t)
            resumed.append(t["code"])
    return {"ok": True, "finished": finished, "resumed": resumed}
