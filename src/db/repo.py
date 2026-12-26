"""Firestore bilan ishlash (barcha kolleksiyalar).

Har bir funksiya sinxron yozilgan va `@aio` bilan async qilingan.
Qaytariladigan hujjatlar oddiy `dict`, `id` maydoni qo'shilgan holda.
"""
from __future__ import annotations

import re
import secrets
import string
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from google.api_core.exceptions import AlreadyExists, NotFound
from google.cloud.firestore_v1 import Query
from google.cloud.firestore_v1.base_query import FieldFilter
from google.cloud.firestore_v1.field_path import FieldPath

from src.db.client import ArrayRemove, ArrayUnion, Increment, aio, db, transactional

USERS, GROUPS, TESTS, SUBS, INVITES, META, FSM = (
    "users", "groups", "tests", "submissions", "teacher_invites", "meta", "fsm",
)
CONTENT_PART_SIZE = 200
INVITE_TTL = timedelta(days=7)


class DuplicateSubmission(Exception):
    pass


# ── tejamkorlik: o'zgarmas ma'lumot keshi va "o'zgarish hisoblagichi" ──
# Savollar matni va kalit test yaratilgach o'zgarmaydi — qayta-qayta o'qimaymiz.
_IMMUTABLE: dict[tuple, Any] = {}
_IMMUTABLE_MAX = 200
# Natijalar/a'zolar o'zgarganda oshadi: jurnal keshi shu bilan eskiradi (shu nusxada darhol, boshqalarda TTL bilan)
GEN = [0]


def bump() -> None:
    GEN[0] += 1


def _remember(key: tuple, value: Any) -> Any:
    if len(_IMMUTABLE) >= _IMMUTABLE_MAX:
        _IMMUTABLE.pop(next(iter(_IMMUTABLE)))
    _IMMUTABLE[key] = value
    return value


def now() -> datetime:
    return datetime.now(timezone.utc)


def _d(snap) -> dict | None:
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    data["id"] = snap.id
    return data


def _where(field: str, op: str, value: Any) -> FieldFilter:
    return FieldFilter(field, op, value)


def _member_path(uid: int | str) -> str:
    return FieldPath("members", str(uid)).to_api_repr()


def _rand(n: int) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def name_fields(full_name: str) -> dict:
    lc = " ".join(full_name.lower().split())
    return {"full_name": " ".join(full_name.split()), "name_lc": lc, "name_tokens": sorted(set(lc.split()))}


# ───────────────────────────── users ─────────────────────────────

@aio
def get_user(uid: int) -> dict | None:
    return _d(db().collection(USERS).document(str(uid)).get())


@aio
def get_users(uids: Iterable[int]) -> dict[int, dict]:
    refs = [db().collection(USERS).document(str(u)) for u in set(uids)]
    if not refs:
        return {}
    out = {}
    for snap in db().get_all(refs):
        d = _d(snap)
        if d:
            out[int(d["id"])] = d
    return out


@aio
def register_user(uid: int, full_name: str, username: str | None, signup: str | None = None) -> dict:
    """Ism saqlaydi. Hujjat oldindan bor bo'lsa (masalan /admin qo'shgan "stub") — rolini saqlab qoladi.
    signup: ro'yxatdan o'tish yo'li (bir marta yoziladi; endi har doim 'student')."""
    ref = db().collection(USERS).document(str(uid))
    snap = ref.get()
    data = {**name_fields(full_name), "tg_id": uid, "tg_username": username, "last_seen_at": now()}
    if snap.exists:
        if signup and not (snap.to_dict() or {}).get("signup"):
            data["signup"] = signup
        ref.update(data)
    else:
        data.update(role="student", group_ids=[], settings={"notify": True}, created_at=now(), signup=signup)
        ref.set(data)
    return _d(ref.get())


@aio
def rename_user(uid: int, full_name: str, group_ids: list[str]) -> None:
    batch = db().batch()
    batch.update(db().collection(USERS).document(str(uid)), name_fields(full_name))
    for gid in group_ids:
        batch.update(db().collection(GROUPS).document(gid), {f"{_member_path(uid)}.name": " ".join(full_name.split())})
    batch.commit()


@aio
def set_mcp_token(uid: int, enable: bool = True) -> str | None:
    """Claude (MCP) ulanishi uchun maxfiy kalit: bazada faqat xesh. Yangisi eskisini bekor qiladi; enable=False — o'chiradi."""
    import hashlib
    import secrets
    ref = db().collection(USERS).document(str(uid))
    if not enable:
        ref.update({"mcp_hash": None})
        return None
    token = secrets.token_urlsafe(32)
    ref.update({"mcp_hash": hashlib.sha256(token.encode()).hexdigest(), "mcp_created": now()})
    return token


@aio
def get_user_by_mcp_hash(h: str) -> dict | None:
    for s in db().collection(USERS).where(filter=_where("mcp_hash", "==", h)).limit(1).stream():
        return _d(s)
    return None


SEEN_EVERY_S = 3600   # faollik belgisi soatiga ko'pi bilan 1 marta yoziladi (Firestore yozuvlarini tejash)


@aio
def touch_user(uid: int, user: dict | None) -> None:
    """Foydalanuvchi faolligini (last_seen_at) yozadi — faqat oxirgi yozuvga 1 soatdan ko'p bo'lgan bo'lsa. Qo'shimcha o'qish yo'q."""
    if not user or not user.get("full_name"):
        return
    last = user.get("last_seen_at")
    if last and (now() - last).total_seconds() < SEEN_EVERY_S:
        return
    db().collection(USERS).document(str(uid)).update({"last_seen_at": now()})
    user["last_seen_at"] = now()


@aio
def rename_student_everywhere(uid: int, full_name: str, group_ids: list[str]) -> None:
    """Ustoz o'quvchi ismini to'g'rilaganda: profil, guruh a'zolari va avvalgi natijalardagi ism ham yangilanadi."""
    name = " ".join(full_name.split())
    batch = db().batch()
    batch.update(db().collection(USERS).document(str(uid)), name_fields(name))
    for gid in group_ids:
        batch.update(db().collection(GROUPS).document(gid), {f"{_member_path(uid)}.name": name})
    batch.commit()
    subs = list(db().collection(SUBS).where(filter=_where("student_id", "==", uid)).stream())
    for i in range(0, len(subs), 400):
        b = db().batch()
        for s in subs[i:i + 400]:
            b.update(s.reference, {"student_name": name})
        b.commit()
    bump()


def teacher_until(days: int | None) -> datetime | None:
    """Ustozlik tugash vaqti: days=None → umrbod."""
    return now() + timedelta(days=days) if days else None


@aio
def set_role(uid: int, role: str, until: datetime | None = None) -> None:
    """role='teacher' bo'lsa `until` — ustozlik tugash vaqti (None → umrbod)."""
    ref = db().collection(USERS).document(str(uid))
    fields = {"role": role, "teacher_until": until if role == "teacher" else None}
    if ref.get().exists:
        ref.update(fields)
    else:  # hali botga kirmagan — "stub" hujjat; ro'yxatdan o'tganda rol saqlanadi
        ref.set({"tg_id": uid, "full_name": None, **fields, "group_ids": [],
                 "settings": {"notify": True}, "created_at": now()})


@aio
def list_teachers() -> list[dict]:
    q = db().collection(USERS).where(filter=_where("role", "==", "teacher"))
    return [_d(s) for s in q.stream()]


@aio
def claim_user_week(uid: int, week: str) -> bool:
    """Atomik: haftalik xulosa shu hafta uchun faqat bir marta yuboriladi."""
    client = db()
    ref = client.collection(USERS).document(str(uid))

    @transactional
    def run(tx) -> bool:
        snap = ref.get(transaction=tx)
        if not snap.exists or (snap.to_dict() or {}).get("digest_week") == week:
            return False
        tx.update(ref, {"digest_week": week})
        return True

    return run(client.transaction())


@aio
def update_user_setting(uid: int, key: str, value: Any) -> None:
    db().collection(USERS).document(str(uid)).update({f"settings.{key}": value})


@aio
def search_users_global(q: str, limit: int = 30, scan: int = 5000) -> list[dict]:
    """Super-admin qidiruvi: ism/familiyaning istalgan qismi bo'yicha (Firestore'da substring qidiruv yo'q,
    shuning uchun faqat kerakli maydonlar o'qilib, xotirada filtrlanadi)."""
    words = " ".join(q.lower().split()).split()
    if not words:
        return []
    out = []
    for s in db().collection(USERS).select(["full_name", "name_lc", "tg_username"]).limit(scan).stream():
        u = _d(s)
        if u.get("name_lc") and all(w in u["name_lc"] for w in words):
            out.append(u)
    return sorted(out, key=lambda u: u["name_lc"])[:limit]


# ───────────────────────────── teacher_invites ─────────────────────────────

@aio
def create_invite(created_by: int, days: int | None = None) -> str:
    """days — ustozlik muddati (kun), None → umrbod. Havolaning o'zi INVITE_TTL ichida ishlatilishi kerak."""
    token = secrets.token_urlsafe(18)
    db().collection(INVITES).document(token).set(
        {"created_by": created_by, "created_at": now(), "days": days, "used": False, "used_by": None,
         "used_at": None})
    return token


@aio
def redeem_invite(token: str, uid: int) -> tuple[str, datetime | None]:
    """('ok' | 'missing' | 'used' | 'expired', ustozlik tugash vaqti). Bitta token faqat bir marta ishlaydi."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token or ""):
        return "missing", None   # Firestore hujjat nomi bo'lib bo'lmaydigan (bo'sh, "/" li) qiymatlar — havola noto'g'ri
    client = db()
    inv_ref = client.collection(INVITES).document(token)
    user_ref = client.collection(USERS).document(str(uid))

    @transactional
    def run(tx) -> tuple[str, datetime | None]:
        snap = inv_ref.get(transaction=tx)
        if not snap.exists:
            return "missing", None
        inv = snap.to_dict()
        if inv.get("used"):
            return "used", None
        if inv["created_at"] + INVITE_TTL < now():
            return "expired", None
        until = teacher_until(inv.get("days"))
        tx.update(inv_ref, {"used": True, "used_by": uid, "used_at": now()})
        tx.update(user_ref, {"role": "teacher", "teacher_until": until})
        return "ok", until

    return run(client.transaction())


# ───────────────────────────── groups ─────────────────────────────

@aio
def create_group(owner_id: int, name: str) -> dict:
    ref = db().collection(GROUPS).document(f"g_{_rand(10)}")
    data = {"name": name, "owner_id": owner_id, "invite_code": _rand(8), "members": {},
            "member_count": 0, "test_ids": [], "is_archived": False, "created_at": now()}
    ref.set(data)
    return {**data, "id": ref.id}


@aio
def get_group(gid: str) -> dict | None:
    if not gid or "/" in gid or gid in (".", "..") or (gid.startswith("__") and gid.endswith("__")):
        return None   # so'rov tanasidan kelgan yaroqsiz ID — Firestore 500 bermasin
    return _d(db().collection(GROUPS).document(gid).get())


@aio
def get_groups(gids: Iterable[str]) -> dict[str, dict]:
    refs = [db().collection(GROUPS).document(g) for g in set(gids) if g]
    out = {}
    for snap in db().get_all(refs) if refs else []:
        d = _d(snap)
        if d:
            out[d["id"]] = d
    return out


@aio
def get_group_by_invite(code: str) -> dict | None:
    q = db().collection(GROUPS).where(filter=_where("invite_code", "==", code)).limit(1)
    for s in q.stream():
        return _d(s)
    return None


@aio
def list_owner_groups(owner_id: int) -> list[dict]:
    q = (db().collection(GROUPS).where(filter=_where("owner_id", "==", owner_id))
         .order_by("created_at", direction=Query.DESCENDING))
    return [g for g in (_d(s) for s in q.stream()) if not g.get("is_archived")]


@aio
def add_member(gid: str, uid: int, name: str) -> str:
    """'added' | 'already'"""
    bump()
    client = db()
    g_ref = client.collection(GROUPS).document(gid)
    u_ref = client.collection(USERS).document(str(uid))

    @transactional
    def run(tx) -> str:
        g = g_ref.get(transaction=tx).to_dict() or {}
        if str(uid) in (g.get("members") or {}):
            return "already"
        tx.update(g_ref, {_member_path(uid): {"name": name, "joined_at": now()}, "member_count": Increment(1)})
        tx.update(u_ref, {"group_ids": ArrayUnion([gid])})
        return "added"

    return run(client.transaction())


@aio
def remove_member(gid: str, uid: int) -> bool:
    bump()
    client = db()
    g_ref = client.collection(GROUPS).document(gid)
    u_ref = client.collection(USERS).document(str(uid))

    @transactional
    def run(tx) -> bool:
        g = g_ref.get(transaction=tx).to_dict() or {}
        if str(uid) not in (g.get("members") or {}):
            return False
        from src.db.client import DELETE_FIELD
        tx.update(g_ref, {_member_path(uid): DELETE_FIELD, "member_count": Increment(-1)})
        tx.update(u_ref, {"group_ids": ArrayRemove([gid])})
        return True

    return run(client.transaction())


@aio
def regenerate_invite(gid: str) -> str:
    code = _rand(8)
    db().collection(GROUPS).document(gid).update({"invite_code": code})
    return code


@aio
def archive_group(gid: str) -> None:
    bump()
    """Guruhni o'chirish (yumshoq): ro'yxatdan va a'zolarning profilidan yo'qoladi, havola ishlamaydi.
    Testlar va natijalar saqlanib qoladi."""
    client = db()
    ref = client.collection(GROUPS).document(gid)
    members = [int(u) for u in ((ref.get().to_dict() or {}).get("members") or {})]
    ref.update({"is_archived": True, "archived_at": now(), "invite_code": _rand(12)})
    for i in range(0, len(members), 400):   # Firestore: bitta paketda ko'pi bilan 500 ta yozuv
        batch = client.batch()
        for uid in members[i:i + 400]:
            batch.update(client.collection(USERS).document(str(uid)), {"group_ids": ArrayRemove([gid])})
        batch.commit()


# ───────────────────────────── tests ─────────────────────────────

CODES = "test_codes"
CODE_MIN, CODE_MAX = 100_000, 999_999   # 6 xonali, tasodifiy (taxmin qilib bo'lmaydi)


def _reserve_code(client, test_id: str) -> int:
    """Tasodifiy unikal kod. `test_codes/{kod}` hujjatini create() bilan band qilish atomik: ikki test bir kodni ololmaydi."""
    for _ in range(30):
        code = secrets.randbelow(CODE_MAX - CODE_MIN + 1) + CODE_MIN
        try:
            client.collection(CODES).document(str(code)).create({"test_id": test_id, "created_at": now()})
            return code
        except AlreadyExists:
            continue
    raise RuntimeError("Test kodi yaratib bo'lmadi (juda ko'p to'qnashuv)")


@aio
def create_test(meta: dict, questions: list[dict] | None, key: dict[str, list[str]]) -> dict:
    """meta — tests hujjati maydonlari (code/stats/... shu yerda qo'shiladi)."""
    client = db()
    test_id = f"t_{_rand(12)}"
    code = _reserve_code(client, test_id)
    ref = client.collection(TESTS).document(test_id)
    parts = [questions[i:i + CONTENT_PART_SIZE] for i in range(0, len(questions or []), CONTENT_PART_SIZE)]
    data = {**meta, "code": code, "content_parts": len(parts), "status": "active",
            "stats": {"submissions": 0, "sum_percent": 0.0}, "broadcast": None,
            "created_at": now(), "finished_at": None}
    batch = client.batch()
    batch.set(ref, data)
    batch.set(ref.collection("private").document("key"), {"answers": key})
    for i, part in enumerate(parts):
        batch.set(ref.collection("content").document(f"part_{i}"), {"questions": part})
    if meta.get("group_id"):
        batch.update(client.collection(GROUPS).document(meta["group_id"]), {"test_ids": ArrayUnion([ref.id])})
    batch.commit()
    return {**data, "id": ref.id}


@aio
def recode_test(tid: str) -> tuple[int, int]:
    """Mavjud testga yangi tasodifiy kod berish (eski ketma-ket kodlarni almashtirish). Natijalardagi kod ham yangilanadi."""
    client = db()
    ref = client.collection(TESTS).document(tid)
    old = int(ref.get().to_dict()["code"])
    new = _reserve_code(client, tid)
    ref.update({"code": new})
    snaps = list(client.collection(SUBS).where(filter=_where("test_id", "==", tid)).stream())
    for i in range(0, len(snaps), 400):
        batch = client.batch()
        for sn in snaps[i:i + 400]:
            batch.update(sn.reference, {"test_code": new})
        batch.commit()
    return old, new


@aio
def get_test(tid: str) -> dict | None:
    return _d(db().collection(TESTS).document(tid).get())


@aio
def get_tests(tids: Iterable[str]) -> dict[str, dict]:
    refs = [db().collection(TESTS).document(t) for t in set(tids) if t]
    out = {}
    for snap in db().get_all(refs) if refs else []:
        d = _d(snap)
        if d:
            out[d["id"]] = d
    return out


@aio
def get_test_by_code(code: int) -> dict | None:
    for s in db().collection(TESTS).where(filter=_where("code", "==", code)).limit(1).stream():
        return _d(s)
    return None


@aio
def get_key(tid: str) -> dict[str, list[str]]:
    import copy
    if ("key", tid) in _IMMUTABLE:
        return copy.deepcopy(_IMMUTABLE[("key", tid)])
    snap = db().collection(TESTS).document(tid).collection("private").document("key").get()
    out = (snap.to_dict() or {}).get("answers", {}) if snap.exists else {}
    if out:
        _remember(("key", tid), copy.deepcopy(out))
    return out


@aio
def get_content(tid: str, parts: int) -> list[dict]:
    import copy
    if not parts:
        return []
    if ("content", tid, parts) in _IMMUTABLE:
        return copy.deepcopy(_IMMUTABLE[("content", tid, parts)])
    col = db().collection(TESTS).document(tid).collection("content")
    snaps = db().get_all([col.document(f"part_{i}") for i in range(parts)])
    by_id = {s.id: (s.to_dict() or {}).get("questions", []) for s in snaps if s.exists}
    out: list[dict] = []
    for i in range(parts):
        out.extend(by_id.get(f"part_{i}", []))
    for q in out:  # Firestore map kalitlar tartibini saqlamaydi → A, B, C, ... tartibida qaytarish
        if isinstance(q.get("options"), dict):
            q["options"] = dict(sorted(q["options"].items()))
    if out:
        _remember(("content", tid, parts), copy.deepcopy(out))
    return out


@aio
def list_owner_tests(owner_id: int, limit: int = 50) -> list[dict]:
    q = (db().collection(TESTS).where(filter=_where("owner_id", "==", owner_id))
         .order_by("created_at", direction=Query.DESCENDING).limit(limit))
    return [_d(s) for s in q.stream()]


@aio
def update_test(tid: str, fields: dict) -> None:
    db().collection(TESTS).document(tid).update(fields)


@aio
def list_expired_active(at: datetime) -> list[dict]:
    q = (db().collection(TESTS).where(filter=_where("status", "==", "active"))
         .where(filter=_where("deadline", "<=", at)))
    return [_d(s) for s in q.stream()]


@aio
def list_deadline_passed(at: datetime, window_days: int = 3, since: datetime | None = None) -> list[dict]:
    """Muddati [since yoki at - window_days, at] oralig'ida o'tgan testlar (bitta maydon bo'yicha oraliq — indeks shart emas)."""
    lo = max(since, at - timedelta(days=window_days)) if since else at - timedelta(days=window_days)
    q = (db().collection(TESTS).where(filter=_where("deadline", "<=", at))
         .where(filter=_where("deadline", ">=", lo)))
    return [_d(s) for s in q.stream()]


@aio
def claim_missed_notice(tid: str) -> bool:
    """Atomik: «muddat o'tdi» xabarini faqat bitta jarayon yuboradi (True — shu jarayon oldi)."""
    client = db()
    ref = client.collection(TESTS).document(tid)

    @transactional
    def run(tx) -> bool:
        snap = ref.get(transaction=tx)
        if not snap.exists or (snap.to_dict() or {}).get("missed_notified"):
            return False
        tx.update(ref, {"missed_notified": True})
        return True

    return run(client.transaction())


@aio
def claim_flag(tid: str, field: str) -> bool:
    """Atomik bir martalik belgi (masalan, eslatma yuborilgan): True — shu jarayon birinchi bo'lib belgiladi."""
    client = db()
    ref = client.collection(TESTS).document(tid)

    @transactional
    def run(tx) -> bool:
        snap = ref.get(transaction=tx)
        if not snap.exists or (snap.to_dict() or {}).get(field):
            return False
        tx.update(ref, {field: True})
        return True

    return run(client.transaction())


BROADCAST_LEASE_S = 90   # Vercel maxDuration (60 s) dan katta: egasi to'xtab qolsa ham ijara o'zi tugaydi


@aio
def claim_finish(tid: str, total: int) -> bool:
    """Atomik: faol testni «yakunlangan» qiladi. True — shu jarayon yakunladi (ustozga reyting shu jarayon yuboradi)."""
    client = db()
    ref = client.collection(TESTS).document(tid)

    @transactional
    def run(tx) -> bool:
        snap = ref.get(transaction=tx)
        if not snap.exists or (snap.to_dict() or {}).get("status") == "finished":
            return False
        tx.update(ref, {"status": "finished", "finished_at": now(),
                        "broadcast": {"status": "partial", "cursor": 0, "total": total}})
        return True

    return run(client.transaction())


@aio
def claim_broadcast(tid: str) -> tuple[bool, dict]:
    """Ommaviy xabarni bir vaqtda faqat bitta jarayon yuboradi (aks holda o'quvchilar natijani ikki marta oladi).
    (True, broadcast) — ijara olindi; (False, broadcast) — tugagan yoki boshqa jarayon yuboryapti (`busy`)."""
    client = db()
    ref = client.collection(TESTS).document(tid)

    @transactional
    def run(tx) -> tuple[bool, dict]:
        snap = ref.get(transaction=tx)
        bc = dict(((snap.to_dict() or {}) if snap.exists else {}).get("broadcast") or {})
        if bc.get("status") != "partial":
            return False, bc
        if bc.get("lease") and bc["lease"] > now():
            return False, {**bc, "busy": True}
        tx.update(ref, {"broadcast.lease": now() + timedelta(seconds=BROADCAST_LEASE_S)})
        return True, bc

    return run(client.transaction())


@aio
def claim_resend(tid: str, cooldown_s: int) -> bool:
    """Natijalarni qayta yuborish: `cooldown_s` ichida faqat bir marta (atomik — ikki marta bosish ikki marta yubormaydi)."""
    client = db()
    ref = client.collection(TESTS).document(tid)

    @transactional
    def run(tx) -> bool:
        snap = ref.get(transaction=tx)
        last = ((snap.to_dict() or {}) if snap.exists else {}).get("results_resent_at")
        if not snap.exists or (last and (now() - last).total_seconds() < cooldown_s):
            return False
        tx.update(ref, {"results_resent_at": now()})
        return True

    return run(client.transaction())


@aio
def list_deadline_between(lo: datetime, hi: datetime) -> list[dict]:
    """Muddati (lo, hi] oralig'idagi testlar (bitta maydon bo'yicha oraliq — indeks shart emas)."""
    q = (db().collection(TESTS).where(filter=_where("deadline", ">", lo)).where(filter=_where("deadline", "<=", hi)))
    return [_d(s) for s in q.stream()]


@aio
def list_partial_broadcasts() -> list[dict]:
    q = db().collection(TESTS).where(filter=_where("broadcast.status", "==", "partial"))
    return [_d(s) for s in q.stream()]


# ───────────────────────────── submissions ─────────────────────────────

def submission_id(tid: str, uid: int) -> str:
    return f"{tid}_{uid}"


def _hist(sub: dict, no: int) -> dict:
    st, end = sub.get("started_at"), sub.get("submitted_at")
    return {"no": no, "percent": sub["percent"], "correct": sub["correct"], "total": sub["total"],
            "submitted_at": end, "started_at": st, "duration_s": max(0, int((end - st).total_seconds())) if st and end else None,
            "answers": sub.get("answers"), "wrong": sub.get("wrong"), "away_count": int(sub.get("away_count") or 0),
            "away_s": int(sub.get("away_s") or 0), "late": bool(sub.get("is_late")), "source": sub.get("source")}


_BEST_FIELDS = ("answers", "wrong", "correct", "total", "percent", "submitted_at", "is_late", "source", "started_at",
                "away_count", "away_s")


@aio
def create_submission(sub: dict, max_attempts: int = 1, expected_no: int | None = None) -> dict:
    """Atomik. Birinchi urinish — yangi hujjat; keyingilari (max_attempts gacha) — eng yaxshi natija saqlanadi,
    barcha urinishlar `history`da. Limit tugagan bo'lsa — DuplicateSubmission.
    Qaytaradi: shu urinishning o'z natijasi + attempt_no / best_percent (ranking esa eng yaxshisini ko'radi)."""
    client = db()
    ref = client.collection(SUBS).document(submission_id(sub["test_id"], sub["student_id"]))
    test_ref = client.collection(TESTS).document(sub["test_id"])

    @transactional
    def run(tx) -> dict:
        snap = ref.get(transaction=tx)
        if not snap.exists:
            no = expected_no or 1   # oldingi «Boshlash» vaqti tugab topshirilmagan bo'lsa, raqam 1 dan katta bo'lishi mumkin
            if no > max_attempts:
                raise DuplicateSubmission()
            tx.create(ref, {**sub, "attempts_used": no, "best_no": no, "history": [_hist(sub, no)]})
            tx.update(test_ref, {"stats.submissions": Increment(1), "stats.sum_percent": Increment(sub["percent"])})
            return {**sub, "id": ref.id, "attempt_no": no, "best_percent": sub["percent"]}
        cur = snap.to_dict()
        used = int(cur.get("attempts_used", 1))
        no = expected_no or used + 1
        if no <= used or no > max_attempts:
            # limit tugagan yoki shu «Boshlash» allaqachon topshirilgan (qo'sh bosish) — qayta hisoblamaymiz
            raise DuplicateSubmission()
        upd: dict[str, Any] = {"attempts_used": no,
                               "history": (cur.get("history") or [_hist(cur, 1)]) + [_hist(sub, no)]}
        best = cur["percent"]
        # Urinishlar bonussiz solishtiriladi; ustoz qo'shgan bonus esa yangi eng yaxshi natijaga ham o'tadi
        from src.core.grading import calc_percent
        if sub["percent"] > calc_percent(cur["correct"], 0, cur["total"]):
            best = calc_percent(sub["correct"], float(cur.get("bonus") or 0), sub["total"])
            upd.update({k: sub.get(k) for k in _BEST_FIELDS})
            upd.update(best_no=no, percent=best)
            tx.update(test_ref, {"stats.sum_percent": Increment(best - cur["percent"])})
        tx.update(ref, upd)
        return {**sub, "id": ref.id, "attempt_no": no, "best_percent": best}

    res = run(client.transaction())
    bump()
    return res


@aio
def get_submission(sid: str) -> dict | None:
    return _d(db().collection(SUBS).document(sid).get())


@aio
def mark_fixed(sid: str, num: int) -> None:
    """Xatolar ustida ishlash: savol mashqda to'g'ri yechildi (natija shu orada o'chirilgan bo'lsa — jim o'tadi)."""
    try:
        db().collection(SUBS).document(sid).update({"fixed": ArrayUnion([int(num)])})
    except NotFound:
        pass


@aio
def get_attempt(tid: str, uid: int) -> dict | None:
    """O'quvchining testni boshlash yozuvi (1 soatlik taymer shundan sanaladi)."""
    snap = db().collection(TESTS).document(tid).collection("attempts").document(str(uid)).get()
    return snap.to_dict() if snap.exists else None


@aio
def start_attempt(tid: str, uid: int, limit_min: int, no: int = 1, lapsed: dict | None = None) -> dict:
    """«Boshlash» yozuvi (taymer shundan sanaladi). Shu urinish uchun yozuv bor bo'lsa — o'sha qaytadi
    (taymer qayta boshlanmaydi); bo'lmasa (yoki oldingi urinishniki bo'lsa) — yangi yoziladi."""
    ref = db().collection(TESTS).document(tid).collection("attempts").document(str(uid))
    started = now()
    data = {"student_id": uid, "no": no, "started_at": started, "expires_at": started + timedelta(minutes=limit_min)}
    try:
        ref.create(data)
        return data
    except AlreadyExists:
        cur = ref.get().to_dict()
        if int(cur.get("no", 1)) == no:
            return cur
        # vaqti tugab topshirilmagan oldingi «Boshlash»lar ustoz ko'rishi uchun saqlanadi
        data["lapsed"] = (cur.get("lapsed") or []) + ([lapsed] if lapsed else [])
        ref.set(data)
        return data


@aio
def list_active_group_tests(gids: Iterable[str]) -> list[dict]:
    """Guruhlardagi FAQAT faol testlar (yakunlanganlari o'qilmaydi). Faqat tenglik filtrlari — qo'shimcha indeks shart emas."""
    out = []
    for gid in set(g for g in gids if g):
        q = (db().collection(TESTS).where(filter=_where("group_id", "==", gid))
             .where(filter=_where("status", "==", "active")))
        out.extend(_d(s) for s in q.stream())
    return out


@aio
def solved_test_ids(uid: int, tids: Iterable[str]) -> set[str]:
    """O'quvchi shu testlarning qaysilarini topshirgan — natija hujjatlari ID'si ma'lum (test_o'quvchi), shuning uchun
    butun natijalar tarixini emas, faqat kerakli hujjatlarni o'qiymiz."""
    tids = [t for t in set(tids) if t]
    if not tids:
        return set()
    refs = [db().collection(SUBS).document(submission_id(t, uid)) for t in tids]
    return {s.id[: -len(str(uid)) - 1] for s in db().get_all(refs) if s.exists}


@aio
def list_member_submissions(owner_id: int, member_ids: list[int]) -> list[dict]:
    """Ustoz testlari bo'yicha FAQAT shu a'zolarning natijalari (ustozning barcha natijalari o'rniga)."""
    out = []
    ids = list(member_ids)
    for i in range(0, len(ids), 30):
        q = (db().collection(SUBS).where(filter=_where("owner_id", "==", owner_id))
             .where(filter=_where("student_id", "in", ids[i:i + 30])))
        out.extend(_d(s) for s in q.stream())
    return out


@aio
def list_test_attempts(tid: str) -> list[dict]:
    """Testni boshlagan barcha o'quvchilarning «Boshlash» yozuvlari (topshirmaganlar ham)."""
    return [{**s.to_dict(), "student_id": int(s.id)} for s in db().collection(TESTS).document(tid).collection("attempts").stream()]


@aio
def list_test_submissions(tid: str) -> list[dict]:
    q = (db().collection(SUBS).where(filter=_where("test_id", "==", tid))
         .order_by("percent", direction=Query.DESCENDING))
    return [_d(s) for s in q.stream()]


@aio
def list_group_submissions(gid: str) -> list[dict]:
    q = db().collection(SUBS).where(filter=_where("group_id", "==", gid))
    return [_d(s) for s in q.stream()]


@aio
def list_student_submissions(uid: int, limit: int = 300) -> list[dict]:
    q = (db().collection(SUBS).where(filter=_where("student_id", "==", uid))
         .order_by("submitted_at", direction=Query.DESCENDING).limit(limit))
    return [_d(s) for s in q.stream()]


@aio
def list_owner_submissions(owner_id: int, limit: int = 3000) -> list[dict]:
    """Ustoz testlariga berilgan barcha javoblar (guruh jurnalidagi qo'shimcha ustunlar uchun)."""
    q = (db().collection(SUBS).where(filter=_where("owner_id", "==", owner_id))
         .order_by("submitted_at", direction=Query.DESCENDING).limit(limit))
    return [_d(s) for s in q.stream()]


@aio
def list_owner_students(owner_id: int, limit: int = 3000) -> dict[int, str]:
    """Ustoz testlarini yechgan o'quvchilar: {student_id: student_name}."""
    q = (db().collection(SUBS).where(filter=_where("owner_id", "==", owner_id))
         .select(["student_id", "student_name"]).limit(limit))
    out: dict[int, str] = {}
    for s in q.stream():
        d = s.to_dict() or {}
        out.setdefault(int(d["student_id"]), d.get("student_name") or "")
    return out


@aio
def owner_has_student(owner_id: int, student_id: int) -> bool:
    q = (db().collection(SUBS).where(filter=_where("owner_id", "==", owner_id))
         .where(filter=_where("student_id", "==", student_id)).limit(1))
    return any(True for _ in q.stream())


@aio
def add_bonus(sid: str, delta: float) -> dict | None:
    client = db()
    ref = client.collection(SUBS).document(sid)

    @transactional
    def run(tx) -> dict | None:
        snap = ref.get(transaction=tx)
        if not snap.exists:
            return None
        s = snap.to_dict()
        from src.core.grading import calc_percent
        bonus = round(float(s.get("bonus", 0)) + delta, 2)
        percent = calc_percent(s["correct"], bonus, s["total"])
        tx.update(ref, {"bonus": bonus, "percent": percent})
        bump()
        tx.update(client.collection(TESTS).document(s["test_id"]),
                  {"stats.sum_percent": Increment(percent - s["percent"])})
        return {**s, "id": snap.id, "bonus": bonus, "percent": percent}

    return run(client.transaction())


# ───────────────────────────── fsm ─────────────────────────────

@aio
def fsm_get(key: str) -> dict:
    snap = db().collection(FSM).document(key).get()
    return snap.to_dict() or {} if snap.exists else {}


@aio
def fsm_set(key: str, fields: dict) -> None:
    # merge=[maydonlar] — ko'rsatilgan maydonlar BUTUNLAY almashtiriladi (data ichidan o'chirilgan kalitlar qolib ketmaydi)
    db().collection(FSM).document(key).set({**fields, "updated_at": now()}, merge=[*fields, "updated_at"])


@aio
def list_all_users(limit: int = 5000) -> list[dict]:
    """Super-admin: barcha foydalanuvchilar (faqat ro'yxat uchun kerakli maydonlar)."""
    fields = ["full_name", "name_lc", "tg_username", "role", "teacher_until", "created_at", "last_seen_at", "group_ids"]
    return [_d(s) for s in db().collection(USERS).select(fields).limit(limit).stream()]



