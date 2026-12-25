"""/api/webhook, /api/set-webhook, /api/health, /api/cron/close-expired"""
from __future__ import annotations

import hmac
import logging
import os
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
from src.services.deadlines import close_expired_tests, process_missed_deadlines, process_reminders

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


_digest_at = -1e9
_hook_at = -1e9
_profile_done, _profile_at = False, -1e9
AUTH_FAIL = DistributedLimiter("authfail", capacity=10, per_seconds=60)   # noto'g'ri maxfiy kalit bilan urinishlar (IP bo'yicha)


async def _deny(request: Request, status: int, detail: str) -> HTTPException:
    """Noto'g'ri maxfiy kalit: urinishlar IP bo'yicha cheklanadi (kalitni terib topishga qarshi) — oshsa 429."""
    from src.web.limits import client_ip
    if not await AUTH_FAIL.hit(client_ip(request)):
        return HTTPException(429, "Juda ko'p urinish.")
    return HTTPException(status, detail)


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
    res = await housekeeping()
    return {"ok": True, "db": touched, **res}


HOUSE_BUDGET_S = 50      # Vercel maxDuration (60 s) dan kichik: yarmida uzilib, belgilangan-u yuborilmagan xabar qolmasin
HOUSE_MIN_LEFT_S = 12    # shundan kam vaqt qolsa yangi bosqich boshlanmaydi (keyingi chaqiruvda bajariladi)
HOUSE_EVERY_S = 300      # webhook orqali: instansiyada 5 daqiqada ko'pi bilan 1 marta
_house_at = -1e9


async def housekeeping(budget_s: float = HOUSE_BUDGET_S) -> dict:
    """Muddat ogohlantirishlari, eslatmalar, haftalik xulosa, webhook nazorati va avto-yakunlash. Hech qachon yiqilmaydi.
    Har bosqich faqat vaqt yetsa boshlanadi va qolgan vaqtdan oshmaydi."""
    global _digest_at, _hook_at, _house_at
    import time
    start = _house_at = time.monotonic()

    def left() -> float:
        return budget_s - (time.monotonic() - start)

    missed: dict = {}
    closed: list = []
    try:   # muddati o'tgan uyga vazifalar bo'yicha ogohlantirish (instansiyada 2 daqiqada 1 martadan ko'p emas)
        if left() > HOUSE_MIN_LEFT_S:
            missed = await process_missed_deadlines(budget_s=left() - HOUSE_MIN_LEFT_S)
    except Exception:  # noqa: BLE001
        log.exception("missed-deadline check failed")
    try:   # muddatiga 3 soat / 1 soat qolgan testlar: topshirmaganlarga eslatma
        if left() > HOUSE_MIN_LEFT_S:
            await process_reminders(budget_s=left() - HOUSE_MIN_LEFT_S)
    except Exception:  # noqa: BLE001
        log.exception("reminder check failed")
    try:   # ustozlarga haftalik xulosa (dushanba 08:00 dan keyin, haftasiga 1 marta)
        if left() > HOUSE_MIN_LEFT_S and start - _digest_at > 600:
            _digest_at = start
            from src.services.progress import process_weekly_digest
            await process_weekly_digest()
    except Exception:  # noqa: BLE001
        log.exception("weekly digest failed")
    try:   # webhook o'chib qolgan bo'lsa (bot "qotib qoladi") — o'zi tiklaydi; 15 daqiqada 1 marta
        if left() > HOUSE_MIN_LEFT_S and start - _hook_at > 900:
            _hook_at = start
            await ensure_webhook()
    except Exception:  # noqa: BLE001
        log.exception("webhook check failed")
    if left() > HOUSE_MIN_LEFT_S and not _profile_done and os.environ.get("VERCEL_ENV") == "production":
        async with bot_session() as bot:
            await sync_profile_once(bot)
    try:   # muddati o'tgan testlarni o'zi yakunlash (instansiyada 5 daqiqada 1 martadan ko'p emas)
        from src.services import deadlines
        if left() > HOUSE_MIN_LEFT_S and time.monotonic() - deadlines._last_close >= 300:
            async with bot_session() as bot:
                closed = await close_expired_tests(bot, require_notified=True, min_interval_s=300, budget_s=left() - HOUSE_MIN_LEFT_S)
    except Exception:  # noqa: BLE001
        log.exception("auto-close check failed")
    return {"warned": missed.get("warned", 0), "closed": len(closed)}


async def _housekeeping_after_update(started: float) -> None:
    """Tashqi pinger (noutbuk, GitHub cron) ishlamay qolsa ham eslatma va avto-yakunlash kechikmasin: foydalanuvchiga
    javob ketgach, 5 daqiqada ko'pi bilan 1 marta. Update'ning o'zi uzoq ishlagan bo'lsa — keyingisiga qoldiriladi."""
    import time
    now = time.monotonic()
    if os.environ.get("VERCEL_ENV") != "production" or now - _house_at < HOUSE_EVERY_S or now - started > 10:
        return
    await housekeeping(HOUSE_BUDGET_S - (now - started))


@router.post("/webhook")
async def webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")) -> dict:
    if not _eq(x_telegram_bot_api_secret_token, get_settings().webhook_secret):
        raise await _deny(request, 403, "forbidden")
    try:
        data = await request.json()
    except (ValueError, RecursionError):
        return {"ok": True}
    if not isinstance(data, dict):
        return {"ok": True}
    import time
    started = time.monotonic()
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
        await sync_profile_once(bot)
    await _housekeeping_after_update(started)
    return {"ok": True}


async def sync_profile_once(bot) -> None:
    """Faqat production'da, har bir instansiyada bir marta (xato bo'lsa 15 daqiqadan keyin qayta). Hech qachon yiqilmaydi."""
    global _profile_done, _profile_at
    import time
    now = time.monotonic()
    if _profile_done or os.environ.get("VERCEL_ENV") != "production" or now - _profile_at < 900:
        return
    _profile_at = now
    try:
        from src.services.bot_profile import sync_profile
        if await sync_profile(bot):
            log.info("bot profili yangilandi")
        _profile_done = True
    except Exception:  # noqa: BLE001
        log.exception("bot profile sync failed")


async def ensure_webhook() -> bool:
    """Telegram'dagi webhook manzili kutilganidan farq qilsa (masalan, bo'sh) — navbatdagi xabarlarni yo'qotmasdan qayta o'rnatadi.
    True — tiklandi."""
    s = get_settings()
    if not s.public_url or os.environ.get("VERCEL_ENV", "production") != "production":   # preview deploy tegmasin
        return False
    url = f"{s.public_url}/api/webhook"
    async with bot_session() as bot:
        info = await bot.get_webhook_info()
        if info.url == url:
            return False
        log.warning("webhook %r kutilgan %r emas — qayta o'rnatilmoqda", info.url, url)
        await bot.set_webhook(url, secret_token=s.webhook_secret, drop_pending_updates=False,
                              allowed_updates=["message", "callback_query"])
        from src.services.alerts import alert_admin
        await alert_admin(bot, "webhook o'chib qolgan edi, avtomatik tiklandi", RuntimeError(f"oldingi manzil: {info.url or '(bo`sh)'}"))
    return True


@router.get("/set-webhook")
async def set_webhook(request: Request, authorization: str = Header(default="")) -> dict:
    """Kalit URL'da emas, sarlavhada: URL'lar server loglarida va brauzer tarixida qoladi."""
    s = get_settings()
    if not s.setup_key or not _eq(authorization, f"Bearer {s.setup_key}"):
        raise await _deny(request, 403, "forbidden")
    async with bot_session() as bot:
        url = f"{s.public_url}/api/webhook"
        await bot.set_webhook(url, secret_token=s.webhook_secret, drop_pending_updates=False,
                              allowed_updates=["message", "callback_query"])
        await apply_bot_profile(bot)
        info = await bot.get_webhook_info()
        me = await bot.get_me()
    return {"ok": True, "bot": me.username, "webhook": info.url, "pending": info.pending_update_count}


@router.get("/cron/close-expired")
async def cron_close_expired(request: Request, authorization: str = Header(default=""), fast: int = 0) -> dict:
    """Vercel Cron (kuniga 1 marta): muddati o'tgan testlarni yakunlash + to'xtab qolgan xabarlarni davom ettirish."""
    secret = get_settings().cron_secret
    if not secret or not _eq(authorization, f"Bearer {secret}"):
        raise await _deny(request, 401, "unauthorized")
    import time
    started = time.monotonic()
    async with bot_session() as bot:
        try:  # avval zaxira (tez), keyin testlarni yopish (fast=1 — kechqurungi qo'shimcha ishga tushirish: zaxirasiz)
            backup = {"ok": True, "skipped": True} if fast else await send_backup(bot)
        except Exception as e:  # noqa: BLE001
            log.exception("backup failed")
            await alert_admin(bot, "kunlik zaxira nusxa", e)
            backup = {"ok": False, "error": str(e)[:200]}
        try:   # avval topshirmaganlarga ogohlantirish (test yakunlanmasdan oldin)
            missed = await process_missed_deadlines(force=True, budget_s=max(5.0, 35 - (time.monotonic() - started)))
        except Exception as e:  # noqa: BLE001
            log.exception("missed-deadline failed")
            await alert_admin(bot, "muddat ogohlantirishi", e)
            missed = {}
        finished = await close_expired_tests(bot, budget_s=max(3.0, HOUSE_BUDGET_S - (time.monotonic() - started)))
    return {"ok": True, "finished": finished, "resumed": [], "missed": missed,
            "backup": {k: v for k, v in backup.items() if k != "counts"}}
