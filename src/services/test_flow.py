"""Test yaratish (3 usul uchun umumiy) va yakunlash + ommaviy xabar."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta

from aiogram import Bot

from src.core.grading import rank
from src.core.test_draft import TestDraft
from src.db import repo
from src.services import texts
from src.bot.keyboards import webapp_kb
from src.services import parents
from src.services.messaging import BROADCAST_DELAY, send_chunks, send_safe
from src.services.parents import notify_children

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


async def resend_final_to_students(bot: Bot, test: dict) -> int:
    """Yakunlangan test natijalarini o'quvchilarga qayta yuboradi (guruh reytingi bilan). Yuborilganlar soni."""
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


async def run_broadcast(bot: Bot, test: dict) -> dict:
    """Yechgan har bir o'quvchiga: ball + o'rin (+ reveal_key bo'lsa to'liq kalit).
    Vaqt byudjeti tugasa — cursor saqlanadi va 'partial' qaytadi (keyin davom ettiriladi)."""
    bc = test.get("broadcast") or {}
    if bc.get("status") != "partial":
        return {"status": "done", "sent": bc.get("cursor", 0), "total": bc.get("total", 0)}

    subs = await repo.list_test_submissions(test["id"])
    ranked = rank(subs)
    key = await repo.get_key(test["id"]) if test.get("reveal_key") else None
    students = await repo.get_users([s["student_id"] for _, s in ranked])   # ota-onalar uchun (bitta so'rov)
    parent_docs = await repo.get_users({int(p) for u in students.values() for p in (u.get("parent_ids") or [])})
    n = len(ranked)
    group = await repo.get_group(test["group_id"]) if test.get("group_id") else None
    gname = group["name"] if group else ""
    # Ota-onalarga reyting muddat tugaganda allaqachon yuborilgan (kechikishga ruxsatsiz test) — takroran yuborilmaydi
    skip_parents = bool(test.get("missed_notified")) and not test.get("accept_late")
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
        for pid in (students.get(sub["student_id"]) or {}).get("parent_ids") or []:
            if skip_parents:
                break
            if (p := parent_docs.get(int(pid))) and parents.wants(p, "final"):
                await send_safe(bot, int(pid), parents.t_final(sub["student_name"], test, sub, place, n, ranked, gname, sub["student_id"]),
                                reply_markup=webapp_kb("📱 To'liq natijalar", f"presult/{test['id']}/{sub['student_id']}"))
                await asyncio.sleep(BROADCAST_DELAY)
        i += 1
        if i % CURSOR_SAVE_EVERY == 0 and i < n:
            await repo.update_test(test["id"], {"broadcast.cursor": i})
    await repo.update_test(test["id"], {"broadcast": {"status": "done", "cursor": n, "total": n}})
    if not skip_parents:
        await _notify_nonsolvers_parents(bot, test, group, ranked, n, gname)
    return {"status": "done", "sent": n, "total": n}


async def notify_parents_final(bot: Bot, test: dict, *, only_student_ids: set[int] | None = None,
                               only_parent: int | None = None) -> int:
    """YAKUNLANGAN test natijalari + guruh reytingi ota-onalarga (har kimning eng yaxshi urinishi bo'yicha).
    only_student_ids / only_parent — faqat shu farzand yoki shu ota-onaga (yangi ulangan ota-ona uchun). Yuborilganlar soni qaytadi."""
    group = await repo.get_group(test["group_id"]) if test.get("group_id") else None
    if not group:
        return 0
    ranked = rank(await repo.list_test_submissions(test["id"]))
    n = len(ranked)
    by_sid = {s["student_id"]: (pl, s) for pl, s in ranked}
    targets = [int(u) for u in (group.get("members") or {}) if int(u) != test["owner_id"]
               and (only_student_ids is None or int(u) in only_student_ids)]
    students = await repo.get_users(targets)
    parent_docs = await repo.get_users({int(p) for u in students.values() for p in (u.get("parent_ids") or [])})
    start, sent = time.monotonic(), 0
    for sid, st in students.items():
        for pid in st.get("parent_ids") or []:
            if only_parent is not None and int(pid) != only_parent:
                continue
            p = parent_docs.get(int(pid))
            if not p or not parents.wants(p, "final"):
                continue
            if time.monotonic() - start > BROADCAST_BUDGET_S:
                log.warning("parents final %s cut at %s", test["id"], sent)
                return sent
            pl, sub = by_sid.get(sid, (None, None))
            text = parents.t_final(st.get("full_name") or "", test, sub, pl, n, ranked, group["name"], sid)
            sent += await send_safe(bot, int(pid), text, reply_markup=webapp_kb("📱 To'liq natijalar", f"presult/{test['id']}/{sid}"))
            await asyncio.sleep(BROADCAST_DELAY)
    return sent


BACKLOG_TESTS = 3       # yangi ulangan ota-onaga eng ko'pi bilan shuncha oxirgi yakunlangan test
BACKLOG_DAYS = 30


async def send_backlog_to_parent(bot: Bot, child_id: int, parent_id: int) -> int:
    """Ota-ona endi ulandi — farzandi guruhlaridagi oxirgi yakunlangan testlar natijasini ham oladi (ulanishdan oldin yakunlangan bo'lsa ham)."""
    child = await repo.get_user(child_id)
    gids = [g for g in (child or {}).get("group_ids") or []]
    if not gids:
        return 0
    cutoff = repo.now() - timedelta(days=BACKLOG_DAYS)
    recent = [t for t in await repo.list_group_finished_tests(gids)
              if (t.get("finished_at") or t.get("created_at")) >= cutoff][:BACKLOG_TESTS]
    sent = 0
    for t in reversed(recent):   # eskisidan yangisiga
        sent += await notify_parents_final(bot, t, only_student_ids={child_id}, only_parent=parent_id)
    return sent


async def _notify_nonsolvers_parents(bot: Bot, test: dict, group: dict | None, ranked: list, n: int, gname: str) -> None:
    """Testni yechmagan o'quvchilarning ota-onalariga ham guruh natijalari boradi (faqat shu guruh)."""
    if not group:
        return
    try:
        solved = {s["student_id"] for _, s in ranked}
        absent = [int(u) for u in (group.get("members") or {}) if int(u) not in solved and int(u) != test["owner_id"]]
        students = await repo.get_users(absent)
        parent_docs = await repo.get_users({int(p) for u in students.values() for p in (u.get("parent_ids") or [])})
        for sid, st in students.items():
            for pid in st.get("parent_ids") or []:
                if (p := parent_docs.get(int(pid))) and parents.wants(p, "final"):
                    await send_safe(bot, int(pid), parents.t_final(st.get("full_name") or "", test, None, None, n, ranked, gname, sid),
                                    reply_markup=webapp_kb("📱 To'liq natijalar", f"presult/{test['id']}/{sid}"))
                    await asyncio.sleep(BROADCAST_DELAY)
    except Exception:  # noqa: BLE001
        log.exception("non-solver parents notify failed")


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
    try:   # ota-onalarga ham (sozlamasi ruxsat bersa)
        await notify_children(bot, uids, "new", lambda sid, s: parents.t_new_homework(s.get("full_name") or "", test, group), kb=kb)
    except Exception:  # noqa: BLE001
        log.exception("parent announce failed")
    return {"sent": sent, "total": len(uids)}
