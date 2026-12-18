"""/settings — ismni o'zgartirish va (ustoz uchun) umumiy bildirishnomalar."""
from __future__ import annotations

from html import escape as esc

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import BTN_SETTINGS, SetCb, main_menu, onoff
from src.bot.states import SettingsSt
from src.core.names import name_problem
from src.db import repo
from src.services.parents import KINDS, wants
from src.services.roles import ROLE_LABELS, effective_role, is_teacher

router = Router(name="settings")



def _view(user: dict, role: str) -> tuple[str, InlineKeyboardMarkup]:
    notify = (user.get("settings") or {}).get("notify", True)
    lines = ["⚙️ <b>Sozlamalar</b>", "", f"👤 Ism: <b>{esc(user['full_name'])}</b>", f"🎭 Rol: {ROLE_LABELS[role]}"]
    b = InlineKeyboardBuilder()
    b.button(text="✏️ Ismni o'zgartirish", callback_data=SetCb(action="name"))
    if is_teacher(role):
        lines.append("\n🔔 Bildirishnomalar — o'quvchi test yechganda darhol xabar keladi. "
                     "Har bir test panelida alohida ham o'chirish mumkin.")
        b.button(text=f"🔔 Bildirishnomalar: {onoff(notify)}", callback_data=SetCb(action="notify"))
        b.button(text="🤖 Claude bilan ulash", callback_data=SetCb(action="claude"))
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


def _claude_text(url: str | None, connected: bool) -> tuple[str, InlineKeyboardMarkup]:
    b = InlineKeyboardBuilder()
    if url:
        text = ("🤖 <b>Claude bilan ulandi</b>\n\nBu havola — sizning shaxsiy kalitingiz. <b>Hech kimga bermang</b>, "
                "kimda bo'lsa, o'sha sizning nomingizdan test yuborishi mumkin.\n\n"
                f"<code>{esc(url)}</code>\n\n"
                "<b>Qanday ulanadi (Claude ilovasi, telefon yoki kompyuter):</b>\n"
                "1. Sozlamalar → <b>Konnektorlar</b> (Connectors)\n"
                "2. <b>Maxsus konnektor qo'shish</b> (Add custom connector)\n"
                "3. Nomi: <i>Ibratli Study</i>, manzil: yuqoridagi havola → Saqlash\n\n"
                "Keyin Claude'ga yozing, masalan: <i>«7-sinf uchun kasrlar bo'yicha 10 ta savoldan test tuz va 7-A guruhga yubor»</i>. "
                "Claude yuborishdan oldin sizdan tasdiq so'raydi.\n\n"
                "Havola faqat shu xabarda ko'rsatiladi — saqlab qo'ying.")
    elif connected:
        text = ("🤖 <b>Claude ulangan</b>\n\nHavola xavfsizlik uchun qayta ko'rsatilmaydi. Yangisini yaratsangiz, eskisi ishlamay qoladi "
                "(Claude'dagi konnektorni yangilash kerak bo'ladi).")
    else:
        text = ("🤖 <b>Claude bilan ulash</b>\n\nClaude ilovasi orqali test tuzing va uni guruhga Telegram orqali yuboring.")
    if connected or url:
        b.button(text="🔄 Yangi havola", callback_data=SetCb(action="claude_new"))
        b.button(text="⛔ O'chirish", callback_data=SetCb(action="claude_off"))
    else:
        b.button(text="🔗 Havola yaratish", callback_data=SetCb(action="claude_new"))
    b.adjust(1)
    return text, b.as_markup()


@router.callback_query(SetCb.filter(F.action.in_({"claude", "claude_new", "claude_off"})))
async def cb_claude(cq: CallbackQuery, callback_data: SetCb, user: dict, role: str) -> None:
    if not is_teacher(role):
        await cq.answer()
        return
    uid = cq.from_user.id
    act = callback_data.action
    if act == "claude_off":
        await repo.set_mcp_token(uid, False)
        text, kb = _claude_text(None, False)
        await cq.message.answer("⛔ Claude ulanishi o'chirildi.\n\n" + text, reply_markup=kb)
    elif act == "claude_new":
        token = await repo.set_mcp_token(uid, True)
        from src.config import get_settings
        text, kb = _claude_text(f"{get_settings().public_url.rstrip('/')}/api/mcp/{token}", True)
        await cq.message.answer(text, reply_markup=kb)
    else:
        text, kb = _claude_text(None, bool(user.get("mcp_hash")))
        await cq.message.answer(text, reply_markup=kb)
    await cq.answer()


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
    if name_problem(name):
        await msg.answer("❗️ Haqiqiy ism-familiyangizni yozing: avval familiya, keyin ism (masalan: Aliyev Vali). Raqam, belgi yoki gap mumkin emas. Qaytadan yozing:")
        return
    await state.clear()
    await repo.rename_user(msg.from_user.id, name, user.get("group_ids") or [])
    user.update(full_name=name)
    await msg.answer("✅ Ism yangilandi.")
    text, kb = _view(user, role)
    await msg.answer(text, reply_markup=kb)
