"""/api/webhook, /api/set-webhook, /api/health, /api/cron/close-expired"""
from __future__ import annotations

import hmac
import logging
import sys

from aiogram.types import Update
from fastapi import APIRouter, Header, HTTPException, Request

from src.bot.fsm_storage import fsm_scope
from src.bot.loader import bot_session, dp
from src.config import get_settings
from src.core.ratelimit import DistributedLimiter
from src.services.messaging import send_safe
from src.db import repo
from src.services.alerts import alert_admin
from src.services.backup import send_backup
from src.services.bot_profile import apply_bot_profile
from src.services.deadlines import process_missed_deadlines
from src.services.test_flow import finish_test, run_broadcast

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

# Bir foydalanuvchidan 30 soniyada 20 tadan ortiq update — Firestore'ga yetkazmasdan tashlanadi
BOT_LIMIT = DistributedLimiter("bot", capacity=20, per_seconds=30)
BOT_WARNED = DistributedLimiter("botwarn", capacity=1, per_seconds=30)


def _update_user(data: dict) -> tuple[int | None, str | None]:
    """(foydalanuvchi ID, callback_query ID)"""
    for kind in ("message", "callback_query", "edited_message"):
        obj = data.get(kind)
        if isinstance(obj, dict) and isinstance(obj.get("from"), dict):
            return obj["from"].get("id"), obj.get("id") if kind == "callback_query" else None
    return None, None


def _eq(a: str, b: str) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a.encode(), b.encode())


@router.get("/health")
async def health() -> dict:
    return {"ok": True}


_warm_at = 0.0


@router.get("/warm")
async def warm() -> dict:
    """Funksiyani "uxlatmaslik" uchun (tashqi pinger chaqiradi): Firestore ulanishi va tokenini oldindan tayyorlaydi.
    Ochiq, lekin arzon: Firestore'ga bir nusxada daqiqasiga 1 martadan ko'p tegmaydi (suiiste'mol qilib bo'lmasin)."""
    global _warm_at
    import time
    now = time.monotonic()
    touched = now - _warm_at > 60
    if touched:
        _warm_at = now
        await repo.get_user(0)
    try:   # muddati o'tgan uyga vazifalar bo'yicha ogohlantirish (instansiyada 2 daqiqada 1 martadan ko'p emas)
        missed = await process_missed_deadlines()
    except Exception:  # noqa: BLE001 — warm hech qachon yiqilmasin
        log.exception("missed-deadline check failed")
        missed = {}
    return {"ok": True, "db": touched, "warned": missed.get("warned", 0)}


@router.post("/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")) -> dict:
    if not _eq(x_telegram_bot_api_secret_token, get_settings().webhook_secret):
        raise HTTPException(403, "forbidden")
    data = await request.json()
    uid, cq_id = _update_user(data)
    async with bot_session() as bot:
        if uid and not await BOT_LIMIT.hit(str(uid)):
            try:
                if cq_id:
                    await bot.answer_callback_query(cq_id, "⏳ Juda tez! Biroz kuting.")
                elif await BOT_WARNED.hit(str(uid)):
                    await send_safe(bot, uid, "⏳ Juda ko'p xabar yubordingiz. Bir necha soniya kuting.")
            except Exception:  # noqa: BLE001
                pass
            return {"ok": True}
        try:
            update = Update.model_validate(data, context={"bot": bot})
            # To'liq await qilinadi — Vercel javobdan keyin funksiyani muzlatadi
            with fsm_scope():
                await dp.feed_update(bot, update)
        except Exception:  # noqa: BLE001 — Telegram qayta-qayta yubormasligi uchun har doim 200
            log.exception("update %s failed", data.get("update_id"))
            await alert_admin(bot, "webhook", sys.exc_info()[1])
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
        await apply_bot_profile(bot)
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
        try:  # avval zaxira (tez), keyin testlarni yopish
            backup = await send_backup(bot)
        except Exception as e:  # noqa: BLE001
            log.exception("backup failed")
            await alert_admin(bot, "kunlik zaxira nusxa", e)
            backup = {"ok": False, "error": str(e)[:200]}
        try:   # avval topshirmaganlarga ogohlantirish (test yakunlanmasdan oldin)
            missed = await process_missed_deadlines(force=True)
        except Exception as e:  # noqa: BLE001
            log.exception("missed-deadline failed")
            await alert_admin(bot, "muddat ogohlantirishi", e)
            missed = {}
        for t in await repo.list_expired_active(repo.now()):
            if t.get("accept_late"):
                continue  # kechikkanlar qabul qilinadi — ustoz o'zi yakunlaydi
            try:   # bitta test xatosi qolganlarini yakunlashga to'sqinlik qilmasin
                await finish_test(bot, t)
                finished.append(t["code"])
            except Exception as e:  # noqa: BLE001
                log.exception("auto-finish %s failed", t.get("id"))
                await alert_admin(bot, f"testni avto-yakunlash #{t.get('code')}", e)
        for t in await repo.list_partial_broadcasts():
            try:
                await run_broadcast(bot, t)
                resumed.append(t["code"])
            except Exception as e:  # noqa: BLE001
                log.exception("resume broadcast %s failed", t.get("id"))
                await alert_admin(bot, f"xabarni davom ettirish #{t.get('code')}", e)
    return {"ok": True, "finished": finished, "resumed": resumed, "missed": missed,
            "backup": {k: v for k, v in backup.items() if k != "counts"}}
