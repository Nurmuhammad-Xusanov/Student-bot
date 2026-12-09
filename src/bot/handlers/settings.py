"""/settings — ismni o'zgartirish va (ustoz uchun) umumiy bildirishnomalar."""
from __future__ import annotations

import re
from html import escape as esc

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import BTN_SETTINGS, SetCb, main_menu, onoff
from src.bot.states import SettingsSt
from src.db import repo
from src.services.parents import KINDS, wants
from src.services.roles import ROLE_LABELS, effective_role, is_teacher

router = Router(name="settings")

_NAME_RE = re.compile(r"^[^\d@/#<>]{3,60}$")


def _view(user: dict, role: str) -> tuple[str, InlineKeyboardMarkup]:
    notify = (user.get("settings") or {}).get("notify", True)
    lines = ["⚙️ <b>Sozlamalar</b>", "", f"👤 Ism: <b>{esc(user['full_name'])}</b>", f"🎭 Rol: {ROLE_LABELS[role]}"]
    b = InlineKeyboardBuilder()
    b.button(text="✏️ Ismni o'zgartirish", callback_data=SetCb(action="name"))
    if is_teacher(role):
        lines.append("\n🔔 Bildirishnomalar — o'quvchi test yechganda darhol xabar keladi. "
                     "Har bir test panelida alohida ham o'chirish mumkin.")
        b.button(text=f"🔔 Bildirishnomalar: {onoff(notify)}", callback_data=SetCb(action="notify"))
    if role == "parent":
        lines.append("\n🔔 <b>Qaysi xabarlar kerak?</b> (ustozning o'z xabarlari doim keladi)")
        for k, label in KINDS.items():
            b.button(text=f"{onoff(wants(user, k))} {label}", callback_data=SetCb(action=f"pk_{k}"))
        b.button(text="🚪 Ota-onalikdan chiqish", callback_data=SetCb(action="pleave"))
    b.adjust(1)
    return "\n".join(lines), b.as_markup()


@router.message(Command("settings"))
@router.message(F.text == BTN_SETTINGS)
async def cmd_settings(msg: Message, state: FSMContext, user: dict, role: str) -> None:
    await state.clear()
    text, kb = _view(user, role)
    await msg.answer(text, reply_markup=kb)


@router.callback_query(SetCb.filter(F.action == "notify"))
async def cb_notify(cq: CallbackQuery, user: dict, role: str) -> None:
    if not is_teacher(role):
        await cq.answer()
        return
    new = not (user.get("settings") or {}).get("notify", True)
    await repo.update_user_setting(cq.from_user.id, "notify", new)
    user.setdefault("settings", {})["notify"] = new
    text, kb = _view(user, role)
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer("Bildirishnomalar " + ("yoqildi 🔔" if new else "o'chirildi 🔕"))


@router.callback_query(SetCb.filter(F.action.startswith("pk_")))
async def cb_parent_kind(cq: CallbackQuery, callback_data: SetCb, user: dict, role: str) -> None:
    kind = callback_data.action[3:]
    if role != "parent" or kind not in KINDS:
        await cq.answer()
        return
    new = not wants(user, kind)
    await repo.update_user_setting(cq.from_user.id, f"p_{kind}", new)
    user.setdefault("settings", {})[f"p_{kind}"] = new
    text, kb = _view(user, role)
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer("Yoqildi 🔔" if new else "O'chirildi 🔕")


@router.callback_query(SetCb.filter(F.action == "pleave"))
async def cb_parent_leave(cq: CallbackQuery, role: str) -> None:
    if role != "parent":
        await cq.answer()
        return
    b = InlineKeyboardBuilder()
    b.button(text="🚪 Ha, chiqaman", callback_data=SetCb(action="pleave_ok"))
    b.button(text="⬅️ Yo'q, qolaman", callback_data=SetCb(action="pleave_no"))
    b.adjust(1)
    await cq.message.edit_text("❓ <b>Ota-onalikdan chiqasizmi?</b>\n"
                               "<blockquote>• Barcha farzandlaringiz bilan aloqa uziladi\n• Ularga oid xabarlar kelishi to'xtaydi</blockquote>\n"
                               "Keyin ustozdan yangi havola olib, qayta ulanishingiz mumkin.", reply_markup=b.as_markup())
    await cq.answer()


@router.callback_query(SetCb.filter(F.action == "pleave_no"))
async def cb_parent_stay(cq: CallbackQuery, user: dict, role: str) -> None:
    text, kb = _view(user, role)
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer()


@router.callback_query(SetCb.filter(F.action == "pleave_ok"))
async def cb_parent_leave_ok(cq: CallbackQuery, user: dict, role: str) -> None:
    if role != "parent":
        await cq.answer()
        return
    me = cq.from_user.id
    for sid in [int(x) for x in (user.get("children") or [])]:
        await repo.unlink_parent(sid, me)
    new_role = effective_role(me, await repo.get_user(me))
    await cq.message.edit_text("✅ Siz ota-onalikdan chiqdingiz. Farzandlaringiz haqidagi xabarlar endi kelmaydi.")
    await cq.message.answer("Qayta ulanish uchun ustozdan yangi ota-ona havolasini so'rang.", reply_markup=main_menu(new_role))
    await cq.answer()


@router.callback_query(SetCb.filter(F.action == "name"))
async def cb_name(cq: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(SettingsSt.name)
    await cq.message.answer("✍️ Yangi ism va familiyangizni yozing:")
    await cq.answer()


@router.message(SettingsSt.name, TEXT_INPUT)
async def name_input(msg: Message, state: FSMContext, user: dict, role: str) -> None:
    name = " ".join(msg.text.split())
    if not _NAME_RE.match(name):
        await msg.answer("❗️ Ism 3–60 belgi bo'lsin va raqam/maxsus belgilarsiz. Qaytadan yozing:")
        return
    await state.clear()
    await repo.rename_user(msg.from_user.id, name, user.get("group_ids") or [])
    user.update(full_name=name)
    await msg.answer("✅ Ism yangilandi.")
    text, kb = _view(user, role)
    await msg.answer(text, reply_markup=kb)
