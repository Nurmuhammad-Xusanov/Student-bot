"""Ota-onalar: o'quvchiga biriktirish, avtomatik xabarlar va ustozning to'g'ridan-to'g'ri xabari.

Ota-ona botni o'zi ochib ro'yxatdan o'tadi (Telegram botga o'zi yozmagan odamga xabar yuborishga ruxsat bermaydi).
Biriktirish: ustoz o'quvchi profilidan havola oladi → ota-ona bosadi → ulanadi. Bir o'quvchiga ko'pi bilan 4 ta ota-ona."""
from __future__ import annotations

import asyncio
import logging
from html import escape as esc
from typing import Callable, Iterable

from aiogram import Bot

from src.config import get_settings
from src.db import repo
from src.services.messaging import BROADCAST_DELAY, send_safe
from src.services.texts import fmt_dt, score_str

log = logging.getLogger(__name__)

MAX_PARENTS = 4
KINDS = {
    "missed": "Vazifa bajarilmasa",
    "new": "Yangi vazifa berilganda",
    "result": "Farzandim test yechganda",
    "final": "Test yakunlanganda (reyting)",
}


def wants(parent: dict, kind: str) -> bool:
    return bool((parent.get("settings") or {}).get(f"p_{kind}", True))


def link_for(code: str) -> str:
    return get_settings().bot_link(f"par_{code}")


# ───────────────────────────── xabar matnlari ─────────────────────────────

def t_new_homework(child: str, test: dict, group: dict) -> str:
    dl = f"\n🕒 Muddat: <b>{fmt_dt(test['deadline'])}</b>" if test.get("deadline") else ""
    return (f"📚 <b>Farzandingizga uyga vazifa berildi</b>\n<blockquote>👤 {esc(child)}\n📝 {esc(test['title'])}\n"
            f"👥 {esc(group['name'])}{dl}\n🔢 Kod: <code>{test['code']}</code></blockquote>\n"
            f"🔑 Havola ochilmasa, shu kodni botga yuboring: <code>{test['code']}</code>")


def t_result(child: str, test: dict, sub: dict) -> str:
    extra = ""
    mx = int(sub.get("max_attempts") or 1)
    if mx > 1:
        extra = f"\n🔁 Urinish: {sub.get('attempt_no', 1)}/{mx}"
    late = "\n⏰ Kechikib topshirildi" if sub.get("is_late") else ""
    return (f"✅ <b>{esc(child)}</b> testni yechdi\n<blockquote>📝 {esc(test['title'])}\n"
            f"🎯 <b>{score_str(sub)}</b>{extra}{late}</blockquote>")


def t_missed(child: str, test: dict, group: dict, late_ok: bool) -> str:
    tail = ("Ustoz kechikib topshirishga ruxsat bergan — farzandingizga vazifani hoziroq bajarishni eslatib qo'ying."
            if late_ok else "Iltimos, farzandingiz bilan gaplashib, keyingi vazifalarni o'z vaqtida bajarishini nazorat qiling.")
    return (f"⚠️ <b>Farzandingiz uyga vazifani bajarmadi</b>\n<blockquote>👤 {esc(child)}\n📝 {esc(test['title'])}\n"
            f"👥 {esc(group['name'])}\n🕒 Muddat: {fmt_dt(test.get('deadline'))}</blockquote>\n{tail}")


def t_final(child: str, test: dict, sub: dict, place: int, n: int) -> str:
    return (f"🏁 <b>Test yakunlandi</b>\n<blockquote>👤 {esc(child)}\n📝 {esc(test['title'])}\n"
            f"🎯 Yakuniy ball: <b>{score_str(sub)}</b>\n🏆 O'rni: <b>{place}</b> / {n}</blockquote>")


def t_from_teacher(teacher: str, child: str, text: str) -> str:
    return (f"👨‍🏫 <b>Ustozdan xabar</b> — {esc(teacher)}\n<blockquote>{esc(text)}</blockquote>\n"
            f"👤 Farzandingiz: <b>{esc(child)}</b>")


# ───────────────────────────── yuborish ─────────────────────────────

async def notify_children(bot: Bot, student_ids: Iterable[int], kind: str,
                          build: Callable[[int, dict], str | None], kb=None) -> int:
    """Berilgan o'quvchilarning ota-onalariga (sozlamasi ruxsat bersa) xabar yuboradi. Yuborilganlar soni qaytadi.
    Barcha o'quvchi va ota-onalar hujjatlari bittadan o'qiladi."""
    ids = list(set(int(s) for s in student_ids))
    if not ids:
        return 0
    students = await repo.get_users(ids)
    parent_ids = {int(p) for s in students.values() for p in (s.get("parent_ids") or [])}
    if not parent_ids:
        return 0
    parents = await repo.get_users(parent_ids)
    sent = 0
    for sid, s in students.items():
        for pid in s.get("parent_ids") or []:
            p = parents.get(int(pid))
            if not p or not wants(p, kind):
                continue
            text = build(sid, s)
            if not text:
                continue
            sent += await send_safe(bot, int(pid), text, reply_markup=kb)
            await asyncio.sleep(BROADCAST_DELAY)
    return sent


async def message_parents(bot: Bot, student: dict, teacher_name: str, text: str) -> tuple[int, int]:
    """Ustozning xabari: (yuborildi, jami ota-ona). Ota-ona sozlamasidan qat'i nazar yuboriladi (ustoz yozgan)."""
    parents = await repo.get_users(student.get("parent_ids") or [])
    sent = 0
    for pid, _p in parents.items():
        sent += await send_safe(bot, pid, t_from_teacher(teacher_name, student.get("full_name") or "", text))
        await asyncio.sleep(BROADCAST_DELAY)
    return sent, len(parents)
