from __future__ import annotations

import asyncio
from html import escape as esc

from aiogram.types import Message

from src.bot.keyboards import webapp_kb
from src.db import repo
from src.services.submission_flow import attempt_state, check_access, max_attempts_of
from src.services.texts import fmt_dt


async def show_test_intro(msg: Message, code: int, uid: int, user: dict, role: str) -> None:
    """Test haqida qisqa ma'lumot + Mini App'da yechish tugmasi."""
    test = await repo.get_test_by_code(code)
    if not test:
        await msg.answer(f"❌ <code>{code}</code> kodli test topilmadi.")
        return
    sub, cur = await asyncio.gather(repo.get_submission(repo.submission_id(test["id"], uid)), repo.get_attempt(test["id"], uid))
    mx = max_attempts_of(test)
    used, consumed, _expired, _cur = attempt_state(sub, cur)
    if not sub and consumed >= mx:
        await msg.answer("⛔️ Boshlangan urinishning vaqti tugagan va javob yuborilmagan — barcha urinishlar ishlatilgan. "
                         "Ustozingizga murojaat qiling.")
        return
    used = consumed
    if sub and used >= mx:
        await msg.answer(f"ℹ️ Siz <b>{esc(test['title'])}</b> testini allaqachon yechgansiz: "
                         f"{sub['correct']}/{sub['total']} — {sub['percent']:g}%"
                         + (f"\n🔒 {mx} ta urinishning hammasi ishlatilgan." if mx > 1 else ""))
        return
    access = check_access(test, uid, user, role)
    if not access.ok:
        await msg.answer(f"⛔️ {access.reason}")
        return
    qt = test["question_types"]
    info = [f"🔢 Kod: <code>{test['code']}</code>", f"❓ {len(qt)} savol"]
    if mx > 1:
        info.append(f"🔁 Urinishlar: {used + 1}/{mx}" + (f" (eng yaxshi natija: {sub['percent']:g}%)" if sub else ""))
    if test.get("deadline"):
        info.append(f"🕒 Muddat: {fmt_dt(test['deadline'])}" + (" (kechikkan)" if access.is_late else ""))
    lines = [f"📝 <b>{esc(test['title'])}</b>", f"<blockquote>{chr(10).join(info)}</blockquote>",
             ("⚠️ Eng yaxshi natijangiz hisobga olinadi." if mx > 1 else "⚠️ Har bir testga faqat <b>1 marta</b> javob berish mumkin.")]
    lines.append(f"🔑 Tugma ochilmasa, kodni botga yuboring: <code>{code}</code>")
    if "o" not in qt and not test.get("has_text"):
        lines.append(f"\n✍️ Matn bilan ham: <code>{code}*abcd...</code>")
    await msg.answer("\n".join(lines), reply_markup=webapp_kb("📱 Testni yechish", f"solve/{code}"))
