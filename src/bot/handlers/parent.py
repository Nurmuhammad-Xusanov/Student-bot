"""👪 Farzandlarim — ota-ona uchun xulosa."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.bot.keyboards import BTN_CHILDREN, webapp_kb
from src.services import overview

router = Router(name="parent")


@router.message(F.text == BTN_CHILDREN)
async def menu_children(msg: Message, state: FSMContext, role: str, user: dict) -> None:
    await state.clear()
    if role != "parent" and not user.get("children"):
        await msg.answer("ℹ️ Bu bo'lim faqat ota-onalar uchun.")
        return
    await msg.answer(await overview.parent_summary(msg.from_user.id), reply_markup=webapp_kb("📱 Ilovada ko'rish"))
