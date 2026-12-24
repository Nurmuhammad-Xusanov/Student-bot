"""«Xato / taklif» bo'limi: hisobotlar Firestore'dagi `fix_reports` navbatiga yoziladi.
Ularni ustozning noutbukidagi ishchi (alohida loyiha: student-bot-autofix) oladi, Claude Code bilan tuzatadi va PR ochadi.
Bu yerda KOD O'ZGARTIRILMAYDI — faqat qabul qilish, navbat va tugma bosilishini qayd qilish."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from google.api_core.exceptions import AlreadyExists

from src.config import get_settings
from src.db import repo
from src.db.client import Increment, aio, db, transactional
from src.services.roles import SUPER_ADMIN, effective_role

FIX, DRAFTS = "fix_reports", "fix_drafts"
TAKE_LOCK_S = 60
META_ACCESS, META_COUNTER = "fix_access", "fix_counter"
MAX_DAILY = 10
MAX_ITEMS, MAX_TEXT = 12, 4000
STATUS_UZ = {"queued": "⏳ navbatda", "running": "⚙️ ishlanmoqda", "pr-ready": "✅ PR tayyor", "failed": "❌ xato",
             "merged": "🚀 chiqarildi", "closed": "🚫 bekor",
             "answered": "ℹ️ javob berildi"}
STATUS_SIMPLE = {"queued": "⏳ navbatda", "running": "⚙️ tayyorlanyapti", "pr-ready": "✅ tayyor — tasdig'ingizni kutyapti",
                 "failed": "😔 bajarilmadi", "merged": "🚀 botga qo'shildi", "closed": "🚫 bekor qilindi",
                 "answered": "💬 javob berildi"}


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


# ── qoralama: har bir xabar — alohida hujjat (fix_drafts/{uid}/items/{message_id}).
#    Albom (bir nechta rasm) parallel webhook'larda keladi: bitta ro'yxatga qo'shib yozish xabarlarni yo'qotadi yoki
#    tranzaksiya qulfida tiqiladi; alohida hujjatlarda to'qnashuv yo'q va tartib saqlanadi.
def _draft_col(uid: int):
    return db().collection(DRAFTS).document(str(int(uid))).collection("items")


@aio
def draft_reset(uid: int) -> None:
    for snap in _draft_col(uid).stream():
        snap.reference.delete()


@aio
def draft_add(uid: int, seq: int, item: dict) -> tuple[list[dict], str | None]:
    """(qoralama, xato). `seq` — Telegram message_id. Chegaradan oshsa xabar qo'shilmaydi."""
    col = _draft_col(uid)
    ref = col.document(f"{int(seq):020d}")
    ref.set(item)
    items = [s.to_dict() for s in col.stream()]
    err = validate_items(items)
    if err:
        ref.delete()
        items.remove(item)
    return items, err


@aio
def draft_take(uid: int) -> list[dict]:
    """Qoralamani bir marta oladi (o'qib o'chiradi) — «Fix qil» ikki marta bosilsa ham bitta hisobot.
    Qulf `create()` bilan olinadi (atomik): so'rovli tranzaksiya parallel chaqiruvlarda qulfda tiqilib xato berardi."""
    client = db()
    lock = client.collection(DRAFTS).document(str(int(uid)))
    try:
        lock.create({"at": repo.now()})
    except AlreadyExists:
        at = (lock.get().to_dict() or {}).get("at")
        if at and (repo.now() - at).total_seconds() < TAKE_LOCK_S:
            return []
        lock.set({"at": repo.now()})   # oldingi jarayon to'xtab qolgan — qulf eskirgan
    try:
        snaps = list(_draft_col(uid).stream())
        if snaps:
            batch = client.batch()
            for snap in snaps:
                batch.delete(snap.reference)
            batch.commit()
        return [snap.to_dict() for snap in snaps]
    finally:
        lock.delete()


@aio
def _count_today() -> int:
    return sum(1 for _ in db().collection(FIX).where(filter=repo.FieldFilter("day", "==", _today())).stream())


async def can_queue_more() -> bool:
    return await _count_today() < MAX_DAILY


@aio
def create_report(uid: int, items: list[dict], status_msg: int | None = None) -> int:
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
        "title": title, "starts": 0, "msgs": {str(int(uid)): status_msg} if status_msg else {},
    })
    return n


@aio
def set_status_msg(rid: int, chat_id: int, message_id: int) -> None:
    """Holat xabari raqami: ishchi yangisini yubormasdan shuni tahrirlaydi."""
    db().collection(FIX).document(str(int(rid))).update({f"msgs.`{int(chat_id)}`": int(message_id)})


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
