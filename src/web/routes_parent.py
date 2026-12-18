"""Ota-ona: farzandlari (faqat o'qish)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException

from src.core.grading import rank
from src.db import repo

from src.services import matrix as mx
from src.services import overview
from src.services.roles import SUPER_ADMIN
from src.web.auth import Actor, parent_actor

router = APIRouter(prefix="/api/parent")


@router.get("/children")
async def children(actor: Actor = Depends(parent_actor)) -> dict:
    return {"children": await overview.children_info(actor.uid)}


@router.get("/children/{sid}")
async def child_profile(sid: int, actor: Actor = Depends(parent_actor)) -> dict:
    """Faqat o'z farzandi. Natijalar, bajarilmagan va kutilayotgan vazifalar (savolma-savol javoblar ko'rsatilmaydi)."""
    if sid not in [int(x) for x in (actor.user.get("children") or [])]:
        raise HTTPException(403, "Bu o'quvchi sizning farzandingiz emas.")
    try:
        return await mx.student_profile(actor.uid, SUPER_ADMIN, sid)
    except mx.NotFound as e:
        raise HTTPException(404, str(e))


@router.get("/children/{sid}/tests/{tid}")
async def child_test_ranking(sid: int, tid: str, actor: Actor = Depends(parent_actor)) -> dict:
    """Yakunlangan testning butun guruh natijalari (har kimning eng yaxshi urinishi) — faqat farzandi shu guruhda bo'lsa."""
    if sid not in [int(x) for x in (actor.user.get("children") or [])]:
        raise HTTPException(403, "Bu o'quvchi sizning farzandingiz emas.")
    t, child = await asyncio.gather(repo.get_test(tid), repo.get_user(sid))
    if not t or t.get("status") != "finished" or not t.get("group_id") or t["group_id"] not in ((child or {}).get("group_ids") or []):
        raise HTTPException(404, "Natijalar topilmadi yoki test hali yakunlanmagan.")
    subs, group = await asyncio.gather(repo.list_test_submissions(tid), repo.get_group(t["group_id"]))
    ranked = rank(subs)
    n = len(ranked)
    rows = [{"place": pl, "student_id": s["student_id"], "name": s["student_name"], "me": s["student_id"] == sid,
             "correct": s["correct"], "bonus": s.get("bonus", 0), "total": s["total"], "percent": s["percent"],
             "attempts": int(s.get("attempts_used", 1)),
             "duration_s": (max(0, int((s["submitted_at"] - s["started_at"]).total_seconds()))
                            if s.get("started_at") and s.get("submitted_at") else None)} for pl, s in ranked]
    return {"test": {"id": tid, "title": t["title"], "code": t["code"], "question_count": t["question_count"]},
            "group": group["name"] if group else "", "child": {"id": sid, "name": (child or {}).get("full_name") or ""},
            "ranking": rows, "n": n, "avg": round(sum(s["percent"] for _, s in ranked) / n, 1) if n else None}
