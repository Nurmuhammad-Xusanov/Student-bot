"""Guruh jurnali (matritsa) va 🔍 O'quvchi profili (Student Inspector)."""
from __future__ import annotations

import asyncio

from src.core.names import is_valid_name
from src.db import repo
from src.services.roles import SUPER_ADMIN


class Forbidden(Exception):
    pass


class NotFound(Exception):
    pass


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def _is_open(test: dict, now) -> bool:
    """Test hali yechish mumkin bo'lgan holatdami (bajarilmagan emas, 'kutilmoqda')."""
    if test["status"] != "active":
        return False
    return not test.get("deadline") or test["deadline"] > now


def _test_brief(t: dict) -> dict:
    return {"id": t["id"], "code": t["code"], "title": t["title"], "total": t["question_count"],
            "deadline": t["deadline"].isoformat() if t.get("deadline") else None, "status": t["status"],
            "created_at": t["created_at"].isoformat() if t.get("created_at") else None,
            "max_attempts": max(1, min(3, int(t.get("max_attempts") or 1)))}


def _duration_s(sub: dict) -> int | None:
    """Testni boshlashdan topshirishgacha sarflangan vaqt (soniya); boshlanish yozuvi bo'lmasa (bot orqali) — None."""
    st, end = sub.get("started_at"), sub.get("submitted_at")
    return max(0, int((end - st).total_seconds())) if st and end else None


def _cell(sub: dict) -> dict:
    return {"status": "done", "score": round(sub["correct"] + (sub.get("bonus") or 0), 2),
            "total": sub["total"], "percent": sub["percent"], "late": bool(sub.get("is_late")),
            "submitted_at": sub["submitted_at"].isoformat(),
            "started_at": sub["started_at"].isoformat() if sub.get("started_at") else None,
            "duration_s": _duration_s(sub), "attempts": int(sub.get("attempts_used", 1)),
            "away_count": int(sub.get("away_count") or 0), "away_s": int(sub.get("away_s") or 0),
            "attempt_percents": [h["percent"] for h in (sub.get("history") or [])],
            "source": sub.get("source")}


_CACHE: dict[str, tuple[float, int, dict]] = {}
CACHE_TTL_S = 20


async def build_matrix(group: dict) -> dict:
    """Jurnal 20 soniya keshlanadi; natija/a'zo o'zgarganda (shu nusxada) darhol eskiradi — har ochilishda minglab o'qish bo'lmasin."""
    import time
    hit = _CACHE.get(group["id"])
    if hit and time.monotonic() - hit[0] < CACHE_TTL_S and hit[1] == repo.GEN[0] and hit[2]["_members"] == len(group.get("members") or {}):
        return {k: v for k, v in hit[2].items() if k != "_members"}
    out = await _build_matrix(group)
    if len(_CACHE) > 100:
        _CACHE.clear()
    _CACHE[group["id"]] = (time.monotonic(), repo.GEN[0], {**out, "_members": len(group.get("members") or {})})
    return out


async def _build_matrix(group: dict) -> dict:
    """Ustunlar: avval guruhga berilgan uyga vazifalar, keyin guruh a'zolari yechgan ustozning boshqa testlari
    (ochiq testlar va h.k.). Boshqa testlarni yechmaganlik "bajarilmagan" hisoblanmaydi."""
    hw_ids = group.get("test_ids") or []
    member_ids = {int(u) for u in (group.get("members") or {})}
    # Faqat shu guruh a'zolarining natijalari o'qiladi (ustozning BARCHA natijalari emas) — o'qishlar keskin kam
    hw_by_id, owner_subs = await asyncio.gather(
        repo.get_tests(hw_ids), repo.list_member_submissions(group["owner_id"], sorted(member_ids)))
    group_subs = [s for s in owner_subs if s["test_id"] in set(hw_ids)]
    homework = [hw_by_id[t] for t in hw_ids if t in hw_by_id]
    hw_set = {t["id"] for t in homework}

    extra_subs = [s for s in owner_subs if s["student_id"] in member_ids and s["test_id"] not in hw_set]
    extra_by_id = await repo.get_tests({s["test_id"] for s in extra_subs})
    extra = sorted(extra_by_id.values(), key=lambda t: t["created_at"])

    subs = [s for s in group_subs if s["test_id"] in hw_set] + extra_subs
    by_key = {(s["student_id"], s["test_id"]): s for s in subs}
    now = repo.now()

    students = []
    for uid_s, m in (group.get("members") or {}).items():
        uid = int(uid_s)
        joined = m.get("joined_at")
        cells, done, percents, missing, skipped = {}, 0, [], 0, 0
        for t in homework:
            s = by_key.get((uid, t["id"]))
            if s:
                cells[t["id"]] = _cell(s)
                done += 1
                percents.append(s["percent"])
            elif _is_open(t, now):
                cells[t["id"]] = {"status": "pending"}
            elif joined and t.get("deadline") and t["deadline"] < joined:
                cells[t["id"]] = {"status": "na"}      # muddati guruhga qo'shilishidan OLDIN tugagan — bajarilmagan emas
                skipped += 1
            else:
                cells[t["id"]] = {"status": "missing"}
                missing += 1
        for t in extra:
            s = by_key.get((uid, t["id"]))
            cells[t["id"]] = _cell(s) if s else {"status": "na"}
            if s:
                percents.append(s["percent"])
        students.append({"id": uid, "name": m.get("name") or "Nomsiz", "name_ok": is_valid_name(m.get("name") or ""), "done": done, "assigned": len(homework) - skipped,
                         "missing": missing, "solved": len(percents), "avg": _avg(percents), "cells": cells})
    students.sort(key=lambda s: s["name"].lower())

    test_rows = []
    for t in homework + extra:
        ps = [s["percent"] for s in subs if s["test_id"] == t["id"] and s["student_id"] in member_ids]
        test_rows.append({**_test_brief(t), "homework": t["id"] in hw_set, "avg": _avg(ps), "done": len(ps)})

    return {"group": {"id": group["id"], "name": group["name"], "member_count": group.get("member_count", 0)},
            "tests": test_rows, "students": students}


# ───────────────────────────── Student Inspector ─────────────────────────────

_POOL: dict[int, tuple[float, int, dict[int, dict]]] = {}
POOL_TTL_S = 60


async def _owner_pool(viewer: int) -> dict[int, dict]:
    """Ustozning qidiriladigan o'quvchilari. 60 soniya keshlanadi: har bosilgan harfda barcha natijalar (3000 tagacha) qayta o'qilmasin."""
    import time
    hit, gen = _POOL.get(viewer), repo.GEN[0]
    if hit and time.monotonic() - hit[0] < POOL_TTL_S and hit[1] == gen:
        return hit[2]
    groups, solved = await asyncio.gather(repo.list_owner_groups(viewer), repo.list_owner_students(viewer))
    pool: dict[int, dict] = {}
    for g in groups:
        for uid_s, m in (g.get("members") or {}).items():
            e = pool.setdefault(int(uid_s), {"id": int(uid_s), "name": m.get("name") or "", "groups": []})
            e["groups"].append(g["name"])
    for uid, name in solved.items():
        pool.setdefault(uid, {"id": uid, "name": name, "groups": []})
    if len(_POOL) > 100:
        _POOL.clear()
    _POOL[viewer] = (time.monotonic(), gen, pool)
    return pool


async def search_students(viewer: int, role: str, q: str) -> list[dict]:
    q = " ".join((q or "").lower().split())
    if len(q) < 2:
        return []
    if role == SUPER_ADMIN:
        users = await repo.search_users_global(q)
        return [{"id": int(u["id"]), "name": u.get("full_name") or "", "username": u.get("tg_username")}
                for u in users if u.get("full_name")]

    pool = await _owner_pool(viewer)
    words = q.split()
    hits = [p for p in pool.values() if all(w in p["name"].lower() for w in words)]
    return sorted(hits, key=lambda p: p["name"].lower())[:30]


async def _visible_scope(viewer: int, role: str, student: dict) -> tuple[list[dict], list[dict]]:
    """(ko'rinadigan guruhlar, ko'rinadigan natijalar) — ruxsat qoidasi shu yerda."""
    uid = int(student["id"])
    groups_by_id, subs = await asyncio.gather(
        repo.get_groups(student.get("group_ids") or []), repo.list_student_submissions(uid))
    groups = [g for g in groups_by_id.values() if not g.get("is_archived")]
    if role != SUPER_ADMIN:
        groups = [g for g in groups if g["owner_id"] == viewer]
        subs = [s for s in subs if s["owner_id"] == viewer]
        if not groups and not subs:
            raise Forbidden("Bu o'quvchi sizning guruhingizda emas va testlaringizni yechmagan.")
    return groups, subs


async def visible_student(viewer: int, role: str, student_id: int) -> dict:
    """O'quvchi hujjati — faqat shu ustoz ko'ra oladigan o'quvchi uchun (aks holda Forbidden/NotFound)."""
    student = await repo.get_user(student_id)
    if not student or not student.get("full_name"):
        raise NotFound("O'quvchi topilmadi.")
    await _visible_scope(viewer, role, student)
    return student


async def student_profile(viewer: int, role: str, student_id: int) -> dict:
    student = await repo.get_user(student_id)
    if not student or not student.get("full_name"):
        raise NotFound("O'quvchi topilmadi.")
    groups, subs = await _visible_scope(viewer, role, student)

    hw_ids = [t for g in groups for t in (g.get("test_ids") or [])]
    hw_tests = await repo.get_tests(hw_ids)
    solved_ids = {s["test_id"] for s in subs}
    open_ids = [tid for tid in dict.fromkeys(hw_ids) if tid in hw_tests and tid not in solved_ids]
    atts = dict(zip(open_ids, await asyncio.gather(*(repo.get_attempt(tid, student_id) for tid in open_ids))))
    from src.services.submission_flow import attempt_state

    def started(tid: str) -> dict | None:
        a = atts.get(tid)
        if not a:
            return None
        return {"no": int(a.get("no", 1)), "at": a["started_at"].isoformat(), "expired": attempt_state(None, {**a, "no": 1})[2]}
    now = repo.now()
    missing, pending, skipped, seen = [], [], 0, set()
    for g in groups:
        joined = ((g.get("members") or {}).get(str(student_id)) or {}).get("joined_at")
        for tid in g.get("test_ids") or []:
            t = hw_tests.get(tid)
            if not t or tid in solved_ids or tid in seen:
                continue
            seen.add(tid)
            if _is_open(t, now):
                pending.append({**_test_brief(t), "started": started(tid)})
            elif joined and t.get("deadline") and t["deadline"] < joined:
                skipped += 1      # muddati guruhga qo'shilishidan oldin tugagan
            else:
                missing.append({**_test_brief(t), "started": started(tid)})

    return {
        "student": {"id": student_id, "name": student["full_name"], "username": student.get("tg_username"),
                    "groups": [{"id": g["id"], "name": g["name"]} for g in groups]},
        "stats": {"solved": len(subs), "avg": _avg([s["percent"] for s in subs]),
                  "homework_total": len(hw_tests) - skipped, "homework_missing": len(missing),
                  "homework_pending": len(pending)},
        "submissions": [{"test_id": s["test_id"], "code": s["test_code"], "title": s["test_title"],
                         "group_id": s.get("group_id"), **_cell(s)} for s in subs],
        "missing": missing,
        "pending": pending,
    }


async def student_test_detail(viewer: int, role: str, student_id: int, test_id: str) -> dict:
    test, sub = await asyncio.gather(repo.get_test(test_id),
                                     repo.get_submission(repo.submission_id(test_id, student_id)))
    if not test:
        raise NotFound("Test topilmadi.")
    if role != SUPER_ADMIN and test["owner_id"] != viewer:
        raise Forbidden("Bu test sizga tegishli emas.")
    if not sub:
        raise NotFound("O'quvchi bu testni yechmagan.")
    return await detail_payload(test, sub)


async def detail_payload(test: dict, sub: dict) -> dict:
    """Bitta natija bo'yicha savolma-savol: o'quvchi javobi, to'g'ri javob, ✅/❌."""
    key, content = await asyncio.gather(repo.get_key(test["id"]),
                                        repo.get_content(test["id"], test.get("content_parts", 0)))
    by_num = {q["num"]: q for q in content}
    qt = test["question_types"]
    wrong = set(sub["wrong"])
    rows = []
    for n in range(1, len(qt) + 1):
        q = by_num.get(n, {})
        rows.append({"num": n, "type": "choice" if qt[n - 1] == "c" else "open", "text": q.get("text"),
                     "options": q.get("options"), "given": sub["answers"].get(str(n)),
                     "correct": key.get(str(n), []), "ok": n not in wrong})
    return {"test": {**_test_brief(test), "keyboard_type": test["keyboard_type"]},
            "result": _cell(sub), "questions": rows}
