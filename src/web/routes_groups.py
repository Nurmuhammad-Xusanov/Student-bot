"""Guruhlar, guruh jurnali (matritsa) va eksport, 🔍 O'quvchi profili."""
from __future__ import annotations

import re

from aiogram.types import BufferedInputFile
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from src.bot.loader import bot_session
from src.config import get_settings
from src.core.export import to_csv, to_xlsx
from src.db import repo
from src.services import matrix as mx
from src.services.roles import can_manage
from src.web.auth import Actor, teacher_actor

router = APIRouter(prefix="/api")


class GroupCreate(BaseModel):
    name: str


async def _managed_group(gid: str, actor: Actor) -> dict:
    g = await repo.get_group(gid)
    if not can_manage(actor.uid, actor.role, g) or g.get("is_archived"):
        raise HTTPException(404, "Guruh topilmadi.")
    return g


@router.get("/groups")
async def list_groups(actor: Actor = Depends(teacher_actor)) -> dict:
    groups = await repo.list_owner_groups(actor.uid)
    s = get_settings()
    return {"groups": [{"id": g["id"], "name": g["name"], "member_count": g.get("member_count", 0),
                        "test_count": len(g.get("test_ids") or []),
                        "invite_link": s.bot_link(f"grp_{g['invite_code']}")} for g in groups]}


@router.post("/groups")
async def create_group(body: GroupCreate, actor: Actor = Depends(teacher_actor)) -> dict:
    name = " ".join(body.name.split())
    if not 2 <= len(name) <= 60:
        raise HTTPException(400, "Guruh nomi 2–60 belgi bo'lishi kerak.")
    g = await repo.create_group(actor.uid, name)
    return {"group": {"id": g["id"], "name": g["name"], "member_count": 0, "test_count": 0,
                      "invite_link": get_settings().bot_link(f"grp_{g['invite_code']}")}}


@router.delete("/groups/{gid}")
async def delete_group(gid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    """Guruhni o'chirish: ro'yxatdan yo'qoladi, a'zolar chiqariladi, taklif havolasi ishlamaydi. Natijalar saqlanadi."""
    g = await _managed_group(gid, actor)
    await repo.archive_group(g["id"])
    return {"ok": True}


@router.delete("/groups/{gid}/members/{uid}")
async def kick_member(gid: str, uid: int, actor: Actor = Depends(teacher_actor)) -> dict:
    g = await _managed_group(gid, actor)
    if not await repo.remove_member(g["id"], uid):
        raise HTTPException(404, "O'quvchi bu guruhda yo'q.")
    return {"ok": True}


@router.get("/groups/{gid}/matrix")
async def group_matrix(gid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    return await mx.build_matrix(await _managed_group(gid, actor))


@router.post("/groups/{gid}/export")
async def export_group(gid: str, fmt: str = Query("xlsx", pattern="^(xlsx|csv)$"),
                       actor: Actor = Depends(teacher_actor)) -> dict:
    """Faylni bot orqali ustozga yuboradi (Telegram WebView'da yuklab olish ishonchsiz)."""
    group = await _managed_group(gid, actor)
    m = await mx.build_matrix(group)
    data = to_xlsx(m) if fmt == "xlsx" else to_csv(m)
    safe = re.sub(r"[^\w\-]+", "_", group["name"]).strip("_") or "guruh"
    stamp = repo.now().astimezone(get_settings().tz).strftime("%Y-%m-%d")
    async with bot_session() as bot:
        await bot.send_document(actor.uid, BufferedInputFile(data, filename=f"{safe}_{stamp}.{fmt}"),
                                caption=f"📊 {group['name']} — guruh jurnali ({stamp})", parse_mode=None)
    return {"ok": True}


@router.get("/students/search")
async def search_students(q: str = Query("", max_length=60), actor: Actor = Depends(teacher_actor)) -> dict:
    return {"students": await mx.search_students(actor.uid, actor.role, q)}


@router.get("/students/{student_id}")
async def student_profile(student_id: int, actor: Actor = Depends(teacher_actor)) -> dict:
    try:
        return await mx.student_profile(actor.uid, actor.role, student_id)
    except mx.Forbidden as e:
        raise HTTPException(403, str(e))
    except mx.NotFound as e:
        raise HTTPException(404, str(e))


@router.get("/students/{student_id}/tests/{tid}")
async def student_test(student_id: int, tid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    try:
        return await mx.student_test_detail(actor.uid, actor.role, student_id, tid)
    except mx.Forbidden as e:
        raise HTTPException(403, str(e))
    except mx.NotFound as e:
        raise HTTPException(404, str(e))
