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
from src.bot.keyboards import webapp_kb
from src.services.messaging import BROADCAST_DELAY, send_safe
from src.services.texts import fmt_dt, score_str

log = logging.getLogger(__name__)

MAX_PARENTS = 4
KINDS = {
    "missed": "Muddat tugaganda (reyting, kim bajarmagan)",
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


def short_name(name: str) -> str:
    """Boshqa bolalarning ismi xabarda qisqartiriladi: «Familiya I.»"""
    p = (name or "").split()
    return f"{p[0]} {p[1][0]}." if len(p) > 1 else (name or "Nomsiz")


def t_final(child: str, test: dict, sub: dict | None, place: int | None, n: int, ranked: list[tuple[int, dict]],
            group_name: str = "", child_id: int | None = None) -> str:
    """Test yakunlanganda ota-onaga: farzandining ENG YAXSHI natijasi + butun guruh reytingi (taqqoslash uchun).
    `sub` None bo'lsa — farzandi testni yechmagan."""
    avg = sum(s["percent"] for _, s in ranked) / n if n else 0
    if sub:
        head = (f"👤 <b>{esc(child)}</b>\n🎯 Eng yaxshi natijasi: <b>{score_str(sub)}</b>"
                + (f" ({int(sub.get('attempts_used') or 1)} urinish)" if int(sub.get('attempts_used') or 1) > 1 else "")
                + f"\n🏆 O'rni: <b>{place}</b> / {n} · guruh o'rtachasi {avg:.1f}%")
    else:
        head = f"👤 <b>{esc(child)}</b>\n❌ Bu testni yechmagan · guruh o'rtachasi {avg:.1f}%"
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}

    def line(i: int, pl: int, s: dict) -> str:
        me = bool(sub) and s["student_id"] == child_id
        txt = f"{medals.get(pl, str(pl) + '.')} {'▶ ' if me else ''}{esc(short_name(s['student_name']))} — {s['percent']:g}%"
        return f"<b>{txt}</b>" if me else txt

    rows = [line(i, pl, s) for i, (pl, s) in enumerate(ranked)]
    if len(rows) > 16:   # xabar uzun bo'lmasin: boshidagi 12 ta, farzandi, oxirgi 3 ta
        mine = next((r for r, (_, s) in zip(rows, ranked) if sub and s["student_id"] == child_id), None)
        keep = rows[:12]
        if mine and mine not in keep and mine not in rows[-3:]:
            keep += ["…", mine]
        rows = keep + ["…"] + rows[-3:]
    return (f"🏁 <b>Test yakunlandi</b>\n<blockquote>📝 {esc(test['title'])}"
            + (f"\n👥 {esc(group_name)} · {n} ta o'quvchi" if group_name else "") + f"</blockquote>\n{head}\n\n"
            f"📊 <b>Guruh natijalari</b> <i>(har kimning eng yaxshi urinishi)</i>\n" + "\n".join(rows))


def t_deadline(child: str, test: dict, group_name: str, n_members: int, ranked: list[tuple[int, dict]],
               non_solvers: list[tuple[int, str]], child_id: int) -> str:
    """Muddat tugaganda HAMMA ota-onaga: farzandi nechanchi o'rinda yoki bajarmaganmi + guruhdagi hamma o'quvchining holati
    (topshirganlar reytingi, bajarmaganlar «bajarmadi» deb ko'rsatiladi)."""
    from src.services import texts
    mine = next(((pl, s) for pl, s in ranked if s["student_id"] == child_id), None)
    if mine:
        head = f"✅ Natijasi: <b>{mine[1]['percent']:g}%</b> · 🏆 O'rni: <b>{mine[0]}</b> / {len(ranked)}"
    else:
        head = "❌ <b>Farzandingiz topshiriqni o'z vaqtida bajarmadi</b>"
    lines = [f"⏰ <b>Muddat tugadi</b>",
             f"<blockquote>📝 {esc(test['title'])}\n👥 {esc(group_name)} · {n_members} ta o'quvchi\n🕒 Muddat: {fmt_dt(test.get('deadline'))}</blockquote>",
             f"👤 <b>{esc(child)}</b>", head]
    if ranked:
        lines += ["", "📊 <b>Topshirganlar</b> <i>(eng yaxshi natija bo'yicha)</i>", *texts.ranking_block(ranked, child_id)]
    if non_solvers:
        lines += ["", f"❌ <b>Bajarmaganlar ({len(non_solvers)})</b> <i>— o'z vaqtida topshirmadi</i>"]
        shown = sorted(non_solvers, key=lambda x: x[1].lower())[:25]
        for uid, name in shown:
            me = uid == child_id
            txt = f"❌ {'▶ ' if me else ''}{esc(texts.short_name(name))} — bajarmadi"
            lines.append(f"<b>{txt}</b>" if me else txt)
        if len(non_solvers) > len(shown):
            lines.append(f"… va yana {len(non_solvers) - len(shown)} ta")
    else:
        lines += ["", "🎉 Guruhdagi hamma o'quvchi topshirgan!"]
    return "\n".join(lines)


async def notify_deadline(bot: Bot, test: dict, group: dict, subs: list[dict], non_solvers: list[tuple[int, str]]) -> int:
    """Muddat tugadi: guruhning BARCHA o'quvchilari ota-onalariga (topshirgan ham, topshirmagan ham) bir xil tuzilmadagi xabar."""
    from src.core.grading import rank
    ranked = rank(subs)
    members = [int(u) for u in (group.get("members") or {}) if int(u) != test["owner_id"]]
    students = await repo.get_users(members)
    parent_docs = await repo.get_users({int(p) for u in students.values() for p in (u.get("parent_ids") or [])})
    sent = 0
    for sid, st in students.items():
        for pid in st.get("parent_ids") or []:
            p = parent_docs.get(int(pid))
            if not p or not wants(p, "missed"):
                continue
            text = t_deadline(st.get("full_name") or "", test, group["name"], len(members), ranked, non_solvers, sid)
            sent += await send_safe(bot, int(pid), text, reply_markup=webapp_kb("📱 Farzandimning natijalari", f"child/{sid}"))
            await asyncio.sleep(BROADCAST_DELAY)
    return sent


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
