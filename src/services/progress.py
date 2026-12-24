"""O'quvchilar taraqqiyoti: ketma-ket vazifa (streak), oylik reyting, nishonlar va «xavfdagi» o'quvchilar.
Hammasi guruh jurnali (matritsa) dan hisoblanadi; talabalar ochganda Firestore'ni qiynamaslik uchun guruh bo'yicha 10 daqiqa keshlanadi."""
from __future__ import annotations

import time
from datetime import datetime

from src.config import get_settings
from src.db import repo
from src.services import matrix as mx

CACHE_TTL_S = 600
RISK_MIN_MISSED = 2          # ketma-ket shuncha vazifani bajarmagan o'quvchi «xavfda» hisoblanadi
STREAK_BADGES = ((10, "🔥 10 ta ketma-ket"), (5, "🔥 5 ta ketma-ket"), (3, "🔥 3 ta ketma-ket"))
_CACHE: dict[str, tuple[float, dict]] = {}


def _hw_sorted(m: dict) -> list[dict]:
    """Uyga vazifalar — eng yangisi birinchi (muddati yoki yaratilgan vaqti bo'yicha)."""
    hw = [t for t in m["tests"] if t.get("homework")]
    return sorted(hw, key=lambda t: t.get("deadline") or t.get("created_at") or "", reverse=True)


def streak_of(student: dict, hw_desc: list[dict]) -> int:
    """Eng yangi vazifalardan boshlab ketma-ket O'Z VAQTIDA topshirilganlar soni (kechikkan yoki bajarilmagan — to'xtatadi)."""
    n = 0
    for t in hw_desc:
        c = student["cells"].get(t["id"]) or {}
        st = c.get("status")
        if st in ("pending", "na", None):
            continue                      # hali muddati o'tmagan yoki guruhga qo'shilishdan oldingi — hisobga olinmaydi
        if st == "done" and not c.get("late"):
            n += 1
            continue
        break
    return n


def missed_in_row(student: dict, hw_desc: list[dict]) -> int:
    n = 0
    for t in hw_desc:
        st = (student["cells"].get(t["id"]) or {}).get("status")
        if st in ("pending", "na", None):
            continue
        if st == "missing":
            n += 1
            continue
        break
    return n


def month_board(m: dict, hw_desc: list[dict], now: datetime) -> list[dict]:
    """Joriy oy (Toshkent vaqti) uchun: o'sha oydagi vazifalar bo'yicha o'rtacha natija; ko'p vazifa — yuqori."""
    tz = get_settings().tz
    local = now.astimezone(tz)
    ids = []
    for t in hw_desc:
        ref = t.get("deadline") or t.get("created_at")
        if not ref:
            continue
        d = datetime.fromisoformat(ref).astimezone(tz) if isinstance(ref, str) else ref.astimezone(tz)
        if (d.year, d.month) == (local.year, local.month):
            ids.append(t["id"])
    rows = []
    for s in m["students"]:
        ps = [s["cells"][i]["percent"] for i in ids if (s["cells"].get(i) or {}).get("status") == "done"]
        if ps:
            rows.append({"id": s["id"], "name": s["name"], "avg": round(sum(ps) / len(ps), 1), "done": len(ps)})
    rows.sort(key=lambda r: (-r["avg"], -r["done"], r["name"].lower()))
    for i, r in enumerate(rows, 1):
        r["place"] = i
    return rows


def badges_of(student: dict, streak: int, place: int | None, board_n: int, hw_desc: list[dict], month_ids_hundred: bool) -> list[str]:
    out = [label for need, label in STREAK_BADGES if streak >= need][:1]
    if month_ids_hundred:
        out.append("💯 100% natija")
    if place and board_n >= 3 and place <= 3:
        out.append({1: "🥇", 2: "🥈", 3: "🥉"}[place] + " Oy yetakchisi")
    return out


def week_stats(m: dict, hw_desc: list[dict], now: datetime) -> dict:
    """So'nggi 7 kun ichida muddati o'tgan (yoki berilgan) uyga vazifalar: nechta, bajarilish %, o'rtacha natija."""
    from datetime import timedelta
    ids = []
    for t in hw_desc:
        ref = t.get("deadline") or t.get("created_at")
        if not ref:
            continue
        d = datetime.fromisoformat(ref) if isinstance(ref, str) else ref
        if timedelta(0) <= now - d <= timedelta(days=7):
            ids.append(t["id"])
    done = total = 0
    percents: list[float] = []
    for s in m["students"]:
        for i in ids:
            c = s["cells"].get(i) or {}
            if c.get("status") in ("done", "missing"):
                total += 1
                if c["status"] == "done":
                    done += 1
                    percents.append(c["percent"])
    return {"tests": len(ids), "completion": round(done / total * 100) if total else None,
            "avg": round(sum(percents) / len(percents), 1) if percents else None}


async def group_progress(group: dict) -> dict:
    """Guruh bo'yicha hammasi: {gid, board:[...], members:{uid:{streak, place, avg, badges}}, at_risk:[...]} (10 daqiqa keshlanadi)."""
    hit = _CACHE.get(group["id"])
    if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
        return hit[1]
    m = await mx.build_matrix(group)
    now = repo.now()
    hw = _hw_sorted(m)
    board = month_board(m, hw, now)
    by_id = {r["id"]: r for r in board}
    members, risk = {}, []
    for s in m["students"]:
        sk, miss = streak_of(s, hw), missed_in_row(s, hw)
        r = by_id.get(s["id"])
        hundred = any((c or {}).get("status") == "done" and c.get("percent", 0) >= 100 for c in s["cells"].values())
        members[s["id"]] = {"streak": sk, "place": r["place"] if r else None, "avg": r["avg"] if r else None,
                            "badges": badges_of(s, sk, r["place"] if r else None, len(board), hw, hundred)}
        if miss >= RISK_MIN_MISSED:
            risk.append({"id": s["id"], "name": s["name"], "missed": miss})
    risk.sort(key=lambda x: (-x["missed"], x["name"].lower()))
    out = {"gid": group["id"], "name": group["name"], "board": board, "members": members, "at_risk": risk,
           "n": len(m["students"]), "homework": len(hw), "week": week_stats(m, hw, now)}
    if len(_CACHE) > 100:
        _CACHE.clear()
    _CACHE[group["id"]] = (time.monotonic(), out)
    return out


# ───────────── haftalik xulosa (ustozga) ─────────────

def digest_text(groups: list[dict], now: datetime) -> str | None:
    """Ustozning guruhlari bo'yicha haftalik xulosa; vazifa ham, xavfdagi ham yo'q bo'lsa — None (bo'sh xabar yuborilmaydi)."""
    from datetime import timedelta
    from html import escape as esc
    tz = get_settings().tz
    a, b = (now - timedelta(days=7)).astimezone(tz), now.astimezone(tz)
    blocks = []
    for p in groups:
        if not p["n"]:
            continue
        w = p["week"]
        if not w["tests"] and not p["at_risk"]:
            continue
        lines = [f"👥 <b>{esc(p['name'])}</b> · {p['n']} ta o'quvchi"]
        if w["tests"]:
            lines.append(f"• Vazifalar: <b>{w['tests']} ta</b> · bajarilish <b>{w['completion']}%</b>" + (f" · o'rtacha <b>{w['avg']:g}%</b>" if w["avg"] is not None else ""))
        top = [r for r in p["board"][:3]]
        if top:
            lines.append("• 🏆 Oy reytingi: " + ", ".join(f"{esc(r['name'])} ({r['avg']:g}%)" for r in top))
        if p["at_risk"]:
            lines.append(f"• ⚠️ <b>Xavfda</b> ({RISK_MIN_MISSED}+ ketma-ket bajarmagan): " + ", ".join(
                f"{esc(r['name'])} ({r['missed']})" for r in p["at_risk"][:8]) + (f" … +{len(p['at_risk']) - 8}" if len(p["at_risk"]) > 8 else ""))
        blocks.append("\n".join(lines))
    if not blocks:
        return None
    return f"📅 <b>Haftalik xulosa</b> ({a.strftime('%d.%m')} – {b.strftime('%d.%m')})\n\n" + "\n\n".join(blocks)


async def process_weekly_digest(*, force: bool = False) -> int:
    """Har dushanba 08:00 dan keyin (birinchi imkoniyatda) har bir ustozga 1 marta haftalik xulosa. Yuborilganlar soni."""
    from src.bot.loader import bot_session
    from src.services.messaging import send_chunks
    from src.services.texts import chunk
    tz = get_settings().tz
    now = repo.now()
    local = now.astimezone(tz)
    if not force and local.weekday() == 0 and local.hour < 8:
        return 0       # dushanba 08:00 gacha yuborilmaydi; keyin butun hafta davomida (bot kech uyg'ongan bo'lsa ham) — haftasiga 1 marta
    wk = f"{local.isocalendar().year}-W{local.isocalendar().week:02d}"
    sent = 0
    teachers = await repo.list_teachers()
    sa = get_settings().super_admin_id
    if sa and not any(int(t["id"]) == sa for t in teachers):
        if admin := await repo.get_user(sa):
            teachers.append(admin)
    async with bot_session() as bot:
        for tch in teachers:
            if (tch.get("settings") or {}).get("notify", True) is False or tch.get("digest_week") == wk:
                continue
            if not await repo.claim_user_week(tch["id"], wk):
                continue
            groups = [g for g in await repo.list_owner_groups(int(tch["id"])) if g.get("member_count", 0) > 0]
            text = digest_text([await group_progress(g) for g in groups], now) if groups else None
            if text:
                sent += await send_chunks(bot, int(tch["id"]), chunk(text.split("\n")))
    return sent
