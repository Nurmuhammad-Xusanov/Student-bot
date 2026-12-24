"""«Xato / taklif» bo'limi: hisobotlar Firestore'dagi `fix_reports` navbatiga yoziladi.
Ularni ustozning noutbukidagi ishchi (alohida loyiha: student-bot-autofix) oladi, Claude Code bilan tuzatadi va PR ochadi.
Bu yerda KOD O'ZGARTIRILMAYDI — faqat qabul qilish, navbat va tugma bosilishini qayd qilish."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from src.config import get_settings
from src.db import repo
from src.db.client import Increment, aio, db, transactional
from src.services.roles import SUPER_ADMIN, effective_role

FIX, DRAFTS = "fix_reports", "fix_drafts"
META_ACCESS, META_COUNTER = "fix_access", "fix_counter"
MAX_DAILY = 10
MAX_ITEMS, MAX_TEXT = 12, 4000
STATUS_UZ = {"queued": "⏳ navbatda", "running": "⚙️ ishlanmoqda", "pr-ready": "✅ PR tayyor", "failed": "❌ xato",
             "merged": "🚀 chiqarildi", "closed": "🚫 bekor"}


def _today() -> str:
    return datetime.now(get_settings().tz).strftime("%Y-%m-%d")


@aio
def access_ids() -> set[int]:
    snap = db().collection(repo.META).document(META_ACCESS).get()
    return {int(x) for x in ((snap.to_dict() or {}).get("ids") or [])} if snap.exists else set()


async def can_use(uid: int, user: dict | None) -> bool:
    """Super-admin har doim; boshqalar — faqat super-admin ruxsat bergan ID'lar."""
    if effective_role(uid, user) == SUPER_ADMIN:
        return True
    return uid in await access_ids()


@aio
def set_access(uid: int, allow: bool) -> list[int]:
    ref = db().collection(repo.META).document(META_ACCESS)
    snap = ref.get()
    ids = {int(x) for x in ((snap.to_dict() or {}).get("ids") or [])} if snap.exists else set()
    (ids.add if allow else ids.discard)(int(uid))
    ref.set({"ids": sorted(ids)})
    return sorted(ids)


def validate_items(items: list[dict]) -> str | None:
    """Draft ichidagi xabarlar chegaralari. Xato matni (o'zbekcha) yoki None."""
    if not items:
        return "Qoralama bo'sh."
    if len(items) > MAX_ITEMS:
        return f"Bir hisobotda {MAX_ITEMS} tadan ortiq xabar bo'lmasin."
    if sum(len(i.get("text", "")) for i in items) > MAX_TEXT:
        return f"Matn juda uzun (eng ko'pi {MAX_TEXT} belgi)."
    return None


# ── qoralama: alohida hujjat + tranzaksiya. Albom (bir nechta rasm) parallel webhook'larda keladi —
#    FSM'da «o'qib-qo'shib-yozish» qilinsa, xabarlar bir-birini o'chirib yuboradi; «Fix qil» ikki marta bosilsa ham 2 ta hisobot chiqmaydi.
def _draft_ref(uid: int):
    return db().collection(DRAFTS).document(str(int(uid)))


@aio
def draft_reset(uid: int) -> None:
    _draft_ref(uid).delete()


@aio
def draft_add(uid: int, item: dict) -> tuple[list[dict], str | None]:
    """(qoralama, xato). Chegaradan oshsa xabar qo'shilmaydi."""
    client = db()
    ref = _draft_ref(uid)

    @transactional
    def _go(tx):
        items = list((ref.get(transaction=tx).to_dict() or {}).get("items") or [])
        err = validate_items(items + [item])
        if err:
            return items, err
        tx.set(ref, {"items": items + [item], "updated_at": repo.now()})
        return items + [item], None

    return _go(client.transaction(max_attempts=15))


@aio
def draft_take(uid: int) -> list[dict]:
    """Qoralamani bir marta oladi (o'qib o'chiradi)."""
    client = db()
    ref = _draft_ref(uid)

    @transactional
    def _go(tx):
        items = list((ref.get(transaction=tx).to_dict() or {}).get("items") or [])
        if items:
            tx.delete(ref)
        return items

    return _go(client.transaction())


@aio
def _count_today() -> int:
    return sum(1 for _ in db().collection(FIX).where(filter=repo.FieldFilter("day", "==", _today())).stream())


async def can_queue_more() -> bool:
    return await _count_today() < MAX_DAILY


@aio
def create_report(uid: int, items: list[dict]) -> int:
    """Navbatga qo'yadi; tartib raqami (ketma-ket butun son) qaytariladi — branch nomi shundan hosil bo'ladi."""
    client = db()
    counter = client.collection(repo.META).document(META_COUNTER)

    @transactional
    def _next(tx) -> int:
        snap = counter.get(transaction=tx)
        n = int((snap.to_dict() or {}).get("n", 0)) + 1
        while client.collection(FIX).document(str(n)).get(transaction=tx).exists:   # hisoblagich tozalangan bo'lsa ham ustiga yozmaymiz
            n += 1
        tx.set(counter, {"n": n})
        return n

    n = _next(client.transaction())
    title = next((" ".join(i["text"].split())[:60] for i in items if i["kind"] in ("text", "voice") and i.get("text")),
                 "(ovoz)" if any(i["kind"] == "voice" for i in items) else "(rasm)")
    client.collection(FIX).document(str(n)).set({
        "id": n, "reporter_id": int(uid), "created_at": repo.now(), "day": _today(), "status": "queued", "pending": True,
        "items": [{"kind": i["kind"], "text": i.get("text", ""), "file_id": i.get("file_id", "")} for i in items],
        "title": title, "starts": 0,
    })
    return n


@aio
def recent(uid: int | None = None, n: int = 5) -> list[dict]:
    q = db().collection(FIX)
    if uid is not None:
        q = q.where(filter=repo.FieldFilter("reporter_id", "==", int(uid)))
    docs = sorted((d.to_dict() for d in q.stream()), key=lambda d: d.get("id", 0), reverse=True)
    return docs[:n]


@aio
def get(rid: int) -> dict | None:
    snap = db().collection(FIX).document(str(int(rid))).get()
    return snap.to_dict() if snap.exists else None


@aio
def request_action(rid: int, action: str, by: int) -> bool:
    """PR tugmasi bosildi (merge/close): ishchi (noutbuk) uni bajaradi. Faqat 'pr-ready' holatda va bir marta."""
    assert action in ("merge", "close")
    client = db()
    ref = client.collection(FIX).document(str(int(rid)))

    @transactional
    def _go(tx) -> bool:
        snap = ref.get(transaction=tx)
        d = snap.to_dict() or {}
        if d.get("status") != "pr-ready" or d.get("action_req"):
            return False
        tx.update(ref, {"action_req": action, "action_by": int(by), "pending": True})
        return True

    return _go(client.transaction())
