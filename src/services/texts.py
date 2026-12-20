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


def qblock(lines: list[str], per: int = 15, expandable: bool = False) -> list[str]:
    """Ro'yxatni <blockquote> bloklariga o'raydi. HAR BIR blok bitta bo'linmas "qator" — chunk() uni o'rtasidan
    kesmaydi, shuning uchun ochilgan teg har doim yopiladi (aks holda Telegram xabarni rad etadi)."""
    tag = "<blockquote expandable>" if expandable else "<blockquote>"
    out, cur, size = [], [], 0
    for line in lines:
        if cur and (len(cur) >= per or size + len(line) + 1 > TG_LIMIT - 200):
            out.append(f"{tag}{chr(10).join(cur)}</blockquote>")
            cur, size = [], 0
        cur.append(line[:TG_LIMIT - 300])   # bitta qator ham limitdan oshmasin
        size += len(line) + 1
    if cur:
        out.append(f"{tag}{chr(10).join(cur)}</blockquote>")
    return out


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
    where = f"👥 {esc(group['name'])}" if group else "🌐 Ochiq test — kodni bilgan har kim yechadi"
    dl = f"🕒 Muddat: {fmt_dt(test['deadline'])}" if test.get("deadline") else "🕒 Muddat: belgilanmagan"
    lines = [
        f"📝 <b>{esc(test['title'])}</b>",
        "<blockquote>"
        f"🔢 Kod: <code>{test['code']}</code>\n"
        f"❓ {len(qt)} savol (variantli {qt.count('c')}, ochiq {qt.count('o')})\n"
        f"{where}\n{dl}\n"
        + (f"🔁 Urinishlar: {test['max_attempts']} marta\n" if int(test.get("max_attempts") or 1) > 1 else "") +
        f"📊 Yechganlar: {n}{avg}"
        "</blockquote>",
        ("🟢 <b>Faol</b>" if test["status"] == "active" else "🔴 <b>Yakunlangan</b>"),
        "",
        f"🔗 {s.bot_link('t_' + str(test['code']))}",
    ]
    if "o" not in qt:
        lines.append(f"✍️ Matn bilan javob: <code>{test['code']}*abcd...</code>")
    return "\n".join(lines)


def new_homework(test: dict, group: dict) -> str:
    qt = test["question_types"]
    dl = f"🕒 Muddat: <b>{fmt_dt(test['deadline'])}</b>" if test.get("deadline") else "🕒 Muddat: belgilanmagan"
    return "\n".join([
        "📚 <b>Yangi uyga vazifa!</b>",
        "<blockquote>"
        f"📝 {esc(test['title'])}\n"
        f"👥 {esc(group['name'])}\n"
        f"❓ {len(qt)} savol\n{dl}\n"
        f"🔢 Kod: <code>{test['code']}</code>"
        "</blockquote>",
        "Pastdagi tugma orqali hoziroq yeching 👇",
        f"\n🔑 Tugma ochilmasa, shu kodni botga yuboring: <code>{test['code']}</code>",
    ])


def attempt_lines(test: dict, sub: dict) -> list[str]:
    """Urinishlar haqida: nechanchi urinish, eng yaxshi natija, yana nechta urinish qoldi."""
    mx = int(sub.get("max_attempts") or test.get("max_attempts") or 1)
    if mx <= 1:
        return []
    no = int(sub.get("attempt_no", 1))
    out = [f"🔁 Urinish: <b>{no}/{mx}</b>"]
    if no > 1:
        out.append(f"🏅 Eng yaxshi natija: <b>{fmt_num(sub.get('best_percent', sub['percent']))}%</b>")
    left = mx - no
    out.append(f"♻️ Yana <b>{left} ta</b> urinish qoldi — kod: <code>{test['code']}</code>" if left
               else "🔒 Urinishlar tugadi — eng yaxshi natijangiz hisobga olinadi.")
    return out


def student_result(test: dict, sub: dict) -> str:
    lines = [
        "✅ <b>Javobingiz qabul qilindi</b>",
        "",
        f"📝 <b>{esc(test['title'])}</b> · <code>#{test['code']}</code>",
        f"🎯 Natija: <b>{score_str(sub)}</b>",
        *attempt_lines(test, sub),
    ]
    if sub.get("is_late"):
        lines.append("⏰ Kechikib topshirildi")
    if test.get("show_mistakes") and sub["wrong"]:
        qt = test["question_types"]
        items = []
        for n in sub["wrong"][:60]:
            given = sub["answers"].get(str(n))
            items.append(f"{n}. " + (f"siz: {esc(answer_label(qt[n - 1], given))} ❌" if given else "javob berilmagan ⚪️"))
        if len(sub["wrong"]) > 60:
            items.append(f"… va yana {len(sub['wrong']) - 60} ta (to'liq ro'yxat Mini App'da)")
        lines += ["", "🔠 <b>Kalitlardagi xatoliklarim</b> 🔠", *qblock(items, per=60, expandable=True)]
        if test.get("reveal_key"):
            lines += ["", "<i>🔑 To'g'ri javoblar test yakunlanganda yuboriladi.</i>"]
    elif test.get("show_mistakes"):
        lines += ["", "🏆 <b>Barcha javoblar to'g'ri!</b>"]
    return "\n".join(lines)


def teacher_notify(test: dict, sub: dict, group: dict | None) -> str:
    n = (test.get("stats") or {}).get("submissions", 0) + 1
    of = f"/{group.get('member_count', 0)}" if group else ""
    where = f" · {esc(group['name'])}" if group else ""
    retry = int(sub.get("attempt_no", 1)) > 1
    extra = (f"\n🔁 Urinish: {sub['attempt_no']}/{sub.get('max_attempts', 1)} · eng yaxshi: "
             f"{fmt_num(sub.get('best_percent', sub['percent']))}%") if retry else ""
    lines = [
        f"🔔 <b>{esc(sub['student_name'])}</b> testni {'qayta ' if retry else ''}yechdi",
        f"<blockquote>📝 {esc(test['title'])} · <code>#{test['code']}</code>{where}\n"
        f"🎯 <b>{score_str(sub)}</b>{extra}" + ("" if retry else f"\nYechganlar: {n}{of}") + "</blockquote>",
    ]
    if sub.get("is_late"):
        lines.append("⏰ Kechikib topshirildi")
    if int(sub.get("away_count") or 0) >= 1:
        lines.append(f"👀 Test paytida ilovadan <b>{sub['away_count']} marta</b> chiqdi (jami {int(sub.get('away_s') or 0)} soniya)")
    return "\n".join(lines)


def ranking_lines(test: dict, ranked: list[tuple[int, dict]], title: str = "📊 Natijalar") -> list[str]:
    head = [f"{title}: <b>{esc(test['title'])}</b> · <code>#{test['code']}</code>", f"Yechganlar: <b>{len(ranked)}</b>", ""]
    if not ranked:
        return head + ["Hali hech kim yechmagan."]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    rows = [f"{medals.get(place, f'{place}.')} {esc(s['student_name'])} — {score_str(s)}{' ⏰' if s.get('is_late') else ''}"
            for place, s in ranked]
    return head + qblock(rows, per=15)


def hardest_block(test: dict, subs: list[dict], content: list[dict] | None = None, threshold: float = 0.4, min_solvers: int = 3) -> list[str]:
    """Ustoz uchun avtomatik xulosa: o'quvchilarning kamida 40% xato qilgan eng qiyin savollar (ko'pi bilan 3 ta) va takrorlash tavsiyasi."""
    n = len(subs)
    if n < min_solvers:
        return []
    miss: dict[int, int] = {}
    for s in subs:
        for q in s.get("wrong") or []:
            miss[q] = miss.get(q, 0) + 1
    hard = sorted(((q, c) for q, c in miss.items() if c / n >= threshold), key=lambda x: (-x[1], x[0]))[:3]
    if not hard:
        return ["", "✅ <b>Qiyin savollar yo'q</b> — hech bir savolda 40% dan ko'p xato bo'lmagan. Mavzu yaxshi o'zlashtirilgan."]
    by_num = {q.get("num"): q for q in (content or [])}
    lines = ["", "🎯 <b>Eng qiyin savollar</b>"]
    for q, c in hard:
        snip = " ".join(str((by_num.get(q) or {}).get("text") or "").replace("$", "").split())[:60]
        lines.append(f"• <b>{q}-savol</b> — {c}/{n} o'quvchi xato ({round(c / n * 100)}%)" + (f": <i>{esc(snip)}</i>" if snip else ""))
    nums = ", ".join(str(q) for q, _ in hard)
    lines.append(f"💡 <b>{nums}-savollar mavzusini</b> sinfda qayta tushuntirish yoki takrorlash tavsiya etiladi.")
    return lines


def mistakes_lines(test: dict, subs: list[dict]) -> list[str]:
    total = len(test["question_types"])
    n = len(subs)
    head = [f"✅ <b>Xatolar tahlili</b>: {esc(test['title'])} · <code>#{test['code']}</code>", ""]
    if not n:
        return head + ["Hali hech kim yechmagan."]
    miss = [0] * (total + 1)
    for s in subs:
        for q in s["wrong"]:
            miss[q] += 1
    hardest = [q for q in sorted(range(1, total + 1), key=lambda q: -miss[q])[:15] if miss[q]]
    out = head + ["📉 <b>Eng ko'p xato qilingan savollar</b>"]
    out += qblock([f"{q}-savol — {miss[q]}/{n} ({miss[q] * 100 // n}%)" for q in hardest] or ["Hamma savol to'g'ri yechilgan 🏆"], per=15)
    rows = []
    for s in sorted(subs, key=lambda x: x["student_name"]):
        w = s["wrong"]
        shown = ", ".join(map(str, w[:40])) + (" …" if len(w) > 40 else "")
        rows.append(f"{esc(s['student_name'])}: {shown or 'xatosiz 🏆'}")
    return out + ["", "👤 <b>O'quvchilar xatolari</b>", *qblock(rows, per=12, expandable=True)]


def key_lines(test: dict, key: dict[str, list[str]]) -> list[str]:
    qt = test["question_types"]
    rows = []
    for n in range(1, len(qt) + 1):
        vals = key.get(str(n), [])
        rows.append(f"{n}. " + (vals[0].upper() if qt[n - 1] == "c" and vals else esc(" | ".join(vals))))
    return [f"🔑 <b>To'g'ri javoblar</b>: {esc(test['title'])} · <code>#{test['code']}</code>", "", *qblock(rows, per=25, expandable=True)]


def short_name(name: str) -> str:
    """Boshqa o'quvchilarning ismi xabarda qisqartiriladi: «Familiya I.»"""
    p = (name or "").split()
    return f"{p[0]} {p[1][0]}." if len(p) > 1 else (name or "Nomsiz")


def ranking_block(ranked: list[tuple[int, dict]], me_id: int | None = None) -> list[str]:
    """Guruh reytingi: HAMMA o'quvchi (o'zi ajratilgan). Xabar Telegram limitiga sig'masa, send_chunks uni bo'laklarga ajratadi;
    faqat 120 tadan ko'p bo'lsagina o'rtasi qisqartiriladi."""
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}

    def line(pl: int, s: dict) -> str:
        me = me_id is not None and s["student_id"] == me_id
        txt = f"{medals.get(pl, str(pl) + '.')} {'▶ ' if me else ''}{esc(short_name(s['student_name']))} — {fmt_num(s['percent'])}%"
        return f"<b>{txt}</b>" if me else txt

    rows = [line(pl, s) for pl, s in ranked]
    if len(rows) > 120:
        mine = next((r for r, (_, s) in zip(rows, ranked) if me_id is not None and s["student_id"] == me_id), None)
        keep = rows[:60]
        if mine and mine not in keep and mine not in rows[-20:]:
            keep += ["…", mine]
        rows = keep + ["…"] + rows[-20:]
    return rows


def nonsolver_block(non_solvers: list[tuple[int, str]], me_id: int | None = None) -> list[str]:
    """Bajarmaganlar — qizil belgi bilan, hammaga ko'rinadi."""
    if not non_solvers:
        return []
    lines = ["", f"🔴 <b>BAJARMAGANLAR ({len(non_solvers)})</b>"]
    for uid, name in sorted(non_solvers, key=lambda x: x[1].lower())[:40]:
        txt = f"🔴 {'▶ ' if uid == me_id else ''}{esc(short_name(name))} — BAJARMADI"
        lines.append(f"<b>{txt}</b>" if uid == me_id else txt)
    if len(non_solvers) > 40:
        lines.append(f"… va yana {len(non_solvers) - 40} ta")
    return lines


def final_nonsolver_lines(test: dict, n_members: int, ranked: list[tuple[int, dict]], non_solvers: list[tuple[int, str]],
                          me_id: int, group_name: str = "") -> list[str]:
    """Testni umuman topshirmagan o'quvchiga yakuniy xabar: qizil «BAJARMADINGIZ» + hamma natija va bajarmaganlar."""
    lines = [
        "🏁 <b>Test yakunlandi</b>",
        f"<blockquote>📝 {esc(test['title'])} (#{test['code']})"
        + (f"\n👥 {esc(group_name)} · {n_members} ta o'quvchi" if group_name else "") + "</blockquote>",
        "🔴 <b>SIZ BU TESTNI BAJARMADINGIZ</b> — natijangiz <b>0</b>.",
        "Uyga vazifani o'z vaqtida topshirish — sizning mas'uliyatingiz. Ustozingiz bu haqda xabardor.",
    ]
    if ranked:
        lines += ["", "📊 <b>Topshirganlar</b> <i>(eng yaxshi natija bo'yicha)</i>", *ranking_block(ranked, me_id)]
    return lines + nonsolver_block(non_solvers, me_id)


def final_student_lines(test: dict, sub: dict, place: int, n: int, key: dict | None,
                        ranked: list[tuple[int, dict]] | None = None, group_name: str = "",
                        non_solvers: list[tuple[int, str]] | None = None) -> list[str]:
    """Test yakunlanganda o'quvchiga: eng yaxshi natijasi, o'rni, butun guruh reytingi (+ kalit bo'lsa to'g'ri javoblar)."""
    avg = (sum(s["percent"] for _, s in ranked) / len(ranked)) if ranked else 0
    tries = int(sub.get("attempts_used") or 1)
    lines = [
        "🏁 <b>Test yakunlandi!</b>",
        f"<blockquote>📝 {esc(test['title'])} (#{test['code']})"
        + (f"\n👥 {esc(group_name)} · {n} ta o'quvchi" if group_name else "") + "</blockquote>",
        f"🎯 Eng yaxshi natijangiz: <b>{score_str(sub)}</b>" + (f" ({tries} urinish)" if tries > 1 else ""),
        f"🏆 O'rningiz: <b>{place}</b> / {n}" + (f" · guruh o'rtachasi {avg:.1f}%" if ranked else ""),
    ]
    if ranked:
        lines += ["", "📊 <b>Guruh natijalari</b> <i>(har kimning eng yaxshi urinishi)</i>", *ranking_block(ranked, sub["student_id"])]
    lines += nonsolver_block(non_solvers or [], sub["student_id"])
    if key is not None:
        qt = test["question_types"]
        wrong = set(sub["wrong"])
        rows = []
        for q in range(1, len(qt) + 1):
            vals = key.get(str(q), [])
            right = vals[0].upper() if qt[q - 1] == "c" and vals else " | ".join(vals)
            if q in wrong:
                given = answer_label(qt[q - 1], sub["answers"].get(str(q)))
                rows.append(f"{q}. ❌ siz: {esc(given)} → to'g'ri: <b>{esc(right)}</b>")
            else:
                rows.append(f"{q}. ✅ {esc(right)}")
        lines += ["", "🔑 <b>To'g'ri javoblar va xatolaringiz</b>", *qblock(rows, per=25, expandable=True)]
    return lines
