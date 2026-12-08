"""Super-admin: barcha foydalanuvchilar ro'yxati va to'liq ma'lumotlari."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query

from src.db import repo
from src.services import matrix as mx
from src.services.roles import SUPER_ADMIN, STUDENT, TEACHER, effective_role
from src.web.auth import Actor, super_actor

router = APIRouter(prefix="/api/admin")


def _iso(v) -> str | None:
    return v.isoformat() if v else None


def _row(u: dict) -> dict:
    return {"id": int(u["id"]), "name": u.get("full_name") or "", "username": u.get("tg_username"),
            "role": effective_role(int(u["id"]), u), "teacher_until": _iso(u.get("teacher_until")),
            "registered": bool(u.get("full_name")), "created_at": _iso(u.get("created_at")),
            "last_seen_at": _iso(u.get("last_seen_at")), "group_count": len(u.get("group_ids") or [])}


@router.get("/users")
async def users(q: str = Query("", max_length=60), role: str = Query("", pattern="^(|student|teacher|super_admin|pending)$"),
                actor: Actor = Depends(super_actor)) -> dict:
    rows = [_row(u) for u in await repo.list_all_users()]
    counts = {"all": len(rows), "student": 0, "teacher": 0, "super_admin": 0, "pending": 0}
    for r in rows:
        counts["pending" if not r["registered"] else r["role"]] += 1
    words = " ".join(q.lower().split()).split()
    if words:
        rows = [r for r in rows if all(w in f"{r['name']} {r['username'] or ''} {r['id']}".lower() for w in words)]
    if role:
        rows = [r for r in rows if (not r["registered"] if role == "pending" else r["registered"] and r["role"] == role)]
    rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
    return {"counts": counts, "users": rows[:300], "truncated": len(rows) > 300}


@router.get("/users/{uid}")
async def user_detail(uid: int, actor: Actor = Depends(super_actor)) -> dict:
    u = await repo.get_user(uid)
    if not u:
        raise HTTPException(404, "Foydalanuvchi topilmadi.")
    joined, owned, tests, subs = await asyncio.gather(
        repo.get_groups(u.get("group_ids") or []), repo.list_owner_groups(uid),
        repo.list_owner_tests(uid, 200), repo.list_student_submissions(uid, 300))
    percents = [s["percent"] for s in subs]
    return {
        "user": {**_row(u), "settings": u.get("settings") or {}},
        "joined_groups": [{"id": g["id"], "name": g["name"], "owner_id": g.get("owner_id"),
                           "archived": bool(g.get("is_archived"))} for g in joined.values()],
        "owned_groups": [{"id": g["id"], "name": g["name"], "member_count": g.get("member_count", 0),
                          "test_count": len(g.get("test_ids") or [])} for g in owned],
        "owned_tests": [{"id": t["id"], "code": t.get("code"), "title": t.get("title"), "status": t.get("status"),
                         "questions": t.get("question_count"), "created_at": _iso(t.get("created_at"))} for t in tests],
        "solved": {"count": len(subs), "avg": round(sum(percents) / len(percents), 1) if percents else None,
                   "last_at": _iso(subs[0].get("submitted_at")) if subs else None},
        "can_profile": bool(u.get("full_name")),
    }
