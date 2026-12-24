"""Zaxira nusxa: barcha kolleksiyalar → gzip JSON → super-admin'ga Telegram fayl sifatida.

Bepul Firebase (Spark) rejasida Firestore'ning o'z eksporti yo'q, shuning uchun hujjatlar o'qib olinadi.
Format: {"version": 1, "created_at": ..., "collections": {"users": {"<id>": {...}}, ...},
         "subcollections": {"tests/<id>/private": {"key": {...}}, ...}}
Sana/vaqt qiymatlari {"__ts__": "<ISO>"} ko'rinishida saqlanadi (restore_backup.py qaytadan Timestamp qiladi).
"""
from __future__ import annotations

import gzip
import json
from datetime import datetime
from typing import Any

from aiogram import Bot
from aiogram.types import BufferedInputFile

from src.config import get_settings
from src.db import repo
from src.db.client import aio, db

COLLECTIONS = ("users", "groups", "tests", "submissions", "teacher_invites", "meta", "test_codes",
               "fix_reports", "deleted_users")
TEST_SUBCOLLECTIONS = ("private", "content", "attempts")
TG_FILE_LIMIT = 49 * 1024 * 1024


def encode(v: Any) -> Any:
    if isinstance(v, datetime):
        return {"__ts__": v.isoformat()}
    if isinstance(v, dict):
        return {k: encode(x) for k, x in v.items()}
    if isinstance(v, list):
        return [encode(x) for x in v]
    return v


def decode(v: Any) -> Any:
    if isinstance(v, dict):
        if set(v) == {"__ts__"}:
            return datetime.fromisoformat(v["__ts__"])
        return {k: decode(x) for k, x in v.items()}
    if isinstance(v, list):
        return [decode(x) for x in v]
    return v


@aio
def dump() -> tuple[bytes, dict[str, int]]:
    client = db()
    data: dict[str, Any] = {"version": 1, "created_at": repo.now().isoformat(), "collections": {},
                            "subcollections": {}}
    counts: dict[str, int] = {}
    for col in COLLECTIONS:
        docs = {}
        for snap in client.collection(col).stream():
            docs[snap.id] = encode(snap.to_dict() or {})
            if col == "tests":
                for sub in TEST_SUBCOLLECTIONS:
                    sub_docs = {s.id: encode(s.to_dict() or {}) for s in snap.reference.collection(sub).stream()}
                    if sub_docs:
                        data["subcollections"][f"tests/{snap.id}/{sub}"] = sub_docs
        data["collections"][col] = docs
        counts[col] = len(docs)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    return gzip.compress(raw, compresslevel=9), counts


async def send_backup(bot: Bot, chat_id: int | None = None) -> dict:
    s = get_settings()
    chat_id = chat_id or s.super_admin_id
    blob, counts = await dump()
    stamp = repo.now().astimezone(s.tz).strftime("%Y-%m-%d_%H-%M")
    summary = ", ".join(f"{k}: {v}" for k, v in counts.items())
    if len(blob) > TG_FILE_LIMIT:
        await bot.send_message(chat_id, f"⚠️ Zaxira nusxa juda katta ({len(blob) // 1024 // 1024} MB) — "
                                        "Telegram orqali yuborib bo'lmaydi.", parse_mode=None)
        return {"ok": False, "size": len(blob), "counts": counts}
    await bot.send_document(
        chat_id, BufferedInputFile(blob, filename=f"backup_{stamp}.json.gz"),
        caption=f"🗄 Zaxira nusxa — {stamp}\n{summary}\n\nTiklash: scripts/restore_backup.py", parse_mode=None,
        disable_notification=True)
    return {"ok": True, "size": len(blob), "counts": counts}
