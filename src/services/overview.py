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
    tids = [t for g in groups.values() if not g.get("is_archived") for t in (g.get("test_ids") or [])]
    if not tids:
        return [], bool(groups)
    tests, subs = await asyncio.gather(repo.get_tests(tids), repo.list_student_submissions(uid, limit=300))
    solved = {s["test_id"] for s in subs}
    now = repo.now()
    pending = []
    for t in tests.values():
        if t["status"] != "active" or t["id"] in solved:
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
