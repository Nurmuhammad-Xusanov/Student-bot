"""Test yaratish (3 usul uchun umumiy) va yakunlash + ommaviy xabar."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from aiogram import Bot

from src.core.grading import rank
from src.core.test_draft import TestDraft
from src.db import repo
from src.services import texts
from src.bot.keyboards import webapp_kb
from src.services.messaging import BROADCAST_DELAY, send_chunks, send_safe

log = logging.getLogger(__name__)

BROADCAST_BUDGET_S = 45  # Vercel maxDuration=60 dan oldin to'xtab, joyini saqlab qo'yish
CURSOR_SAVE_EVERY = 20

DEFAULT_OPTIONS = {"show_mistakes": True, "reveal_key": True, "notify": True, "accept_late": False, "max_attempts": 1}
MAX_ATTEMPTS = 3   # ustoz tanlay oladigan eng ko'p urinish


def clamp_attempts(v) -> int:
    try:
        return max(1, min(MAX_ATTEMPTS, int(v)))
    except (TypeError, ValueError):
        return 1


async def create_test(draft: TestDraft, *, owner_id: int, group_id: str | None,
                      deadline: datetime | None = None, options: dict | None = None) -> dict:
    opts = {**DEFAULT_OPTIONS, **{k: bool(v) for k, v in (options or {}).items() if k in DEFAULT_OPTIONS and k != "max_attempts"}}
    opts["max_attempts"] = clamp_attempts((options or {}).get("max_attempts"))
    meta = {
        "title": draft.title,
        "owner_id": owner_id,
        "group_id": group_id,
        "kind": "homework" if group_id else "public",
        "source": draft.source,
        "keyboard_type": draft.keyboard_type,
        "question_count": draft.total,
        "question_types": draft.question_types,
        "options_count": draft.options_count,
        "has_text": draft.has_text,
        "deadline": deadline,
        **opts,
    }
    return await repo.create_test(meta, draft.questions, draft.key)


async def finish_test(bot: Bot, test: dict) -> dict:
    """Testni yakunlaydi, ustozga reyting yuboradi va o'quvchilarga ommaviy xabarni boshlaydi."""
    if test["status"] != "finished":
        subs = await repo.list_test_submissions(test["id"])
        test["status"] = "finished"
        test["broadcast"] = {"status": "partial", "cursor": 0, "total": len(subs)}
        await repo.update_test(test["id"], {"status": "finished", "finished_at": repo.now(),
                                            "broadcast": test["broadcast"]})
        ranked = rank(subs)
        await send_chunks(bot, test["owner_id"], texts.chunk(texts.ranking_lines(test, ranked, "🏁 Yakuniy natijalar")))
    return await run_broadcast(bot, test)


async def _send_final(bot: Bot, test: dict, sub: dict, place: int, n: int, ranked: list, key: dict | None, gname: str) -> None:
    lines = texts.final_student_lines(test, sub, place, n, key, ranked, gname)
    kb = webapp_kb("📱 To'liq natijalar", f"ranking/{test['id']}") if test.get("group_id") else None
    await send_chunks(bot, sub["student_id"], texts.chunk(lines), reply_markup=kb)


async def run_broadcast(bot: Bot, test: dict) -> dict:
    """Yechgan har bir o'quvchiga: eng yaxshi natija + o'rin + butun guruh reytingi (+ reveal_key bo'lsa to'liq kalit).
    Vaqt byudjeti tugasa — cursor saqlanadi va 'partial' qaytadi (keyin davom ettiriladi)."""
    bc = test.get("broadcast") or {}
    if bc.get("status") != "partial":
        return {"status": "done", "sent": bc.get("cursor", 0), "total": bc.get("total", 0)}

    subs = await repo.list_test_submissions(test["id"])
    ranked = rank(subs)
    key = await repo.get_key(test["id"]) if test.get("reveal_key") else None
    n = len(ranked)
    group = await repo.get_group(test["group_id"]) if test.get("group_id") else None
    gname = group["name"] if group else ""
    start = time.monotonic()
    i = int(bc.get("cursor", 0))
    while i < n:
        if time.monotonic() - start > BROADCAST_BUDGET_S:
            await repo.update_test(test["id"], {"broadcast": {"status": "partial", "cursor": i, "total": n}})
            log.info("broadcast %s paused at %s/%s", test["id"], i, n)
            return {"status": "partial", "sent": i, "total": n}
        place, sub = ranked[i]
        await _send_final(bot, test, sub, place, n, ranked, key, gname)
        await asyncio.sleep(BROADCAST_DELAY)
        i += 1
        if i % CURSOR_SAVE_EVERY == 0 and i < n:
            await repo.update_test(test["id"], {"broadcast.cursor": i})
    await repo.update_test(test["id"], {"broadcast": {"status": "done", "cursor": n, "total": n}})
    return {"status": "done", "sent": n, "total": n}


async def resend_final_to_students(bot: Bot, test: dict) -> int:
    """Yakunlangan test natijalarini o'quvchilarga qayta yuboradi (yangi ko'rinishda: guruh reytingi bilan). Yuborilganlar soni."""
    ranked = rank(await repo.list_test_submissions(test["id"]))
    key = await repo.get_key(test["id"]) if test.get("reveal_key") else None
    group = await repo.get_group(test["group_id"]) if test.get("group_id") else None
    start, sent = time.monotonic(), 0
    for place, sub in ranked:
        if time.monotonic() - start > BROADCAST_BUDGET_S:
            log.warning("resend final %s cut at %s/%s", test["id"], sent, len(ranked))
            break
        await _send_final(bot, test, sub, place, len(ranked), ranked, key, group["name"] if group else "")
        sent += 1
        await asyncio.sleep(BROADCAST_DELAY)
    return sent


ANNOUNCE_BUDGET_S = 40


async def announce_homework(bot: Bot, test: dict, group: dict | None) -> dict:
    """Guruhga uyga vazifa berilganda — guruh a'zolariga (ustozdan tashqari) xabar + «Yechish» tugmasi."""
    if not group:
        return {"sent": 0, "total": 0}
    uids = [int(u) for u in (group.get("members") or {}) if int(u) != test["owner_id"]]
    kb = webapp_kb("📱 Testni yechish", f"solve/{test['code']}")
    text = texts.new_homework(test, group)
    start, sent = time.monotonic(), 0
    for uid in uids:
        if time.monotonic() - start > ANNOUNCE_BUDGET_S:
            log.warning("announce %s cut at %s/%s", test["id"], sent, len(uids))
            break
        sent += await send_safe(bot, uid, text, reply_markup=kb)
        await asyncio.sleep(BROADCAST_DELAY)
    return {"sent": sent, "total": len(uids)}
