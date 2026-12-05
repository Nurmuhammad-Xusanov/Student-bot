"""Super-admin: /admin (ustozlar ro'yxati, qo'shish, olib tashlash) va /gen_teacher."""
from __future__ import annotations

from html import escape as esc

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import BTN_ADMIN, AdminCb, main_menu
from src.bot.middlewares import SuperAdminFilter
from src.bot.states import AdminSt
from src.config import get_settings
from src.db import repo
from src.services.messaging import send_safe
from src.services.roles import STUDENT, TEACHER

router = Router(name="admin")
router.message.filter(SuperAdminFilter())
router.callback_query.filter(SuperAdminFilter())


async def _panel() -> tuple[str, InlineKeyboardMarkup]:
    teachers = sorted(await repo.list_teachers(), key=lambda u: (u.get("full_name") or "").lower())
    lines = ["🛡 <b>Admin panel</b>", "", f"👨‍🏫 Ustozlar: <b>{len(teachers)}</b>"]
    b = InlineKeyboardBuilder()
    for i, t in enumerate(teachers, 1):
        name = t.get("full_name") or "⏳ hali botga kirmagan"
        uname = f" @{t['tg_username']}" if t.get("tg_username") else ""
        lines.append(f"{i}. {esc(name)}{esc(uname)} — <code>{t['id']}</code>")
        b.button(text=f"🚫 {name[:25]} — ustozlikni olib tashlash", callback_data=AdminCb(action="demote", uid=int(t["id"])))
    b.button(text="➕ ID orqali ustoz qo'shish", callback_data=AdminCb(action="add"))
    b.button(text="🔗 Bir martalik taklif havolasi", callback_data=AdminCb(action="gen"))
    b.button(text="🔄 Yangilash", callback_data=AdminCb(action="refresh"))
    b.adjust(1)
    return "\n".join(lines), b.as_markup()


@router.message(Command("admin"))
@router.message(F.text == BTN_ADMIN)
async def cmd_admin(msg: Message, state: FSMContext) -> None:
    await state.clear()
    text, kb = await _panel()
    await msg.answer(text, reply_markup=kb)


@router.callback_query(AdminCb.filter(F.action == "refresh"))
async def cb_refresh(cq: CallbackQuery) -> None:
    text, kb = await _panel()
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer()


async def _gen_link(created_by: int) -> str:
    token = await repo.create_invite(created_by)
    link = get_settings().bot_link(f"teach_{token}")
    return ("🔗 <b>Bir martalik ustozlik havolasi:</b>\n\n"
            f"<code>{link}</code>\n\n"
            "• Faqat <b>1 kishi</b> foydalana oladi\n• 7 kun amal qiladi\n"
            "• Kim bossa — o'sha ustoz bo'ladi, shuning uchun faqat kerakli odamga yuboring.")


@router.message(Command("gen_teacher"))
async def cmd_gen_teacher(msg: Message) -> None:
    await msg.answer(await _gen_link(msg.from_user.id))


@router.callback_query(AdminCb.filter(F.action == "gen"))
async def cb_gen(cq: CallbackQuery) -> None:
    await cq.message.answer(await _gen_link(cq.from_user.id))
    await cq.answer()


@router.callback_query(AdminCb.filter(F.action == "demote"))
async def cb_demote(cq: CallbackQuery, callback_data: AdminCb, bot: Bot) -> None:
    await repo.set_role(callback_data.uid, STUDENT)
    await send_safe(bot, callback_data.uid, "ℹ️ Sizning ustozlik huquqingiz bekor qilindi.",
                    reply_markup=main_menu(STUDENT))
    text, kb = await _panel()
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer("Ustozlik olib tashlandi ✅")


@router.callback_query(AdminCb.filter(F.action == "add"))
async def cb_add(cq: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSt.add_id)
    await cq.message.answer("🆔 Yangi ustozning <b>Telegram ID</b> raqamini yuboring.\n"
                            "<i>(ID ni @userinfobot orqali bilish mumkin)</i>")
    await cq.answer()


@router.message(AdminSt.add_id, TEXT_INPUT)
async def add_id_input(msg: Message, state: FSMContext, bot: Bot) -> None:
    raw = msg.text.strip()
    if not raw.isdigit() or not 3 <= len(raw) <= 15:
        await msg.answer("❗️ ID faqat raqamlardan iborat bo'lishi kerak. Qaytadan yuboring:")
        return
    uid = int(raw)
    await state.clear()
    if uid == get_settings().super_admin_id:
        await msg.answer("ℹ️ Bu sizning ID'ingiz — siz super-adminsiz.")
        return
    existing = await repo.get_user(uid)
    await repo.set_role(uid, TEACHER)
    delivered = await send_safe(bot, uid, "🎉 <b>Sizga ustoz huquqi berildi!</b>", reply_markup=main_menu(TEACHER))
    who = esc(existing["full_name"]) if existing and existing.get("full_name") else f"<code>{uid}</code>"
    note = "" if delivered else "\n⚠️ U hali botga /start bosmagan — bosganda ustoz bo'lib kiradi."
    await msg.answer(f"✅ {who} ustoz qilib belgilandi.{note}")
    text, kb = await _panel()
    await msg.answer(text, reply_markup=kb)
