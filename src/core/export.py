"""Guruh jurnalini CSV / XLSX faylga aylantirish — to'liq ma'lumot bilan: ball, topshirilgan vaqt,
sarflangan vaqt, urinishlar soni (Mini App'dagi jurnal bilan bir xil)."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime

from src.config import get_settings

DETAIL_HEAD = ["№", "O'quvchi", "Test", "Kod", "Turi", "Holat", "Ball", "Jami", "Foiz %", "Topshirilgan sana",
               "Topshirilgan vaqt", "Sarflangan vaqt", "Sarflangan (daqiqa)", "Urinishlar", "Urinishlar natijasi %",
               "Kechikkan", "Manba", "Muddat", "Ilovadan chiqish (marta)", "Tashqarida (soniya)"]


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")   # Excel qabul qilmaydigan boshqaruv belgilari


def safe(v):
    """CSV/Excel formula injection'dan himoya: «=», «+», «-», «@» bilan boshlanadigan matn formula bo'lib ketmasin
    (o'quvchi ismi yoki test sarlavhasi shunday boshlanishi mumkin)."""
    if isinstance(v, str):
        v = _CTRL.sub("", v)
        if v and v[0] in "=+-@\t\r":
            return "'" + v
    return v


def _dt(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso).astimezone(get_settings().tz) if iso else None


def fmt_duration(sec: int | None) -> str:
    if sec is None:
        return "—"
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return (f"{h} soat " if h else "") + (f"{m} daq " if h or m else "") + f"{s} s"


def _status(c: dict | None) -> str:
    return {"done": "Topshirgan", "pending": "Kutilmoqda", "missing": "Bajarilmagan", "na": "Yechmagan"}.get((c or {}).get("status"), "Bajarilmagan")


def detail_rows(matrix: dict) -> list[list]:
    """Har bir (o'quvchi × test) uchun bitta qator."""
    tests = matrix["tests"]
    rows = []
    for i, st in enumerate(matrix["students"], 1):
        for t in tests:
            c = st["cells"].get(t["id"]) or {"status": "missing"}
            if c["status"] == "na":
                continue   # qo'shimcha (uyga vazifa bo'lmagan) testni yechmagan — jadvalni to'ldirmaymiz
            at = _dt(c.get("submitted_at"))
            dl = _dt(t.get("deadline"))
            mx = t.get("max_attempts", 1)
            done = c["status"] == "done"
            rows.append([
                i, st["name"], t["title"], t["code"], "Uyga vazifa" if t.get("homework", True) else "Qo'shimcha test",
                _status(c) + (" (kechikkan)" if done and c.get("late") else ""),
                c["score"] if done else "", c["total"] if done else t["total"], c["percent"] if done else "",
                at.strftime("%Y-%m-%d") if at else "", at.strftime("%H:%M:%S") if at else "",
                fmt_duration(c.get("duration_s")) if done else "",
                round(c["duration_s"] / 60, 1) if done and c.get("duration_s") is not None else "",
                f"{c['attempts']}/{mx}" if done else f"0/{mx}",
                ", ".join(f"{p:g}" for p in c.get("attempt_percents") or []) if done else "",
                "Ha" if done and c.get("late") else "", (c.get("source") or "").replace("webapp", "Mini App").replace("bot_text", "Bot matni") if done else "",
                dl.strftime("%Y-%m-%d %H:%M") if dl else "",
                c.get("away_count", 0) if done else "", c.get("away_s", 0) if done else "",
            ])
    return rows


def summary_rows(matrix: dict) -> tuple[list[str], list[list]]:
    """Guruh jurnali: har o'quvchi uchun bitta qator + har test uchun ustun."""
    tests = matrix["tests"]
    head = ["№", "O'quvchi", "Bajarilgan", "Bajarilmagan", "O'rtacha %", "Jami urinishlar", "O'rtacha sarflangan vaqt",
            "Oxirgi faollik"] + [f"#{t['code']} {t['title']}" + ("" if t.get("homework", True) else " (qo'shimcha)") for t in tests]
    rows = []
    for i, st in enumerate(matrix["students"], 1):
        done_cells = [c for c in st["cells"].values() if c.get("status") == "done"]
        durs = [c["duration_s"] for c in done_cells if c.get("duration_s") is not None]
        last = max((c["submitted_at"] for c in done_cells), default=None)
        row = [i, st["name"], f"{st['done']}/{st['assigned']}", st["missing"], st["avg"] if st["avg"] is not None else "",
               sum(c["attempts"] for c in done_cells), fmt_duration(round(sum(durs) / len(durs))) if durs else "—",
               _dt(last).strftime("%Y-%m-%d %H:%M") if last else "—"]
        for t in tests:
            c = st["cells"].get(t["id"])
            if c and c["status"] == "done":
                extra = f" · {c['attempts']} urinish" if c["attempts"] > 1 else ""
                row.append(f"{c['score']}/{c['total']} ({c['percent']}%)" + (" kech" if c.get("late") else "") + extra)
            elif c and c["status"] == "pending":
                row.append("Kutilmoqda")
            elif c and c["status"] == "na":
                row.append("")
            else:
                row.append("Bajarilmagan")
        rows.append(row)
    return head, rows


def to_csv(matrix: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")  # Excel (UZ/RU lokal) ";" ni ustun ajratuvchi sifatida kutadi
    w.writerow(DETAIL_HEAD)
    w.writerows([[safe(c) for c in row] for row in detail_rows(matrix)])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")  # BOM — Excel UTF-8 ni to'g'ri o'qishi uchun


def to_xlsx(matrix: dict) -> bytes:
    from openpyxl import Workbook  # lazy: faqat Excel eksportda kerak (sovuq ishga tushish tezroq bo'lsin)
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    head_fill = PatternFill("solid", fgColor="5A0A10")      # Ibratli Study: to'q bordo
    green, lime, red, grey, gold = (PatternFill("solid", fgColor=x) for x in ("D9F2C2", "EEF7DC", "F8D3D6", "ECE7E1", "FBE9B0"))

    thin = Side(style="thin", color="D8CCBE")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style(ws, head_len: int, widths: dict[int, int], freeze: str) -> None:
        """Hamma katak o'z qutisi ichida markazda; chegaralar, yetarli kenglik, sarlavha o'ralishi."""
        center = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row in ws.iter_rows():
            for c in row:
                c.alignment = center
                c.border = border
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = head_fill
        ws.row_dimensions[1].height = 48
        for r in range(2, ws.max_row + 1):
            ws.row_dimensions[r].height = 24
        for i in range(1, head_len + 1):
            ws.column_dimensions[get_column_letter(i)].width = widths.get(i, 18)
        ws.freeze_panes = freeze
        ws.page_setup.orientation = "landscape"      # chop etganda ham barcha ustunlar bitta sahifaga sig'sin
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.auto_filter.ref = ws.dimensions

    wb = Workbook()
    # 1) Jurnal
    ws = wb.active
    ws.title = "Jurnal"
    head, rows = summary_rows(matrix)
    ws.append([safe(c) for c in head])
    for r in rows:
        ws.append([safe(c) for c in r])
    for row in ws.iter_rows(min_row=2, min_col=9):
        for c in row:
            v = str(c.value or "")
            if v:
                c.fill = red if v == "Bajarilmagan" else grey if v == "Kutilmoqda" else green
    style(ws, len(head), {1: 7, 2: 30, 3: 16, 4: 17, 5: 14, 6: 17, 7: 24, 8: 22, **{i: 30 for i in range(9, len(head) + 1)}}, "C2")

    # 2) Natijalar (batafsil)
    wd = wb.create_sheet("Natijalar")
    wd.append(DETAIL_HEAD)
    for r in detail_rows(matrix):
        wd.append([safe(c) for c in r])
    for row in wd.iter_rows(min_row=2):
        st = str(row[5].value or "")
        fill = red if st.startswith("Bajarilmagan") else grey if st.startswith("Kutilmoqda") else gold if "kechikkan" in st else (green if (row[8].value or 0) >= 60 else lime)
        row[5].fill = fill
        if isinstance(row[8].value, (int, float)):
            row[8].fill = green if row[8].value >= 60 else lime if row[8].value >= 40 else red
    style(wd, len(DETAIL_HEAD), {1: 7, 2: 30, 3: 30, 4: 13, 5: 18, 6: 26, 7: 10, 8: 10, 9: 11, 10: 18, 11: 18, 12: 20, 13: 18, 14: 13, 15: 24, 16: 13, 17: 14, 18: 20}, "C2")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
