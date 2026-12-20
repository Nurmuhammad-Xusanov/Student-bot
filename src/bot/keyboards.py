from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup,
                           WebAppInfo)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.config import get_settings
from src.services.roles import SUPER_ADMIN, is_teacher

# ── Asosiy menyu tugmalari ──
BTN_SOLVE = "📝 Test yechish"
BTN_RESULTS = "📈 Natijalarim"
BTN_SETTINGS = "⚙️ Sozlamalar"
BTN_CREATE = "⚡ Test tuzish"
BTN_IMPORT = "📥 JSON import"
BTN_GROUPS = "🏫 Guruhlarim"
BTN_TESTS = "📋 Testlarim"
BTN_JOURNAL = "📊 Guruh jurnali"
BTN_SEARCH = "🔍 O'quvchi qidirish"
BTN_ADMIN = "🛡 Admin panel"
BTN_HELP = "ℹ️ Yordam"
BTN_CHILDREN = "👪 Farzandlarim"


class GroupCb(CallbackData, prefix="g"):
    action: str
    gid: str = "-"
    uid: int = 0


class TestCb(CallbackData, prefix="t"):
    action: str
    tid: str
    uid: int = 0


class AssignCb(CallbackData, prefix="as"):
    gid: str  # "-" → ochiq test, "x" → bekor qilish


class AdminCb(CallbackData, prefix="a"):
    action: str
    uid: int = 0
    days: int = 0  # ustozlik muddati; 0 → umrbod


class PgCb(CallbackData, prefix="pg"):
    """Ota-ona guruh havolasi orqali farzandini tanlaydi: s=0 — sahifa almashtirish."""
    g: str
    s: int = 0
    p: int = 0


class SetCb(CallbackData, prefix="s"):
    action: str


def main_menu(role: str) -> ReplyKeyboardMarkup:
    from src.bot.copy import PLACEHOLDER_PARENT, PLACEHOLDER_STUDENT, PLACEHOLDER_TEACHER
    rows: list[list[str]]
    if is_teacher(role):
        rows = [[BTN_CREATE, BTN_IMPORT], [BTN_GROUPS, BTN_TESTS], [BTN_JOURNAL, BTN_SEARCH],
                [BTN_SOLVE, BTN_SETTINGS, BTN_HELP]]
        if role == SUPER_ADMIN:
            rows.append([BTN_ADMIN])
    elif role == "parent":
        rows = [[BTN_CHILDREN, BTN_SOLVE], [BTN_SETTINGS, BTN_HELP]]
    else:
        rows = [[BTN_SOLVE, BTN_RESULTS], [BTN_SETTINGS, BTN_HELP]]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in r] for r in rows], resize_keyboard=True,
                               input_field_placeholder=PLACEHOLDER_TEACHER if is_teacher(role) else PLACEHOLDER_PARENT if role == "parent" else PLACEHOLDER_STUDENT)


def webapp_button(text: str, route: str = "") -> InlineKeyboardButton:
    # Inline tugma: reply-klaviaturadan ochilgan Mini App'da initData bo'lmaydi
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=get_settings().webapp_route(route)))


def webapp_kb(text: str, route: str = "") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[webapp_button(text, route)]])


def onoff(v: bool) -> str:
    return "✅" if v else "❌"


def test_panel_kb(test: dict) -> InlineKeyboardMarkup:
    tid = test["id"]
    b = InlineKeyboardBuilder()
    b.button(text="✅ Nechta topgani", callback_data=TestCb(action="rank", tid=tid))
    b.button(text="✅ Qaysi xatolari", callback_data=TestCb(action="mist", tid=tid))
    b.button(text="❌ To'g'ri javoblar", callback_data=TestCb(action="key", tid=tid))
    b.button(text="🕒 Tugash vaqti", callback_data=TestCb(action="dl", tid=tid))
    b.button(text="📊 Ball qo'shish", callback_data=TestCb(action="bonus", tid=tid))
    b.button(text="📄 PDF hisobot", callback_data=TestCb(action="pdf", tid=tid))
    if test["status"] == "active":
        b.button(text="♻️ Testni yakunlash", callback_data=TestCb(action="fin", tid=tid))
    elif (test.get("broadcast") or {}).get("status") == "partial":
        b.button(text="📨 Qolganlarga yuborish", callback_data=TestCb(action="bc", tid=tid))
    else:
        b.button(text="🔄 Yangilash", callback_data=TestCb(action="view", tid=tid))
    b.button(text=f"🔠 Xatolarni ko'rsatish: {onoff(test.get('show_mistakes'))}",
             callback_data=TestCb(action="tg_show_mistakes", tid=tid))
    b.button(text=f"🔑 To'g'ri javoblar berilishi: {onoff(test.get('reveal_key'))}",
             callback_data=TestCb(action="tg_reveal_key", tid=tid))
    b.button(text=f"🔔 Bildirishnomalar: {onoff(test.get('notify', True))}",
             callback_data=TestCb(action="tg_notify", tid=tid))
    b.button(text=f"⏰ Kechikkanlarni qabul qilish: {onoff(test.get('accept_late'))}",
             callback_data=TestCb(action="tg_accept_late", tid=tid))
    b.adjust(2, 2, 2, 1, 1, 1, 1, 1)
    b.row(webapp_button("📱 Mini App'da ochish", f"test/{tid}"))
    return b.as_markup()


MENU_BUTTONS = {BTN_SOLVE, BTN_RESULTS, BTN_SETTINGS, BTN_CREATE, BTN_IMPORT, BTN_GROUPS, BTN_TESTS, BTN_JOURNAL,
                BTN_SEARCH, BTN_ADMIN, BTN_HELP, BTN_CHILDREN}
