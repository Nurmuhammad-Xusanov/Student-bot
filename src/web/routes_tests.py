"""Mini App API: profil, testlar (yaratish/import/yechish/boshqarish), ball qo'shish."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, Field

from src.bot.loader import bot_session
from src.core.grading import best_attempt_no, rank
from src.config import get_settings
from src.core.test_draft import AI_PROMPTS, DraftError, TestDraft, from_manual, parse_test_json
from src.db import repo
from src.services import matrix as mx
from src.services.deadlines import DEADLINE_RESET
from src.services.integrity import analyze
from src.services import practice
from src.services.overview import student_pending
from src.services.practice import review_status
from src.services.report_flow import send_report
from src.services.roles import can_manage
from src.services.submission_flow import (SubmitError, attempt_state, check_access, close_at, max_attempts_of, submit,
                                          time_limit_min)
from src.services.test_flow import DEFAULT_OPTIONS, announce_homework, create_test, finish_test, run_broadcast
from src.web.auth import Actor, current_actor, teacher_actor

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")
TEST_ID = r"^t_[A-Za-z0-9]{1,40}$"   # repo.create_test beradigan ID (yo'l ajratuvchi yoki band nomlar o'tmasin)


# ───────────────────────────── modellar ─────────────────────────────

class TestOptions(BaseModel):
    show_mistakes: bool = True
    reveal_key: bool = True
    notify: bool = True
    accept_late: bool = False
    max_attempts: int = Field(1, ge=1, le=3)   # o'quvchi testni necha marta yecha oladi (1–3)


class CreateCommon(BaseModel):
    group_id: str | None = None
    deadline: datetime | None = None
    options: TestOptions = Field(default_factory=TestOptions)


class ManualCreate(CreateCommon):
    title: str
    keyboard_type: str = "normal"
    questions: list[dict[str, Any]]


class JsonImport(CreateCommon):
    json_data: Any = Field(alias="json")
    dry_run: bool = False


class Away(BaseModel):
    """Mijoz hisoboti: test paytida ilovadan necha marta va jami necha soniya chiqib ketgan (ma'lumot sifatida — jazo emas)."""
    count: int = Field(0, ge=0, le=500)
    seconds: int = Field(0, ge=0, le=86400)


class SubmitBody(BaseModel):
    answers: dict[str, str]
    away: Away | None = None


class TestPatch(BaseModel):
    title: str | None = None
    deadline: datetime | None = None
    clear_deadline: bool = False
    show_mistakes: bool | None = None
    reveal_key: bool | None = None
    notify: bool | None = None
    accept_late: bool | None = None
    late_until: datetime | None = None          # kechikib qabul qilish tugaydigan vaqt (muddatdan keyin)
    clear_late_until: bool = False
    max_attempts: int | None = Field(None, ge=1, le=3)


class BonusBody(BaseModel):
    delta: float = Field(ge=-1000, le=1000)


# ───────────────────────────── yordamchilar ─────────────────────────────

def _test_out(t: dict) -> dict:
    st = t.get("stats") or {}
    n = st.get("submissions", 0)
    return {
        "id": t["id"], "code": t["code"], "title": t["title"], "group_id": t.get("group_id"),
        "kind": t.get("kind"), "source": t.get("source"), "keyboard_type": t["keyboard_type"],
        "question_count": t["question_count"], "question_types": t["question_types"],
        "options_count": t["options_count"], "has_text": t.get("has_text", False),
        "deadline": t.get("deadline"), "close_at": close_at(t), "time_limit_min": time_limit_min(t), "status": t["status"], "created_at": t.get("created_at"),
        **{k: t.get(k, v) for k, v in DEFAULT_OPTIONS.items()},
        "stats": {"submissions": n, "avg": round(st.get("sum_percent", 0) / n, 1) if n else None},
        "broadcast": t.get("broadcast"),
    }


async def _managed_test(tid: str, actor: Actor) -> dict:
    t = await repo.get_test(tid)
    if not can_manage(actor.uid, actor.role, t):
        raise HTTPException(404, "Test topilmadi.")
    return t


async def _check_group(group_id: str | None, actor: Actor) -> dict | None:
    if not group_id:
        return None
    g = await repo.get_group(group_id)
    if not can_manage(actor.uid, actor.role, g) or g.get("is_archived"):
        raise HTTPException(404, "Guruh topilmadi.")
    return g


def _check_deadline(dl: datetime | None) -> datetime | None:
    if dl is None:
        return None
    if dl.tzinfo is None:
        dl = dl.replace(tzinfo=timezone.utc)
    if dl <= repo.now():
        raise HTTPException(400, "Tugash vaqti kelajakda bo'lishi kerak.")
    if dl.year > 2100:   # 9999-yil — vaqt mintaqasiga o'girishda OverflowError
        raise HTTPException(400, "Tugash vaqti juda uzoq.")
    return dl


async def _create(draft: TestDraft, body: CreateCommon, actor: Actor) -> dict:
    group = await _check_group(body.group_id, actor)
    t = await create_test(draft, owner_id=actor.uid, group_id=group["id"] if group else None,
                          deadline=_check_deadline(body.deadline), options=body.options.model_dump())
    notified = {"sent": 0, "total": 0}
    if group:
        try:
            async with bot_session() as bot:
                notified = await announce_homework(bot, t, group)
        except Exception:  # noqa: BLE001 — xabar yuborilmasa ham test yaratilgan bo'ladi
            log.exception("homework announce failed")
    return {"test": _test_out(t), "notified": notified}


# ───────────────────────────── profil ─────────────────────────────

@router.get("/me")
async def me(actor: Actor = Depends(current_actor)) -> dict:
    groups = await repo.get_groups(actor.user.get("group_ids") or [])
    return {"id": actor.uid, "name": actor.user["full_name"], "role": actor.role, "is_teacher": actor.is_teacher,
            "notify": (actor.user.get("settings") or {}).get("notify", True),
            "bot_username": get_settings().bot_username,
            "ai_prompts": AI_PROMPTS if actor.is_teacher else None,
            "groups": [{"id": g["id"], "name": g["name"]} for g in groups.values() if not g.get("is_archived")]}


@router.get("/my/progress")
async def my_progress(actor: Actor = Depends(current_actor)) -> dict:
    """O'quvchi uchun: har bir guruhda ketma-ket vazifalar (streak), oylik reyting o'rni, nishonlar va oylik reyting."""
    from src.services.progress import group_progress
    groups = await repo.get_groups(actor.user.get("group_ids") or [])
    out = []
    for g in groups.values():
        if g.get("is_archived") or g["owner_id"] == actor.uid:
            continue
        p = await group_progress(g)
        mine = p["members"].get(actor.uid)
        if not mine:
            continue
        out.append({"id": g["id"], "name": g["name"], **mine, "board_n": len(p["board"]),
                    "board": [{**r, "me": r["id"] == actor.uid} for r in p["board"][:30]]})
    return {"groups": out}


@router.get("/my/pending")
async def my_pending(actor: Actor = Depends(current_actor)) -> dict:
    """O'quvchiga berilgan, hali yechilmagan uyga vazifalar (guruh testlari)."""
    names: dict[str, str] = {}
    pending, has_group = await student_pending(actor.uid, actor.user, names)
    return {"has_group": has_group, "pending": [
        {"id": t["id"], "code": t["code"], "title": t["title"], "deadline": t.get("deadline"),
         "questions": t.get("question_count"), "group": names.get(t.get("group_id")),
         "late": bool(t.get("deadline") and t["deadline"] < repo.now())} for t in pending]}


@router.get("/my/results")
async def my_results(actor: Actor = Depends(current_actor)) -> dict:
    subs = await repo.list_student_submissions(actor.uid, limit=100)
    tests = await repo.get_tests({s["test_id"] for s in subs})
    out = []
    for s in subs:
        t = tests.get(s["test_id"])
        can, why = review_status(t) if t else (False, "Test o'chirilgan.")
        out.append({"test_id": s["test_id"], "code": s["test_code"], "title": s["test_title"],
                    "correct": s["correct"], "total": s["total"], "bonus": s.get("bonus", 0),
                    "percent": s["percent"], "late": s.get("is_late", False), "submitted_at": s["submitted_at"],
                    "status": t["status"] if t else None, "review": can, "review_note": why,
                    "mistakes": len(practice.left_nums(t, s))})   # hali to'g'rilanmagan xatolar (mashq uchun)
    return {"results": out}


@router.get("/my/results/{tid}")
async def my_review(tid: str, actor: Actor = Depends(current_actor)) -> dict:
    """O'quvchining o'z javoblari + to'g'ri javoblar (faqat test yakunlangandan keyin)."""
    t, sub = await asyncio.gather(repo.get_test(tid), repo.get_submission(repo.submission_id(tid, actor.uid)))
    if not t or not sub:
        raise HTTPException(404, "Natija topilmadi.")
    can, why = review_status(t)
    if not can:
        raise HTTPException(403, why)
    return {**await mx.detail_payload(t, sub), "mistakes": len(practice.left_nums(t, sub))}


# ───────────────────────────── o'quvchi: xatolar ustida ishlash ─────────────────────────────

class PracticeAnswer(BaseModel):
    test_id: str = Field(pattern=TEST_ID)
    num: int = Field(ge=1, le=1000)
    answer: str = Field("", max_length=500)   # bo'sh — «bilmayman»


@router.get("/my/practice")
async def practice_overview(actor: Actor = Depends(current_actor)) -> dict:
    return await practice.overview(actor.uid)


@router.get("/my/practice/questions")
async def practice_questions(test_id: Annotated[str | None, Query(pattern=TEST_ID)] = None,
                             actor: Actor = Depends(current_actor)) -> dict:
    return await practice.questions(actor.uid, test_id)


@router.post("/my/practice/check")
async def practice_check(body: PracticeAnswer, actor: Actor = Depends(current_actor)) -> dict:
    res = await practice.check(actor.uid, body.test_id, body.num, body.answer)
    if res is None:
        raise HTTPException(404, "Bu savol mashq ro'yxatida yo'q.")
    return res


# ───────────────────────────── o'quvchi: yechish ─────────────────────────────

def _attempt_out(attempt: dict | None) -> dict | None:
    if not attempt:
        return None
    return {"started_at": attempt["started_at"], "expires_at": attempt["expires_at"], "server_now": repo.now()}


@router.get("/tests/by-code/{code}")
async def test_for_solving(code: Annotated[int, Path(ge=1, le=999_999_999)], actor: Actor = Depends(current_actor)) -> dict:
    t = await repo.get_test_by_code(code)
    if not t:
        raise HTTPException(404, f"{code} kodli test topilmadi.")
    sub, attempt = await asyncio.gather(repo.get_submission(repo.submission_id(t["id"], actor.uid)),
                                        repo.get_attempt(t["id"], actor.uid))
    access = check_access(t, actor.uid, actor.user, actor.role)
    mx = max_attempts_of(t)
    # Boshlangan, lekin vaqti tugab topshirilmagan urinish ham SARFLANGAN hisoblanadi (qolgan urinishi bo'lsa — qayta boshlaydi)
    used, consumed, expired, attempt = attempt_state(sub, attempt)
    can_solve = access.ok and consumed < mx
    if expired:
        attempt = None
    # Savol matnlari faqat testni BOSHLAGAN va vaqti tugamagan o'quvchiga (taymer «Boshlash» bosilganda ketadi)
    content = (await repo.get_content(t["id"], t.get("content_parts", 0))) if can_solve and attempt else []
    test_out = {k: v for k, v in _test_out(t).items() if k not in ("stats", "broadcast", "notify")}
    if access.code == "not_member" and not sub:   # begona guruh testi: kodni taxmin qilgan odamga tuzilmasi berilmaydi
        test_out = {"code": t["code"], "title": t["title"]}
    out = {
        "test": test_out,
        "questions": content,  # javobsiz! kalit alohida hujjatda
        "access": {"ok": can_solve, "reason": access.reason, "code": access.code, "late": access.is_late},
        "attempt": _attempt_out(attempt) if can_solve else None,
        "needs_start": can_solve and not attempt,
        "expired_before": bool(expired and can_solve),
        "submission": None,
        "retake": {"allowed": bool(sub) and can_solve, "used": consumed, "max": mx},
    }
    if access.ok and consumed >= mx and not sub:
        out["access"].update(ok=False, code="attempts_used", reason=(
            "Boshlangan urinish(lar)ning vaqti tugagan va javob yuborilmagan — barcha urinishlar ishlatilgan. "
            "Ustozingizga murojaat qiling."))
    if sub:
        if consumed >= mx:
            out["access"].update(ok=False, code="duplicate", reason="Siz bu testni allaqachon yechgansiz.")
        out["submission"] = _own_submission(t, sub)
        out["review"] = review_status(t)[0]
    return out


@router.post("/tests/by-code/{code}/start")
async def start_test(code: Annotated[int, Path(ge=1, le=999_999_999)], actor: Actor = Depends(current_actor)) -> dict:
    """Testni boshlash: shu daqiqadan vaqt sanaladi (qayta chaqirilsa taymer o'sha joydan davom etadi)."""
    t = await repo.get_test_by_code(code)
    if not t:
        raise HTTPException(404, f"{code} kodli test topilmadi.")
    sub, cur = await asyncio.gather(repo.get_submission(repo.submission_id(t["id"], actor.uid)),
                                    repo.get_attempt(t["id"], actor.uid))
    used, consumed, expired, cur = attempt_state(sub, cur)
    if consumed >= max_attempts_of(t):
        raise HTTPException(409, "Siz bu testni allaqachon yechgansiz." if used else
                            "Boshlangan urinishning vaqti tugagan — barcha urinishlar ishlatilgan. Ustozingizga murojaat qiling.")
    access = check_access(t, actor.uid, actor.user, actor.role)
    if not access.ok:
        raise HTTPException(400, access.reason)
    # joriy (tugamagan) «Boshlash» davom etadi; vaqti tugagani sarflangan hisoblanadi va keyingi raqam bilan yangi taymer beriladi
    no = int(cur["no"]) if cur and not expired else consumed + 1
    lapsed = {"no": int(cur["no"]), "started_at": cur["started_at"]} if cur and expired else None
    attempt = await repo.start_attempt(t["id"], actor.uid, time_limit_min(t), no, lapsed)
    content = await repo.get_content(t["id"], t.get("content_parts", 0))
    return {"attempt": _attempt_out(attempt), "questions": content}


def _own_submission(t: dict, sub: dict) -> dict:
    mx = max_attempts_of(t)
    return {"correct": sub["correct"], "total": sub["total"], "bonus": sub.get("bonus", 0),
            "percent": sub["percent"], "late": sub.get("is_late", False), "submitted_at": sub["submitted_at"],
            "duration_s": (max(0, int((sub["submitted_at"] - sub["started_at"]).total_seconds()))
                           if sub.get("started_at") and sub.get("submitted_at") else None),
            "answers": sub["answers"], "wrong": sub["wrong"] if t.get("show_mistakes") else None,
            "attempt_no": sub.get("attempt_no", sub.get("attempts_used", 1)), "max_attempts": mx,
            "best_percent": sub.get("best_percent", sub["percent"]),
            "attempts_left": max(0, mx - int(sub.get("attempts_used", sub.get("attempt_no", 1))))}


@router.post("/tests/by-code/{code}/submit")
async def submit_answers(code: Annotated[int, Path(ge=1, le=999_999_999)], body: SubmitBody, actor: Actor = Depends(current_actor)) -> dict:
    async with bot_session() as bot:
        try:
            t, sub = await submit(bot, uid=actor.uid, user=actor.user, role=actor.role, code=code,
                                  raw_answers=body.answers, source="webapp",
                                  away=body.away.model_dump() if body.away else None)
        except SubmitError as e:
            raise HTTPException(409 if e.code == "duplicate" else 400, e.message)
    return {"submission": _own_submission(t, sub)}


# ───────────────────────────── ustoz: yaratish ─────────────────────────────

@router.post("/tests")
async def create_manual(body: ManualCreate, actor: Actor = Depends(teacher_actor)) -> dict:
    try:
        draft = from_manual(body.model_dump(include={"title", "keyboard_type", "questions"}))
    except DraftError as e:
        raise HTTPException(422, {"errors": e.errors})
    return await _create(draft, body, actor)


@router.post("/tests/import")
async def import_json(body: JsonImport, actor: Actor = Depends(teacher_actor)) -> dict:
    try:
        draft = parse_test_json(body.json_data)
    except DraftError as e:
        raise HTTPException(422, {"errors": e.errors})
    if body.dry_run:
        return {"preview": draft.summary(), "questions": draft.questions or []}
    return await _create(draft, body, actor)


# ───────────────────────────── ustoz: boshqarish ─────────────────────────────

@router.get("/tests/mine")
async def my_tests(actor: Actor = Depends(teacher_actor)) -> dict:
    tests, groups = await asyncio.gather(repo.list_owner_tests(actor.uid, limit=100),
                                         repo.list_owner_groups(actor.uid))
    names = {g["id"]: g["name"] for g in groups}
    return {"tests": [{**_test_out(t), "group_name": names.get(t.get("group_id"))} for t in tests]}


@router.get("/tests/{tid}/results")
async def test_results(tid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    t = await _managed_test(tid, actor)
    subs, key, content, group, attempts = await asyncio.gather(
        repo.list_test_submissions(tid), repo.get_key(tid), repo.get_content(tid, t.get("content_parts", 0)),
        repo.get_group(t["group_id"]) if t.get("group_id") else asyncio.sleep(0, None),
        repo.list_test_attempts(tid))
    total = t["question_count"]
    miss = [0] * (total + 1)
    for s in subs:
        for q in s["wrong"]:
            miss[q] += 1
    ranking = [{"place": p, "sid": s["id"], "student_id": s["student_id"], "name": s["student_name"],
                "correct": s["correct"], "total": s["total"], "bonus": s.get("bonus", 0), "percent": s["percent"],
                "wrong": s["wrong"], "answers": s["answers"], "late": s.get("is_late", False),
                "submitted_at": s["submitted_at"], "away_count": int(s.get("away_count") or 0),
                "away_s": int(s.get("away_s") or 0),
                "duration_s": (max(0, int((s["submitted_at"] - s["started_at"]).total_seconds()))
                               if s.get("started_at") and s.get("submitted_at") else None),
                "attempts": int(s.get("attempts_used", 1))} for p, s in rank(subs)]
    not_solved = []
    if group:
        solved = {s["student_id"] for s in subs}
        not_solved = sorted((m.get("name") or "" for u, m in (group.get("members") or {}).items()
                             if int(u) not in solved), key=str.lower)
    # «Boshlash»ni bosgan, lekin natija yubormaganlar (vaqti tugagan urinish sarflangan hisoblanadi)
    by_sid = {s["student_id"]: int(s.get("attempts_used", 1)) for s in subs}
    stuck = [a for a in attempts if int(a.get("no", 1)) > by_sid.get(a["student_id"], 0)]
    names = {uid: u.get("full_name") for uid, u in (await repo.get_users([a["student_id"] for a in stuck])).items()}
    unfinished = sorted(({"student_id": a["student_id"], "name": names.get(a["student_id"]) or "Nomsiz",
                          "no": int(a.get("no", 1)), "started_at": a["started_at"],
                          "expired": attempt_state(None, {**a, "no": 1})[2]} for a in stuck), key=lambda x: x["started_at"])
    return {"test": {**_test_out(t), "group_name": group["name"] if group else None},
            "ranking": ranking, "not_solved": not_solved, "unfinished": unfinished, "key": key, "questions": content,
            "integrity": analyze(t, subs),
            "question_stats": [{"num": q, "wrong": miss[q], "total": len(subs)} for q in range(1, total + 1)]}


@router.get("/tests/{tid}/students/{sid}/attempts")
async def student_attempts(tid: str, sid: Annotated[int, Path(ge=1, le=10**13)], actor: Actor = Depends(teacher_actor)) -> dict:
    """Bitta o'quvchining shu testdagi BARCHA urinishlari: topshirilganlar, vaqti tugagan va davom etayotgani."""
    t = await _managed_test(tid, actor)
    sub, attempt, user = await asyncio.gather(repo.get_submission(repo.submission_id(tid, sid)),
                                              repo.get_attempt(tid, sid), repo.get_user(sid))
    if not sub and not attempt:
        raise HTTPException(404, "Bu o'quvchi testni boshlamagan.")
    used = int(sub.get("attempts_used", 1)) if sub else 0
    rows: list[dict] = []
    best_at = sub["submitted_at"] if sub else None
    for h in (sub.get("history") or [{"no": 1, "percent": sub["percent"], "correct": sub["correct"], "total": sub["total"],
                                       "submitted_at": sub["submitted_at"], "duration_s": None}]) if sub else []:
        h = dict(h)
        is_best = bool(sub) and h.get("submitted_at") == best_at
        if is_best and h.get("wrong") is None:   # eski yozuvlarda javoblar faqat eng yaxshi urinishda saqlangan
            h.update(answers=sub.get("answers"), wrong=sub.get("wrong"), away_count=int(sub.get("away_count") or 0),
                     away_s=int(sub.get("away_s") or 0), late=bool(sub.get("is_late")), source=sub.get("source"),
                     started_at=h.get("started_at") or sub.get("started_at"))
            if h.get("duration_s") is None and sub.get("started_at") and sub.get("submitted_at"):
                h["duration_s"] = max(0, int((sub["submitted_at"] - sub["started_at"]).total_seconds()))
        rows.append({**h, "state": "done", "best": is_best,
                     "score": round(h["correct"] + (sub.get("bonus") or 0 if is_best else 0), 2)})
    if len(rows) > 1 and not any(r["best"] for r in rows):
        max(rows, key=lambda r: r["percent"])["best"] = True
    for lp in (attempt or {}).get("lapsed") or []:
        rows.append({"no": int(lp["no"]), "state": "lapsed", "started_at": lp["started_at"]})
    if attempt and int(attempt.get("no", 1)) > used:
        rows.append({"no": int(attempt["no"]), "started_at": attempt["started_at"],
                     "state": "lapsed" if attempt_state(None, {**attempt, "no": 1})[2] else "running"})
    rows.sort(key=lambda r: r["no"])
    return {"test": {"id": tid, "title": t["title"], "code": t["code"], "question_count": t["question_count"],
                     "max_attempts": max_attempts_of(t), "question_types": t["question_types"]},
            "student": {"id": sid, "name": (sub or {}).get("student_name") or (user or {}).get("full_name") or "Nomsiz",
                        "username": (user or {}).get("tg_username")},
            "sid": repo.submission_id(tid, sid) if sub else None,
            "bonus": (sub or {}).get("bonus", 0), "percent": (sub or {}).get("percent"),
            "attempts": rows}


@router.post("/tests/{tid}/report")
async def test_report(tid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    """Reyting hisobotini (PDF) botdagi chatga yuboradi (Telegram WebView'da yuklab olish ishonchsiz)."""
    t = await _managed_test(tid, actor)
    async with bot_session() as bot:
        n = await send_report(bot, t, actor.uid)
    return {"ok": True, "participants": n}


class CopyBody(BaseModel):
    group_id: str | None = None
    deadline: datetime | None = None


@router.post("/tests/{tid}/copy")
async def copy_test(tid: str, body: CopyBody, actor: Actor = Depends(teacher_actor)) -> dict:
    """Testni (savollar, kalit, sozlamalar) YANGI test sifatida boshqa guruhga beradi — yangi kod, alohida natijalar; guruhga xabar ketadi."""
    t = await _managed_test(tid, actor)
    group = await _check_group(body.group_id, actor)
    if group and group["id"] == t.get("group_id"):
        raise HTTPException(400, "Bu test allaqachon shu guruhga berilgan.")
    content, key = await asyncio.gather(repo.get_content(tid, t.get("content_parts", 0)), repo.get_key(tid))
    meta = {k: t[k] for k in ("title", "keyboard_type", "question_count", "question_types", "options_count", "has_text", "source") if k in t}
    meta.update({"owner_id": actor.uid, "group_id": group["id"] if group else None, "kind": "homework" if group else "public",
                 "deadline": _check_deadline(body.deadline), "copied_from": tid,
                 **{k: t.get(k, v) for k, v in DEFAULT_OPTIONS.items()}})
    new = await repo.create_test(meta, content, key)
    notified = {"sent": 0, "total": 0}
    if group:
        try:
            async with bot_session() as bot:
                notified = await announce_homework(bot, new, group)
        except Exception:  # noqa: BLE001 — xabar ketmasa ham test yaratilgan
            log.exception("copy announce failed")
    return {"test": _test_out(new), "notified": notified}


@router.post("/tests/{tid}/resend-results")
async def resend_results(tid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    """Yakunlangan test natijalari va guruh reytingini o'quvchilarga qayta yuboradi (10 daqiqada 1 marta)."""
    t = await _managed_test(tid, actor)
    if t["status"] != "finished":
        raise HTTPException(400, "Bu faqat yakunlangan testlar uchun.")
    if (t.get("broadcast") or {}).get("status") == "partial":
        raise HTTPException(409, "Natijalar hali yuborilmoqda. Birozdan keyin qayta urinib ko'ring.")
    if not await repo.claim_resend(tid, 600):
        raise HTTPException(429, "Natijalar yaqinda yuborilgan. 10 daqiqadan keyin qayta urinib ko'ring.")
    from src.services.test_flow import resend_final_to_students
    async with bot_session() as bot:
        sent = await resend_final_to_students(bot, t)
    return {"sent": sent}


@router.get("/tests/{tid}/ranking")
async def group_ranking(tid: str, actor: Actor = Depends(current_actor)) -> dict:
    """Yakunlangan guruh testining reytingi (har kimning eng yaxshi urinishi): shu guruh a'zosi yoki egasi ko'radi."""
    t = await repo.get_test(tid)
    if not t or t.get("status") != "finished" or not t.get("group_id"):
        raise HTTPException(404, "Natijalar topilmadi yoki test hali yakunlanmagan.")
    if t["group_id"] not in (actor.user.get("group_ids") or []) and not can_manage(actor.uid, actor.role, t):
        raise HTTPException(403, "Bu test sizning guruhingizga tegishli emas.")
    subs, group = await asyncio.gather(repo.list_test_submissions(tid), repo.get_group(t["group_id"]))
    ranked = rank(subs)
    n = len(ranked)
    rows = [{"place": pl, "student_id": s["student_id"], "name": s["student_name"], "me": s["student_id"] == actor.uid,
             "correct": s["correct"], "bonus": s.get("bonus", 0), "total": s["total"], "percent": s["percent"],
             "attempts": best_attempt_no(s),
             "duration_s": (max(0, int((s["submitted_at"] - s["started_at"]).total_seconds()))
                            if s.get("started_at") and s.get("submitted_at") else None)} for pl, s in ranked]
    from src.services.test_flow import non_solvers_of
    non = non_solvers_of(t, group, {int(s["student_id"]) for s in subs})
    return {"test": {"id": tid, "title": t["title"], "code": t["code"], "question_count": t["question_count"]},
            "non_solvers": [{"student_id": u, "name": nm, "me": u == actor.uid} for u, nm in sorted(non, key=lambda x: x[1].lower())],
            "group": group["name"] if group else "", "ranking": rows, "n": n,
            "avg": round(sum(s["percent"] for _, s in ranked) / n, 1) if n else None}


@router.patch("/tests/{tid}")
async def patch_test(tid: str, body: TestPatch, actor: Actor = Depends(teacher_actor)) -> dict:
    t = await _managed_test(tid, actor)
    fields: dict[str, Any] = {k: v for k, v in body.model_dump(
        include={"show_mistakes", "reveal_key", "notify", "accept_late", "max_attempts"}).items() if v is not None}
    if body.title is not None:
        title = " ".join(body.title.split())
        if not 1 <= len(title) <= 100:
            raise HTTPException(400, "Test nomi 1–100 belgi bo'lishi kerak.")
        fields["title"] = title
    if body.clear_deadline or body.deadline is not None:
        fields.update(DEADLINE_RESET)
    if body.clear_deadline:
        fields["deadline"] = None
        fields["late_until"] = None
    elif body.deadline is not None:
        fields["deadline"] = _check_deadline(body.deadline)
    if body.clear_late_until:
        fields["late_until"] = None
    elif body.late_until is not None:
        lu = body.late_until if body.late_until.tzinfo else body.late_until.replace(tzinfo=timezone.utc)
        dl = fields.get("deadline") or t.get("deadline")
        if not dl or lu <= dl:
            raise HTTPException(400, "Qabul qilish tugashi muddatdan keyin bo'lishi kerak.")
        if lu.year > 2100:
            raise HTTPException(400, "Qabul qilish tugashi juda uzoq.")
        fields["late_until"] = lu
    if fields:
        await repo.update_test(tid, fields)
        t.update(fields)
    return {"test": _test_out(t)}


@router.post("/tests/{tid}/finish")
async def finish(tid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    t = await _managed_test(tid, actor)
    async with bot_session() as bot:
        res = await finish_test(bot, t)
    return {"broadcast": res}


@router.post("/tests/{tid}/broadcast")
async def continue_broadcast(tid: str, actor: Actor = Depends(teacher_actor)) -> dict:
    t = await _managed_test(tid, actor)
    async with bot_session() as bot:
        res = await run_broadcast(bot, t)
    return {"broadcast": res}


@router.post("/submissions/{sid}/bonus")
async def bonus(sid: str, body: BonusBody, actor: Actor = Depends(teacher_actor)) -> dict:
    sub = await repo.get_submission(sid)
    if not sub or not can_manage(actor.uid, actor.role, sub):  # submission.owner_id — test egasi
        raise HTTPException(404, "Natija topilmadi.")
    if body.delta == 0:
        raise HTTPException(400, "Ball 0 bo'lmasin.")
    updated = await repo.add_bonus(sid, body.delta)
    return {"submission": {"sid": sid, "bonus": updated["bonus"], "percent": updated["percent"]}}
