"""Super-admin: /admin (ustozlar ro'yxati, qo'shish, olib tashlash) va /gen_teacher.
Ustozlik muddatini tanlash mumkin: 7 kunlik yoki umrbod."""
from __future__ import annotations

from datetime import datetime
from html import escape as esc

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import BTN_ADMIN, AdminCb, main_menu
from src.bot.middlewares import SuperAdminFilter
from src.bot.states import AdminSt
from src.config import get_settings
from src.db import repo
from src.services import user_delete
from src.services.backup import send_backup
from src.services.messaging import send_safe
from src.services.roles import STUDENT, TEACHER, TEACHER_DURATIONS
from src.services.texts import fmt_dt

router = Router(name="admin")
router.message.filter(SuperAdminFilter())
router.callback_query.filter(SuperAdminFilter())


def term_label(until: datetime | None) -> str:
    if not until:
        return "♾ umrbod"
    if until <= repo.now():
        return "⌛ muddati tugagan"
    return f"⏳ {fmt_dt(until)} gacha"


def duration_kb(action: str, uid: int = 0) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for days, label in TEACHER_DURATIONS.items():
        b.button(text=label, callback_data=AdminCb(action=action, uid=uid, days=days))
    b.button(text="❌ Bekor qilish", callback_data=AdminCb(action="refresh"))
    b.adjust(2, 1)
    return b.as_markup()


async def _panel() -> tuple[str, InlineKeyboardMarkup]:
    teachers = sorted(await repo.list_teachers(), key=lambda u: (u.get("full_name") or "").lower())
    lines = ["🛡 <b>Admin panel</b>", "", f"👨‍🏫 Ustozlar: <b>{len(teachers)}</b>"]
    b = InlineKeyboardBuilder()
    for i, t in enumerate(teachers, 1):
        name = t.get("full_name") or "⏳ hali botga kirmagan"
        uname = f" @{t['tg_username']}" if t.get("tg_username") else ""
        lines.append(f"{i}. {esc(name)}{esc(uname)} — <code>{t['id']}</code>\n    {term_label(t.get('teacher_until'))}")
        b.button(text=f"🚫 {name[:25]} — ustozlikni olib tashlash", callback_data=AdminCb(action="demote", uid=int(t["id"])))
        if t.get("teacher_until"):
            b.button(text=f"♾ {name[:25]} — umrbod qilish", callback_data=AdminCb(action="forever", uid=int(t["id"])))
    b.button(text="➕ ID orqali ustoz qo'shish", callback_data=AdminCb(action="add"))
    b.button(text="🔗 Bir martalik taklif havolasi", callback_data=AdminCb(action="genmenu"))
    b.button(text="🗑 O'quvchini o'chirish", callback_data=AdminCb(action="del"))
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
async def cb_refresh(cq: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    text, kb = await _panel()
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer()


# ── Bir martalik havola ──

GEN_PROMPT = "🔗 <b>Ustozlik havolasi</b>\n\nHavola orqali kirgan odam qancha muddatga ustoz bo'lsin?"


@router.message(Command("gen_teacher"))
async def cmd_gen_teacher(msg: Message) -> None:
    await msg.answer(GEN_PROMPT, reply_markup=duration_kb("gen"))


@router.callback_query(AdminCb.filter(F.action == "genmenu"))
async def cb_gen_menu(cq: CallbackQuery) -> None:
    await cq.message.answer(GEN_PROMPT, reply_markup=duration_kb("gen"))
    await cq.answer()


@router.callback_query(AdminCb.filter(F.action == "gen"))
async def cb_gen(cq: CallbackQuery, callback_data: AdminCb) -> None:
    days = callback_data.days or None
    token = await repo.create_invite(cq.from_user.id, days)
    link = get_settings().bot_link(f"teach_{token}")
    term = f"<b>{days} kun</b> (havolani bosgan paytdan boshlab)" if days else "<b>umrbod</b>"
    await cq.message.edit_text(
        "🔗 <b>Bir martalik ustozlik havolasi:</b>\n\n"
        f"<code>{link}</code>\n\n"
        f"• Ustozlik muddati: {term}\n"
        "• Faqat <b>1 kishi</b> foydalana oladi\n"
        "• Havola 7 kun ichida ishlatilishi kerak\n"
        "• Kim bossa — o'sha ustoz bo'ladi, shuning uchun faqat kerakli odamga yuboring.")
    await cq.answer()


# ── Ustozlarni boshqarish ──

@router.callback_query(AdminCb.filter(F.action == "demote"))
async def cb_demote(cq: CallbackQuery, callback_data: AdminCb, bot: Bot) -> None:
    await repo.set_role(callback_data.uid, STUDENT)
    await send_safe(bot, callback_data.uid, "ℹ️ Sizning ustozlik huquqingiz bekor qilindi.",
                    reply_markup=main_menu(STUDENT))
    text, kb = await _panel()
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer("Ustozlik olib tashlandi ✅")


@router.callback_query(AdminCb.filter(F.action == "forever"))
async def cb_forever(cq: CallbackQuery, callback_data: AdminCb, bot: Bot) -> None:
    await repo.set_role(callback_data.uid, TEACHER, None)
    await send_safe(bot, callback_data.uid, "🎉 Ustozlik huquqingiz <b>umrbod</b> qilib uzaytirildi.",
                    reply_markup=main_menu(TEACHER))
    text, kb = await _panel()
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer("Umrbod qilindi ♾")


@router.callback_query(AdminCb.filter(F.action == "add"))
async def cb_add(cq: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSt.add_id)
    await cq.message.answer("🆔 Yangi ustozning <b>Telegram ID</b> raqamini yuboring.\n"
                            "<i>(ID ni @userinfobot orqali bilish mumkin)</i>")
    await cq.answer()


@router.message(AdminSt.add_id, TEXT_INPUT)
async def add_id_input(msg: Message, state: FSMContext) -> None:
    raw = msg.text.strip()
    if not (raw.isascii() and raw.isdigit()) or not 3 <= len(raw) <= 15:
        await msg.answer("❗️ ID faqat raqamlardan iborat bo'lishi kerak. Qaytadan yuboring:")
        return
    uid = int(raw)
    await state.clear()
    if uid == get_settings().super_admin_id:
        await msg.answer("ℹ️ Bu sizning ID'ingiz — siz super-adminsiz.")
        return
    await msg.answer(f"🆔 <code>{uid}</code> qancha muddatga ustoz bo'lsin?", reply_markup=duration_kb("add_ok", uid))


@router.callback_query(AdminCb.filter(F.action == "add_ok"))
async def cb_add_ok(cq: CallbackQuery, callback_data: AdminCb, bot: Bot) -> None:
    uid, days = callback_data.uid, callback_data.days or None
    if days and not 0 < days <= 3650:
        await cq.answer("Muddat noto'g'ri.", show_alert=True)
        return
    existing = await repo.get_user(uid)
    until = repo.teacher_until(days)
    await repo.set_role(uid, TEACHER, until)
    term = f"{days} kunlik ({fmt_dt(until)} gacha)" if days else "umrbod"
    delivered = await send_safe(bot, uid, f"🎉 <b>Sizga {term} ustoz huquqi berildi!</b>",
                                reply_markup=main_menu(TEACHER))
    who = esc(existing["full_name"]) if existing and existing.get("full_name") else f"<code>{uid}</code>"
    note = "" if delivered else "\n⚠️ U hali botga /start bosmagan — bosganda ustoz bo'lib kiradi."
    await cq.message.edit_text(f"✅ {who} — {term} ustoz qilib belgilandi.{note}")
    text, kb = await _panel()
    await cq.message.answer(text, reply_markup=kb)
    await cq.answer()


# ── O'quvchini butunlay o'chirish: qidirish → ma'lumotni ko'rish → tasdiqlash ──

DEL_PROMPT = "🗑 <b>O'quvchini o'chirish</b>\n\nIsm-familiyasini yoki Telegram ID'sini yozing:"


async def _show_matches(msg: Message, query: str) -> bool:
    found = await user_delete.find(query)
    if not found:
        await msg.answer("🔍 Topilmadi. Ism yoki ID'ni qayta yozing:")
        return False
    b = InlineKeyboardBuilder()
    for u in found:
        b.button(text=f"{(u.get('full_name') or '—')[:30]} · {u['id']}", callback_data=AdminCb(action="del_ask", uid=int(u["id"])))
    b.button(text="❌ Bekor qilish", callback_data=AdminCb(action="refresh"))
    b.adjust(1)
    await msg.answer("Kimni o'chiramiz?", reply_markup=b.as_markup())
    return True


@router.message(Command("ochir"))
async def cmd_delete(msg: Message, command: CommandObject, state: FSMContext) -> None:
    await state.clear()
    if not (command.args or "").strip() or not await _show_matches(msg, command.args):
        await state.set_state(AdminSt.del_query)
        if not (command.args or "").strip():
            await msg.answer(DEL_PROMPT)


@router.callback_query(AdminCb.filter(F.action == "del"))
async def cb_delete_menu(cq: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminSt.del_query)
    await cq.message.answer(DEL_PROMPT)
    await cq.answer()


@router.message(AdminSt.del_query, TEXT_INPUT)
async def delete_query(msg: Message, state: FSMContext) -> None:
    if await _show_matches(msg, msg.text):
        await state.clear()


@router.callback_query(AdminCb.filter(F.action == "del_ask"))
async def cb_delete_ask(cq: CallbackQuery, callback_data: AdminCb) -> None:
    info = await user_delete.preview(callback_data.uid)
    if not info:
        await cq.answer("Bu foydalanuvchi allaqachon yo'q.", show_alert=True)
        return
    if info["blocked"]:
        await cq.answer(info["blocked"], show_alert=True)
        return
    u = info["user"]
    b = InlineKeyboardBuilder()
    b.button(text="🗑 Ha, butunlay o'chirish", callback_data=AdminCb(action="del_ok", uid=callback_data.uid))
    b.button(text="⬅️ Yo'q", callback_data=AdminCb(action="refresh"))
    b.adjust(1)
    lines = [f"❓ <b>{esc(u.get('full_name') or '—')}</b> butunlay o'chirilsinmi?",
             f"🆔 <code>{callback_data.uid}</code>" + (f" · @{esc(u['tg_username'])}" if u.get("tg_username") else ""),
             f"📅 Ro'yxatdan: {fmt_dt(u['created_at']) if u.get('created_at') else '—'}",
             f"👁 Oxirgi faollik: {fmt_dt(u['last_seen_at']) if u.get('last_seen_at') else '—'}",
             f"👥 Guruhlar: {esc(', '.join(info['groups'])) or '—'}",
             f"📝 Topshirgan testlari: {info['submissions']}",
             "", "Profili, guruh a'zoligi va natijalari o'chadi."]
    await cq.message.edit_text("\n".join(lines), reply_markup=b.as_markup())
    await cq.answer()


@router.callback_query(AdminCb.filter(F.action == "del_ok"))
async def cb_delete_ok(cq: CallbackQuery, callback_data: AdminCb) -> None:
    res = await user_delete.delete_student(callback_data.uid, cq.from_user.id)
    if not res:
        await cq.answer("O'chirib bo'lmadi: topilmadi yoki ustoz.", show_alert=True)
        return
    await cq.message.edit_text(f"✅ <b>{esc(res['name'])}</b> o'chirildi.\n"
                               f"Natijalar: {res['submissions']} ta, guruhlar: {res['groups']} ta. Zaxira nusxasi bazada saqlandi.")
    await cq.answer("O'chirildi")


@router.message(Command("backup"))
async def cmd_backup(msg: Message, bot: Bot) -> None:
    await msg.answer("⏳ Zaxira nusxa tayyorlanmoqda...")
    res = await send_backup(bot, msg.chat.id)
    if not res["ok"]:
        await msg.answer("❌ Zaxira nusxani yuborib bo'lmadi.")
