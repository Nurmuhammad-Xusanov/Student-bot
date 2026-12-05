"""O'quvchi: 📝 Test yechish, 📈 Natijalarim, test kodi, "13*abcd" javob, va noma'lum xabarlar."""
from __future__ import annotations

from html import escape as esc

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.bot.handlers.common import show_test_intro
from src.bot.keyboards import BTN_RESULTS, BTN_SOLVE, main_menu, webapp_kb
from src.core.key_parser import KeyParseError, parse_quick_submission
from src.db import repo
from src.services.submission_flow import SubmitError, submit
from src.services.texts import fmt_dt

router = Router(name="student")


@router.message(F.text == BTN_SOLVE)
async def menu_solve(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer("📝 <b>Test yechish</b>\n\n"
                     "• Test <b>kodini</b> yuboring (masalan: <code>13</code>), yoki\n"
                     "• Javoblarni matn bilan yuboring: <code>13*abcdabcd</code> yoki <code>13*1a2b3c</code>\n"
                     "• Yoki Mini App'da yeching 👇",
                     reply_markup=webapp_kb("📱 Mini App'da yechish", "solve"))


@router.message(F.text == BTN_RESULTS)
async def menu_results(msg: Message, state: FSMContext) -> None:
    await state.clear()
    subs = await repo.list_student_submissions(msg.from_user.id, limit=15)
    if not subs:
        await msg.answer("📈 Hali birorta test yechmagansiz.")
        return
    lines = ["📈 <b>Natijalarim</b> (oxirgi 15 ta)", ""]
    for s in subs:
        lines.append(f"• {fmt_dt(s['submitted_at'])} — <b>{esc(s['test_title'])}</b> (#{s['test_code']}): "
                     f"{s['correct']}/{s['total']} — {s['percent']:g}%")
    await msg.answer("\n".join(lines), reply_markup=webapp_kb("📱 Batafsil", "results"))


@router.message(StateFilter(None), F.text.regexp(r"^\s*\d{1,9}\s*$"))
async def test_code(msg: Message, user: dict, role: str) -> None:
    await show_test_intro(msg, int(msg.text), msg.from_user.id, user, role)


@router.message(StateFilter(None), F.text.regexp(r"^\s*\d{1,9}\s*\*"))
async def quick_submit(msg: Message, bot: Bot, user: dict, role: str) -> None:
    try:
        parsed = parse_quick_submission(msg.text)
        if not parsed:
            raise KeyParseError("Format: 13*abcd yoki 13*1a2b3c")
    except KeyParseError as e:
        await msg.answer(f"❌ {esc(str(e))}")
        return
    code, answers = parsed
    test = await repo.get_test_by_code(code)
    if test and "o" in test["question_types"]:
        await msg.answer("ℹ️ Bu testda ochiq (yoziladigan) savollar bor — uni Mini App'da yeching.",
                         reply_markup=webapp_kb("📱 Testni yechish", f"solve/{code}"))
        return
    if test and len(answers) and max(answers) > test["question_count"]:
        await msg.answer(f"❌ Bu testda {test['question_count']} ta savol bor, siz {max(answers)} ta yubordingiz.")
        return
    try:
        # Natija xabari submit() ichida yuboriladi
        await submit(bot, uid=msg.from_user.id, user=user, role=role, code=code,
                     raw_answers={str(k): v for k, v in answers.items()}, source="bot_text")
    except SubmitError as e:
        await msg.answer(f"⛔️ {esc(e.message)}")


@router.message(StateFilter(None))
async def fallback(msg: Message, role: str) -> None:
    await msg.answer("🤔 Tushunmadim.\n\nTest kodini yuboring (masalan <code>13</code>) yoki "
                     "javobni <code>13*abcd</code> ko'rinishida yuboring. Menyu pastda 👇",
                     reply_markup=main_menu(role))


@router.message()
async def in_state_other(msg: Message) -> None:
    await msg.answer("✍️ Kutilgan javobni matn ko'rinishida yuboring yoki menyudan boshqa bo'limni tanlang.")
