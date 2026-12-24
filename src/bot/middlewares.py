"""Foydalanuvchini yuklash va rolni aniqlash. Ro'yxatdan o'tmaganlarni ism so'rashga yo'naltirish."""
from __future__ import annotations

import re
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.filters import Filter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove, TelegramObject

from src.bot.copy import REG_PROMPT
from src.bot.states import Reg
from src.db import repo
from src.services.roles import SUPER_ADMIN, effective_role, is_teacher

_RESERVED_ID = re.compile(r"(^|:)(\.\.?|__[^:]*__)(:|$)|/")   # soxta tugma ma'lumoti Firestore yo'liga tushmasin


class UserMiddleware(BaseMiddleware):
    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        tg_user = data.get("event_from_user")
        if not tg_user or tg_user.is_bot:
            return None
        chat = data.get("event_chat")
        if chat is not None and chat.type != "private":
            return None   # bot faqat shaxsiy chatda ishlaydi (guruh/kanalga qo'shib qo'yilsa — jim turadi)
        if isinstance(event, CallbackQuery) and _RESERVED_ID.search(event.data or ""):
            await event.answer()
            return None
        user = await repo.get_user(tg_user.id)
        try:
            await repo.touch_user(tg_user.id, user)
        except Exception:  # noqa: BLE001 — faollik belgisi xatosi botni to'xtatmasin
            pass
        data["user"] = user
        data["role"] = effective_role(tg_user.id, user)

        registered = bool(user and user.get("full_name"))
        if not registered:
            if isinstance(event, Message):
                is_start = (event.text or "").startswith("/start")
                if not is_start and data.get("raw_state") != Reg.name.state:
                    state: FSMContext = data["state"]
                    await state.set_state(Reg.name)
                    await event.answer(REG_PROMPT, reply_markup=ReplyKeyboardRemove())
                    return None
            elif isinstance(event, CallbackQuery):
                await event.answer("Avval /start bosib ro'yxatdan o'ting.", show_alert=True)
                return None
        return await handler(event, data)


class TeacherFilter(Filter):
    async def __call__(self, event: TelegramObject, role: str) -> bool:
        return is_teacher(role)


class SuperAdminFilter(Filter):
    async def __call__(self, event: TelegramObject, role: str) -> bool:
        return role == SUPER_ADMIN

