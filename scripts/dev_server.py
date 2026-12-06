"""Lokal sinov: API + Mini App bitta manzilda, Firestore emulyatori bilan. Telegram'ga hech narsa yuborilmaydi.

    npx -y firebase-tools@13.29.1 emulators:start --only firestore --project demo-testbot
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/python scripts/dev_seed.py      # sinov ma'lumotlari + havolalar
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/uvicorn scripts.dev_server:app --port 8000
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if not os.environ.get("FIRESTORE_EMULATOR_HOST"):
    sys.exit("FIRESTORE_EMULATOR_HOST o'rnatilmagan — production bazaga ulanib ketmaslik uchun to'xtatildi.")

DEV_TOKEN = "123456:DEV-token"
os.environ.update(BOT_TOKEN=DEV_TOKEN, BOT_USERNAME="dev_test_bot", PUBLIC_URL="http://localhost:8000",
                  SUPER_ADMIN_ID="1", WEBHOOK_SECRET="dev", CRON_SECRET="dev", SETUP_KEY="dev")

from aiogram import Bot  # noqa: E402
from aiogram.client.session.base import BaseSession  # noqa: E402
from aiogram.types import Chat, Message  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402


class NullSession(BaseSession):
    """Telegram API o'rniga: so'rovlarni konsolga yozadi."""

    async def make_request(self, bot, method, timeout=None):
        d = method.model_dump()
        print(f"[tg] {type(method).__name__} → {d.get('chat_id')}: {(d.get('text') or d.get('caption') or '')[:80]!r}")
        if type(method).__name__ in {"AnswerCallbackQuery", "EditMessageReplyMarkup"}:
            return True
        return Message(message_id=1, date=int(time.time()), chat=Chat(id=d.get("chat_id") or 0, type="private"))

    async def stream_content(self, *a, **kw):
        yield b""

    async def close(self):
        pass


import src.bot.loader as loader  # noqa: E402

loader.make_bot = lambda: Bot(DEV_TOKEN, session=NullSession())

from src.main import app  # noqa: E402

import json as _json  # noqa: E402

_static_headers = next(h["headers"] for h in _json.load(open(ROOT / "vercel.json"))["headers"]
                       if h["source"].startswith("/((?!api/)"))


@app.middleware("http")
async def _vercel_headers(request, call_next):
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        for h in _static_headers:
            resp.headers[h["key"]] = h["value"]
    return resp


app.mount("/webapp", StaticFiles(directory=ROOT / "webapp", html=True), name="webapp")
