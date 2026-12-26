"""Xatolar ustida ishlash: o'quvchi yakunlangan testlardagi xato (yoki javobsiz) savollarini qayta mashq qiladi.

Holat natija hujjatining o'zida saqlanadi: `fixed` — mashqda to'g'ri yechilgan savol raqamlari (alohida kolleksiya yo'q:
qo'shimcha o'qish, zaxira va o'chirish mantig'i kerak emas). Foiz, ball va reytingga ta'sir qilmaydi.
"""
from __future__ import annotations

import asyncio
import random

from src.core.grading import clean_answers, is_correct
from src.db import repo

SESSION_MAX = 20      # bitta mashqda ko'pi bilan shuncha savol
SUBS_LIMIT = 100      # «Natijalarim» bilan bir xil: oxirgi 100 ta natija


def review_status(t: dict) -> tuple[bool, str]:
    """O'quvchi o'z javoblarini to'g'ri javoblar bilan ko'ra oladimi: test yakunlangan va kalit ochiq bo'lsa."""
    if t["status"] != "finished":
        return False, "To'g'ri javoblar ustoz testni yakunlagandan keyin ko'rinadi."
    if not t.get("reveal_key", True):
        return False, "Ustoz bu test uchun to'g'ri javoblarni yopgan."
    return True, ""


def practicable(t: dict | None) -> bool:
    """Mashq to'g'ri javobni ochadi — shuning uchun faqat tahlili ochiq va savol matni bor testlar."""
    return bool(t and t.get("has_text") and review_status(t)[0])


def left_nums(t: dict | None, sub: dict) -> list[int]:
    """Hali to'g'rilanmagan xato savollar raqamlari."""
    if not practicable(t):
        return []
    fixed = set(sub.get("fixed") or [])
    return [n for n in sub.get("wrong") or [] if n not in fixed]


async def _pairs(uid: int) -> list[tuple[dict, dict]]:
    subs = await repo.list_student_submissions(uid, limit=SUBS_LIMIT)
    tests = await repo.get_tests({s["test_id"] for s in subs if s.get("wrong")})
    return [(tests[s["test_id"]], s) for s in subs if s.get("wrong") and practicable(tests.get(s["test_id"]))]


async def overview(uid: int) -> dict:
    rows = []
    for t, s in await _pairs(uid):
        left = len(left_nums(t, s))
        rows.append({"test_id": t["id"], "code": t["code"], "title": t["title"],
                     "left": left, "total": len(s["wrong"])})
    return {"tests": rows, "left": sum(r["left"] for r in rows), "total": sum(r["total"] for r in rows)}


async def questions(uid: int, test_id: str | None = None) -> dict:
    """Mashq uchun savollar (javobsiz), aralash tartibda: bitta testdan yoki hammasidan."""
    if test_id:
        t, s = await asyncio.gather(repo.get_test(test_id), repo.get_submission(repo.submission_id(test_id, uid)))
        pairs = [(t, s)] if s and practicable(t) else []
    else:
        pairs = await _pairs(uid)
    pool = [(t, n) for t, s in pairs for n in left_nums(t, s)]
    picked = random.sample(pool, min(SESSION_MAX, len(pool)))
    tests = {t["id"]: t for t, _ in picked}
    contents = await asyncio.gather(*(repo.get_content(tid, t.get("content_parts", 0)) for tid, t in tests.items()))
    by_num = {tid: {q["num"]: q for q in c} for tid, c in zip(tests, contents)}
    out = []
    for t, n in picked:
        q = by_num[t["id"]].get(n, {})
        out.append({"test_id": t["id"], "title": t["title"], "num": n,
                    "type": "choice" if t["question_types"][n - 1] == "c" else "open",
                    "options_count": int(t["options_count"][n - 1]), "text": q.get("text"), "options": q.get("options")})
    return {"questions": out, "left": len(pool)}


async def check(uid: int, test_id: str, num: int, answer: str) -> dict | None:
    """Javobni tekshiradi; to'g'ri bo'lsa savol «to'g'rilangan» deb belgilanadi. None — bunday xato savol yo'q.
    Bo'sh javob — «bilmayman»: to'g'ri javob ko'rsatiladi, savol ro'yxatda qoladi."""
    sid = repo.submission_id(test_id, uid)
    t, s = await asyncio.gather(repo.get_test(test_id), repo.get_submission(sid))
    if not s or not practicable(t) or num not in (s.get("wrong") or []):
        return None
    key = (await repo.get_key(test_id)).get(str(num), [])
    given = clean_answers({num: answer}, t["question_types"], t["options_count"]).get(str(num), "")
    ok = is_correct(t["question_types"][num - 1], given, key)
    if ok and num not in (s.get("fixed") or []):
        await repo.mark_fixed(sid, num)
    return {"correct": ok, "answer": key}
