"""🛠 «Xato / taklif» bo'limi: matn, ovoz va rasmlar bitta hisobotga yig'iladi → «Fix qil» → navbatga.
Faqat super-admin va u ruxsat bergan ID'lar. Kod o'zgartirish noutbukdagi ishchi tomonidan bajariladi (PR orqali)."""
from __future__ import annotations

import re
from html import escape as esc

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import BTN_FIX, FixCb, FixPrCb
from src.bot.middlewares import SuperAdminFilter
from src.bot.states import FixSt
from src.services import fixreports as fx

router = Router(name="fix")


def _is_fix_button(text: str | None) -> bool:
    """Tugma matni emoji variant belgisi (U+FE0F) yoki bo'shliqlar bilan kelishi mumkin (qo'lda yozilganda/nusxalanganda)."""
    t = "".join(ch for ch in (text or "") if ch not in "\ufe0f\u200d").strip().lower()
    return t.endswith("xato / taklif") and len(t) <= len("🛠 xato / taklif") + 1

INTRO = ("🛠 <b>Xato / taklif</b>\n\nMuammo yoki yangi imkoniyatni yozing — <b>matn, ovozli xabar, rasm yoki skrinshot</b> "
         "yuborishingiz mumkin. Bir nechta xabarni ketma-ket yuborsangiz, hammasi bitta hisobotga birlashadi.\n"
         "Tayyor bo'lgach <b>🛠 Fix qil</b> tugmasini bosing.")
DENIED = "Bu bo'lim siz uchun emas."
MAX_FILE = 20 * 1024 * 1024   # Bot API getFile chegarasi


def draft_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🛠 Fix qil", callback_data=FixCb(action="go"))
    b.button(text="🗑 Bekor qilish", callback_data=FixCb(action="cancel"))
    b.adjust(2)
    return b.as_markup()


async def _allowed(uid: int, user: dict | None) -> bool:
    return await fx.can_use(uid, user)


async def _status_text(uid: int | None) -> str:
    """uid=None — super-admin (hammasi, PR havolasi va xato bilan); aks holda o'z hisobotlari, sodda va havolasiz."""
    rows = await fx.recent(uid, 5)
    if not rows:
        return "📊 Hisobotlar hali yo'q."
    lines = ["📊 <b>So'nggi hisobotlar</b>"]
    for r in rows:
        names, extra = fx.STATUS_SIMPLE, ""
        if uid is None:
            names = fx.STATUS_UZ
            extra = f' — <a href="{esc(r["pr_url"])}">PR</a>' if r.get("pr_url") else (f" — {esc(str(r['error'])[:60])}" if r.get("error") else "")
        lines.append(f"#{r['id']} {names.get(r.get('status'), r.get('status'))} · {esc(r.get('title', ''))}{extra}")
    return "\n".join(lines)


@router.message(Command("fix"))
@router.message(F.text.func(_is_fix_button))
async def cmd_fix(msg: Message, state: FSMContext, user: dict | None) -> None:
    if not await _allowed(msg.from_user.id, user):
        await msg.answer(DENIED)
        return
    await state.clear()
    await fx.draft_reset(msg.from_user.id)
    await state.set_state(FixSt.collect)
    await msg.answer(INTRO)


@router.message(Command("fix_status"))
async def cmd_status(msg: Message, user: dict | None) -> None:
    if await _allowed(msg.from_user.id, user):
        from src.services.roles import SUPER_ADMIN, effective_role
        sa = effective_role(msg.from_user.id, user) == SUPER_ADMIN
        await msg.answer(await _status_text(None if sa else msg.from_user.id))


# ── ruxsat boshqaruvi (faqat super-admin) ──
@router.message(Command("fix_ruxsat"), SuperAdminFilter())
async def cmd_grant(msg: Message, command: CommandObject) -> None:
    arg = (command.args or "").strip()
    if not re.fullmatch(r"-?[0-9]{1,15}", arg):
        ids = await fx.access_ids()
        await msg.answer("Foydalanish: <code>/fix_ruxsat 123456789</code> — ruxsat berish, "
                         "<code>/fix_ruxsat -123456789</code> — olib tashlash.\nHozir ruxsatlilar: "
                         + (", ".join(f"<code>{i}</code>" for i in sorted(ids)) or "faqat siz"))
        return
    uid = int(arg)
    ids = await fx.set_access(abs(uid), allow=uid > 0)
    await msg.answer(("✅ Ruxsat berildi" if uid > 0 else "🚫 Ruxsat olib tashlandi") + f": <code>{abs(uid)}</code>\n"
                     "Ruxsatlilar: " + (", ".join(f"<code>{i}</code>" for i in ids) or "faqat siz"))


# ── qoralama yig'ish ──
async def _draft_message(msg: Message, state: FSMContext, text: str, markup: InlineKeyboardMarkup | None) -> None:
    """Qoralama xabari chatda BITTA: yangisi pastda chiqadi, eskisi o'chiriladi."""
    old = (await state.get_data()).get("draft_msg")
    if old:
        try:
            await msg.bot.delete_message(msg.chat.id, old)
        except Exception:  # noqa: BLE001 — allaqachon o'chirilgan yoki juda eski
            pass
    sent = await msg.answer(text, reply_markup=markup)
    await state.update_data(draft_msg=sent.message_id)


async def _add(msg: Message, state: FSMContext, item: dict) -> None:
    items, err = await fx.draft_add(msg.from_user.id, msg.message_id, item)
    if err:
        await _draft_message(msg, state, f"⚠️ {err}", draft_kb() if items else None)
        return
    kinds = {k: sum(1 for i in items if i["kind"] == k) for k in ("text", "voice", "image")}
    parts = [f"{n} ta {name}" for name, n in (("matn", kinds["text"]), ("ovoz", kinds["voice"]), ("rasm", kinds["image"])) if n]
    await _draft_message(msg, state, f"📝 Qoralama: {', '.join(parts)}.\nYana qo'shishingiz yoki yuborishingiz mumkin 👇", draft_kb())


@router.message(FixSt.collect, TEXT_INPUT)
async def got_text(msg: Message, state: FSMContext) -> None:
    await _add(msg, state, {"kind": "text", "text": msg.text.strip()})


@router.message(FixSt.collect, F.voice | F.audio)
async def got_voice(msg: Message, state: FSMContext) -> None:
    v = msg.voice or msg.audio
    if (v.duration or 0) > 300 or (v.file_size or 0) > MAX_FILE:
        await msg.answer("⚠️ Ovozli xabar 5 daqiqadan (20 MB dan) oshmasin.")
        return
    await _add(msg, state, {"kind": "voice", "text": (msg.caption or "").strip(), "file_id": v.file_id})


@router.message(FixSt.collect, F.photo | (F.document & F.document.mime_type.startswith("image/")))
async def got_image(msg: Message, state: FSMContext) -> None:
    f = msg.photo[-1] if msg.photo else msg.document
    if (f.file_size or 0) > MAX_FILE:
        await msg.answer("⚠️ Rasm 20 MB dan oshmasin.")
        return
    await _add(msg, state, {"kind": "image", "text": (msg.caption or "").strip(), "file_id": f.file_id})


@router.message(FixSt.collect, F.video | F.video_note | F.document | F.sticker | F.animation)
async def got_other(msg: Message) -> None:
    await msg.answer("⚠️ Faqat matn, ovozli xabar yoki rasm (skrinshot) yuboring.")


@router.callback_query(FixCb.filter(F.action == "cancel"))
async def cb_cancel(cq: CallbackQuery, state: FSMContext) -> None:
    if await state.get_state() == FixSt.collect.state:   # eski tugma boshqa oqimni buzmasin
        await state.clear()
        await fx.draft_reset(cq.from_user.id)
    await cq.message.edit_text("🗑 Qoralama o'chirildi.")
    await cq.answer()


@router.callback_query(FixCb.filter(F.action == "go"))
async def cb_go(cq: CallbackQuery, state: FSMContext, user: dict | None) -> None:
    if not await _allowed(cq.from_user.id, user):
        await cq.answer(DENIED, show_alert=True)
        return
    if not await fx.can_queue_more():
        await cq.answer(f"Kunlik limit ({fx.MAX_DAILY} ta) tugadi. Ertaga urinib ko'ring.", show_alert=True)
        return
    collecting = await state.get_state() == FixSt.collect.state
    items = await fx.draft_take(cq.from_user.id) if collecting else []
    if not items:
        await cq.answer("Qoralama bo'sh yoki allaqachon yuborilgan.", show_alert=True)
        return
    try:
        rid = await fx.create_report(cq.from_user.id, items, status_msg=cq.message.message_id)
    except Exception:   # yozib bo'lmadi — qoralama yo'qolmasin
        for n, item in enumerate(items):
            await fx.draft_add(cq.from_user.id, n, item)
        raise
    await state.clear()
    # Shu xabarning o'zi holat xabariga aylanadi — ishchi (noutbuk) keyingi bosqichlarda ham uni tahrirlaydi
    text = (f"🛠 <b>Hisobot #{rid}</b>\n\n⏳ Navbatga qo'yildi. Tayyor bo'lganda shu xabar yangilanadi "
            "(dasturchining kompyuteri o'chiq bo'lsa, biroz kechikishi mumkin).\nHolat: /fix_status")
    try:
        await cq.message.edit_text(text)
    except Exception:  # noqa: BLE001 — tahrirlab bo'lmasa yangi xabar; ishchi endi shuni yangilaydi
        sent = await cq.message.answer(text)
        await fx.set_status_msg(rid, cq.from_user.id, sent.message_id)
    await cq.answer("Navbatga qo'yildi")


# ── PR tugmalari (ishchi yuborgan xabarda): amalni noutbuk bajaradi ──
@router.callback_query(FixPrCb.filter())
async def cb_pr(cq: CallbackQuery, callback_data: FixPrCb, user: dict | None) -> None:
    if not await _allowed(cq.from_user.id, user):
        await cq.answer(DENIED, show_alert=True)
        return
    ok = await fx.request_action(callback_data.rid, callback_data.action, cq.from_user.id)
    if not ok:
        await cq.answer("Bu hisobot allaqachon hal qilingan yoki so'rov yuborilgan.", show_alert=True)
    else:
        await cq.answer("So'rov yuborildi — natija bir necha daqiqada keladi.", show_alert=True)
    try:
        await cq.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
