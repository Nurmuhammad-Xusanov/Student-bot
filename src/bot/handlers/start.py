"""/start, ro'yxatdan o'tish va deep-linklar: grp_<kod>, teach_<token>, t_<test kodi>."""
from __future__ import annotations

import logging
from html import escape as esc

from aiogram import Bot, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot import copy
from src.bot.filters import TEXT_INPUT
from src.bot.handlers.common import show_test_intro
from src.core.names import name_problem
from src.bot.keyboards import GroupCb, PgCb, main_menu, webapp_button, webapp_kb
from src.bot.states import Reg
from src.db import repo
from src.services import overview
from src.services.messaging import send_safe
from src.services.roles import ROLE_LABELS, SUPER_ADMIN, TEACHER, effective_role, is_teacher
from src.services.texts import fmt_dt

log = logging.getLogger(__name__)
router = Router(name="start")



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

def _is_parent_payload(p: str) -> bool:
    return p.startswith(("par_", "pg_"))


@router.message(CommandStart())
async def cmd_start(msg: Message, command: CommandObject, state: FSMContext, bot: Bot,
                    user: dict | None, role: str) -> None:
    payload = (command.args or "").strip()
    await state.clear()
    if not user or not user.get("full_name"):
        await state.set_state(Reg.name)
        await state.update_data(payload=payload)
        await msg.answer(copy.PARENT_REG_PROMPT if _is_parent_payload(payload) else copy.REG_PROMPT)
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
    if name_problem(name):
        await msg.answer(copy.NAME_INVALID)
        return
    data = await state.get_data()
    await state.clear()
    user = await repo.register_user(msg.from_user.id, name, msg.from_user.username,
                                    signup="parent" if _is_parent_payload(data.get("payload") or "") else "student")
    role = effective_role(msg.from_user.id, user)
    is_par_link = _is_parent_payload(data.get("payload") or "")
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
    elif payload.startswith("pg_"):
        await _parent_group_link(msg, payload[3:], user)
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
        await _send_backlog(msg.bot, sid, me)


# ───────────── ota-onalar uchun GURUH havolasi: ota-ona ro'yxatdan farzandini tanlaydi ─────────────

PG_PAGE = 30


async def _send_backlog(bot: Bot, child_id: int, parent_id: int) -> None:
    """Yangi ulangan ota-onaga farzandining guruhidagi oxirgi yakunlangan testlar natijasi."""
    try:
        from src.services.test_flow import send_backlog_to_parent
        await send_backlog_to_parent(bot, child_id, parent_id)
    except Exception:  # noqa: BLE001
        log.exception("parent backlog failed")


def _group_students(group: dict) -> list[tuple[int, str]]:
    return sorted(((int(u), m.get("name") or "Nomsiz") for u, m in (group.get("members") or {}).items()
                   if int(u) != group["owner_id"]), key=lambda x: x[1].lower())


def _picker_kb(group: dict, linked: set[int], page: int) -> InlineKeyboardMarkup:
    people = _group_students(group)
    pages = max(1, (len(people) + PG_PAGE - 1) // PG_PAGE)
    page = max(0, min(page, pages - 1))
    b = InlineKeyboardBuilder()
    for sid, name in people[page * PG_PAGE:(page + 1) * PG_PAGE]:
        b.button(text=("✅ " if sid in linked else "") + name[:40], callback_data=PgCb(g=group["id"], s=sid, p=page))
    b.adjust(1)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ Oldingi", callback_data=PgCb(g=group["id"], s=0, p=page - 1).pack()))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="Keyingi ▶️", callback_data=PgCb(g=group["id"], s=0, p=page + 1).pack()))
    kb = b.as_markup()
    if nav:
        kb.inline_keyboard.append(nav)
    return kb


async def _parent_group_link(msg: Message, code: str, user: dict) -> None:
    me = msg.from_user.id
    group = await repo.get_group_by_parent_code(code)
    if not group:
        await msg.answer("❌ Havola eskirgan yoki noto'g'ri.\nUstozingizdan yangisini so'rang.")
        return
    if await repo.is_student_account(me, user):
        await msg.answer("⛔️ Siz <b>o'quvchi</b> sifatida ro'yxatdan o'tgansiz, shuning uchun ota-ona bo'la olmaysiz.\n"
                         "Bu havolani ota-onangizning <b>o'z Telegram akkauntida</b> oching.")
        return
    if group["owner_id"] == me:
        await msg.answer("ℹ️ Bu sizning guruhingiz. Havolani ota-onalarga yuboring.")
        return
    linked = {int(c) for c in (user.get("children") or [])}
    await msg.answer(f"👪 <b>{esc(group['name'])}</b>\n\nFarzandingizning ismini ro'yxatdan tanlang 👇\n"
                     "<i>Ro'yxatda yo'q bo'lsa, ustozga ayting.</i>", reply_markup=_picker_kb(group, linked, 0))


@router.callback_query(PgCb.filter())
async def cb_pick_child(cq: CallbackQuery, callback_data: PgCb, user: dict | None, bot: Bot) -> None:
    me = cq.from_user.id
    user = user or {}
    group = await repo.get_group(callback_data.g)
    if not group or group.get("is_archived") or not group.get("parent_code"):
        await cq.answer("Havola eskirgan.", show_alert=True)
        return
    if callback_data.s == 0:   # sahifa almashtirish
        await cq.message.edit_reply_markup(reply_markup=_picker_kb(group, {int(c) for c in (user.get('children') or [])}, callback_data.p))
        await cq.answer()
        return
    if await repo.is_student_account(me, user):
        await cq.answer("O'quvchi akkaunti ota-ona bo'la olmaydi.", show_alert=True)
        return
    sid = callback_data.s
    if str(sid) not in (group.get("members") or {}) or sid == group["owner_id"]:
        await cq.answer("Bu o'quvchi guruhda yo'q.", show_alert=True)
        return
    res = await repo.link_parent(sid, me)
    child = await repo.get_user(sid)
    cname = esc((child or {}).get("full_name") or "")
    if res == "full":
        await cq.answer(f"{cname} uchun ota-onalar soni to'lgan. Ustoz bilan bog'laning.", show_alert=True)
        return
    role = effective_role(me, await repo.get_user(me))
    await cq.answer("Ulandi ✅" if res == "ok" else "Allaqachon ulangansiz")
    await cq.message.answer(("✅" if res == "ok" else "ℹ️") + f" Siz <b>{cname}</b> ning ota-onasi sifatida ulangansiz.\n"
                            "Yana farzandingiz bo'lsa, shu havolani qayta bosib, uni ham tanlang.", reply_markup=main_menu(role))
    if res == "ok":
        await cq.message.answer(copy.PARENT_HOWTO)
        await send_safe(bot, group["owner_id"], f"👪 <b>Yangi ota-ona ulandi</b>\n<blockquote>👤 {esc(user.get('full_name') or '')}"
                        f"\n👦 Farzand: <b>{cname}</b>\n👥 {esc(group['name'])}</blockquote>\n"
                        "Noto'g'ri tanlagan bo'lsa: o'quvchi profili → Ota-onalar → olib tashlash.",
                        reply_markup=webapp_kb("👦 O'quvchi profili", f"student/{sid}"))
        await _send_backlog(bot, sid, me)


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
