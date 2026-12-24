"""Super-admin: o'quvchini butunlay o'chirish. O'chirishdan oldin nusxasi `deleted_users`ga olinadi (xato bo'lsa tiklash uchun)."""
from __future__ import annotations

from src.config import get_settings
from src.db import repo
from src.db.client import ArrayRemove, DELETE_FIELD, Increment, aio, db, transactional

ARCHIVE = "deleted_users"
MAX_FOUND = 10


async def find(query: str) -> list[dict]:
    """ID yoki ism/familiya bo'yicha."""
    q = query.strip()
    if q.isascii() and q.isdigit() and len(q) <= 15:   # «²» ham isdigit() — int() yiqilardi
        u = await repo.get_user(int(q))
        return [u] if u else []
    return await repo.search_users_global(q, limit=MAX_FOUND)


@aio
def preview(uid: int) -> dict | None:
    """O'chirishdan oldin ko'rsatiladigan ma'lumot; `blocked` — o'chirib bo'lmaydigan sabab."""
    client = db()
    snap = client.collection(repo.USERS).document(str(uid)).get()
    if not snap.exists:
        return None
    user = {**snap.to_dict(), "id": int(uid)}
    subs = list(client.collection(repo.SUBS).where(filter=repo.FieldFilter("student_id", "==", int(uid))).stream())
    groups = [g.to_dict() or {} for g in
              (client.collection(repo.GROUPS).document(x).get() for x in user.get("group_ids") or []) if g.exists]

    def owns(col: str) -> bool:
        return any(client.collection(col).where(filter=repo.FieldFilter("owner_id", "==", int(uid))).limit(1).stream())

    blocked = None
    if int(uid) == get_settings().super_admin_id:
        blocked = "Super-adminni o'chirib bo'lmaydi."
    elif user.get("role") == "teacher" or owns(repo.GROUPS) or owns(repo.TESTS):
        blocked = "Bu ustoz (guruh yoki testlari bor) — o'chirib bo'lmaydi."
    return {"user": user, "groups": [g.get("name", "") for g in groups], "submissions": len(subs), "blocked": blocked}


@aio
def _delete(uid: int, by: int) -> dict:
    client = db()
    uid = int(uid)
    user_ref = client.collection(repo.USERS).document(str(uid))
    user = user_ref.get().to_dict() or {}
    subs = list(client.collection(repo.SUBS).where(filter=repo.FieldFilter("student_id", "==", uid)).stream())
    gids = list(user.get("group_ids") or [])

    # 1) zaxira nusxa
    archive = client.collection(ARCHIVE).document(f"{uid}_{int(repo.now().timestamp())}")
    archive.set({"user": user, "uid": uid, "deleted_at": repo.now(), "deleted_by": int(by)})
    for s in subs:
        archive.collection("submissions").document(s.id).set(s.to_dict())

    # 2) natijalar (test statistikasi bilan birga)
    test_ids = set()
    for s in subs:
        test_ref = client.collection(repo.TESTS).document(s.to_dict()["test_id"])
        test_ids.add(test_ref.id)

        @transactional
        def _one(tx, sub_ref=s.reference, t_ref=test_ref):
            cur = sub_ref.get(transaction=tx)
            if not cur.exists:
                return
            has_test = t_ref.get(transaction=tx).exists
            tx.delete(sub_ref)
            if has_test:
                tx.update(t_ref, {"stats.submissions": Increment(-1),
                                  "stats.sum_percent": Increment(-cur.to_dict().get("percent", 0))})

        _one(client.transaction())

    # 3) guruhlar va boshlangan urinishlar
    for gid in gids:
        g_ref = client.collection(repo.GROUPS).document(gid)
        g = g_ref.get().to_dict()
        if not g:
            continue
        test_ids.update(g.get("test_ids") or [])
        if str(uid) in (g.get("members") or {}):
            g_ref.update({repo._member_path(uid): DELETE_FIELD, "member_count": Increment(-1)})
        user_ref.update({"group_ids": ArrayRemove([gid])})
    for tid in test_ids:
        client.collection(repo.TESTS).document(tid).collection("attempts").document(str(uid)).delete()

    # 4) bot holati va profil
    bot_id = get_settings().bot_token.split(":")[0]
    client.collection(repo.FSM).document(f"{bot_id}:{uid}:{uid}").delete()
    user_ref.delete()
    repo.bump()
    return {"name": user.get("full_name") or str(uid), "submissions": len(subs), "groups": len(gids)}


async def delete_student(uid: int, by: int) -> dict | None:
    """None — topilmadi yoki o'chirish mumkin emas."""
    info = await preview(uid)
    if not info or info["blocked"]:
        return None
    res = await _delete(uid, by)
    from src.services import fixreports as fx
    await fx.draft_reset(uid)
    if uid in await fx.access_ids():
        await fx.set_access(uid, False)
    return res
