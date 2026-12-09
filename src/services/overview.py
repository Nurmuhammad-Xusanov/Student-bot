"""/start dagi "bugungi holat": o'quvchi uchun bajarilmagan uyga vazifalar, ustoz uchun qisqa statistika."""
from __future__ import annotations

import asyncio

from src.db import repo


async def student_pending(uid: int) -> tuple[list[dict], bool]:
    """(bajarilmagan faol uyga vazifalar — muddat bo'yicha tartiblangan, o'quvchi biror guruhga a'zomi)."""
    user = await repo.get_user(uid)
    gids = (user or {}).get("group_ids") or []
    if not gids:
        return [], False
    groups = await repo.get_groups(gids)
    live = [g["id"] for g in groups.values() if not g.get("is_archived")]
    if not live:
        return [], bool(groups)
    tests = await repo.list_active_group_tests(live)          # faqat faol testlar o'qiladi
    if not tests:
        return [], True
    solved = await repo.solved_test_ids(uid, [t["id"] for t in tests])   # faqat shu testlar bo'yicha natija hujjatlari
    now = repo.now()
    pending = []
    for t in tests:
        if t["id"] in solved:
            continue
        dl = t.get("deadline")
        if dl and dl < now and not t.get("accept_late"):
            continue
        pending.append(t)
    far = now.replace(year=now.year + 50)
    pending.sort(key=lambda t: (t.get("deadline") or far, t["created_at"]))
    return pending, True


async def teacher_stats(uid: int) -> dict:
    tests, groups = await asyncio.gather(repo.list_owner_tests(uid, limit=100), repo.list_owner_groups(uid))
    return {
        "groups": len(groups),
        "students": sum(g.get("member_count", 0) for g in groups),
        "active_tests": sum(1 for t in tests if t["status"] == "active"),
        "total_tests": len(tests),
    }


async def children_info(parent_id: int) -> list[dict]:
    """Ota-onaning farzandlari: ism, o'rtacha %, bajarilmagan va kutilayotgan vazifalar soni."""
    from src.services import matrix as mx
    from src.services.roles import SUPER_ADMIN
    parent = await repo.get_user(parent_id)
    kids = await repo.get_users((parent or {}).get("children") or [])
    out = []
    for sid, kid in sorted(kids.items(), key=lambda kv: (kv[1].get("full_name") or "")):
        try:
            p = await mx.student_profile(parent_id, SUPER_ADMIN, sid)   # ota-ona o'z farzandi uchun to'liq ko'rinish
        except Exception:  # noqa: BLE001
            continue
        st = p["stats"]
        out.append({"id": sid, "name": kid.get("full_name") or "", "groups": [g["name"] for g in p["student"]["groups"]],
                    "avg": st["avg"], "solved": st["solved"], "missing": st["homework_missing"],
                    "pending": st["homework_pending"]})
    return out


async def parent_summary(parent_id: int) -> str:
    from html import escape as esc
    kids = await children_info(parent_id)
    if not kids:
        return "👪 Hozircha farzand biriktirilmagan."
    lines = ["👪 <b>Farzandlarim</b>", ""]
    for k in kids:
        avg = "—" if k["avg"] is None else f"{k['avg']:g}%"
        warn = f" · ⚠️ bajarilmagan: <b>{k['missing']}</b>" if k["missing"] else ""
        lines.append(f"👤 <b>{esc(k['name'])}</b>\n<blockquote>📊 O'rtacha: {avg} · yechgan: {k['solved']}\n"
                     f"⏳ Kutilayotgan vazifa: {k['pending']}{warn}</blockquote>")
    return "\n".join(lines)
