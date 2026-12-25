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


async def finish_test(bot: Bot, test: dict, budget_s: float = BROADCAST_BUDGET_S) -> dict:
    """Testni yakunlaydi, ustozga reyting yuboradi va o'quvchilarga ommaviy xabarni boshlaydi."""
    subs = await repo.list_test_submissions(test["id"]) if test["status"] != "finished" else []
    first = test["status"] != "finished" and await repo.claim_finish(test["id"], len(subs))
    test["status"] = "finished"
    if first:   # ikki marta bosish / parallel cron: ustozga reyting faqat bir marta ketadi
        ranked = rank(subs)
        try:   # eng qiyin savollar bo'yicha avtomatik xulosa
            content = await repo.get_content(test["id"], test.get("content_parts", 0))
            hardest = texts.hardest_block(test, subs, content)
        except Exception:  # noqa: BLE001 — xulosa chiqmasa ham reyting yuboriladi
            log.exception("hardest block failed")
            hardest = []
        await send_chunks(bot, test["owner_id"], texts.chunk(texts.ranking_lines(test, ranked, "🏁 Yakuniy natijalar") + hardest))
    return await run_broadcast(bot, test, budget_s)


def non_solvers_of(test: dict, group: dict | None, solved: set[int]) -> list[tuple[int, str]]:
    """Guruhda testni topshirmaganlar (ustoz va muddatdan KEYIN qo'shilganlar hisobga olinmaydi)."""
    if not group:
        return []
    dl = test.get("deadline")
    out = []
    for uid_s, m in (group.get("members") or {}).items():
        uid = int(uid_s)
        joined = m.get("joined_at")
        if uid == test["owner_id"] or uid in solved or (dl and joined and joined > dl):
            continue
        out.append((uid, m.get("name") or ""))
    return out


async def _send_final(bot: Bot, test: dict, sub: dict, place: int, n: int, ranked: list, key: dict | None, gname: str,
                      non_solvers: list[tuple[int, str]] | None = None) -> bool:
    lines = texts.final_student_lines(test, sub, place, n, key, ranked, gname, non_solvers)
    kb = webapp_kb("📱 To'liq natijalar", f"ranking/{test['id']}") if test.get("group_id") else None
    return await send_chunks(bot, sub["student_id"], texts.chunk(lines), reply_markup=kb)


async def _send_final_nonsolver(bot: Bot, test: dict, uid: int, n_members: int, ranked: list,
                                non_solvers: list[tuple[int, str]], gname: str) -> bool:
    lines = texts.final_nonsolver_lines(test, n_members, ranked, non_solvers, uid, gname)
    return await send_chunks(bot, uid, texts.chunk(lines), reply_markup=webapp_kb("📱 To'liq natijalar", f"ranking/{test['id']}"))


async def _recipients(test: dict):
    subs = await repo.list_test_submissions(test["id"])
    ranked = rank(subs)
    group = await repo.get_group(test["group_id"]) if test.get("group_id") else None
    # o'chirilgan (arxivlangan) guruh a'zolariga «bajarmadingiz» xabari yuborilmaydi
    non = [] if (group or {}).get("is_archived") else non_solvers_of(test, group, {int(s["student_id"]) for s in subs})
    key = await repo.get_key(test["id"]) if test.get("reveal_key") else None
    n_members = len([1 for u in ((group or {}).get("members") or {}) if int(u) != test["owner_id"]])
    return ranked, non, key, group, n_members


def _item_uid(i: int, ranked: list, non: list) -> int:
    n = len(ranked)
    return int(ranked[i][1]["student_id"]) if i < n else int(non[i - n][0])


async def _send_item(bot: Bot, test: dict, i: int, ranked: list, non: list, key, gname: str, n_members: int) -> bool:
    """True — xabar yetdi. False — Telegram qabul qilmadi (bot bloklangan, /start bosilmagan, cheklov...)."""
    n = len(ranked)
    if i < n:
        place, sub = ranked[i]
        return await _send_final(bot, test, sub, place, n, ranked, key, gname, non)
    uid = non[i - n][0]
    return await _send_final_nonsolver(bot, test, uid, n_members, ranked, non, gname)


async def _retry_failed(bot: Bot, test: dict, failed: list[int], ranked: list, non: list, key, gname: str, n_members: int) -> list[int]:
    """Yetmaganlarga bir marta qayta urinish (vaqtinchalik xato / cheklov bo'lishi mumkin). Hali yetmaganlar qaytadi."""
    if not failed:
        return []
    await asyncio.sleep(2)
    idx = {_item_uid(i, ranked, non): i for i in range(len(ranked) + len(non))}
    still = []
    for uid in failed:
        i = idx.get(uid)
        if i is None or not await _send_item(bot, test, i, ranked, non, key, gname, n_members):
            still.append(uid)
        await asyncio.sleep(BROADCAST_DELAY)
    return still


async def _report_undelivered(bot: Bot, test: dict, failed: list[int], names: dict[int, str]) -> None:
    """Ustozga: natija kimlarga yetmadi (aks holda ular «ustoz yubormadi» deb yozadi)."""
    if not failed:
        return
    who = "\n".join(f"• {texts.esc(names.get(u) or str(u))}" for u in failed[:30])
    more = f"\n… va yana {len(failed) - 30} ta" if len(failed) > 30 else ""
    await send_safe(bot, test["owner_id"],
                    f"⚠️ <b>Natija {len(failed)} ta o'quvchiga yetib bormadi</b> · <code>#{test['code']}</code>\n"
                    f"<blockquote>{who}{more}</blockquote>\n"
                    "Sabab: o'quvchi botni bloklagan yoki botga /start bosmagan. Ularga natijani Mini App → "
                    "«To'liq natijalar» orqali ko'rishni ayting yoki botni qayta ishga tushirsin.")


async def run_broadcast(bot: Bot, test: dict, budget_s: float = BROADCAST_BUDGET_S) -> dict:
    """Yakunlangan test: har bir o'quvchiga eng yaxshi natija + o'rin + butun guruh reytingi, TOPSHIRMAGANLARGA esa qizil
    «BAJARMADINGIZ» xabari; hammada «Bajarmaganlar» ro'yxati ko'rinadi. Vaqt byudjeti tugasa — cursor saqlanadi ('partial')."""
    claimed, bc = await repo.claim_broadcast(test["id"])
    if not claimed:
        if bc.get("busy"):
            return {"status": "partial", "sent": bc.get("cursor", 0), "total": bc.get("total", 0), "busy": True}
        return {"status": "done", "sent": bc.get("cursor", 0), "total": bc.get("total", 0)}
    ranked, non, key, group, n_members = await _recipients(test)
    gname = group["name"] if group else ""
    total = len(ranked) + len(non)
    start = time.monotonic()
    i = int(bc.get("cursor", 0))
    failed: list[int] = [int(u) for u in bc.get("failed", [])]
    while i < total:
        if time.monotonic() - start > budget_s:
            await repo.update_test(test["id"], {"broadcast": {"status": "partial", "cursor": i, "total": total, "failed": failed}})
            log.info("broadcast %s paused at %s/%s", test["id"], i, total)
            return {"status": "partial", "sent": i, "total": total}
        if not await _send_item(bot, test, i, ranked, non, key, gname, n_members):
            failed.append(_item_uid(i, ranked, non))
        await asyncio.sleep(BROADCAST_DELAY)
        i += 1
        if i % CURSOR_SAVE_EVERY == 0 and i < total:
            await repo.update_test(test["id"], {"broadcast.cursor": i, "broadcast.failed": failed})
    failed = await _retry_failed(bot, test, failed, ranked, non, key, gname, n_members)
    await repo.update_test(test["id"], {"broadcast": {"status": "done", "cursor": total, "total": total, "failed": failed}})
    if failed:
        names = {int(u): (m.get("name") or "") for u, m in ((group or {}).get("members") or {}).items()}
        log.warning("broadcast %s: %s undelivered", test["id"], len(failed))
        await _report_undelivered(bot, test, failed, names)
    return {"status": "done", "sent": total - len(failed), "total": total, "failed": len(failed)}


async def resend_final_to_students(bot: Bot, test: dict) -> int:
    """Yakunlangan test natijalarini qayta yuboradi (topshirmaganlarga ham). Yuborilganlar soni."""
    ranked, non, key, group, n_members = await _recipients(test)
    total = len(ranked) + len(non)
    start, sent = time.monotonic(), 0
    gname = group["name"] if group else ""
    failed: list[int] = []
    for i in range(total):
        if time.monotonic() - start > BROADCAST_BUDGET_S:
            log.warning("resend final %s cut at %s/%s", test["id"], sent, total)
            break
        if await _send_item(bot, test, i, ranked, non, key, gname, n_members):
            sent += 1
        else:
            failed.append(_item_uid(i, ranked, non))
        await asyncio.sleep(BROADCAST_DELAY)
    before = len(failed)
    failed = await _retry_failed(bot, test, failed, ranked, non, key, gname, n_members)
    sent += before - len(failed)
    if failed:
        names = {int(u): (m.get("name") or "") for u, m in ((group or {}).get("members") or {}).items()}
        await _report_undelivered(bot, test, failed, names)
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
