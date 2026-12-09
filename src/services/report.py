"""Test natijalari hisoboti (PDF): umumiy ko'rsatkichlar, taqsimot, eng yaxshi uchtalik va barcha natijalar jadvali.
Ranglar — Ibratli Study brendi (to'q bordo, laym-yashil, oltin). Faqat reportlab (sof Python) — Vercel'da ishlaydi."""
from __future__ import annotations

import io
import statistics
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from src.core.grading import rank

ASSETS = Path(__file__).resolve().parent.parent / "assets"
BURG_D, BURG = HexColor("#2E0509"), HexColor("#5A0A10")
GOLD, LIME, GREEN = HexColor("#E8B729"), HexColor("#8FD23A"), HexColor("#5FA21F")
ORANGE, RED, SILVER, BRONZE = HexColor("#E07A1F"), HexColor("#C8323C"), HexColor("#A9A9B3"), HexColor("#C07A3C")
INK, MUTED, LINE, PAPER = HexColor("#2A080C"), HexColor("#7A6258"), HexColor("#EADCC8"), HexColor("#FFFBF4")
ROW_ALT, TOP_TINT = HexColor("#FBF4E8"), (HexColor("#FFF1C9"), HexColor("#EEF0F4"), HexColor("#F8E3D2"))

W, H = A4
MX = 28
ROW_H = 22
_fonts_ready = False


def _fonts() -> None:
    global _fonts_ready
    if not _fonts_ready:
        pdfmetrics.registerFont(TTFont("NS", str(ASSETS / "NotoSans-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("NS-B", str(ASSETS / "NotoSans-Bold.ttf")))
        _fonts_ready = True


def _num(x: float) -> str:
    return f"{x:g}"


def _fit(text: str, font: str, size: float, width: float) -> str:
    text = text or ""
    if pdfmetrics.stringWidth(text, font, size) <= width:
        return text
    while text and pdfmetrics.stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text + "…"


# ───────────────────────────── ma'lumotlar ─────────────────────────────

def build_report(test: dict, group: dict | None, subs: list[dict], *, teacher: str, bot_username: str,
                 tz: ZoneInfo, now: datetime) -> dict:
    ranked = rank(subs)
    rows = []
    for place, s in ranked:
        score = s["correct"] + (s.get("bonus") or 0)
        at = s["submitted_at"].astimezone(tz)
        rows.append({"place": place, "name": s["student_name"], "score": score, "total": s["total"],
                     "percent": s["percent"], "date": at.strftime("%Y.%m.%d"), "time": at.strftime("%H:%M:%S"),
                     "at": at, "late": bool(s.get("is_late"))})
    n = len(rows)
    scores = [r["score"] for r in rows]
    pcts = [r["percent"] for r in rows]
    total = test["question_count"]
    buckets = [("81-100%", 81, 101, GREEN), ("61-80%", 61, 81, LIME), ("41-60%", 41, 61, GOLD),
               ("21-40%", 21, 41, ORANGE), ("0-20%", 0, 21, RED)]
    dist = [{"label": lb, "count": sum(1 for p in pcts if lo <= p < hi), "color": col} for lb, lo, hi, col in buckets]
    best = max(rows, key=lambda r: (r["score"], -r["at"].timestamp())) if rows else None
    worst = min(rows, key=lambda r: (r["score"], r["at"].timestamp())) if rows else None
    ge60 = sum(1 for p in pcts if p >= 60)
    full = sum(1 for p in pcts if p >= 100)
    return {
        "title": test["title"], "code": test["code"], "group": group["name"] if group else None,
        "teacher": teacher, "bot": bot_username, "made_at": now.astimezone(tz), "total": total, "n": n,
        "avg_score": round(sum(scores) / n, 1) if n else 0, "avg_pct": round(sum(pcts) / n, 1) if n else 0,
        "median": round(statistics.median(scores), 1) if n else 0,
        "best": best, "worst": worst, "ge60": ge60, "full": full,
        "first_at": min(r["at"] for r in rows) if rows else None, "last_at": max(r["at"] for r in rows) if rows else None,
        "dist": dist, "top3": rows[:3], "rows": rows,
        "members": len((group or {}).get("members") or {}) if group else None,
    }


# ───────────────────────────── chizish ─────────────────────────────

def _rr(c, x, y, w, h, r, fill=None, stroke=None, sw=1):
    c.saveState()
    if fill is not None:
        c.setFillColor(fill)
    if stroke is not None:
        c.setStrokeColor(stroke); c.setLineWidth(sw)
    c.roundRect(x, y, w, h, r, stroke=1 if stroke is not None else 0, fill=1 if fill is not None else 0)
    c.restoreState()


def _text(c, x, y, s, font="NS", size=10, color=INK, align="l"):
    c.setFont(font, size); c.setFillColor(color)
    {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[align](x, y, s)


def _header(c, r):
    hh = 168
    c.setFillColor(BURG_D); c.rect(0, H - hh, W, hh, stroke=0, fill=1)
    c.saveState()   # yumshoq «yorug'lik» doiralari
    c.setFillColor(Color(0.91, 0.72, 0.16, alpha=0.10)); c.circle(W - 40, H - 10, 120, stroke=0, fill=1)
    c.restoreState()
    c.drawImage(str(ASSETS / "ibratli-logo.png"), MX, H - 62, 40, 40, mask="auto")
    _text(c, MX + 50, H - 38, "IBRATLI STUDY", "NS-B", 11, GOLD)
    _text(c, MX + 50, H - 52, "O'quv markazi", "NS", 8.5, HexColor("#D9B9A8"))
    _text(c, MX, H - 84, "TEST NATIJALARI — REYTING", "NS-B", 9, LIME)
    _text(c, MX, H - 112, _fit(r["title"], "NS-B", 28, W - MX * 2 - 190), "NS-B", 28, white)
    sub = f"Test tuzuvchi: {r['teacher']}" + (f"  |  Guruh: {r['group']}" if r["group"] else "") + f"  |  Bot: @{r['bot']}"
    _text(c, MX, H - 132, _fit(sub, "NS", 9.5, W - MX * 2 - 190), "NS", 9.5, HexColor("#E6CFC2"))
    _text(c, MX, H - 148, f"Hisobot sanasi: {r['made_at']:%Y.%m.%d %H:%M}", "NS", 8.5, HexColor("#C9A99A"))
    # test kodi kartasi
    cw, ch = 150, 70
    _rr(c, W - MX - cw, H - 30 - ch, cw, ch, 14, fill=white)
    _text(c, W - MX - cw / 2, H - 52, "TEST KODI", "NS-B", 8.5, MUTED, "c")
    _text(c, W - MX - cw / 2, H - 86, str(r["code"]), "NS-B", 28, BURG, "c")
    c.setFillColor(GOLD); c.rect(W - MX - cw + 20, H - 94 - 3, cw - 40, 2.5, stroke=0, fill=1)


def _kpis(c, r, top):
    gap, cw, ch = 10, (W - MX * 2 - 30) / 4, 56
    b, wst = r["best"], r["worst"]
    cards = [
        ("QATNASHCHILAR", f"{r['n']} ta", f"{r['members']} a'zodan" if r["members"] else "ochiq test", BURG),
        ("JAMI BALL", f"{r['total']}", "maksimal ball", GOLD),
        ("O'RTACHA BALL", _num(r["avg_score"]), f"{_num(r['avg_pct'])}% o'rtacha foiz", GREEN),
        ("MEDIANA", _num(r["median"]), "o'rtadagi natija", LIME),
        ("ENG YUQORI BALL", _num(b["score"]) if b else "—", b["name"] if b else "", GOLD),
        ("ENG PAST BALL", _num(wst["score"]) if wst else "—", wst["name"] if wst else "", RED),
        ("60% VA UNDAN YUQORI", f"{r['ge60']} ta", f"{round(r['ge60'] / r['n'] * 100) if r['n'] else 0}% qatnashchilar", GREEN),
        ("100% NATIJA", f"{r['full']} ta", f"{round(r['full'] / r['n'] * 100) if r['n'] else 0}% qatnashchilar", ORANGE),
    ]
    for i, (lab, val, sub, col) in enumerate(cards):
        x = MX + (i % 4) * (cw + gap)
        y = top - (i // 4) * (ch + gap) - ch
        _rr(c, x, y, cw, ch, 10, fill=white, stroke=LINE)
        _rr(c, x + 8, y + 10, 3.2, ch - 20, 1.6, fill=col)
        _text(c, x + 18, y + ch - 17, lab, "NS-B", 6.8, MUTED)
        _text(c, x + 18, y + 23, val, "NS-B", 18, INK)
        _text(c, x + 18, y + 9, _fit(sub, "NS", 7.2, cw - 26), "NS", 7.2, MUTED)
    return top - 2 * (ch + gap)


def _charts(c, r, top):
    gw = (W - MX * 2 - 14)
    lw, rw, ch = gw * 0.52, gw * 0.48, 150
    y = top - ch
    # taqsimot
    _rr(c, MX, y, lw, ch, 12, fill=white, stroke=LINE)
    _rr(c, MX + 14, y + ch - 28, 3.5, 14, 1.7, fill=BURG)
    _text(c, MX + 24, y + ch - 26, "Natijalar taqsimoti", "NS-B", 10.5, INK)
    mx = max([d["count"] for d in r["dist"]] + [1])
    for i, d in enumerate(r["dist"]):
        ry = y + ch - 52 - i * 21
        _text(c, MX + 14, ry, d["label"], "NS-B", 8, MUTED)
        bx, bw = MX + 66, lw - 66 - 80
        _rr(c, bx, ry - 3, bw, 11, 5.5, fill=ROW_ALT)
        if d["count"]:
            _rr(c, bx, ry - 3, max(11, bw * d["count"] / mx), 11, 5.5, fill=d["color"])
        pc = round(d["count"] / r["n"] * 100) if r["n"] else 0
        _text(c, bx + bw + 8, ry, f"{d['count']} ta ({pc}%)", "NS", 8, INK)
    # top 3
    x2 = MX + lw + 14
    _rr(c, x2, y, rw, ch, 12, fill=white, stroke=LINE)
    _rr(c, x2 + 14, y + ch - 28, 3.5, 14, 1.7, fill=GOLD)
    _text(c, x2 + 24, y + ch - 26, "Eng yaxshi uchtalik", "NS-B", 10.5, INK)
    medals = (GOLD, SILVER, BRONZE)
    for i, t in enumerate(r["top3"]):
        ry = y + ch - 62 - i * 38
        c.setFillColor(medals[i]); c.circle(x2 + 28, ry + 4, 11, stroke=0, fill=1)
        _text(c, x2 + 28, ry, str(t["place"]), "NS-B", 10, white, "c")
        _text(c, x2 + 48, ry + 6, _fit(t["name"], "NS-B", 9.5, rw - 48 - 70), "NS-B", 9.5, INK)
        _text(c, x2 + 48, ry - 6, f"{_num(t['score'])} / {t['total']} ball", "NS", 8, MUTED)
        _text(c, x2 + rw - 14, ry - 1, f"{_num(t['percent'])}%", "NS-B", 15, GREEN if t["percent"] >= 60 else ORANGE, "r")
    if not r["top3"]:
        _text(c, x2 + rw / 2, y + ch / 2 - 6, "Hali natija yo'q", "NS", 9.5, MUTED, "c")
    return y - 18


def _table_head(c, y):
    _rr(c, MX, y - 22, W - MX * 2, 26, 9, fill=BURG_D)
    cols = [("T/r", MX + 16, "c"), ("Ism familyasi", MX + 38, "l"), ("Natijasi", MX + 262, "r"),
            ("Foizda", MX + 282, "l"), ("Sana", MX + 442, "c"), ("Vaqt", MX + 500, "c")]
    for lab, x, al in cols:
        _text(c, x, y - 14, lab, "NS-B", 8.5, white, al)
    return y - 26


def _row(c, y, i, row):
    tint = TOP_TINT[row["place"] - 1] if row["place"] <= 3 and i < 3 else (ROW_ALT if i % 2 else None)
    if tint is not None:
        c.setFillColor(tint); c.rect(MX, y - ROW_H + 4, W - MX * 2, ROW_H, stroke=0, fill=1)
    ty = y - 12
    if row["place"] <= 3 and i < 3:
        c.setFillColor((GOLD, SILVER, BRONZE)[row["place"] - 1]); c.circle(MX + 16, ty + 3, 8.5, stroke=0, fill=1)
        _text(c, MX + 16, ty, str(row["place"]), "NS-B", 8.5, white, "c")
    else:
        _text(c, MX + 16, ty, str(row["place"]), "NS", 8.5, MUTED, "c")
    bold = "NS-B" if row["place"] <= 3 else "NS"
    _text(c, MX + 38, ty, _fit(row["name"], bold, 9, 190), bold, 9, INK)
    _text(c, MX + 262, ty, f"{_num(row['score'])} ball", "NS-B", 9, INK, "r")
    col = GREEN if row["percent"] >= 80 else LIME if row["percent"] >= 60 else GOLD if row["percent"] >= 40 else ORANGE if row["percent"] >= 21 else RED
    _rr(c, MX + 282, ty - 2, 78, 8, 4, fill=LINE)
    if row["percent"] > 0:
        _rr(c, MX + 282, ty - 2, max(8, 78 * row["percent"] / 100), 8, 4, fill=col)
    _text(c, MX + 405, ty, f"{_num(row['percent'])}%", "NS-B", 8.5, GREEN if row["percent"] >= 60 else col, "r")
    _text(c, MX + 442, ty, row["date"], "NS", 8.5, INK, "c")
    _text(c, MX + 500, ty, row["time"], "NS", 8.5, INK, "c")
    if row["late"]:
        _text(c, MX + 222, ty, "kechikkan", "NS", 6.5, ORANGE, "r")


def _footer(c, r, page, pages):
    c.setStrokeColor(LINE); c.setLineWidth(0.8); c.line(MX, 40, W - MX, 40)
    _text(c, MX, 26, f"@{r['bot']} | Test #{r['code']}", "NS", 8, MUTED)
    _text(c, W / 2, 26, f"Tuzildi: {r['made_at']:%Y-%m-%d %H:%M}", "NS", 8, MUTED, "c")
    _text(c, W - MX, 26, f"Sahifa {page} / {pages}", "NS-B", 8, MUTED, "r")


def _render(r: dict, pages: int) -> tuple[bytes, int]:
    _fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"{r['title']} — natijalar"); c.setAuthor("Ibratli Study")
    rows = r["rows"]
    bottom = 56
    _header(c, r)
    y = _kpis(c, r, H - 168 - 16)
    y = _charts(c, r, y)
    _rr(c, MX, y - 14, 4, 18, 2, fill=BURG)
    _text(c, MX + 12, y - 9, "Barcha natijalar", "NS-B", 13, INK)
    _text(c, W - MX, y - 8, f"jami {r['n']} ta qatnashchi", "NS", 8.5, MUTED, "r")
    if r["first_at"]:
        _text(c, MX, y - 28, f"Birinchi topshirilgan: {r['first_at']:%Y.%m.%d %H:%M:%S}    "
                             f"Oxirgi topshirilgan: {r['last_at']:%Y.%m.%d %H:%M:%S}", "NS", 7.5, MUTED)
    ty = _table_head(c, y - 36)
    idx, page = 0, 1
    while True:
        for _ in range(int((ty - bottom) // ROW_H)):
            if idx >= len(rows):
                break
            _row(c, ty, idx, rows[idx]); ty -= ROW_H; idx += 1
        _footer(c, r, page, pages)
        if idx >= len(rows):
            break
        c.showPage(); page += 1
        ty = _table_head(c, H - 40)
    if not rows:
        _text(c, W / 2, ty - 30, "Hali hech kim topshirmagan", "NS", 10, MUTED, "c")
    c.save()
    return buf.getvalue(), page


def render_pdf(r: dict) -> bytes:
    data, pages = _render(r, 1)
    return data if pages == 1 else _render(r, pages)[0]
