"""🏫 Guruhlarim — yaratish, taklif havolasi, a'zolar."""
from __future__ import annotations

from html import escape as esc

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import BTN_GROUPS, BTN_JOURNAL, BTN_SEARCH, GroupCb, webapp_button, webapp_kb
from src.bot.middlewares import TeacherFilter
from src.bot.states import GroupSt
from src.config import get_settings
from src.db import repo
from src.services.roles import can_manage

router = Router(name="groups")
router.message.filter(TeacherFilter())
router.callback_query.filter(TeacherFilter())

MAX_MEMBER_BUTTONS = 40


async def _list_view(uid: int) -> tuple[str, InlineKeyboardMarkup]:
    groups = await repo.list_owner_groups(uid)
    b = InlineKeyboardBuilder()
    for g in groups:
        b.button(text=f"{g['name']} · 👥 {g.get('member_count', 0)}", callback_data=GroupCb(action="view", gid=g["id"]))
    b.button(text="➕ Yangi guruh", callback_data=GroupCb(action="new"))
    b.adjust(1)
    text = "🏫 <b>Guruhlarim</b>\n\n" + ("Guruhni tanlang:" if groups else
                                        "Hali guruh yo'q. Birinchi guruhingizni yarating 👇")
    return text, b.as_markup()


def _card(g: dict) -> tuple[str, InlineKeyboardMarkup]:
    link = get_settings().bot_link(f"grp_{g['invite_code']}")
    text = (f"🏫 <b>{esc(g['name'])}</b>\n"
            f"<blockquote>👥 A'zolar: {g.get('member_count', 0)}\n📝 Uyga vazifalar: {len(g.get('test_ids') or [])}</blockquote>\n"
            f"🔗 <b>Taklif havolasi</b> — o'quvchilarga yuboring:\n<code>{link}</code>")
    b = InlineKeyboardBuilder()
    b.button(text="👥 A'zolar", callback_data=GroupCb(action="mem", gid=g["id"]))
    b.button(text="🔄 Havolani yangilash", callback_data=GroupCb(action="relink", gid=g["id"]))
    b.button(text="🗑 Guruhni o'chirish", callback_data=GroupCb(action="arch", gid=g["id"]))
    b.button(text="⬅️ Orqaga", callback_data=GroupCb(action="list"))
    b.adjust(2, 2)
    b.row(webapp_button("📊 Guruh jurnali", f"dashboard/{g['id']}"))
    return text, b.as_markup()


async def _owned_group(cq: CallbackQuery, gid: str, role: str) -> dict | None:
    g = await repo.get_group(gid)
    if not can_manage(cq.from_user.id, role, g) or g.get("is_archived"):
        await cq.answer("Guruh topilmadi.", show_alert=True)
        return None
    return g


@router.message(F.text == BTN_GROUPS)
async def menu_groups(msg: Message, state: FSMContext) -> None:
    await state.clear()
    text, kb = await _list_view(msg.from_user.id)
    await msg.answer(text, reply_markup=kb)


@router.message(F.text == BTN_JOURNAL)
async def menu_journal(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer("📊 <b>Guruh natijalari va uyga vazifalar</b>\n\nJadval Mini App'da ochiladi:",
                     reply_markup=webapp_kb("📊 Jurnalni ochish", "dashboard"))


@router.message(F.text == BTN_SEARCH)
async def menu_search(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer("🔍 <b>O'quvchi qidirish</b>\n\nO'quvchi profili va barcha natijalari Mini App'da:",
                     reply_markup=webapp_kb("🔍 Qidirish", "search"))


@router.callback_query(GroupCb.filter(F.action == "list"))
async def cb_list(cq: CallbackQuery) -> None:
    text, kb = await _list_view(cq.from_user.id)
    await cq.message.edit_text(text, reply_markup=kb)
    await cq.answer()


@router.callback_query(GroupCb.filter(F.action == "new"))
async def cb_new(cq: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(GroupSt.name)
    await cq.message.answer("✍️ Yangi guruh nomini yozing (masalan: <i>11-A Matematika</i>):")
    await cq.answer()


@router.message(GroupSt.name, TEXT_INPUT)
async def group_name(msg: Message, state: FSMContext) -> None:
    name = " ".join(msg.text.split())
    if not 2 <= len(name) <= 60:
        await msg.answer("❗️ Nom 2–60 belgi bo'lishi kerak. Qaytadan yozing:")
        return
    await state.clear()
    g = await repo.create_group(msg.from_user.id, name)
    text, kb = _card(g)
    await msg.answer("✅ Guruh yaratildi!\n\n" + text, reply_markup=kb)


@router.callback_query(GroupCb.filter(F.action == "view"))
async def cb_view(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        text, kb = _card(g)
        await cq.message.edit_text(text, reply_markup=kb)
        await cq.answer()


@router.callback_query(GroupCb.filter(F.action == "relink"))
async def cb_relink(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        g["invite_code"] = await repo.regenerate_invite(g["id"])
        text, kb = _card(g)
        await cq.message.edit_text(text, reply_markup=kb)
        await cq.answer("Yangi havola yaratildi. Eskisi endi ishlamaydi.", show_alert=True)


@router.callback_query(GroupCb.filter(F.action == "arch"))
async def cb_arch(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        b = InlineKeyboardBuilder()
        b.button(text="🗑 Ha, o'chirish", callback_data=GroupCb(action="arch_ok", gid=g["id"]))
        b.button(text="⬅️ Yo'q", callback_data=GroupCb(action="view", gid=g["id"]))
        await cq.message.edit_text(f"❓ <b>{esc(g['name'])}</b> guruhini o'chirasizmi?\n"
                                   "A'zolar guruhdan chiqariladi, havola ishlamay qoladi. Testlar va natijalar saqlanib qoladi.",
                                   reply_markup=b.as_markup())
        await cq.answer()


@router.callback_query(GroupCb.filter(F.action == "arch_ok"))
async def cb_arch_ok(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        await repo.archive_group(g["id"])
        text, kb = await _list_view(cq.from_user.id)
        await cq.message.edit_text("✅ Guruh o'chirildi.\n\n" + text, reply_markup=kb)
        await cq.answer()


def _members_view(g: dict) -> tuple[str, InlineKeyboardMarkup]:
    members = sorted((g.get("members") or {}).items(), key=lambda kv: (kv[1].get("name") or "").lower())
    lines = [f"👥 <b>{esc(g['name'])}</b> — a'zolar ({len(members)})", ""]
    lines += [f"{i}. {esc(m.get('name') or '')}" for i, (_, m) in enumerate(members, 1)] or ["Hali a'zo yo'q."]
    b = InlineKeyboardBuilder()
    for uid, m in members[:MAX_MEMBER_BUTTONS]:
        b.button(text=f"🚫 {m.get('name', '')[:30]}", callback_data=GroupCb(action="kick", gid=g["id"], uid=int(uid)))
    b.button(text="⬅️ Orqaga", callback_data=GroupCb(action="view", gid=g["id"]))
    b.adjust(2)
    if members:
        lines += ["", "O'quvchini guruhdan chiqarish uchun 🚫 tugmasini bosing."]
    text = "\n".join(lines)
    if len(text) > 4000:   # teg/entity o'rtasidan kesib yubormaslik uchun oxirgi to'liq qatorda to'xtaymiz
        text = text[:text.rfind("\n", 0, 3980)] + "\n…"
    return text, b.as_markup()


@router.callback_query(GroupCb.filter(F.action == "mem"))
async def cb_members(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        text, kb = _members_view(g)
        await cq.message.edit_text(text, reply_markup=kb)
        await cq.answer()


@router.callback_query(GroupCb.filter(F.action == "kick"))
async def cb_kick(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        name = ((g.get("members") or {}).get(str(callback_data.uid)) or {}).get("name", "")
        b = InlineKeyboardBuilder()
        b.button(text="🚫 Ha, chiqarish", callback_data=GroupCb(action="kick_ok", gid=g["id"], uid=callback_data.uid))
        b.button(text="⬅️ Yo'q", callback_data=GroupCb(action="mem", gid=g["id"]))
        await cq.message.edit_text(f"❓ <b>{esc(name)}</b> guruhdan chiqarilsinmi?", reply_markup=b.as_markup())
        await cq.answer()


@router.callback_query(GroupCb.filter(F.action == "kick_ok"))
async def cb_kick_ok(cq: CallbackQuery, callback_data: GroupCb, role: str) -> None:
    if g := await _owned_group(cq, callback_data.gid, role):
        await repo.remove_member(g["id"], callback_data.uid)
        g = await repo.get_group(g["id"])
        text, kb = _members_view(g)
        await cq.message.edit_text(text, reply_markup=kb)
        await cq.answer("Chiqarildi ✅")
