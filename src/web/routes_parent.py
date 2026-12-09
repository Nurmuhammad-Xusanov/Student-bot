"""Ota-ona: farzandlari (faqat o'qish)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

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
