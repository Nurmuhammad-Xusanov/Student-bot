"""Bot xabarlari matnlari (o'zbek lotin). HTML parse_mode."""
from __future__ import annotations

from datetime import datetime
from html import escape as esc

from src.config import get_settings

TG_LIMIT = 3800


def fmt_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return dt.astimezone(get_settings().tz).strftime("%d.%m.%Y %H:%M")


def fmt_num(x: float) -> str:
    return f"{x:g}"


def chunk(lines: list[str], limit: int = TG_LIMIT) -> list[str]:
    """Qatorlarni Telegram limitiga sig'adigan bo'laklarga ajratish."""
    out, cur = [], ""
    for line in lines:
        if cur and len(cur) + len(line) + 1 > limit:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    if cur:
        out.append(cur)
    return out or [""]


def score_str(sub: dict) -> str:
    bonus = sub.get("bonus") or 0
    extra = f" (+{fmt_num(bonus)} bonus)" if bonus > 0 else f" ({fmt_num(bonus)} ball)" if bonus < 0 else ""
    return f"{sub['correct']}/{sub['total']}{extra} — {fmt_num(sub['percent'])}%"


def answer_label(qtype: str, value: str | None) -> str:
    if not value:
        return "—"
    return value.upper() if qtype == "c" else value


def test_card(test: dict, group: dict | None) -> str:
    s = get_settings()
    st = test.get("stats") or {}
    n = st.get("submissions", 0)
    avg = f" · o'rtacha {st.get('sum_percent', 0) / n:.1f}%" if n else ""
    qt = test["question_types"]
    lines = [
        f"📝 <b>{esc(test['title'])}</b>",
        f"🔢 Kod: <code>{test['code']}</code>",
        f"❓ Savollar: {len(qt)} (variantli: {qt.count('c')}, ochiq: {qt.count('o')})",
        f"👥 Guruh: {esc(group['name'])}" if group else "🌐 Ochiq test (kodni bilgan har kim yechadi)",
        f"🕒 Tugash vaqti: {fmt_dt(test.get('deadline')) if test.get('deadline') else 'belgilanmagan'}",
        f"📊 Yechganlar: {n}{avg}",
        "Holat: " + ("🟢 Faol" if test["status"] == "active" else "🔴 Yakunlangan"),
        "",
        f"🔗 Havola: {s.bot_link(f't_{test['code']}')}",
    ]
    if "o" not in qt:
        lines.append(f"✍️ Matn bilan javob: <code>{test['code']}*abcd...</code>")
    return "\n".join(lines)


def student_result(test: dict, sub: dict) -> str:
    lines = [
        "✅ <b>Javobingiz qabul qilindi!</b>",
        "",
        f"📝 Test: <b>{esc(test['title'])}</b>",
        f"🔢 Kod: <code>{test['code']}</code>",
        f"🎯 Natija: <b>{score_str(sub)}</b>",
    ]
    if sub.get("is_late"):
        lines.append("⏰ Kechikib topshirildi")
    if test.get("show_mistakes") and sub["wrong"]:
        lines += ["", "🔠 <b>Kalitlardagi xatoliklarim</b> 🔠"]
        qt = test["question_types"]
        for n in sub["wrong"][:150]:
            given = sub["answers"].get(str(n))
            lines.append(f"{n}. " + (f"siz: {esc(answer_label(qt[n - 1], given))} ❌" if given else "javob berilmagan ⚪️"))
        if len(sub["wrong"]) > 150:
            lines.append(f"... va yana {len(sub['wrong']) - 150} ta")
        if test.get("reveal_key"):
            lines += ["", "🔑 To'g'ri javoblar test yakunlanganda yuboriladi."]
    elif test.get("show_mistakes"):
        lines += ["", "🏆 Barcha javoblar to'g'ri!"]
    return "\n".join(lines)


def teacher_notify(test: dict, sub: dict, group: dict | None) -> str:
    n = (test.get("stats") or {}).get("submissions", 0) + 1
    of = f"/{group.get('member_count', 0)}" if group else ""
    lines = [
        f"🔔 <b>{esc(sub['student_name'])}</b> testni yechdi",
        f"📝 {esc(test['title'])} (#{test['code']})" + (f" · {esc(group['name'])}" if group else ""),
        f"🎯 {score_str(sub)}   ·   Yechganlar: {n}{of}",
    ]
    if sub.get("is_late"):
        lines.append("⏰ Kechikib topshirildi")
    return "\n".join(lines)


def ranking_lines(test: dict, ranked: list[tuple[int, dict]], title: str = "📊 Natijalar") -> list[str]:
    lines = [f"{title}: <b>{esc(test['title'])}</b> (#{test['code']})", f"Yechganlar: {len(ranked)}", ""]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    for place, s in ranked:
        late = " ⏰" if s.get("is_late") else ""
        lines.append(f"{medals.get(place, f'{place}.')} {esc(s['student_name'])} — {score_str(s)}{late}")
    if not ranked:
        lines.append("Hali hech kim yechmagan.")
    return lines


def mistakes_lines(test: dict, subs: list[dict]) -> list[str]:
    total = len(test["question_types"])
    n = len(subs)
    lines = [f"✅ <b>Xatolar tahlili</b>: {esc(test['title'])} (#{test['code']})", ""]
    if not n:
        return lines + ["Hali hech kim yechmagan."]
    miss = [0] * (total + 1)
    for s in subs:
        for q in s["wrong"]:
            miss[q] += 1
    hardest = sorted(range(1, total + 1), key=lambda q: -miss[q])[:15]
    lines.append("📉 <b>Eng ko'p xato qilingan savollar:</b>")
    for q in hardest:
        if miss[q]:
            lines.append(f"{q}-savol — {miss[q]}/{n} ({miss[q] * 100 // n}%)")
    lines += ["", "👤 <b>O'quvchilar xatolari:</b>"]
    for s in sorted(subs, key=lambda x: x["student_name"]):
        w = s["wrong"]
        shown = ", ".join(map(str, w[:40])) + (" ..." if len(w) > 40 else "")
        lines.append(f"• {esc(s['student_name'])}: {shown or 'xatosiz 🏆'}")
    return lines


def key_lines(test: dict, key: dict[str, list[str]]) -> list[str]:
    qt = test["question_types"]
    lines = [f"🔑 <b>To'g'ri javoblar</b>: {esc(test['title'])} (#{test['code']})", ""]
    for n in range(1, len(qt) + 1):
        vals = key.get(str(n), [])
        lines.append(f"{n}. " + (vals[0].upper() if qt[n - 1] == "c" and vals else esc(" | ".join(vals))))
    return lines


def final_student_lines(test: dict, sub: dict, place: int, n: int, key: dict | None) -> list[str]:
    lines = [
        "🏁 <b>Test yakunlandi!</b>",
        "",
        f"📝 {esc(test['title'])} (#{test['code']})",
        f"🎯 Yakuniy ball: <b>{score_str(sub)}</b>",
        f"🏆 O'rningiz: <b>{place}</b> / {n}",
    ]
    if key is not None:
        qt = test["question_types"]
        lines += ["", "🔑 <b>To'g'ri javoblar va xatolaringiz:</b>"]
        wrong = set(sub["wrong"])
        for q in range(1, len(qt) + 1):
            vals = key.get(str(q), [])
            right = vals[0].upper() if qt[q - 1] == "c" and vals else " | ".join(vals)
            if q in wrong:
                given = answer_label(qt[q - 1], sub["answers"].get(str(q)))
                lines.append(f"{q}. ❌ siz: {esc(given)} → to'g'ri: <b>{esc(right)}</b>")
            else:
                lines.append(f"{q}. ✅ {esc(right)}")
    return lines
