"""Guruhlar, guruh jurnali (matritsa) va eksport, 🔍 O'quvchi profili."""
from __future__ import annotations

import asyncio
import re

from aiogram.types import BufferedInputFile
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.bot.loader import bot_session
from src.config import get_settings
from src.core.export import to_csv, to_xlsx
from src.core.names import name_problem, normalize
from src.db import repo
from src.services import matrix as mx
from src.services import parents as par
from src.core.ratelimit import DistributedLimiter
from src.services.roles import can_manage
from src.web.auth import Actor, current_actor, teacher_actor

router = APIRouter(prefix="/api")
PMSG = DistributedLimiter("pmsg", capacity=30, per_seconds=3600)   # ustozning ota-onaga xabarlari: soatiga 30 ta


class GroupCreate(BaseModel):
    name: str


class NameBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)


NAME_HELP = "Haqiqiy ism-familiya yozing: avval familiya, keyin ism (masalan: Aliyev Vali). Raqam, belgi yoki gap mumkin emas."


class ParentMessage(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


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


@router.get("/students")
async def list_students(actor: Actor = Depends(teacher_actor)) -> dict:
    """Ustozning barcha guruhlaridagi o'quvchilar (bir o'quvchi bir necha guruhda bo'lsa — bir marta)."""
    out: dict[int, dict] = {}
    for g in await repo.list_owner_groups(actor.uid):
        for uid_s, m in (g.get("members") or {}).items():
            e = out.setdefault(int(uid_s), {"id": int(uid_s), "name": m.get("name") or "Nomsiz", "groups": []})
            e["groups"].append(g["name"])
    return {"students": sorted(out.values(), key=lambda s: s["name"].lower())}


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


@router.get("/groups/{gid}/parent-link")
async def group_parent_link(gid: str, regenerate: bool = False, actor: Actor = Depends(teacher_actor)) -> dict:
    """Butun guruh ota-onalari uchun bitta havola: ota-ona uni bosib, ro'yxatdan farzandini tanlaydi."""
    g = await _managed_group(gid, actor)
    code = await repo.ensure_group_parent_code(g["id"], force=regenerate)
    return {"link": get_settings().bot_link(f"pg_{code}")}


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


# ───────────────────────────── ota-onalar (ustoz uchun) ─────────────────────────────

async def _visible(sid: int, actor: Actor) -> dict:
    try:
        return await mx.visible_student(actor.uid, actor.role, sid)
    except mx.Forbidden as e:
        raise HTTPException(403, str(e))
    except mx.NotFound as e:
        raise HTTPException(404, str(e))


def _parents_payload(st: dict, parents: dict, code: str) -> dict:
    return {"link": par.link_for(code), "max": par.MAX_PARENTS,
            "parents": [{"id": pid, "name": p.get("full_name") or "", "username": p.get("tg_username")}
                        for pid, p in parents.items()]}


async def _notify_renamed(uid: int, old: str, new: str, teacher: str) -> None:
    try:
        from src.services.messaging import send_safe
        async with bot_session() as bot:
            await send_safe(bot, uid, f"✏️ Ustoz <b>{teacher}</b> ismingizni to'g'rilab qo'ydi:\n<s>{old}</s> → <b>{new}</b>")
    except Exception:  # noqa: BLE001 — xabar ketmasa ham ism o'zgargan
        pass


@router.put("/me/name")
async def rename_me(body: NameBody, actor: Actor = Depends(current_actor)) -> dict:
    """Foydalanuvchi (o'quvchi, ota-ona, ustoz) o'z ismini to'g'rilaydi."""
    name = normalize(body.name)
    if name_problem(name):
        raise HTTPException(422, NAME_HELP)
    if name != (actor.user.get("full_name") or ""):
        await repo.rename_student_everywhere(actor.uid, name, actor.user.get("group_ids") or [])
    return {"name": name}


@router.put("/students/{sid}/name")
async def rename_student(sid: int, body: NameBody, actor: Actor = Depends(teacher_actor)) -> dict:
    """Ustoz o'z o'quvchisining noto'g'ri yozilgan ismini to'g'rilaydi."""
    from html import escape as esc
    st = await _visible(sid, actor)
    name = normalize(body.name)
    if name_problem(name):
        raise HTTPException(422, NAME_HELP)
    old = st.get("full_name") or ""
    if name != old:
        await repo.rename_student_everywhere(sid, name, st.get("group_ids") or [])
        await _notify_renamed(sid, esc(old), esc(name), esc(actor.user.get("full_name") or "Ustoz"))
    return {"name": name}


@router.put("/students/{sid}/parents/{pid}/name")
async def rename_parent(sid: int, pid: int, body: NameBody, actor: Actor = Depends(teacher_actor)) -> dict:
    """Ustoz o'z o'quvchisiga biriktirilgan ota-onaning ismini to'g'rilaydi."""
    from html import escape as esc
    st = await _visible(sid, actor)
    if pid not in [int(x) for x in (st.get("parent_ids") or [])]:
        raise HTTPException(404, "Bu ota-ona biriktirilmagan.")
    name = normalize(body.name)
    if name_problem(name):
        raise HTTPException(422, NAME_HELP)
    p = await repo.get_user(pid)
    if p and (p.get("full_name") or "") != name:
        await repo.rename_plain_user(pid, name)
        await _notify_renamed(pid, esc(p.get("full_name") or ""), esc(name), esc(actor.user.get("full_name") or "Ustoz"))
    return {"name": name}


@router.get("/students/{sid}/parents")
async def student_parents(sid: int, actor: Actor = Depends(teacher_actor)) -> dict:
    st = await _visible(sid, actor)
    code, parents = await asyncio.gather(repo.ensure_parent_code(sid), repo.get_users(st.get("parent_ids") or []))
    return _parents_payload(st, parents, code)


@router.post("/students/{sid}/parents/link")
async def regenerate_parent_link(sid: int, actor: Actor = Depends(teacher_actor)) -> dict:
    """Yangi havola (eskisi ishlamay qoladi; allaqachon ulangan ota-onalarga tegilmaydi)."""
    st = await _visible(sid, actor)
    code = await repo.ensure_parent_code(sid, force=True)
    return _parents_payload(st, await repo.get_users(st.get("parent_ids") or []), code)


@router.delete("/students/{sid}/parents/{pid}")
async def remove_parent(sid: int, pid: int, actor: Actor = Depends(teacher_actor)) -> dict:
    st = await _visible(sid, actor)
    if pid not in [int(x) for x in (st.get("parent_ids") or [])]:
        raise HTTPException(404, "Bu ota-ona biriktirilmagan.")
    await repo.unlink_parent(sid, pid)
    return {"ok": True}


@router.post("/students/{sid}/parents/message")
async def message_student_parents(sid: int, body: ParentMessage, actor: Actor = Depends(teacher_actor)) -> dict:
    """Ustoz o'quvchining ota-onalariga bot orqali to'g'ridan-to'g'ri yozadi."""
    st = await _visible(sid, actor)
    if not st.get("parent_ids"):
        raise HTTPException(400, "Bu o'quvchiga ota-ona biriktirilmagan.")
    if not await PMSG.hit(str(actor.uid)):
        raise HTTPException(429, "Soatiga 30 tadan ortiq xabar yuborib bo'lmaydi. Birozdan keyin urinib ko'ring.")
    async with bot_session() as bot:
        sent, total = await par.message_parents(bot, st, actor.user.get("full_name") or "Ustoz", body.text.strip())
    return {"sent": sent, "total": total}
