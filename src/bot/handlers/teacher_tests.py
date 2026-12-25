"""Ustoz: test yaratish (matnli kalit, JSON matn/fayl), biriktirish, 📋 Testlarim va test boshqaruv paneli."""
from __future__ import annotations

import json
import re
from datetime import datetime
from html import escape as esc

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.filters import TEXT_INPUT
from src.bot.keyboards import (BTN_CREATE, BTN_IMPORT, BTN_TESTS, AssignCb, TestCb, test_panel_kb, webapp_button,
                               webapp_kb)
from src.bot.middlewares import TeacherFilter
from src.bot.states import TestSt
from src.config import get_settings
from src.core.grading import rank
from src.core.key_parser import KeyParseError, parse_quick_test
from src.core.test_draft import AI_PROMPTS, MAX_JSON_BYTES, DraftError, TestDraft, from_quick_key, parse_test_json
from src.db import repo
from src.services import texts
from src.services.deadlines import DEADLINE_RESET
from src.services.messaging import send_chunks
from src.services.report_flow import send_report
from src.services.roles import can_manage
from src.services.test_flow import announce_homework, create_test, finish_test, run_broadcast

router = Router(name="teacher_tests")
router.message.filter(TeacherFilter())
router.callback_query.filter(TeacherFilter())

TOGGLES = {"show_mistakes", "reveal_key", "notify", "accept_late"}
_JSON_START = re.compile(r"^\s*(```|\{|\[)")


# ───────────────────────────── menyu ─────────────────────────────

@router.message(F.text == BTN_CREATE)
async def menu_create(msg: Message, state: FSMContext) -> None:
    await state.clear()
    await msg.answer(
        "⚡ <b>Test tuzish</b>\n\n"
        "1️⃣ Mini App'da qulay ko'rinishda (variantli + ochiq savollar) 👇\n\n"
        "2️⃣ Yoki shu yerga tezkor kalit yuboring:\n"
        "<code>TestNomi+abcdabcd</code>\n<code>TestNomi+1a2b3c4d</code>",
        reply_markup=webapp_kb("⚡ Test tuzish ⚡", "create"))


@router.message(F.text == BTN_IMPORT)
async def menu_import(msg: Message, state: FSMContext) -> None:
    await state.clear()
    b = InlineKeyboardBuilder()
    b.row(webapp_button("📥 Mini App'da import", "import"))
    b.button(text="🔤 AI prompt: variantli (ABCD)", callback_data=TestCb(action="prompt", tid="abc"))
    b.button(text="✍️ AI prompt: yoziladigan", callback_data=TestCb(action="prompt", tid="full"))
    b.adjust(1)
    await msg.answer(
        "📥 <b>JSON orqali test yuklash</b>\n\n"
        "ChatGPT / Gemini / Claude bergan JSON'ni:\n"
        "• shu chatga <b>matn</b> qilib tashlang (kichik testlar uchun), yoki\n"
        "• <b>.json fayl</b> qilib yuboring (katta testlar uchun, 1 MB gacha), yoki\n"
        "• Mini App'dagi import oynasiga joylang (oldindan ko'rish bilan).\n\n"
        "AI'ga nima deyishni bilmasangiz — pastdagi tugmalardan birini bosing: variantli (ABCD) yoki yoziladigan savollar uchun prompt.",
        reply_markup=b.as_markup())


@router.callback_query(TestCb.filter(F.action == "prompt"))
async def cb_prompt(cq: CallbackQuery, callback_data: TestCb) -> None:
    kind = callback_data.tid if callback_data.tid in AI_PROMPTS else "abc"
    title = "variantli (ABCD)" if kind == "abc" else "yoziladigan"
    await cq.message.answer(f"🤖 <b>{title} test</b> uchun prompt. Nusxalab AI'ga yuboring (&lt;...&gt; joylarini to'ldiring):\n\n"
                            f"<pre>{esc(AI_PROMPTS[kind])}</pre>")
    await cq.answer()


# ───────────────────────────── yaratish ─────────────────────────────

FSM_DRAFT_MAX = 900_000   # Firestore hujjati 1 MiB dan oshmaydi


async def _ask_assign(msg: Message, state: FSMContext, draft: TestDraft) -> None:
    if len(json.dumps(draft.to_dict(), ensure_ascii=False).encode("utf-8", errors="replace")) > FSM_DRAFT_MAX:
        await msg.answer("❗️ Bu test chatda saqlash uchun juda katta. Mini App'dagi «📥 JSON import» orqali yuklang.",
                         reply_markup=webapp_kb("📥 Mini App'da import", "import"))
        return
    groups = await repo.list_owner_groups(msg.chat.id)
    await state.set_state(TestSt.assign)
    await state.update_data(draft=draft.to_dict())
    s = draft.summary()
    b = InlineKeyboardBuilder()
    for g in groups:
        b.button(text=f"🏫 {g['name']} (uyga vazifa)", callback_data=AssignCb(gid=g["id"]))
    b.button(text="🌐 Ochiq test (kodni bilgan har kim)", callback_data=AssignCb(gid="-"))
    b.button(text="❌ Bekor qilish", callback_data=AssignCb(gid="x"))
    b.adjust(1)
    await msg.answer(
        f"✅ <b>Kalit qabul qilindi</b>\n\n"
        f"📝 Nomi: <b>{esc(s['title'])}</b>\n"
        f"❓ Savollar: {s['total']} (variantli: {s['choice']}, ochiq: {s['open']})\n"
        f"⌨️ Klaviatura: {'matematik' if s['keyboard_type'] == 'math' else 'oddiy'}\n"
        f"📖 Savol matnlari: {'bor' if s['has_text'] else 'mavjud emas (faqat javob varaqasi)'}\n\n"
        "Testni qayerga biriktiramiz?",
        reply_markup=b.as_markup())


@router.message(StateFilter(None), F.text.regexp(r"^[^+*\n]{1,100}\+[A-Za-z0-9\s]+$"))
async def quick_key(msg: Message, state: FSMContext) -> None:
    try:
        parsed = parse_quick_test(msg.text)
        if not parsed:
            raise KeyParseError("Format: TestNomi+abcd yoki TestNomi+1a2b3c")
        draft = from_quick_key(*parsed)
    except (KeyParseError, DraftError) as e:
        await msg.answer(f"❌ {esc(str(e))}")
        return
    await _ask_assign(msg, state, draft)


async def _import(msg: Message, state: FSMContext, raw: str | bytes) -> None:
    try:
        draft = parse_test_json(raw)
    except DraftError as e:
        errs = "\n".join(f"• {esc(x)}" for x in e.errors)
        await msg.answer(f"❌ <b>JSON'da xatolar bor:</b>\n\n{errs}\n\nTuzatib qaytadan yuboring.")
        return
    await _ask_assign(msg, state, draft)


@router.message(StateFilter(None), F.text.regexp(_JSON_START))
async def json_text(msg: Message, state: FSMContext) -> None:
    await _import(msg, state, msg.text)


@router.message(StateFilter(None), F.document)
async def json_file(msg: Message, state: FSMContext, bot: Bot) -> None:
    doc = msg.document
    if not (doc.file_name or "").lower().endswith(".json") and doc.mime_type != "application/json":
        await msg.answer("❗️ Faqat <b>.json</b> fayl qabul qilinadi.")
        return
    if (doc.file_size or 0) > MAX_JSON_BYTES:
        await msg.answer("❗️ Fayl hajmi 1 MB dan oshmasligi kerak.")
        return
    buf = await bot.download(doc)
    await _import(msg, state, buf.read())


@router.callback_query(TestSt.assign, AssignCb.filter())
async def cb_assign(cq: CallbackQuery, callback_data: AssignCb, state: FSMContext, role: str, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    if callback_data.gid == "x" or "draft" not in data:
        await cq.message.edit_text("❌ Bekor qilindi.")
        await cq.answer()
        return
    group = None
    if callback_data.gid != "-":
        group = await repo.get_group(callback_data.gid)
        if not can_manage(cq.from_user.id, role, group) or group.get("is_archived"):
            await cq.answer("Guruh topilmadi.", show_alert=True)
            return
    await cq.answer("Saqlanmoqda...")
    test = await create_test(TestDraft.from_dict(data["draft"]), owner_id=cq.from_user.id,
                             group_id=group["id"] if group else None)
    await cq.message.edit_text("✅ <b>Test yaratildi!</b>")
    await cq.message.answer(texts.test_card(test, group), reply_markup=test_panel_kb(test))
    if group:
        res = await announce_homework(bot, test, group)
        await cq.message.answer(f"📣 Guruh o'quvchilariga xabar yuborildi: <b>{res['sent']}/{res['total']}</b>")


@router.callback_query(AssignCb.filter())
async def cb_assign_stale(cq: CallbackQuery) -> None:
    await cq.answer("Bu so'rov eskirgan. Kalitni qaytadan yuboring.", show_alert=True)


# ───────────────────────────── 📋 Testlarim ─────────────────────────────

@router.message(F.text == BTN_TESTS)
async def menu_tests(msg: Message, state: FSMContext) -> None:
    await state.clear()
    tests = await repo.list_owner_tests(msg.from_user.id, limit=20)
    if not tests:
        await msg.answer("📋 Hali test yaratmagansiz. «⚡ Test tuzish» yoki «📥 JSON import» dan boshlang.")
        return
    b = InlineKeyboardBuilder()
    for t in tests:
        icon = "🟢" if t["status"] == "active" else "🔴"
        n = (t.get("stats") or {}).get("submissions", 0)
        b.button(text=f"{icon} #{t['code']} {t['title'][:30]} · 👤{n}", callback_data=TestCb(action="view", tid=t["id"]))
    b.adjust(1)
    b.row(webapp_button("📱 Barcha testlar (Mini App)", "tests"))
    await msg.answer("📋 <b>Testlarim</b> (oxirgi 20 ta):", reply_markup=b.as_markup())


# ───────────────────────────── test paneli ─────────────────────────────

async def _test(cq: CallbackQuery, tid: str, role: str) -> dict | None:
    t = await repo.get_test(tid)
    if not can_manage(cq.from_user.id, role, t):
        await cq.answer("Test topilmadi.", show_alert=True)
        return None
    return t


async def _card_text(test: dict) -> str:
    group = await repo.get_group(test["group_id"]) if test.get("group_id") else None
    return texts.test_card(test, group)


@router.callback_query(TestCb.filter(F.action == "view"))
async def cb_view(cq: CallbackQuery, callback_data: TestCb, role: str) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await cq.message.answer(await _card_text(t), reply_markup=test_panel_kb(t))
        await cq.answer()


@router.callback_query(TestCb.filter(F.action.startswith("tg_")))
async def cb_toggle(cq: CallbackQuery, callback_data: TestCb, role: str) -> None:
    field = callback_data.action[3:]
    if field not in TOGGLES:
        await cq.answer()
        return
    if t := await _test(cq, callback_data.tid, role):
        default = field == "notify"
        t[field] = not t.get(field, default)
        await repo.update_test(t["id"], {field: t[field]})
        await cq.message.edit_reply_markup(reply_markup=test_panel_kb(t))
        await cq.answer("✅ Yoqildi" if t[field] else "❌ O'chirildi")


@router.callback_query(TestCb.filter(F.action == "rank"))
async def cb_rank(cq: CallbackQuery, callback_data: TestCb, role: str, bot: Bot) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await cq.answer()
        ranked = rank(await repo.list_test_submissions(t["id"]))
        await send_chunks(bot, cq.from_user.id, texts.chunk(texts.ranking_lines(t, ranked)))


@router.callback_query(TestCb.filter(F.action == "pdf"))
async def cb_pdf(cq: CallbackQuery, callback_data: TestCb, role: str, bot: Bot) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await cq.answer("📄 Hisobot tayyorlanmoqda...")
        await send_report(bot, t, cq.from_user.id)


@router.callback_query(TestCb.filter(F.action == "mist"))
async def cb_mistakes(cq: CallbackQuery, callback_data: TestCb, role: str, bot: Bot) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await cq.answer()
        subs = await repo.list_test_submissions(t["id"])
        await send_chunks(bot, cq.from_user.id, texts.chunk(texts.mistakes_lines(t, subs)))


@router.callback_query(TestCb.filter(F.action == "key"))
async def cb_key(cq: CallbackQuery, callback_data: TestCb, role: str, bot: Bot) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await cq.answer()
        await send_chunks(bot, cq.from_user.id, texts.chunk(texts.key_lines(t, await repo.get_key(t["id"]))))


# ── 🕒 Tugash vaqti ──

def parse_deadline(text: str, now_local: datetime) -> datetime | None:
    """'25.12.2026 18:00' | '25.12 18:00' | '25.12.2026' (23:59). Mahalliy vaqt → aware datetime."""
    m = re.match(r"^\s*(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?(?:\s+(\d{1,2})[:.](\d{2}))?\s*$", text)
    if not m:
        raise ValueError
    d, mo, y, h, mi = m.groups()
    year = int(y) + (2000 if y and len(y) == 2 else 0) if y else now_local.year
    if year > 2100:   # juda uzoq sana keyingi hisoblarda (muddat + 4 soat, vaqt mintaqasi) OverflowError berardi
        raise ValueError
    dt = datetime(year, int(mo), int(d), int(h) if h else 23, int(mi) if mi else 59, tzinfo=now_local.tzinfo)
    if not y and dt <= now_local:   # yil yozilmagan va sana bu yilda o'tib ketgan — keyingi yil deb olamiz
        dt = dt.replace(year=dt.year + 1)
    return dt


@router.callback_query(TestCb.filter(F.action == "dl"))
async def cb_deadline(cq: CallbackQuery, callback_data: TestCb, role: str, state: FSMContext) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await state.set_state(TestSt.deadline)
        await state.update_data(tid=t["id"])
        cur = texts.fmt_dt(t["deadline"]) if t.get("deadline") else "belgilanmagan"
        await cq.message.answer(f"🕒 Hozirgi tugash vaqti: <b>{cur}</b>\n\n"
                                "Yangi vaqtni yozing (Toshkent vaqti):\n<code>25.12.2026 18:00</code>\n\n"
                                "Olib tashlash uchun: <code>0</code>")
        await cq.answer()


@router.message(TestSt.deadline, TEXT_INPUT)
async def deadline_input(msg: Message, state: FSMContext, role: str) -> None:
    tid = (await state.get_data()).get("tid")
    t = await repo.get_test(tid) if tid else None
    if not can_manage(msg.from_user.id, role, t):
        await state.clear()
        return
    if msg.text.strip() == "0":
        dl = None
    else:
        now_local = datetime.now(get_settings().tz)
        try:
            dl = parse_deadline(msg.text, now_local)
        except ValueError:
            await msg.answer("❗️ Format: <code>25.12.2026 18:00</code>. Qaytadan yozing:")
            return
        if dl <= now_local:
            await msg.answer("❗️ Bu vaqt allaqachon o'tib ketgan. Kelajakdagi vaqtni yozing:")
            return
    await state.clear()
    await repo.update_test(t["id"], {"deadline": dl, **DEADLINE_RESET})
    t["deadline"] = dl
    await msg.answer("✅ Tugash vaqti " + (f"belgilandi: <b>{texts.fmt_dt(dl)}</b>" if dl else "olib tashlandi."))
    await msg.answer(await _card_text(t), reply_markup=test_panel_kb(t))


# ── 📊 Ball qo'shish ──

@router.callback_query(TestCb.filter(F.action == "bonus"))
async def cb_bonus(cq: CallbackQuery, callback_data: TestCb, role: str) -> None:
    if t := await _test(cq, callback_data.tid, role):
        subs = sorted(await repo.list_test_submissions(t["id"]), key=lambda s: s["student_name"].lower())
        if not subs:
            await cq.answer("Hali hech kim yechmagan.", show_alert=True)
            return
        b = InlineKeyboardBuilder()
        for s in subs[:60]:
            b.button(text=f"{s['student_name'][:24]} · {s['percent']:g}%",
                     callback_data=TestCb(action="bonus_s", tid=t["id"], uid=s["student_id"]))
        b.adjust(2)
        await cq.message.answer("📊 Kimga ball qo'shamiz?", reply_markup=b.as_markup())
        await cq.answer()


@router.callback_query(TestCb.filter(F.action == "bonus_s"))
async def cb_bonus_student(cq: CallbackQuery, callback_data: TestCb, role: str, state: FSMContext) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await state.set_state(TestSt.bonus)
        await state.update_data(tid=t["id"], uid=callback_data.uid)
        await cq.message.answer("✍️ Necha ball qo'shilsin? Masalan: <code>2</code>, <code>0.5</code> yoki "
                                "ayirish uchun <code>-1</code>")
        await cq.answer()


@router.message(TestSt.bonus, TEXT_INPUT)
async def bonus_input(msg: Message, state: FSMContext, role: str) -> None:
    data = await state.get_data()
    t = await repo.get_test(data.get("tid", ""))
    if not can_manage(msg.from_user.id, role, t):
        await state.clear()
        return
    try:
        delta = float(msg.text.strip().replace(",", "."))
        if not -1000 <= delta <= 1000 or delta == 0:
            raise ValueError
    except ValueError:
        await msg.answer("❗️ Son yozing, masalan <code>2</code> yoki <code>-1</code>:")
        return
    await state.clear()
    sub = await repo.add_bonus(repo.submission_id(t["id"], int(data["uid"])), delta)
    if not sub:
        await msg.answer("❌ Natija topilmadi.")
        return
    await msg.answer(f"✅ {esc(sub['student_name'])}: {texts.score_str(sub)}")


# ── ♻️ Yakunlash ──

@router.callback_query(TestCb.filter(F.action == "fin"))
async def cb_finish(cq: CallbackQuery, callback_data: TestCb, role: str) -> None:
    if t := await _test(cq, callback_data.tid, role):
        b = InlineKeyboardBuilder()
        b.button(text="♻️ Ha, yakunlash", callback_data=TestCb(action="fin_ok", tid=t["id"]))
        b.button(text="⬅️ Yo'q", callback_data=TestCb(action="view", tid=t["id"]))
        key_note = ("yakuniy ball, o'rni <b>va to'liq kalit</b>" if t.get("reveal_key")
                    else "faqat yakuniy ball va o'rni (kalit yuborilmaydi)")
        await cq.message.answer(f"❓ <b>{esc(t['title'])}</b> yakunlansinmi?\n\n"
                                "• Boshqa javob qabul qilinmaydi\n"
                                f"• Yechgan har bir o'quvchiga {key_note} yuboriladi", reply_markup=b.as_markup())
        await cq.answer()


@router.callback_query(TestCb.filter(F.action.in_({"fin_ok", "bc"})))
async def cb_finish_ok(cq: CallbackQuery, callback_data: TestCb, role: str, bot: Bot) -> None:
    if t := await _test(cq, callback_data.tid, role):
        await cq.answer("Yuborilmoqda...")
        await cq.message.edit_reply_markup(reply_markup=None)
        res = await (finish_test(bot, t) if callback_data.action == "fin_ok" else run_broadcast(bot, t))
        t = await repo.get_test(t["id"])
        if res.get("busy"):
            note = "⏳ Natijalar hozir yuborilmoqda. Birozdan keyin qayta tekshiring."
        elif res["status"] == "partial":
            note = (f"⏳ {res['sent']}/{res['total']} o'quvchiga yuborildi. "
                    "Qolganlariga yuborish uchun «📨 Qolganlarga yuborish» tugmasini bosing.")
        else:
            note = f"✅ Test yakunlandi. Natijalar {res['sent']} o'quvchiga yuborildi."
        await cq.message.answer(note + "\n\n" + await _card_text(t), reply_markup=test_panel_kb(t))
