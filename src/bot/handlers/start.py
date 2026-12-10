"""/start, ro'yxatdan o'tish va deep-linklar: grp_<kod>, teach_<token>, t_<test kodi>."""
from __future__ import annotations

import logging
import re
from html import escape as esc

from aiogram import Bot, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot import copy
from src.bot.filters import TEXT_INPUT
from src.bot.handlers.common import show_test_intro
from src.bot.keyboards import GroupCb, main_menu, webapp_button, webapp_kb
from src.bot.states import Reg
from src.db import repo
from src.services import overview
from src.services.messaging import send_safe
from src.services.roles import ROLE_LABELS, SUPER_ADMIN, TEACHER, effective_role, is_teacher
from src.services.texts import fmt_dt

log = logging.getLogger(__name__)
router = Router(name="start")

_NAME_RE = re.compile(r"^[^\d@/#<>]{3,60}$")


# ───────────── kirish xabarlari ─────────────

def _student_kb(pending: list[dict]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for t in pending[:4]:
        b.row(webapp_button(f"📱 {t['title'][:26]} — yechish", f"solve/{t['code']}"))
    if not pending:
        b.row(webapp_button("📱 Ilovani ochish"))
    return b.as_markup()


def _teacher_kb(stats: dict) -> InlineKeyboardMarkup:
    new_group = InlineKeyboardButton(text="🏫 Guruh yaratish", callback_data=GroupCb(action="new").pack())
    create, imp = webapp_button("⚡ Test tuzish", "create"), webapp_button("📥 JSON import", "import")
    if not stats["groups"]:
        rows = [[new_group], [create, imp]]
    else:
        rows = [[create, imp], [webapp_button("📊 Guruh jurnali", "dashboard")],
                [InlineKeyboardButton(text="🏫 Guruhlarim", callback_data=GroupCb(action="list").pack())]]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def send_overview(msg: Message, uid: int, role: str) -> None:
    """Rolga mos "bugungi holat" xabari. Xato bo'lsa bosh menyuni to'smaydi."""
    try:
        if is_teacher(role):
            stats = await overview.teacher_stats(uid)
            await msg.answer(copy.teacher_home(stats), reply_markup=_teacher_kb(stats))
        elif role == "parent":
            text = await overview.parent_summary(uid)
            await msg.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[webapp_button("📱 Farzandlarim")]]))
        else:
            pending, has_group = await overview.student_pending(uid)
            await msg.answer(copy.student_home(pending, has_group), reply_markup=_student_kb(pending))
    except Exception:  # noqa: BLE001
        log.exception("overview failed for %s", uid)


async def send_intro(msg: Message, role: str) -> None:
    """Birinchi kirishdagi qisqa yo'l-yo'riq."""
    if is_teacher(role):
        stats = {"groups": 0, "students": 0, "active_tests": 0, "total_tests": 0}
        await msg.answer(copy.TEACHER_ONBOARDING, reply_markup=_teacher_kb(stats))
    elif role == "parent":
        await msg.answer(copy.PARENT_HOWTO)
    else:
        await msg.answer(copy.STUDENT_HOWTO, reply_markup=_student_kb([]))


# ───────────── handlerlar ─────────────

@router.message(CommandStart())
async def cmd_start(msg: Message, command: CommandObject, state: FSMContext, bot: Bot,
                    user: dict | None, role: str) -> None:
    payload = (command.args or "").strip()
    await state.clear()
    if not user or not user.get("full_name"):
        await state.set_state(Reg.name)
        await state.update_data(payload=payload)
        await msg.answer(copy.PARENT_REG_PROMPT if payload.startswith("par_") else copy.REG_PROMPT)
        return
    if payload:
        await handle_payload(msg, bot, payload, user, role)
        return
    await msg.answer(f"🏠 <b>Bosh menyu</b>\n{ROLE_LABELS[role]}: <b>{esc(user['full_name'])}</b>",
                     reply_markup=main_menu(role))
    await send_overview(msg, msg.from_user.id, role)


@router.message(Reg.name, TEXT_INPUT)
async def reg_name(msg: Message, state: FSMContext, bot: Bot) -> None:
    name = " ".join(msg.text.split())
    if not _NAME_RE.match(name):
        await msg.answer(copy.NAME_INVALID)
        return
    data = await state.get_data()
    await state.clear()
    user = await repo.register_user(msg.from_user.id, name, msg.from_user.username,
                                    signup="parent" if (data.get("payload") or "").startswith("par_") else "student")
    role = effective_role(msg.from_user.id, user)
    is_par_link = (data.get("payload") or "").startswith("par_")
    await msg.answer(f"✅ Tanishganimdan xursandman, <b>{esc(name)}</b>!" + ("" if is_par_link else f"\n{ROLE_LABELS[role]}"),
                     reply_markup=main_menu(role))
    if data.get("payload"):
        await handle_payload(msg, bot, data["payload"], user, role)
    else:
        await send_intro(msg, role)


@router.message(Reg.name)
async def reg_name_invalid(msg: Message) -> None:
    await msg.answer("✍️ Iltimos, ism va familiyangizni <b>matn</b> ko'rinishida yozing.\n<i>masalan: Ali Valiyev</i>")


async def handle_payload(msg: Message, bot: Bot, payload: str, user: dict, role: str) -> None:
    uid = msg.from_user.id
    if payload.startswith("grp_"):
        await _join_group(msg, payload[4:], user, role)
    elif payload.startswith("teach_"):
        await _redeem_teacher(msg, payload[6:], role)
    elif payload.startswith("par_"):
        await _link_parent(msg, payload[4:], user)
    elif payload.startswith("t_") and payload[2:].isdigit() and len(payload) <= 11:
        await show_test_intro(msg, int(payload[2:]), uid, user, role)
    else:
        await msg.answer("🏠 <b>Bosh menyu</b>", reply_markup=main_menu(role))
        await send_overview(msg, uid, role)


async def _join_group(msg: Message, code: str, user: dict, role: str) -> None:
    group = await repo.get_group_by_invite(code)
    if not group or group.get("is_archived"):
        await msg.answer("❌ Taklif havolasi eskirgan yoki noto'g'ri.\nUstozingizdan yangisini so'rang.")
        return
    if group["owner_id"] == msg.from_user.id:
        await msg.answer("ℹ️ Bu o'zingizning guruhingiz.")
        return
    if role == "parent":
        await msg.answer("⛔️ Siz <b>ota-ona</b> sifatida ro'yxatdan o'tgansiz — guruhga a'zo bo'la olmaysiz.\n"
                         "O'quvchi o'zining Telegram akkauntidan kirishi kerak.")
        return
    res = await repo.add_member(group["id"], msg.from_user.id, user["full_name"])
    if res == "already":
        await msg.answer(f"ℹ️ Siz allaqachon <b>{esc(group['name'])}</b> guruhi a'zosisiz.")
    else:
        await msg.answer(f"✅ Siz <b>{esc(group['name'])}</b> guruhiga qo'shildingiz!")
        await _warn_duplicate_name(msg, group, user)
    if not is_teacher(role):
        await send_overview(msg, msg.from_user.id, role)   # guruhda allaqachon berilgan uyga vazifalar bo'lsa — darhol ko'rinadi


def _norm(name: str) -> str:
    return " ".join((name or "").lower().split())


async def _warn_duplicate_name(msg: Message, group: dict, user: dict) -> None:
    """Guruhda bir xil ismli boshqa a'zo bor bo'lsa — ustozni ogohlantiradi (bir kishi ikki akkaunt bilan kirgan bo'lishi mumkin)."""
    me = msg.from_user.id
    same = [(u, m) for u, m in (group.get("members") or {}).items()
            if int(u) != me and _norm(m.get("name")) == _norm(user["full_name"])]
    if not same:
        return
    ids = ", ".join(f"<code>{u}</code>" for u, _ in same)
    await send_safe(msg.bot, group["owner_id"], "\n".join([
        "⚠️ <b>Guruhda bir xil ismli o'quvchi bor</b>",
        f"<blockquote>👥 {esc(group['name'])}\n👤 <b>{esc(user['full_name'])}</b>\n"
        f"Yangi akkaunt: <code>{me}</code>\nOldingi akkaunt: {ids}</blockquote>",
        "Bu bir kishi ikkinchi akkaunt bilan kirgan bo'lishi mumkin, yoki ismdosh ikki o'quvchi. "
        "Agar bir kishi bo'lsa, ortiqchasini <b>Guruh jurnali → Guruhni boshqarish → Chiqarish</b> orqali olib tashlang.",
    ]), reply_markup=webapp_kb("📊 Guruh jurnali", f"dashboard/{group['id']}"))


async def _link_parent(msg: Message, code: str, user: dict) -> None:
    """Ustoz bergan havola orqali ota-onani o'quvchiga biriktirish."""
    me = msg.from_user.id
    student = await repo.get_user_by_parent_code(code)
    if not student:
        await msg.answer("❌ Havola eskirgan yoki noto'g'ri.\nUstozingizdan yangisini so'rang.")
        return
    sid = int(student["id"])
    if await repo.is_student_account(me, user):
        await msg.answer("⛔️ Siz <b>o'quvchi</b> sifatida ro'yxatdan o'tgansiz, shuning uchun ota-ona bo'la olmaysiz.\n"
                         "Ota-ona havolasini ota-onangizning <b>o'z Telegram akkauntida</b> oching.")
        return
    if sid == me:
        await msg.answer("ℹ️ Bu sizning o'z profilingiz. Ota-ona havolasini ota-onangizga yuboring.")
        return
    res = await repo.link_parent(sid, me)
    if res == "full":
        await msg.answer(f"⚠️ <b>{esc(student.get('full_name') or '')}</b> uchun ota-onalar soni to'lgan. Ustoz bilan bog'laning.")
        return
    fresh = await repo.get_user(me)
    role = effective_role(me, fresh)
    name = esc(student.get("full_name") or "")
    await msg.answer(("ℹ️ Siz allaqachon" if res == "already" else "✅ Siz") + f" <b>{name}</b> ning ota-onasi sifatida ulangansiz."
                     "\nEndi farzandingiz haqidagi xabarlar shu yerga keladi.", reply_markup=main_menu(role))
    if res == "ok":
        await msg.answer(copy.PARENT_HOWTO)
        await send_overview(msg, me, role)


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
        await msg.answer("🎉 <b>Tabriklaymiz! Sizga ustoz huquqi berildi.</b>" + term,
                         reply_markup=main_menu(TEACHER))
        await send_intro(msg, TEACHER)
    else:
        reason = {"used": "allaqachon ishlatilgan", "expired": "muddati tugagan (7 kun)",
                  "missing": "noto'g'ri"}[res]
        await msg.answer(f"❌ Bu ustozlik havolasi {reason}.\nAdministratordan yangisini so'rang.")
