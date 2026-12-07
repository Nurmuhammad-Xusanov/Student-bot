"""Guruh matritsasini CSV / XLSX faylga aylantirish."""
from __future__ import annotations

import csv
import io



def _rows(matrix: dict) -> tuple[list[str], list[list]]:
    tests = matrix["tests"]
    header = ["№", "O'quvchi", "Bajarilgan", "O'rtacha %"] + [f"#{t['code']} {t['title']}" + ("" if t.get("homework", True) else " (qo'shimcha)") for t in tests]
    rows = []
    for i, st in enumerate(matrix["students"], 1):
        row = [i, st["name"], f"{st['done']}/{st['assigned']}", st["avg"] if st["avg"] is not None else ""]
        for t in tests:
            c = st["cells"].get(t["id"])
            if c and c["status"] == "done":
                row.append(f"{c['score']}/{c['total']} ({c['percent']}%)" + (" kech" if c.get("late") else ""))
            elif c and c["status"] == "pending":
                row.append("Kutilmoqda")
            elif c and c["status"] == "na":
                row.append("")
            else:
                row.append("Bajarilmagan")
        rows.append(row)
    return header, rows


def to_csv(matrix: dict) -> bytes:
    header, rows = _rows(matrix)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")  # Excel (UZ/RU lokal) ";" ni ustun ajratuvchi sifatida kutadi
    w.writerow(header)
    w.writerows(rows)
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM — Excel UTF-8 ni to'g'ri o'qishi uchun


def to_xlsx(matrix: dict) -> bytes:
    from openpyxl import Workbook  # lazy: faqat Excel eksportda kerak (sovuq ishga tushish tezroq bo'lsin)
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    header, rows = _rows(matrix)
    wb = Workbook()
    ws = wb.active
    ws.title = (matrix["group"]["name"] or "Guruh")[:31]
    ws.append(header)
    for r in rows:
        ws.append(r)
    bold = Font(bold=True, color="FFFFFF")
    for c in ws[1]:
        c.font = bold
        c.fill = PatternFill("solid", fgColor="1F2937")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    green, red, grey = (PatternFill("solid", fgColor=x) for x in ("C6F6D5", "FED7D7", "E5E7EB"))
    for row in ws.iter_rows(min_row=2, min_col=5):
        for c in row:
            v = str(c.value or "")
            if v:
                c.fill = red if v == "Bajarilmagan" else grey if v == "Kutilmoqda" else green
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 12
    for i in range(5, len(header) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 18
    ws.freeze_panes = "C2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
