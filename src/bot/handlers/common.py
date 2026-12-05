from __future__ import annotations

from html import escape as esc

from aiogram.types import Message

from src.bot.keyboards import webapp_kb
from src.db import repo
from src.services.submission_flow import check_access
from src.services.texts import fmt_dt


async def show_test_intro(msg: Message, code: int, uid: int, user: dict, role: str) -> None:
    """Test haqida qisqa ma'lumot + Mini App'da yechish tugmasi."""
    test = await repo.get_test_by_code(code)
    if not test:
        await msg.answer(f"❌ <code>{code}</code> kodli test topilmadi.")
        return
    sub = await repo.get_submission(repo.submission_id(test["id"], uid))
    if sub:
        await msg.answer(f"ℹ️ Siz <b>{esc(test['title'])}</b> testini allaqachon yechgansiz: "
                         f"{sub['correct']}/{sub['total']} — {sub['percent']:g}%")
        return
    access = check_access(test, uid, user, role)
    if not access.ok:
        await msg.answer(f"⛔️ {access.reason}")
        return
    qt = test["question_types"]
    lines = [
        f"📝 <b>{esc(test['title'])}</b>",
        f"🔢 Kod: <code>{test['code']}</code>",
        f"❓ Savollar soni: {len(qt)}",
    ]
    if test.get("deadline"):
        lines.append(f"🕒 Tugash vaqti: {fmt_dt(test['deadline'])}" + (" (kechikkan)" if access.is_late else ""))
    lines.append("")
    lines.append("⚠️ Har bir testga faqat <b>1 marta</b> javob berish mumkin.")
    if "o" not in qt and not test.get("has_text"):
        lines.append(f"\n✍️ Matn bilan ham yuborish mumkin: <code>{code}*abcd...</code>")
    await msg.answer("\n".join(lines), reply_markup=webapp_kb("📱 Testni yechish", f"solve/{code}"))
