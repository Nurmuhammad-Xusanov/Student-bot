"""Botning "tili": kirish, yo'l-yo'riq va yordam matnlari (o'zbek lotin, Telegram HTML)."""
from __future__ import annotations

from html import escape as esc

from src.services.roles import SUPER_ADMIN, is_teacher
from src.services.texts import fmt_dt

REG_PROMPT = ("👋 <b>Assalomu alaykum!</b>\n"
              "Bu — test va uyga vazifa boti.\n\n"
              "✍️ Boshlash uchun <b>Ism va familiyangizni</b> yozing\n"
              "<i>masalan: Ali Valiyev</i>")

PARENT_REG_PROMPT = ("👋 <b>Assalomu alaykum!</b>\n"
                     "Farzandingizning o'quv jarayonini kuzatish uchun ro'yxatdan o'tamiz.\n\n"
                     "✍️ <b>Ism va familiyangizni</b> yozing\n<i>masalan: Karim Valiyev</i>")

PARENT_HOWTO = (
    "<b>Bu yerda nimalarni olasiz?</b>\n"
    "<blockquote>"
    "📚 Farzandingizga yangi uyga vazifa berilganda\n"
    "⚠️ Vazifa muddatida bajarilmasa\n"
    "✅ Farzandingiz test yechganda — ball va foiz\n"
    "🏁 Test yakunlanganda — yakuniy ball va o'rin\n"
    "👨‍🏫 Ustozning sizga yozgan xabarlari"
    "</blockquote>\n"
    "📱 <b>Farzandlarim</b> bo'limida natijalarini ilovada ko'rasiz. Qaysi xabarlar kerakligini ⚙️ Sozlamalarda tanlang."
)

NAME_INVALID = ("❗️ <b>Haqiqiy ism-familiyangizni</b> yozing: avval familiya, keyin ism.\n<i>masalan: Aliyev Vali</i>\n\n"
                "Raqam, belgi, savol yoki gap yozmang. Ustozingiz sizni shu ism bilan taniydi va natijalaringiz shu nom bilan saqlanadi.")

STUDENT_HOWTO = (
    "<b>Qanday ishlaydi?</b>\n"
    "<blockquote>"
    "1️⃣ Ustoz bergan <b>6 xonali kodni</b> yuboring: <code>123456</code>\n"
    "2️⃣ Savollarga 📱 Ilovada yoki matn bilan javob bering: <code>123456*abcd</code>\n"
    "3️⃣ Natijani darhol ko'rasiz"
    "</blockquote>\n"
    "Ustozingiz <b>guruh havolasini</b> bergan bo'lsa — uni bosing, uyga vazifalar shu yerda paydo bo'ladi."
)

TEACHER_ONBOARDING = (
    "🚀 <b>Boshlaymiz!</b>\n"
    "<blockquote>"
    "1️⃣ 🏫 <b>Guruh yarating</b> — o'quvchilarga taklif havolasi beriladi\n"
    "2️⃣ ⚡ <b>Test tuzing</b> — 📱 Ilovada, JSON (AI) orqali yoki <code>Nom+abcd</code> matni bilan\n"
    "3️⃣ 📊 <b>Jurnalda</b> kim bajarganini kuzating"
    "</blockquote>"
)


def student_home(pending: list[dict], has_group: bool) -> str:
    if pending:
        rows = []
        for i, t in enumerate(pending[:5], 1):
            dl = f" — 🕒 {fmt_dt(t['deadline'])}" if t.get("deadline") else ""
            rows.append(f"{i}. {esc(t['title'])}{dl}")
        more = f"\n… va yana {len(pending) - 5} ta" if len(pending) > 5 else ""
        return (f"📚 <b>Bajarilmagan uyga vazifalar: {len(pending)}</b>\n"
                f"<blockquote>{chr(10).join(rows)}{more}</blockquote>\nYechish uchun tugmani bosing 👇")
    if has_group:
        return "✅ <b>Hozircha bajarilmagan uyga vazifa yo'q.</b>\nYangi vazifa berilsa, shu yerda ko'rinadi."
    return ("💡 <b>Test yechish uchun</b> ustoz bergan kodni yuboring: <code>123456</code>\n"
            "Ustozingiz guruh havolasini bergan bo'lsa — uni bosing.")


def teacher_home(stats: dict) -> str:
    if not stats["groups"] and not stats["total_tests"]:
        return TEACHER_ONBOARDING
    return ("📊 <b>Holat</b>\n"
            "<blockquote>"
            f"🟢 Faol testlar: <b>{stats['active_tests']}</b> (jami {stats['total_tests']})\n"
            f"👥 O'quvchilar: <b>{stats['students']}</b> · guruhlar: <b>{stats['groups']}</b>"
            "</blockquote>\nTezkor amallar 👇")


def help_text(role: str) -> str:
    if role == "parent":
        return ("ℹ️ <b>Yordam (ota-ona)</b>\n\n" + PARENT_HOWTO +
                "\n\n🔒 <b>Maxfiylik:</b> siz faqat o'z farzandingiz ma'lumotini ko'rasiz; boshqa o'quvchilar ko'rinmaydi.")
    privacy = ("🔒 <b>Maxfiylik:</b> ismingiz va natijalaringiz faqat o'zingiz va ustozingizga ko'rinadi. "
               "Boshqa o'quvchilar ularni ko'rmaydi.")
    if not is_teacher(role):
        return (
            "ℹ️ <b>Yordam</b>\n\n"
            "<b>📝 Test yechish</b>\n"
            "<blockquote>• Kodni yuboring: <code>123456</code>\n"
            "• Matn bilan javob: <code>123456*abcd</code> yoki <code>123456*1a2b3c</code>\n"
            "• Formulali va ochiq savollar uchun 📱 Ilovadan foydalaning</blockquote>\n"
            "<b>📈 Natijalarim</b>\n"
            "<blockquote>Barcha yechgan testlar. Ustoz testni yakunlagach to'g'ri javoblar va xatolaringiz ko'rinadi.</blockquote>\n"
            "⚠️ Har bir testga faqat <b>1 marta</b> javob berish mumkin.\n\n" + privacy
        )
    admin = ("\n\n<b>🛡 Super-admin</b>\n<blockquote>/admin — ustozlarni boshqarish\n/gen_teacher — ustozlik havolasi\n"
             "/backup — zaxira nusxa</blockquote>") if role == SUPER_ADMIN else ""
    return (
        "ℹ️ <b>Yordam (ustoz)</b>\n\n"
        "<b>⚡ Test tuzish — 3 usul</b>\n"
        "<blockquote>1️⃣ 📱 Ilovada: javoblarni belgilang\n"
        "2️⃣ 📥 JSON: AI (ChatGPT, Gemini, Claude) tuzgan testni yuboring — matn yoki .json fayl\n"
        "3️⃣ Matn: <code>Algebra+abcdabcd</code> yoki <code>Algebra+1a2b3c</code></blockquote>\n"
        "<b>🏫 Guruhlar</b>\n"
        "<blockquote>Guruh yarating → taklif havolasini o'quvchilarga yuboring. Guruhga biriktirilgan test — uyga vazifa.</blockquote>\n"
        "<b>📊 Natijalar</b>\n"
        "<blockquote>Test kartasidagi tugmalar: reyting, xatolar, to'g'ri javoblar, muddat, ball, yakunlash. "
        "Guruh jurnali va Excel — 📱 Ilovada.</blockquote>\n"
        "<b>👪 Ota-onalar</b>\n"
        "<blockquote>O'quvchi profili (📱 Ilova → 🔍 O'quvchi qidirish) → <b>Ota-onalar</b>: havolani ota-onaga yuboring. "
        "Ular vazifa, natija va muddat haqida xabar oladi; siz ularga to'g'ridan-to'g'ri yoza olasiz. "
        "Test panelida — bajarmaganlarning ota-onalariga eslatma.</blockquote>\n"
        "🔔 O'quvchi yechganda darhol xabar keladi (⚙️ Sozlamalar)." + admin
    )


def fallback(role: str) -> str:
    base = "🤔 <b>Tushunmadim.</b>\n\n"
    if is_teacher(role):
        return base + ("Menyudan tanlang yoki test kalitini yozing: <code>Nom+abcd</code>.\n"
                       "JSON bo'lsa — to'g'ridan-to'g'ri yuboring. Yordam: /help")
    if role == "parent":
        return base + "Menyudan tanlang: <b>👪 Farzandlarim</b> yoki <b>⚙️ Sozlamalar</b>. Yordam: /help"
    return base + "Test kodini yuboring (<code>123456</code>) yoki javobni <code>123456*abcd</code> ko'rinishida.\nYordam: /help"


PLACEHOLDER_STUDENT = "Test kodini yuboring yoki menyudan tanlang"
PLACEHOLDER_PARENT = "Menyudan tanlang"
PLACEHOLDER_TEACHER = "Menyudan tanlang yoki Nom+abcd yozing"
