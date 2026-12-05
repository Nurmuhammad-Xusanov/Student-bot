"""Javob yuborish jarayoni — bot (13*abcd) va Mini App uchun UMUMIY."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from aiogram import Bot

from src.core.grading import clean_answers, grade
from src.db import repo
from src.services import texts
from src.services.messaging import send_safe
from src.services.roles import SUPER_ADMIN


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
    return Access(True, is_late=late)


async def submit(bot: Bot, *, uid: int, user: dict, role: str, code: int, raw_answers: dict,
                 source: str) -> tuple[dict, dict]:
    """Qaytaradi: (test, submission). Xato bo'lsa SubmitError."""
    test = await repo.get_test_by_code(code)
    if not test:
        raise SubmitError(f"{code} kodli test topilmadi.", "not_found")
    access = check_access(test, uid, user, role)
    if not access.ok:
        raise SubmitError(access.reason, access.code)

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
    }
    try:
        sub = await repo.create_submission(sub)
    except repo.DuplicateSubmission:
        raise SubmitError("Siz bu testni allaqachon yechgansiz. Har bir testga faqat 1 marta javob berish mumkin.",
                          "duplicate")

    await _notify(bot, test, sub, uid)
    return test, sub


async def _notify(bot: Bot, test: dict, sub: dict, uid: int) -> None:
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
