"""🛠 «Xato / taklif» bo'limi: matn, ovoz va rasmlar bitta hisobotga yig'iladi → «Fix qil» → navbatga.
Faqat super-admin va u ruxsat bergan ID'lar. Kod o'zgartirish noutbukdagi ishchi tomonidan bajariladi (PR orqali)."""
from __future__ import annotations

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


def draft_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🛠 Fix qil", callback_data=FixCb(action="go"))
    b.button(text="🗑 Bekor qilish", callback_data=FixCb(action="cancel"))
    b.adjust(2)
    return b.as_markup()


async def _allowed(uid: int, user: dict | None) -> bool:
    return await fx.can_use(uid, user)


async def _status_text(uid: int | None) -> str:
    rows = await fx.recent(uid, 5)
    if not rows:
        return "📊 Hisobotlar hali yo'q."
    lines = ["📊 <b>So'nggi hisobotlar</b>"]
    for r in rows:
        extra = f' — <a href="{esc(r["pr_url"])}">PR</a>' if r.get("pr_url") else (f" — {esc(str(r['error'])[:60])}" if r.get("error") else "")
        lines.append(f"#{r['id']} {fx.STATUS_UZ.get(r.get('status'), r.get('status'))} · {esc(r.get('title', ''))}{extra}")
    return "\n".join(lines)


@router.message(Command("fix"))
@router.message(F.text.func(_is_fix_button))
async def cmd_fix(msg: Message, state: FSMContext, user: dict | None) -> None:
    if not await _allowed(msg.from_user.id, user):
        await msg.answer(DENIED)
        return
    await state.clear()
    await state.set_state(FixSt.collect)
    await state.update_data(items=[])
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
    if not arg.lstrip("-").isdigit():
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
async def _add(msg: Message, state: FSMContext, item: dict) -> None:
    data = await state.get_data()
    items = list(data.get("items", []))
    items.append(item)
    err = fx.validate_items(items)
    if err and len(items) > 1:
        await msg.answer(f"⚠️ {err}")
        return
    await state.update_data(items=items)
    kinds = {k: sum(1 for i in items if i["kind"] == k) for k in ("text", "voice", "image")}
    parts = [f"{n} ta {name}" for name, n in (("matn", kinds["text"]), ("ovoz", kinds["voice"]), ("rasm", kinds["image"])) if n]
    await msg.answer(f"📝 Qoralama: {', '.join(parts)}.\nYana qo'shishingiz yoki yuborishingiz mumkin 👇", reply_markup=draft_kb())


@router.message(FixSt.collect, TEXT_INPUT)
async def got_text(msg: Message, state: FSMContext) -> None:
    await _add(msg, state, {"kind": "text", "text": msg.text.strip()})


@router.message(FixSt.collect, F.voice | F.audio)
async def got_voice(msg: Message, state: FSMContext) -> None:
    v = msg.voice or msg.audio
    if (v.duration or 0) > 300:
        await msg.answer("⚠️ Ovozli xabar 5 daqiqadan oshmasin.")
        return
    await _add(msg, state, {"kind": "voice", "text": (msg.caption or "").strip(), "file_id": v.file_id})


@router.message(FixSt.collect, F.photo | (F.document & F.document.mime_type.startswith("image/")))
async def got_image(msg: Message, state: FSMContext) -> None:
    fid = msg.photo[-1].file_id if msg.photo else msg.document.file_id
    await _add(msg, state, {"kind": "image", "text": (msg.caption or "").strip(), "file_id": fid})


@router.callback_query(FixCb.filter(F.action == "cancel"))
async def cb_cancel(cq: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await cq.message.edit_reply_markup(reply_markup=None)
    await cq.message.answer("🗑 Qoralama o'chirildi.")
    await cq.answer()


@router.callback_query(FixCb.filter(F.action == "go"))
async def cb_go(cq: CallbackQuery, state: FSMContext, user: dict | None) -> None:
    if not await _allowed(cq.from_user.id, user):
        await cq.answer(DENIED, show_alert=True)
        return
    items = (await state.get_data()).get("items", [])
    err = fx.validate_items(items)
    if err:
        await cq.answer(err, show_alert=True)
        return
    if not await fx.can_queue_more():
        await cq.answer(f"Kunlik limit ({fx.MAX_DAILY} ta) tugadi. Ertaga urinib ko'ring.", show_alert=True)
        return
    rid = await fx.create_report(cq.from_user.id, items)
    await state.clear()
    await cq.message.edit_reply_markup(reply_markup=None)
    await cq.message.answer(f"🛠 Hisobot <b>#{rid}</b> navbatga qo'yildi.\n"
                            "Dasturchining kompyuteri yoqiq bo'lganda ishga tushadi — natija shu yerga keladi.\n"
                            "Holat: /fix_status")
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
