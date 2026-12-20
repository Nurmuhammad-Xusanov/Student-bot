"""Javob yuborish jarayoni — bot (13*abcd) va Mini App uchun UMUMIY."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta

from aiogram import Bot

from src.core.grading import clean_answers, grade
from src.db import repo
from src.services import texts
from src.services.messaging import send_safe
from src.services.roles import SUPER_ADMIN


LATE_DEFAULT = timedelta(hours=4)   # kechikib topshirishga ruxsat berilgan testda: muddatdan keyin yana shuncha vaqt qabul qilinadi
TIME_LIMIT_MIN = 60      # har bir o'quvchiga test boshlangandan shuncha vaqt beriladi
GRACE_S = 45             # tarmoq kechikishi uchun qo'shimcha (avto-yuborish shu oraliqda qabul qilinadi)


def close_at(test: dict):
    """Test javob qabul qilishni tugatadigan vaqt. Kechikishga ruxsatsiz — muddatning o'zi; ruxsatli — ustoz belgilagan `late_until`
    yoki (belgilanmasa) muddat + 4 soat. Muddatsiz test — None. Muddat o'tishi bilan faqat ogohlantirish ketadi, yopilish keyin."""
    dl = test.get("deadline")
    if not dl:
        return None
    if not test.get("accept_late"):
        return dl
    lu = test.get("late_until")
    return lu if lu and lu > dl else dl + LATE_DEFAULT


def max_attempts_of(test: dict) -> int:
    return max(1, min(3, int(test.get("max_attempts") or 1)))


def time_limit_min(test: dict) -> int:
    return int(test.get("time_limit_min") or TIME_LIMIT_MIN)


def attempt_expired(attempt: dict | None, *, grace: bool = False) -> bool:
    if not attempt:
        return False
    return repo.now() > attempt["expires_at"] + (timedelta(seconds=GRACE_S) if grace else timedelta())


def attempt_state(sub: dict | None, attempt: dict | None) -> tuple[int, int, bool, dict | None]:
    """(topshirilgan, sarflangan, oxirgi «Boshlash» vaqti tugaganmi, joriy «Boshlash» yozuvi).
    Boshlangan, lekin vaqti tugab topshirilmagan urinish ham SARFLANGAN hisoblanadi."""
    used = int(sub.get("attempts_used", 1)) if sub else 0
    if attempt and int(attempt.get("no", 1)) <= used:
        attempt = None   # bu «Boshlash» oldingi urinishga tegishli (allaqachon topshirilgan)
    expired = attempt_expired(attempt, grace=True)
    consumed = max(used, int(attempt["no"]) if expired else 0)
    return used, consumed, expired, attempt


class SubmitError(Exception):
    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class Access:
    ok: bool
    reason: str = ""
    code: str = ""
    is_late: bool = False


def check_access(test: dict, uid: int, user: dict, role: str) -> Access:
    """O'quvchi bu testni yecha oladimi (yuborishdan oldin ham, Mini App'da ochishda ham ishlatiladi)."""
    if test["status"] != "active":
        return Access(False, "Bu test yakunlangan, javob qabul qilinmaydi.", "finished")
    gid = test.get("group_id")
    is_owner = test["owner_id"] == uid or role == SUPER_ADMIN
    if gid and not is_owner and gid not in (user.get("group_ids") or []):
        return Access(False, "Bu test faqat guruh a'zolari uchun berilgan uyga vazifa.", "not_member")
    late = bool(test.get("deadline") and test["deadline"] < repo.now())
    if late and not test.get("accept_late"):
        return Access(False, f"Test muddati tugagan ({texts.fmt_dt(test['deadline'])}).", "deadline")
    if late and repo.now() > close_at(test):
        return Access(False, f"Kechikib topshirish ham yopilgan ({texts.fmt_dt(close_at(test))}).", "closed")
    return Access(True, is_late=late)


async def submit(bot: Bot, *, uid: int, user: dict, role: str, code: int, raw_answers: dict,
                 source: str, away: dict | None = None) -> tuple[dict, dict]:
    """Qaytaradi: (test, submission). Xato bo'lsa SubmitError."""
    test = await repo.get_test_by_code(code)
    if not test:
        raise SubmitError(f"{code} kodli test topilmadi.", "not_found")
    access = check_access(test, uid, user, role)
    if not access.ok:
        raise SubmitError(access.reason, access.code)

    max_attempts = max_attempts_of(test)
    existing, attempt = await asyncio.gather(repo.get_submission(repo.submission_id(test["id"], uid)),
                                             repo.get_attempt(test["id"], uid))
    used, consumed, expired, attempt = attempt_state(existing, attempt)
    if used >= max_attempts:
        raise SubmitError("Siz bu testni allaqachon yechgansiz. " + (
            f"Ruxsat etilgan {max_attempts} ta urinishning hammasi ishlatilgan." if max_attempts > 1
            else "Har bir testga faqat 1 marta javob berish mumkin."), "duplicate")
    if source == "webapp" and not attempt:
        raise SubmitError("Avval testni boshlang (⏱ vaqt shundan hisoblanadi).", "not_started")
    if expired:
        raise SubmitError(f"Vaqt tugadi: testga {time_limit_min(test)} daqiqa berilgan edi. " + (
            "Barcha urinishlar ishlatilgan — ustozingizga murojaat qiling." if consumed >= max_attempts
            else "Mini App'da testni qayta oching va «Boshlash»ni bosing."), "time_up")

    answers = clean_answers(raw_answers, test["question_types"], test["options_count"])
    if not answers:
        raise SubmitError("Hech bo'lmasa bitta savolga javob bering.", "empty")

    key = await repo.get_key(test["id"])
    result = grade(answers, key, test["question_types"])
    sub = {
        "test_id": test["id"],
        "test_code": test["code"],
        "test_title": test["title"],
        "group_id": test.get("group_id"),
        "owner_id": test["owner_id"],
        "student_id": uid,
        "student_name": user.get("full_name") or "Nomsiz",
        "answers": answers,
        "wrong": result.wrong,
        "correct": result.correct,
        "total": result.total,
        "bonus": 0,
        "percent": result.percent,
        "source": source,
        "submitted_at": repo.now(),
        "is_late": access.is_late,
        "started_at": attempt["started_at"] if attempt else None,
        "away_count": int((away or {}).get("count") or 0),     # ilovadan chiqishlar (mijoz hisoboti)
        "away_s": int((away or {}).get("seconds") or 0),
    }
    try:
        sub = await repo.create_submission(sub, max_attempts, int(attempt["no"]) if attempt else consumed + 1)
    except repo.DuplicateSubmission:
        raise SubmitError("Siz bu testni allaqachon yechgansiz. Urinishlar limiti tugagan.", "duplicate")
    sub["max_attempts"] = max_attempts

    await _notify(bot, test, sub, uid, user)
    return test, sub


async def _notify(bot: Bot, test: dict, sub: dict, uid: int, user: dict | None = None) -> None:
    """O'quvchiga natija + ustozga real-time xabar. Ikkalasi ham javob qaytishidan OLDIN tugaydi (serverless)."""
    jobs = [send_safe(bot, uid, texts.student_result(test, sub))]
    if test.get("notify", True) and test["owner_id"] != uid:
        teacher, group = await asyncio.gather(
            repo.get_user(test["owner_id"]),
            repo.get_group(test["group_id"]) if test.get("group_id") else asyncio.sleep(0, None),
        )
        if teacher and (teacher.get("settings") or {}).get("notify", True):
            jobs.append(send_safe(bot, test["owner_id"], texts.teacher_notify(test, sub, group)))
    await asyncio.gather(*jobs)
