"""Muddat o'tib ketdi — topshirmagan o'quvchilarga qat'iy ogohlantirish, ustozga esa ro'yxat.
Har bir test uchun faqat 1 marta (atomik belgi `missed_notified`). /api/warm (har 5 daqiqa) va kunlik cron chaqiradi."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from html import escape as esc

from src.bot.keyboards import webapp_kb
from src.core.grading import rank
from src.db import repo
from src.services.messaging import BROADCAST_DELAY, send_chunks, send_safe
from src.services import texts
from src.services.submission_flow import close_at
from src.services.texts import fmt_dt

log = logging.getLogger(__name__)

# muddat o'zgarganda: ogohlantirish va eslatmalar yangi muddat uchun qayta ishlashi kerak
DEADLINE_RESET = {"missed_notified": False, "remind_1h": False, "remind_3h": False}
WINDOW_DAYS = 3        # muddati shuncha kundan oldin o'tgan testlargacha tekshiriladi
BUDGET_S = 40          # Vercel maxDuration dan oldin to'xtash
_last_run = 0.0
_swept_until = None   # shu vaqtgacha bo'lgan muddatlar ko'rib chiqilgan (instansiya ichida)


def student_deadline_text(test: dict, group: dict, n_members: int, ranked: list[tuple[int, dict]],
                          non_solvers: list[tuple[int, str]], me: int, late_ok: bool, close_at_=None) -> str:
    """Muddat tugadi — guruhning HAR BIR a'zosiga (botga start bosgan o'quvchi/ota-ona): o'zi nechanchi o'rinda yoki bajarmaganmi,
    topshirganlar reytingi va hamma bajarmaganlar («bajarmadi») ro'yxati."""
    mine = next(((pl, s) for pl, s in ranked if s["student_id"] == me), None)
    head = ("⏰ <b>Muddat tugadi</b>" if mine else "🚨 <b>MUDDAT O'TDI!</b>")
    lines = [head,
             f"<blockquote>📝 {esc(test['title'])} · <code>#{test['code']}</code>\n👥 {esc(group['name'])}\n"
             f"🕒 Muddat: {fmt_dt(test.get('deadline'))}</blockquote>"]
    if not mine:
        # Topshirmaganga faqat ogohlantirish + topshirish tugmasi (kim ishlagani ko'rsatilmaydi — natijalar test yopilganda boradi)
        lines += ["❌ Siz bu uyga vazifani <b>o'z vaqtida bajarmadingiz</b> — natijangiz hozircha <b>0</b>.",
                  "⚠️ Bu haqda ustozingizga xabar berildi."]
        if late_ok:
            end = f" <b>{fmt_dt(close_at_)}</b> gacha" if close_at_ else ""
            lines += ["", f"⏰ Ustoz kechikib topshirishga ruxsat bergan: <b>hoziroq bajaring</b>{end}. Natija «kechikkan» deb belgilanadi.",
                      f"🔑 Tugma ochilmasa, kodni botga yuboring: <code>{test['code']}</code>"]
        else:
            lines += ["", "Vazifalarni muddatida topshirish — sizning mas'uliyatingiz. Keyingi safar bunday holat takrorlanmasin!"]
        return "\n".join(lines)
    lines.append(f"✅ Sizning natijangiz: <b>{mine[1]['percent']:g}%</b> · 🏆 O'rningiz: <b>{mine[0]}</b> / {len(ranked)}")
    if ranked:
        lines += ["", "📊 <b>Topshirganlar</b> <i>(eng yaxshi natija bo'yicha)</i>", *texts.ranking_block(ranked, me)]
    if non_solvers:
        lines += ["", f"❌ <b>Bajarmaganlar ({len(non_solvers)})</b> <i>— o'z vaqtida topshirmadi</i>"]
        for uid, name in sorted(non_solvers, key=lambda x: x[1].lower())[:25]:
            lines.append(f"❌ {esc(texts.short_name(name))} — bajarmadi")
        if len(non_solvers) > 25:
            lines.append(f"… va yana {len(non_solvers) - 25} ta")
    else:
        lines += ["", "🎉 Guruhdagi hamma o'quvchi topshirgan!"]
    return "\n".join(lines)


def teacher_summary(test: dict, group: dict, names: list[str], total: int) -> str:
    shown = ", ".join(esc(n) for n in names[:40]) + (f" … va yana {len(names) - 40} ta" if len(names) > 40 else "")
    return "\n".join([
        "⚠️ <b>Muddat tugadi — topshirmaganlar bor</b>",
        f"<blockquote>📝 {esc(test['title'])} · <code>#{test['code']}</code>\n👥 {esc(group['name'])}\n"
        f"❌ Topshirmadi: <b>{len(names)}/{total}</b></blockquote>",
        shown,
        "",
        "<i>Ularga ogohlantirish yuborildi.</i>",
    ])


async def process_missed_deadlines(*, min_interval_s: float = 120, force: bool = False, budget_s: float = BUDGET_S) -> dict:
    """Muddati yaqinda o'tgan guruh testlari bo'yicha ogohlantirish yuboradi. Qaytaradi: {"tests": n, "warned": m}."""
    global _last_run
    if not force and time.monotonic() - _last_run < min_interval_s:
        return {"tests": 0, "warned": 0, "skipped": True}
    _last_run = time.monotonic()

    now = repo.now()
    global _swept_until
    # Birinchi marta 3 kunlik oyna; keyin faqat shundan beri o'tgan muddatlar (bir xil testlarni qayta-qayta o'qimaslik uchun)
    since = _swept_until - timedelta(minutes=5) if _swept_until and not force else None
    found = await repo.list_deadline_passed(now, WINDOW_DAYS, since=since)
    prev_swept = _swept_until
    _swept_until = now
    due = [t for t in found
           if t.get("group_id") and t.get("status") == "active" and not t.get("missed_notified")]
    if not due:
        return {"tests": 0, "warned": 0}
    unfinished = False

    from src.bot.loader import bot_session  # kech import: tsiklik bog'liqlikdan qochish
    stats = {"tests": 0, "warned": 0}
    start = time.monotonic()
    async with bot_session() as bot:
        for t in due:
            if time.monotonic() - start > budget_s:
                unfinished = True
                break
            if not await repo.claim_missed_notice(t["id"]):   # boshqa nusxa allaqachon oldi
                continue
            group, subs = await asyncio.gather(repo.get_group(t["group_id"]), repo.list_test_submissions(t["id"]))
            if not group or group.get("is_archived"):
                continue
            solved = {int(s["student_id"]) for s in subs}
            dl = t["deadline"]
            missing: list[tuple[int, str]] = []
            for uid_s, m in (group.get("members") or {}).items():
                uid = int(uid_s)
                joined = m.get("joined_at")
                if uid == t["owner_id"] or uid in solved or (joined and joined > dl):
                    continue   # ustoz, topshirgan yoki muddatdan keyin qo'shilgan o'quvchi
                missing.append((uid, m.get("name") or ""))
            late_ok = bool(t.get("accept_late"))
            ranked = rank(subs)
            n_members = len([1 for u in (group.get("members") or {}) if int(u) != t["owner_id"]])
            missing_ids = {u for u, _ in missing}
            recipients = [int(u) for u in (group.get("members") or {})
                          if int(u) != t["owner_id"] and (int(u) in solved or int(u) in missing_ids)]
            sent = 0
            for uid in recipients:   # topshirganga ham, topshirmaganga ham — o'rni/bajarmaganligi + hamma bajarmaganlar
                text = student_deadline_text(t, group, n_members, ranked, missing, uid, late_ok, close_at(t))
                kb = webapp_kb("📱 Hozir topshirish", f"solve/{t['code']}") if (late_ok and uid in missing_ids) else None
                # katta guruhda reyting bitta xabarga (4096) sig'maydi — qatorlar bo'yicha bo'laklaymiz
                sent += await send_chunks(bot, uid, texts.chunk(text.split("\n")), reply_markup=kb)
                await asyncio.sleep(BROADCAST_DELAY)
            if missing:
                teacher = await repo.get_user(t["owner_id"])
                if teacher and (teacher.get("settings") or {}).get("notify", True):
                    await send_safe(bot, t["owner_id"], teacher_summary(
                        t, group, sorted((n for _, n in missing), key=str.lower), len(group.get("members") or {})))
            await repo.update_test(t["id"], {"missed_count": len(missing)})
            stats["tests"] += 1
            stats["warned"] += sent
            log.info("missed-deadline %s: warned %s/%s", t["id"], sent, len(missing))
    if unfinished:
        _swept_until = prev_swept   # hammasi ulgurilmadi — keyingi safar shu oraliqdan davom etamiz
    return stats


SILENT_AFTER = timedelta(days=5)       # muddatidan 5 kundan ortiq o'tgan test jimgina yopiladi (eski natijalar xabari yuborilmaydi)
CLOSE_BUDGET_S = 40
_last_close = 0.0


async def close_expired_tests(bot, *, require_notified: bool = False, min_interval_s: float = 0,
                              budget_s: float = CLOSE_BUDGET_S) -> list[str]:
    """Muddati o'tgan faol testlarni O'ZI yakunlaydi (natija + guruh reytingi o'quvchilarga ketadi) va to'xtab qolgan xabarlarni davom ettiradi.
    require_notified — guruh testida «muddat o'tdi» ogohlantirishi avval yuborilgan bo'lsa yopadi (warm yo'li)."""
    global _last_close
    if min_interval_s and time.monotonic() - _last_close < min_interval_s:
        return []
    _last_close = time.monotonic()
    from src.services.alerts import alert_admin
    from src.services.test_flow import finish_test, run_broadcast
    now = repo.now()
    start, done = time.monotonic(), []
    for t in await repo.list_expired_active(now):
        if time.monotonic() - start > budget_s:
            break
        end = close_at(t)   # kechikishga ruxsatli test: muddatdan keyin qabul qilish tugagach yopiladi
        if end is None or end > now:
            continue
        if require_notified and t.get("group_id") and not t.get("missed_notified"):
            continue
        try:   # bitta test xatosi qolganlarini yopishga to'sqinlik qilmasin
            if end < now - SILENT_AFTER:
                await repo.update_test(t["id"], {"status": "finished", "finished_at": now,
                                                 "broadcast": {"status": "done", "cursor": 0, "total": 0}})
            else:
                await finish_test(bot, t, max(1.0, budget_s - (time.monotonic() - start)))
            done.append(t["code"])
        except Exception as e:  # noqa: BLE001
            log.exception("auto-finish %s failed", t.get("id"))
            await alert_admin(bot, f"testni avto-yakunlash #{t.get('code')}", e)
    for t in await repo.list_partial_broadcasts():
        if time.monotonic() - start > budget_s:
            break
        try:
            await run_broadcast(bot, t, max(1.0, budget_s - (time.monotonic() - start)))
        except Exception as e:  # noqa: BLE001
            log.exception("resume broadcast %s failed", t.get("id"))
            await alert_admin(bot, f"xabarni davom ettirish #{t.get('code')}", e)
    return done


# ───────────── muddatdan OLDIN eslatma: topshirmaganlarga «Hozir ishlash» tugmali xabar ─────────────
REMIND_STAGES = ((1, "remind_1h"), (3, "remind_3h"))   # (soat, belgi) — yaqini birinchi tekshiriladi
_last_remind = 0.0


def reminder_text(test: dict, group: dict, hours_left: float) -> str:
    left = f"{int(hours_left * 60)} daqiqa" if hours_left < 1 else f"taxminan {round(hours_left)} soat"
    return "\n".join([
        "⏳ <b>Uyga vazifa muddati yaqinlashmoqda</b>",
        f"<blockquote>📝 {esc(test['title'])} · <code>#{test['code']}</code>\n👥 {esc(group['name'])}\n"
        f"🕒 Muddat: {fmt_dt(test.get('deadline'))} · <b>{left} qoldi</b></blockquote>",
        "Siz bu vazifani <b>hali topshirmagansiz</b>. Hoziroq ishlang 👇",
        f"🔑 Tugma ochilmasa, kodni botga yuboring: <code>{test['code']}</code>",
    ])


async def process_reminders(*, min_interval_s: float = 120, force: bool = False, budget_s: float = BUDGET_S) -> dict:
    """Muddatiga 3 soat va 1 soat qolganda topshirmagan o'quvchilarga eslatma. Bot kech «uyg'ongan» bo'lsa (masalan 40 daqiqa qolganda) —
    faqat eng yaqin bosqich yuboriladi. Test eslatma vaqtidan keyin yaratilgan bo'lsa — o'sha bosqich o'tkazib yuboriladi."""
    global _last_remind
    if not force and time.monotonic() - _last_remind < min_interval_s:
        return {"tests": 0, "reminded": 0, "skipped": True}
    _last_remind = time.monotonic()
    now = repo.now()
    out = {"tests": 0, "reminded": 0}
    upcoming = [t for t in await repo.list_deadline_between(now, now + timedelta(hours=REMIND_STAGES[-1][0]))
                if t.get("status") == "active" and t.get("group_id")]
    if not upcoming:
        return out
    from src.bot.loader import bot_session
    start = time.monotonic()
    async with bot_session() as bot:
        for t in upcoming:
            if time.monotonic() - start > budget_s:   # belgi qo'yilmagan testlar keyingi tekshiruvda davom etadi
                break
            left_h = (t["deadline"] - now).total_seconds() / 3600
            stage = next(((h, f) for h, f in REMIND_STAGES if left_h <= h), None)
            if not stage or t.get(stage[1]):
                continue
            created = t.get("created_at")
            if created and created > t["deadline"] - timedelta(hours=stage[0]):   # test shu bosqich vaqtidan keyin yaratilgan
                await repo.claim_flag(t["id"], stage[1])
                continue
            if not await repo.claim_flag(t["id"], stage[1]):
                continue
            for h, f in REMIND_STAGES:          # yaqinroq bosqich yuborilsa, uzoqrog'i qayta yuborilmasin
                if h >= stage[0]:
                    await repo.claim_flag(t["id"], f)
            group, subs = await asyncio.gather(repo.get_group(t["group_id"]), repo.list_test_submissions(t["id"]))
            if not group or group.get("is_archived"):
                continue
            solved = {int(s["student_id"]) for s in subs}
            text = reminder_text(t, group, left_h)
            kb = webapp_kb("📱 Hozir ishlash", f"solve/{t['code']}")
            sent = 0
            for uid_s, m in (group.get("members") or {}).items():
                uid = int(uid_s)
                if uid == t["owner_id"] or uid in solved:
                    continue
                sent += await send_safe(bot, uid, text, reply_markup=kb)
                await asyncio.sleep(BROADCAST_DELAY)
            out["tests"] += 1
            out["reminded"] += sent
            log.info("reminder %s (%sh): %s sent", t["id"], stage[0], sent)
    return out
