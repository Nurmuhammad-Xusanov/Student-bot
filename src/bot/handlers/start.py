"""/start, ro'yxatdan o'tish va deep-linklar: grp_<kod>, teach_<token>, t_<test kodi>."""
from __future__ import annotations

import re
from html import escape as esc

from aiogram import Bot, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import main_menu
from src.bot.states import Reg
from src.bot.handlers.common import show_test_intro
from src.db import repo
from src.services.roles import ROLE_LABELS, SUPER_ADMIN, TEACHER, effective_role
from src.services.texts import fmt_dt

router = Router(name="start")

_NAME_RE = re.compile(r"^[^\d@/#<>]{3,60}$")


@router.message(CommandStart())
async def cmd_start(msg: Message, command: CommandObject, state: FSMContext, bot: Bot,
                    user: dict | None, role: str) -> None:
    payload = (command.args or "").strip()
    await state.clear()
    if not user or not user.get("full_name"):
        await state.set_state(Reg.name)
        await state.update_data(payload=payload)
        await msg.answer("👋 <b>Assalomu alaykum!</b>\n\nBu bot orqali testlar yechasiz va uyga vazifalaringiz "
                         "nazorat qilinadi.\n\n✍️ <b>Ism va familiyangizni</b> yozing (masalan: Ali Valiyev):")
        return
    if payload:
        await handle_payload(msg, bot, payload, user, role)
    else:
        await msg.answer(f"🏠 Bosh menyu\n{ROLE_LABELS[role]}: <b>{esc(user['full_name'])}</b>",
                         reply_markup=main_menu(role))


@router.message(Reg.name, TEXT_INPUT)
async def reg_name(msg: Message, state: FSMContext, bot: Bot) -> None:
    name = " ".join(msg.text.split())
    if not _NAME_RE.match(name):
        await msg.answer("❗️ Ism 3–60 belgi bo'lsin va raqam/maxsus belgilarsiz. Qaytadan yozing:")
        return
    data = await state.get_data()
    await state.clear()
    user = await repo.register_user(msg.from_user.id, name, msg.from_user.username)
    role = effective_role(msg.from_user.id, user)
    await msg.answer(f"✅ Tanishganimdan xursandman, <b>{esc(name)}</b>!\n{ROLE_LABELS[role]}",
                     reply_markup=main_menu(role))
    if data.get("payload"):
        await handle_payload(msg, bot, data["payload"], user, role)


@router.message(Reg.name)
async def reg_name_invalid(msg: Message) -> None:
    await msg.answer("✍️ Iltimos, ism va familiyangizni matn ko'rinishida yozing:")


async def handle_payload(msg: Message, bot: Bot, payload: str, user: dict, role: str) -> None:
    uid = msg.from_user.id
    if payload.startswith("grp_"):
        await _join_group(msg, payload[4:], user)
    elif payload.startswith("teach_"):
        await _redeem_teacher(msg, payload[6:], role)
    elif payload.startswith("t_") and payload[2:].isdigit():
        await show_test_intro(msg, int(payload[2:]), uid, user, role)
    else:
        await msg.answer("🏠 Bosh menyu", reply_markup=main_menu(role))


async def _join_group(msg: Message, code: str, user: dict) -> None:
    group = await repo.get_group_by_invite(code)
    if not group or group.get("is_archived"):
        await msg.answer("❌ Taklif havolasi eskirgan yoki noto'g'ri. Ustozingizdan yangisini so'rang.")
        return
    if group["owner_id"] == msg.from_user.id:
        await msg.answer("ℹ️ Bu o'zingizning guruhingiz.")
        return
    res = await repo.add_member(group["id"], msg.from_user.id, user["full_name"])
    if res == "already":
        await msg.answer(f"ℹ️ Siz allaqachon <b>{esc(group['name'])}</b> guruhi a'zosisiz.")
    else:
        await msg.answer(f"✅ Siz <b>{esc(group['name'])}</b> guruhiga qo'shildingiz!\n\n"
                         "Ustoz uyga vazifa berganda shu bot orqali yechasiz.")


async def _redeem_teacher(msg: Message, token: str, role: str) -> None:
    if role == SUPER_ADMIN:
        await msg.answer("ℹ️ Siz super-adminsiz — ustoz huquqlari sizda allaqachon bor.")
        return
    if role == TEACHER:
        await msg.answer("ℹ️ Siz allaqachon ustozsiz.", reply_markup=main_menu(role))
        return
    res, until = await repo.redeem_invite(token, msg.from_user.id)
    if res == "ok":
        term = f"\n⏳ Muddat: <b>{fmt_dt(until)}</b> gacha" if until else "\n♾ Muddat: umrbod"
        await msg.answer("🎉 <b>Tabriklaymiz! Sizga ustoz huquqi berildi.</b>" + term + "\n\n"
                         "Endi test tuzish, JSON import, guruhlar va guruh jurnali bo'limlari ochiq.",
                         reply_markup=main_menu(TEACHER))
    else:
        reason = {"used": "allaqachon ishlatilgan", "expired": "muddati tugagan (7 kun)",
                  "missing": "noto'g'ri"}[res]
        await msg.answer(f"❌ Bu ustozlik havolasi {reason}. Administratordan yangisini so'rang.")
