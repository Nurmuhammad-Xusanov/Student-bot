"""Test halolligi tahlili: shubhali juftliklar, g'ayritabiiy tezlik, ilovadan ko'p chiqish.

Tizim FAQAT belgilaydi — qarorni ustoz qabul qiladi (bir xil darslikdan tayyorlangan ikki o'quvchi ham o'xshash xato qilishi mumkin)."""
from __future__ import annotations

from itertools import combinations

MAX_SUBS = 400                 # O(n²) tahlil chegarasi
MIN_IDENTICAL = 4              # kamida shuncha BIR XIL xato javob
MIN_SHARE = 0.6                # kichik xatolar to'plamining shuncha ulushi bir xil bo'lishi kerak
CLOSE_GAP_S = 600              # topshirish vaqtlari orasidagi "yaqin" farq (10 daqiqa)
FAST_S_PER_Q = 2.5             # bitta savolga shundan kam vaqt — g'ayritabiiy tez
AWAY_COUNT = 3                 # ilovadan shuncha va undan ko'p chiqish
AWAY_SECONDS = 120             # yoki jami shuncha soniya tashqarida bo'lish


def _norm(v) -> str:
    return " ".join(str(v or "").lower().split())


def analyze(test: dict, subs: list[dict]) -> dict:
    subs = subs[:MAX_SUBS]
    total = int(test.get("question_count") or 0)

    wrong_ans: list[dict[int, str]] = []
    for s in subs:
        ans = s.get("answers") or {}
        wrong_ans.append({int(n): _norm(ans.get(str(n))) for n in (s.get("wrong") or []) if _norm(ans.get(str(n)))})

    pairs = []
    for i, j in combinations(range(len(subs)), 2):
        a, b = wrong_ans[i], wrong_ans[j]
        smaller = min(len(a), len(b))
        if smaller < MIN_IDENTICAL:
            continue
        same = sorted(n for n in a.keys() & b.keys() if a[n] == b[n])
        if len(same) < MIN_IDENTICAL or len(same) / smaller < MIN_SHARE:
            continue
        ta, tb = subs[i].get("submitted_at"), subs[j].get("submitted_at")
        gap = abs(int((ta - tb).total_seconds())) if ta and tb else None
        level = "high" if (len(same) >= 6 and len(same) / smaller >= 0.8) or (gap is not None and gap <= CLOSE_GAP_S) else "mid"
        pairs.append({"a": subs[i]["student_name"], "b": subs[j]["student_name"], "a_id": subs[i]["student_id"],
                      "b_id": subs[j]["student_id"], "same": same, "wrong_a": len(a), "wrong_b": len(b), "gap_s": gap,
                      "level": level})
    pairs.sort(key=lambda p: (p["level"] != "high", -len(p["same"])))

    fast, away = [], []
    for s in subs:
        dur = s.get("duration_s")
        if dur is None and s.get("started_at") and s.get("submitted_at"):
            dur = max(0, int((s["submitted_at"] - s["started_at"]).total_seconds()))
        if dur is not None and total and dur < total * FAST_S_PER_Q and s.get("percent", 0) >= 50:
            fast.append({"name": s["student_name"], "student_id": s["student_id"], "duration_s": dur, "percent": s["percent"]})
        c, sec = int(s.get("away_count") or 0), int(s.get("away_s") or 0)
        if c >= AWAY_COUNT or sec >= AWAY_SECONDS:
            away.append({"name": s["student_name"], "student_id": s["student_id"], "count": c, "seconds": sec})
    away.sort(key=lambda x: (-x["count"], -x["seconds"]))
    return {"pairs": pairs[:20], "fast": fast, "away": away,
            "flagged": len(pairs) + len(fast) + len(away)}
