"""/help va ℹ️ Yordam — rolga mos qisqa qo'llanma."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.bot import copy
from src.bot.keyboards import BTN_HELP, webapp_kb

router = Router(name="help")


@router.message(Command("help"))
@router.message(F.text == BTN_HELP)
async def cmd_help(msg: Message, state: FSMContext, role: str) -> None:
    await state.clear()
    await msg.answer(copy.help_text(role), reply_markup=webapp_kb("📱 Ilovani ochish"))
