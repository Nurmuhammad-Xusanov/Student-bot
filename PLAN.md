# 📚 Test va Uyga Vazifa Nazorati — Telegram Bot + Mini App

> Arxitektura: **Vercel (Serverless, faqat Webhook)** + **Firebase Firestore**
> Backend: Python 3.12 · FastAPI · aiogram 3.x · firebase-admin
> Frontend: Static HTML5 · Vanilla JS · Tailwind CSS (CDN) · KaTeX · Telegram WebApp SDK
> Holat: **TASDIQLANGAN** — kod yozilmoqda (11-bo'limda qabul qilingan qarorlar).

---

## 0. Asosiy arxitektura qarorlari (nega aynan shunday)

| # | Qaror | Sabab |
|---|-------|-------|
| 1 | Bitta Vercel funksiyasi: `api/index.py` (FastAPI) barcha `/api/*` yo'llarni qabul qiladi | Cold start bitta, kod umumiy, Hobby rejada funksiyalar soni muammo emas |
| 2 | Polling yo'q. Telegram → `POST /api/webhook` → `dp.feed_update()` | Serverless'da doimiy jarayon bo'lmaydi |
| 3 | **FSM holati Firestore'da** (`fsm` kolleksiyasi, maxsus `FirestoreStorage`) | `MemoryStorage` har so'rovda yo'qoladi — "ismingizni kiriting" kabi bosqichlar ishlamay qoladi |
| 4 | Barcha ishlar **javob qaytarilishidan oldin** `await` qilinadi (background task yo'q) | Vercel javob qaytgach funksiyani muzlatadi — ustozga xabar yo'qolib qolmasligi uchun |
| 5 | Webhook har doim `200` qaytaradi (xato bo'lsa ham log + 200) | Aks holda Telegram bir xil update'ni qayta-qayta yuboradi |
| 6 | Webhook `X-Telegram-Bot-Api-Secret-Token` bilan himoyalanadi | Begona so'rovlarni rad etish |
| 7 | Mini App'ning **har bir** API so'rovi `initData` HMAC imzosi bilan tekshiriladi | Foydalanuvchi ID'sini soxtalashtirib bo'lmasin |
| 8 | Firestore'ga **faqat backend** (Admin SDK) kiradi, `firestore.rules` = hammasi yopiq | Javob kalitlari brauzerga hech qachon tushmaydi |
| 9 | Javob kaliti testdan **alohida hujjatda** (`tests/{id}/private/key`) | O'quvchiga savollar yuborilganda kalit tasodifan chiqib ketmasin |
| 10 | "1 o'quvchi = 1 javob" → submission ID = `{testId}_{userId}` + `create()` (mavjud bo'lsa xato) | Ikki marta tez bosilsa ham atomik ravishda faqat bittasi o'tadi |
| 11 | Test kodi — **tasodifiy 6 xonali raqam** (100000–999999), `test_codes/{kod}` hujjatini `create()` bilan atomik band qilish | Taxmin qilib bo'lmasin; `123456*abcd` formati uchun baribir qisqa; so'rovlar cheklovi (15/daqiqa) bilan birga ishlaydi |
| 12 | Og'ir kutubxonalar (sympy, pandas) **ishlatilmaydi** | Cold start tez bo'lsin, 250 MB limitdan uzoq bo'lish |
| 13 | Excel eksport: backend `.csv` (UTF-8 BOM) + `.xlsx` (openpyxl) yaratib, **bot orqali ustozga fayl qilib yuboradi** | Telegram ichidagi WebView'da fayl yuklab olish ishonchsiz; botdagi fayl esa har doim ishlaydi |
| 14 | "Tugash vaqti" — **lazy tekshiruv** (javob yuborilganda) + kuniga 1 marta Vercel Cron | Hobby rejada cron kuniga 1 marta; asosiy himoya baribir yuborish paytida |
| 15 | Firestore **sinxron** klienti + `asyncio.to_thread` | Async gRPC kanali event-loop'ga bog'lanib qoladi; serverless'da loop almashsa xato beradi. Sinxron klient loop'ga bog'liq emas |
| 16 | `Bot` obyekti har so'rovda yaratiladi va oxirida `session.close()` | aiohttp sessiyasi ham event-loop'ga bog'liq |
| 17 | Mini App tugmalari **inline** klaviaturada (reply klaviaturada emas) + global Menu Button | Reply-klaviatura tugmasidan ochilgan Mini App'da `initData` bo'lmaydi → avtorizatsiya ishlamaydi |
| 18 | Mini App sahifasi `?r=solve/13` query parametri bilan ochiladi (hash emas) | Telegram o'z parametrlarini URL hash'iga yozadi |
| 19 | Ommaviy xabar (test yakunlash): har xabar orasida `asyncio.sleep(0.05)` + **vaqt byudjeti 45 s** | Telegram flood-limit va Vercel timeout. Ulgurmasa — `broadcast.cursor` saqlanadi, "📨 Davom ettirish" tugmasi yoki cron qolganini yuboradi |

---

## 1. Loyiha strukturasi

```
test-bot/
├── PLAN.md
├── vercel.json                    # Vercel konfiguratsiyasi
├── requirements.txt               # fastapi, aiogram, firebase-admin, openpyxl, pydantic
├── .python-version                # 3.12
├── .env.example                   # Kerakli env o'zgaruvchilar namunasi
├── .vercelignore                  # tests/, .venv/, __pycache__ ...
├── firestore.rules                # allow read, write: if false;
├── firestore.indexes.json         # Kompozit indekslar (6-bo'lim)
│
├── api/
│   └── index.py                   # Vercel entrypoint → `app = create_app()`
│
├── src/
│   ├── config.py                  # Env o'qish (pydantic-settings)
│   ├── main.py                    # create_app(): FastAPI + routerlar
│   │
│   ├── db/
│   │   ├── client.py              # firebase-admin init (singleton, warm reuse)
│   │   ├── models.py              # Pydantic modellar: User, Group, Test, Submission
│   │   ├── users.py               # CRUD
│   │   ├── groups.py
│   │   ├── tests.py               # + kod generatsiya (counter tranzaksiyasi)
│   │   └── submissions.py
│   │
│   ├── core/                      # Toza biznes-logika (Telegram/HTTP'ga bog'liq emas → test qilish oson)
│   │   ├── key_parser.py          # "Nom+abcd", "Nom+1a2b3c", "13*abcd", "13*1a2b"
│   │   ├── json_import.py         # AI JSON validatsiya + normallashtirish
│   │   ├── normalize.py           # Ochiq javoblarni solishtirish (√, ², kasr, vergul...)
│   │   ├── grading.py             # Baholash: correct/total/percent/wrong[]
│   │   └── export.py              # Matritsa → CSV / XLSX
│   │
│   ├── bot/
│   │   ├── loader.py              # Dispatcher (global), Bot (har so'rovda)
│   │   ├── fsm_storage.py         # FirestoreStorage(BaseStorage)
│   │   ├── middlewares.py         # User'ni yuklash/yaratish
│   │   ├── keyboards.py           # Reply/Inline + WebApp tugmalari
│   │   ├── texts.py               # Barcha matnlar (o'zbekcha) bir joyda
│   │   └── handlers/
│   │       ├── start.py           # /start, grp_/teach_/t_ deep-linklar, ism so'rash, menyu
│   │       ├── admin.py           # /admin, /gen_teacher — ustozlarni boshqarish (super_admin)
│   │       ├── settings.py        # /settings — ism, 🔔 bildirishnomalar
│   │       ├── groups.py          # 🏫 Guruhlarim: yaratish, ro'yxat, link, a'zolar
│   │       ├── create_text.py     # "Nom+abcd..." tezkor kalit
│   │       ├── create_json.py     # JSON matn yoki .json fayl qabul qilish
│   │       ├── submit_text.py     # "13*abcd..." javob yuborish
│   │       └── test_panel.py      # Test boshqaruv paneli (inline tugmalar)
│   │
│   ├── web/
│   │   ├── auth.py                # initData HMAC tekshiruvi → Depends(current_user)
│   │   ├── routes_webhook.py      # /api/webhook, /api/set-webhook, /api/health
│   │   ├── routes_tests.py        # Test yaratish/import/olish/yuborish
│   │   ├── routes_groups.py       # Guruhlar, matritsa, eksport
│   │   ├── routes_students.py     # 🔍 O'quvchi qidirish va profili (Student Inspector)
│   │   └── routes_cron.py         # /api/cron/close-expired
│   │
│   └── services/
│       ├── roles.py               # effective_role(), ruxsat tekshiruvlari
│       ├── texts.py               # Natija/reyting/kalit xabarlari formatlash
│       ├── submission_flow.py     # Yuborish: tekshir → baholash → saqla → xabar (bot va Mini App UMUMIY)
│       ├── test_flow.py           # Test yaratish (3 usul uchun umumiy), yakunlash + ommaviy xabar
│       └── matrix.py              # Guruh matritsasi va o'quvchi profili hisoblari
│
├── webapp/                        # Static Mini App (Vercel to'g'ridan-to'g'ri xizmat qiladi)
│   ├── index.html                 # Yagona sahifa, hash-routing (#/create, #/solve/13, ...)
│   ├── css/app.css                # OLED tema, Tailwind ustiga qo'shimchalar
│   └── js/
│       ├── api.js                 # fetch + initData header
│       ├── router.js              # Hash router
│       ├── tg.js                  # Telegram.WebApp: tema, MainButton, BackButton, haptic
│       ├── math-keyboard.js       # √ x² a/b π ≤ ≥ ... klaviaturasi
│       ├── render.js              # KaTeX auto-render yordamchilari
│       └── pages/
│           ├── home.js            # Bosh menyu (rolga qarab)
│           ├── create.js          # ⚡ Test tuzish (2 bosqich)
│           ├── import.js          # 📥 JSON import (paste + jonli preview)
│           ├── solve.js           # Testni yechish (savol matni bilan / faqat varaqa)
│           ├── my-tests.js        # Ustozning testlari ro'yxati
│           ├── test-panel.js      # Test boshqaruv paneli
│           └── dashboard.js       # 📊 Guruh matritsasi + eksport
│
└── tests/                         # pytest (faqat src/core uchun, tez)
    ├── test_key_parser.py
    ├── test_json_import.py
    ├── test_normalize.py
    └── test_grading.py
```

---

## 2. Rollar va oqimlar

### 2.1 Rollar (RBAC)
| Rol | Qanday olinadi | Huquqlari |
|-----|----------------|-----------|
| `student` | Standart — har bir yangi foydalanuvchi | Test yechish, o'z natijalari |
| `teacher` | 1) bir martalik link `?start=teach_<token>`; 2) super-admin `/admin` orqali ID bilan qo'shadi | + test yaratish, JSON import, guruhlar, guruh jurnali, o'z o'quvchilari profili |
| `super_admin` | `.env` dagi `SUPER_ADMIN_ID` (bazadagi qiymatdan qat'i nazar) | + ustozlarni boshqarish, barcha o'quvchilarni ko'rish |

- Rol bitta maydon: `users.role`. `super_admin` bazaga yozilmaydi — har safar `SUPER_ADMIN_ID` bilan solishtiriladi (`services/roles.effective_role`).
- **Ustozlik muddati:** havola yaratishda yoki ID bilan qo'shishda tanlanadi — `⏳ 7 kunlik` yoki `♾ umrbod` (`users.teacher_until`, `teacher_invites.days`). Muddat tugagach rol avtomatik `student` hisoblanadi; `/admin`da `♾ umrbod qilish` tugmasi bor.
- **`/gen_teacher`** → `teacher_invites/{token}` (24 belgi, `secrets.token_urlsafe`) → `https://t.me/<bot>?start=teach_<token>`. Token tranzaksiyada tekshiriladi: mavjud, `used == false`, 7 kundan eski emas → `used: true`, `used_by`, `used_at`.
- **`/admin`** → ustozlar ro'yxati (har biri yonida `[🚫 Ustozlikni olib tashlash]`), `[➕ ID orqali qo'shish]`, `[🔗 Taklif havolasi]`. ID bilan qo'shilgan odam hali botga kirmagan bo'lsa — `users/{id}` "stub" hujjat yaratiladi, ro'yxatdan o'tganda rol saqlanib qoladi.
- Rol o'zgarganda foydalanuvchiga xabar + yangi menyu yuboriladi.
- Bot menyusi va Mini App bo'limlari rolga qarab ochiladi; **backend har bir endpointda rolni qayta tekshiradi** (UI'da yashirish — xavfsizlik emas).

### 2.2 Ro'yxatdan o'tish
```
/start                 → ism yo'q bo'lsa: "Ism-familiyangizni kiriting" (FSM) → bosh menyu
/start grp_<code>      → ism yo'q bo'lsa so'raydi → guruhga a'zo qiladi → "✅ 11-A Matematika guruhiga qo'shildingiz"
/start t_<testCode>    → to'g'ridan-to'g'ri Mini App'da shu testni ochuvchi tugma
```

### 2.3 Guruh (🏫 Guruhlarim)
1. Ustoz "➕ Yangi guruh" → nom kiritadi.
2. Bot `invite_code` (8 belgili, tasodifiy, `[a-z0-9]`) yaratadi va link beradi:
   `https://t.me/<bot_username>?start=grp_<invite_code>`
3. Guruh kartasi: a'zolar soni, link, "🔄 Linkni yangilash", "👥 A'zolar", "🗑 O'quvchini chiqarish", "📊 Natijalar (Mini App)".

### 2.4 Test yaratishning 3 usuli → hammasi bir xil `Test` modeliga keladi

**A) JSON import** (bot: matn yoki `.json` fayl; Mini App: 📥 JSON import)
```json
{
  "title": "Kvadrat tenglamalar",
  "keyboard_type": "math",
  "questions": [
    {
      "num": 1,
      "type": "choice",
      "text": "$x^2 - 5x + 6 = 0$ tenglamaning ildizlari yig'indisi?",
      "options": { "A": "5", "B": "6", "C": "-5", "D": "1", "E": "0" },
      "answer": "A"
    },
    {
      "num": 2,
      "type": "open",
      "text": "$\\frac{1}{2} + \\frac{1}{4}$ ni hisoblang",
      "answer": ["3/4", "0.75"]
    }
  ]
}
```
Validatsiya qoidalari (`core/json_import.py`):
- `title` 1–100 belgi; `keyboard_type` ∈ {`normal`, `math`} (yo'q bo'lsa `normal`).
- `questions` 1–1000 ta; `num` 1..N ketma-ket va takrorlanmas (yo'q bo'lsa avtomatik raqamlanadi).
- `choice`: `options` kamida 2 ta, kalitlar faqat A–E; `answer` shu kalitlardan biri (katta-kichik harf farqsiz).
- `open`: `answer` — satr yoki bo'sh bo'lmagan satrlar massivi.
- Xatolik bo'lsa — **aniq** xabar: `❌ 7-savol: "answer" = "F", lekin variantlar faqat A–D`.
- Ko'p uchraydigan AI "axlati" avtomatik tozalanadi: ```` ```json ```` o'ramlari, oxiridagi vergul, BOM.
- Bonus: botda **"🤖 AI uchun prompt"** tugmasi — ustoz nusxalab ChatGPT/Gemini/Claude'ga beradigan tayyor ko'rsatma (aynan shu sxemada JSON qaytarishni so'raydi).

**B) Mini App qo'lda (⚡ Test tuzish ⚡)**
- 1-bosqich: nom, savollar soni (input 1–1000 + chiplar `1 3 5 10 20 30`), klaviatura (`Oddiy` / `Matematik`), biriktirish (`🌐 Ochiq test` yoki guruh tanlash → uyga vazifa), ixtiyoriy tugash vaqti, `🔠 Xatolarni ko'rsatish` checkbox.
- 2-bosqich: har bir savol qatori: `A B C D E` chiplari yoki `✏️ Ochiq javob` → bir nechta ekvivalent javob qo'shish (`+`). 1000 ta savol uchun ro'yxat virtual emas, lekin 50 tadan sahifalanadi.
- Saqlashda → bot ustozga test kartasini (kod + ulashish linki) yuboradi.

**C) Matn orqali tezkor kalit (bot)**
- `Algebra+abcdabcd` → 1..8 savollar ketma-ket.
- `Algebra+1a2b3c4d` → raqamli format.
- Case-insensitive, bo'sh joylar e'tiborsiz. Faqat `choice` (A–E) savollar. Keyin bot so'raydi: "Guruhga biriktirasizmi?" (inline: guruhlar ro'yxati / Ochiq test).

### 2.5 Testni yechish
- **Mini App:** `#/solve/<code>`.
  - Test `has_text = true` bo'lsa — savol matni + variantlar KaTeX bilan, pastda javob tanlash.
  - Aks holda — **javob varaqasi**: har qatorda `N. (A)(B)(C)(D)(E)` yoki ochiq javob maydoni.
  - `keyboard_type = math` → ochiq javob maydoni bosilganda tizim klaviaturasi o'rniga maxsus matematik klaviatura: `0-9 . , - + / √ x² ^ π ( ) ≤ ≥ ⌫`. Kiritilgan ifoda KaTeX bilan jonli ko'rsatiladi.
  - Javoblar `localStorage`'da qoralama sifatida saqlanadi (tasodifan yopilsa yo'qolmasin).
  - Telegram `MainButton` = "✅ Yuborish (24/30 belgilandi)" → tasdiqlash oynasi.
- **Bot matni:** `13*abcd...` yoki `13*1a2b3c...` (faqat `choice` testlar uchun; ochiq savolli test bo'lsa bot Mini App tugmasini beradi).

Yuborish jarayoni (`services/submission_flow.py`, bot va Mini App uchun UMUMIY):
```
1. Test mavjudmi?  status == active?  deadline o'tmaganmi?
2. Test guruhga biriktirilgan bo'lsa → o'quvchi shu guruh a'zosimi?
3. Kalitni o'qish → grading.grade(answers, key)
4. submissions/{testId}_{userId}.create(...)   ← allaqachon bor bo'lsa: "Siz bu testni yechgansiz"
5. tests/{id}.stats ni Increment bilan yangilash
6. O'quvchiga xabar  +  ustozga xabar  (asyncio.gather, ikkalasi ham await)
```

### 2.6 Natija xabarlari
**O'quvchiga:**
```
📝 Test: Kvadrat tenglamalar
🔢 Kod: 13
✅ Natija: 27/30 — 90%

🔠 Kalitlardagi xatoliklarim 🔠      ← faqat show_mistakes = true bo'lsa
4. siz: B  ✗  to'g'ri: D
11. siz: 0.5  ✗  to'g'ri: 3/4
...
```
**Ustozga (real-time):**
```
🔔 Ali Valiyev testni yechdi
📝 Kvadrat tenglamalar (#13) · 11-A Matematika
✅ 27/30 — 90%   ·   Yechganlar: 18/25
```
Bildirishnoma faqat **ikkalasi ham ON** bo'lsa yuboriladi: ustozning umumiy sozlamasi (`/settings` → `🔔 Bildirishnomalar`) VA testning o'z sozlamasi (test panelidagi `🔔 Bildirishnomalar: ON/OFF`). Ikkalasi ham standart ON.

**O'quvchiga xatolar ko'rsatilishi:** `show_mistakes = ON` bo'lsa yuborgandan keyin darhol qaysi savollarda xato qilgani va o'z javobi ko'rsatiladi; to'g'ri javob esa **faqat test yakunlanganda** va `reveal_key = ON` bo'lsa beriladi (aks holda birinchi yechgan o'quvchi kalitni boshqalarga tarqatib yuborishi mumkin).

### 2.7 Ochiq javoblarni solishtirish (`core/normalize.py`)
1. Unicode NFKC, kichik harf, barcha bo'sh joylarni olib tashlash.
2. Sinonimlar: `,`→`.`, `−`→`-`, `²`→`^2`, `³`→`^3`, `√x`→`sqrt(x)`, `π`→`pi`, `≤`→`<=`, `≥`→`>=`, `×`/`·`→`*`, `÷`→`/`.
3. Ikkala tomon ham son/kasr bo'lsa → `fractions.Fraction` bilan aniq solishtirish (`1/2` = `0.5` = `2/4`).
4. Aks holda normallashtirilgan satrlarni solishtirish; kalitdagi **istalgan** ekvivalent mos kelsa — to'g'ri.

---

## 3. Ustoz uchun panel va dashboard

### 3.1 Test boshqaruv paneli (bot inline + Mini App `#/test/<id>`)
| Tugma | Vazifasi |
|-------|----------|
| `✅ Nechta topgani` | O'quvchilar reytingi: ism — `27/30 (90%)`, ball bo'yicha saralangan |
| `✅ Qaysi xatolari` | O'quvchi tanlanadi → uning noto'g'ri javoblari ro'yxati; + savollar bo'yicha statistika ("7-savolni 80% xato qildi") |
| `❌ To'g'ri javoblar` | Kalitni ko'rsatish (faqat ustozga) |
| `🕒 Tugash vaqti` | Deadline qo'yish/o'zgartirish/olib tashlash (sana-vaqt, Asia/Tashkent) |
| `📊 Ball qo'shish` | O'quvchi tanlanadi → `+N` / `-N` bonus ball (`submissions.bonus`) |
| `♻️ Testni yakunlash` | `status = finished` → boshqa javob qabul qilinmaydi; ustozga yakuniy reyting; yechgan **har bir** o'quvchiga avtomatik: yakuniy ball + o'rni, `reveal_key = ON` bo'lsa + to'liq kalit (xatolari belgilangan holda) |
| `🔠 Xatolarni ko'rsatish: ON/OFF` | `show_mistakes` — yuborgandan keyin xato raqamlari darhol ko'rinadimi |
| `🔑 To'g'ri javoblar berilishi: ON/OFF` | `reveal_key` — yakunlanganda kalit yuboriladimi |
| `🔔 Bildirishnomalar: ON/OFF` | `notify` — shu test bo'yicha real-time xabarlar |
| `⏰ Kechikkanlarni qabul qilish: ON/OFF` | `accept_late` — deadline'dan keyin `⏰ Kechikkan` belgisi bilan qabul qilish (standart OFF) |
| `🔗 Ulashish` | `https://t.me/<bot>?start=t_<code>` |

### 3.2 📊 Guruh natijalari va Uyga vazifalar (Mini App `#/dashboard`)
- Yuqorida guruh tanlash (select).
- **Matritsa:** qatorlar — o'quvchilar (ism bo'yicha), ustunlar — guruh testlari (yangisi o'ngda), birinchi ustun sticky.
  - Yechgan: `28/30 (93%)` — yashil (`≥ 60%`), sariq (`40–59%`), to'q sariq (`< 40%`) — chegaralar sozlanadi.
  - Yechmagan: `❌ Bajarilmagan` — qizil. Deadline hali o'tmagan bo'lsa: `⏳ Kutilmoqda` — kulrang.
- Har bir o'quvchi uchun yig'indi ustunlari: **o'rtacha %** va **bajarilgan / jami** (`4/5`).
- Har bir test uchun pastki qator: o'rtacha % va yechganlar soni.
- Saralash: ism / o'rtacha % / bajarilmaganlar soni bo'yicha.
- `📤 Excel (.xlsx)` va `📄 CSV` → backend fayl yaratadi va **bot orqali ustozga yuboradi** (Mini App'da "Fayl chatga yuborildi ✅" toast).

Matritsa bitta API chaqiruvida keladi (`GET /api/groups/{id}/matrix`), Firestore o'qishlari: `1 (guruh) + T (testlar) + S (submissionlar)`.
O'quvchi ismini bosish → 3.3 dagi profil ochiladi.
Guruh a'zolari ustozning boshqa testlarini (ochiq testlar) yechgan bo'lsa, ular `🌐` belgili qo'shimcha ustunlarda ko'rinadi va o'rtacha foizga qo'shiladi, lekin "bajarilmagan" hisoblanmaydi.

### 3.3 🔍 O'quvchi profili (Student Inspector — faqat o'qish uchun)
- Kirish: guruh jurnalida ismni bosish **yoki** `🔍 O'quvchi qidirish` sahifasida ism/familiya yozish.
- **Profil:** ism, username, a'zo bo'lgan guruhlari; ko'rsatkichlar — ishlagan testlar soni, o'rtacha %, bajarilmagan uyga vazifalar soni.
- **Testlar ro'yxati:** sana, test nomi, `27/30`, `90%`, kechikkan belgisi → bosilganda **batafsil**: har bir savol — o'quvchi javobi, to'g'ri javob, ✅/❌ (savol matni bo'lsa KaTeX bilan).
- **Ruxsat qoidasi (backend'da):**
  - `teacher` — o'quvchini faqat (a) o'zining guruhiga a'zo bo'lsa yoki (b) o'zi yaratgan testni ishlagan bo'lsa ko'radi; profilda ham **faqat o'z testlari** natijalari va o'z guruhlaridagi uyga vazifalar ko'rinadi.
  - `super_admin` — barcha o'quvchilar va barcha natijalar.
- **Qidiruv:** ustoz uchun — o'z guruhlari a'zolari + o'z testlarini yechganlar orasidan (xotirada, ism/familiyaning istalgan qismi bo'yicha). Super-admin uchun — `users.name_tokens` (`array-contains`, so'z bo'yicha) va `users.name_lc` (prefiks) so'rovlari.

---

## 4. API endpointlari

Barcha Mini App endpointlari `X-Telegram-Init-Data` header talab qiladi (initData HMAC + `auth_date` 24 soatdan eski emas).

| Metod | Yo'l | Kim | Vazifasi |
|-------|------|-----|----------|
| POST | `/api/webhook` | Telegram | Update'larni qabul qilish (secret token tekshiriladi) |
| GET | `/api/set-webhook?key=SETUP_KEY` | Admin | Webhook'ni o'rnatish + bot buyruqlari/menu button |
| GET | `/api/health` | — | `{"ok": true}` |
| GET | `/api/me` | hamma | Profil, rollar, guruhlar |
| GET | `/api/groups` | ustoz | Ustoz guruhlari |
| POST | `/api/groups` | ustoz | Guruh yaratish |
| GET | `/api/groups/{id}/matrix` | ustoz (egasi) | Dashboard matritsasi |
| POST | `/api/groups/{id}/export?fmt=xlsx\|csv` | ustoz (egasi) | Faylni bot orqali yuborish |
| POST | `/api/tests` | ustoz | Qo'lda test yaratish |
| POST | `/api/tests/import` | ustoz | JSON import (`?dry_run=1` — faqat validatsiya/preview) |
| GET | `/api/tests/mine` | ustoz | Ustoz testlari |
| GET | `/api/tests/by-code/{code}` | hamma | Yechish uchun test (**kalitsiz**) + "allaqachon yechganmisiz" |
| POST | `/api/tests/by-code/{code}/submit` | o'quvchi | Javob yuborish |
| GET | `/api/tests/{id}/results` | ustoz (egasi) | Reyting, xatolar, savol statistikasi, kalit |
| PATCH | `/api/tests/{id}` | ustoz (egasi) | `deadline`, `show_mistakes`, `title` |
| POST | `/api/tests/{id}/finish` | ustoz (egasi) | Testni yakunlash |
| POST | `/api/submissions/{id}/bonus` | ustoz (egasi) | Ball qo'shish |
| GET | `/api/my/results` | hamma | O'quvchining o'z natijalari |
| GET | `/api/students/search?q=` | ustoz | 🔍 O'quvchi qidirish (ruxsat doirasida) |
| GET | `/api/students/{uid}` | ustoz | O'quvchi profili + testlar ro'yxati |
| GET | `/api/students/{uid}/tests/{testId}` | ustoz | Bitta test bo'yicha batafsil javoblar |
| GET | `/api/cron/close-expired` | Vercel Cron | Muddati o'tgan testlarni `finished` qilish (`Authorization: Bearer CRON_SECRET`) |

---

## 5. Firebase Firestore sxemasi

Asosiy kolleksiyalar: **`users`, `groups`, `tests`, `submissions`, `teacher_invites`**.
Yordamchi (texnik): `fsm` (bot holati), `meta` (hisoblagichlar). Testning ichki subkolleksiyalari: `content`, `private`.

Vaqt maydonlari — Firestore `Timestamp` (UTC). Ko'rsatishda `Asia/Tashkent`.

### 5.1 `users/{telegramUserId}`
```jsonc
{
  "tg_id": 123456789,                  // int (hujjat ID bilan bir xil, string ko'rinishda)
  "full_name": "Ali Valiyev",          // o'quvchi kiritgan ism (null → hali ro'yxatdan o'tmagan "stub")
  "name_lc": "ali valiyev",            // qidiruv (prefiks)
  "name_tokens": ["ali", "valiyev"],   // qidiruv (so'z bo'yicha)
  "tg_username": "ali_v",              // null bo'lishi mumkin
  "role": "student",                   // "student" | "teacher"  (super_admin — faqat .env orqali)
  "teacher_until": Timestamp | null,   // vaqtinchalik ustozlik tugash vaqti; null → umrbod
  "group_ids": ["g_8f3k2m1x"],         // a'zo bo'lgan guruhlar
  "settings": { "notify": true },      // ustozning umumiy bildirishnoma sozlamasi
  "created_at": Timestamp,
  "last_seen_at": Timestamp
}
```

### 5.2 `groups/{groupId}`
```jsonc
{
  "name": "11-A Matematika",
  "owner_id": 111111111,               // ustoz tg_id
  "invite_code": "k7x2m9qa",           // unikal, /start grp_<invite_code>
  "members": {                         // map — guruhni 1 ta o'qish bilan barcha a'zolar keladi
    "123456789": { "name": "Ali Valiyev", "joined_at": Timestamp },
    "987654321": { "name": "Vali Aliyev",  "joined_at": Timestamp }
  },
  "member_count": 2,
  "test_ids": ["t_abc", "t_def"],      // guruhga biriktirilgan testlar (tartib bilan)
  "is_archived": false,
  "created_at": Timestamp
}
```
> `members` map 1 MB limitga ~5 000+ a'zogacha bemalol sig'adi; maktab guruhi uchun yetarli.

### 5.3 `tests/{testId}`
```jsonc
{
  "code": 13,                          // int, unikal, ketma-ket (meta/counters orqali)
  "title": "Kvadrat tenglamalar",
  "owner_id": 111111111,
  "group_id": "g_8f3k2m1x",            // null → ochiq test
  "kind": "homework",                  // "homework" | "public"
  "source": "json",                    // "json" | "manual" | "text"
  "keyboard_type": "math",             // "normal" | "math"
  "question_count": 30,
  "has_text": true,                    // savol matnlari bormi (JSON import)
  "content_parts": 1,                  // nechta content/part_N hujjati bor
  "question_types": "cccocc...",       // har savol turi: c=choice, o=open (yengil, varaqa chizish uchun)
  "options_count": "5555...",          // har choice savoldagi variantlar soni (A–B..A–E)
  "show_mistakes": true,               // 🔠 yuborgandan keyin xato raqamlari
  "reveal_key": true,                  // 🔑 yakunlanganda kalit yuboriladi
  "notify": true,                      // 🔔 shu test bo'yicha ustozga xabar
  "accept_late": false,                // ⏰ deadline'dan keyin qabul qilish
  "deadline": Timestamp | null,
  "status": "active",                  // "active" | "finished"
  "broadcast": { "status": "done", "cursor": 25, "total": 25 },  // yakunlash xabarlari holati
  "stats": {
    "submissions": 18,                 // FieldValue.increment
    "sum_percent": 1530.5              // o'rtacha = sum_percent / submissions
  },
  "created_at": Timestamp,
  "finished_at": Timestamp | null
}
```

**`tests/{testId}/content/part_{N}`** — savol matnlari (faqat `has_text = true` bo'lsa), har bir hujjatda ≤ 200 savol (1 MB limit uchun):
```jsonc
{
  "questions": [
    { "num": 1, "type": "choice", "text": "$x^2-5x+6=0$ ...", "options": {"A":"5","B":"6","C":"-5","D":"1","E":"0"} },
    { "num": 2, "type": "open",   "text": "$\\frac12+\\frac14$ ..." }
  ]
}
```

**`tests/{testId}/private/key`** — javob kaliti (hech qachon o'quvchiga yuborilmaydi):
```jsonc
{
  "answers": {
    "1": ["a"],                        // choice → bitta harf (kichik)
    "2": ["3/4", "0.75"]               // open → ekvivalentlar ro'yxati (asl ko'rinishda)
  }
}
```

### 5.4 `submissions/{testId}_{userId}`
```jsonc
{
  "test_id": "t_abc",
  "test_code": 13,
  "test_title": "Kvadrat tenglamalar", // denormalizatsiya — xabarlar/eksport uchun
  "group_id": "g_8f3k2m1x",            // null — ochiq test
  "owner_id": 111111111,               // ustoz
  "student_id": 123456789,
  "student_name": "Ali Valiyev",
  "answers": { "1": "a", "2": "0.5" }, // o'quvchi javoblari (asl ko'rinishda)
  "wrong": [4, 11, 17],                // noto'g'ri savollar raqamlari
  "correct": 27,
  "total": 30,
  "bonus": 0,                          // 📊 Ball qo'shish
  "percent": 90.0,                     // min(100, (correct + bonus) / total * 100)
  "source": "webapp",                  // "webapp" | "bot_text"
  "submitted_at": Timestamp,
  "is_late": false
}
```

### 5.5 `teacher_invites/{token}`
```jsonc
{
  "created_by": 111111111,             // super_admin
  "days": 7,                           // ustozlik muddati (kun); null → umrbod
  "created_at": Timestamp,
  "used": false,
  "used_by": null,                     // tg_id
  "used_at": null
}
```

### 5.6 Yordamchi kolleksiyalar
```jsonc
// meta/counters
{ "test_code": 13 }                    // tranzaksiyada +1

// fsm/{botId}:{chatId}:{userId}
{ "state": "Reg:name", "data": {...}, "updated_at": Timestamp }   // TTL siyosati: 2 kun
```

### 5.7 Indekslar (`firestore.indexes.json`)
| Kolleksiya | Maydonlar | Qayerda kerak |
|------------|-----------|---------------|
| `submissions` | `group_id ASC`, `submitted_at DESC` | Dashboard matritsasi |
| `submissions` | `test_id ASC`, `percent DESC` | Test reytingi |
| `submissions` | `student_id ASC`, `submitted_at DESC` | O'quvchining "Mening natijalarim" |
| `tests` | `owner_id ASC`, `created_at DESC` | Ustoz testlari |
| `tests` | `status ASC`, `deadline ASC` | Cron: muddati o'tganlar |
| `groups` | `owner_id ASC`, `created_at DESC` | Ustoz guruhlari |
| `submissions` | `owner_id ASC`, `submitted_at DESC` | Inspector qidiruvi (o'z testlarini yechganlar) |
| `groups.invite_code`, `users.role`, `users.name_tokens`, `users.name_lc` | bitta maydon — avtomatik | Link, ustozlar ro'yxati, qidiruv |

### 5.8 Bepul limitlar bahosi (Spark plan: 50k o'qish / 20k yozish / kun)
- 1 ta javob yuborish ≈ **4 o'qish** (user, test, key, group) + **2 yozish** (submission, test.stats).
- Dashboard ochish (30 o'quvchi × 10 test) ≈ **1 + 10 + 300 = 311 o'qish**.
- Taxminan kuniga ~3 000 javob + ~50 dashboard ochilishi bepul limitga bemalol sig'adi.

---

## 6. Muhit o'zgaruvchilari (`.env.example`)
```
BOT_TOKEN=123456:ABC...
BOT_USERNAME=my_test_bot
WEBHOOK_SECRET=<tasodifiy 32+ belgi>          # Telegram secret_token
SETUP_KEY=<tasodifiy>                          # /api/set-webhook himoyasi
CRON_SECRET=<tasodifiy>                        # Vercel Cron avtomatik yuboradi
PUBLIC_URL=https://<project>.vercel.app        # webhook va Mini App manzili
FIREBASE_SERVICE_ACCOUNT_B64=<service account JSON, base64>
SUPER_ADMIN_ID=<sizning Telegram ID raqamingiz>
TZ_NAME=Asia/Tashkent
```

---

## 7. Mini App dizayni
- Fon `#000000`, kartalar `#121212`, chegaralar `#1f1f1f`, matn `#f5f5f5`, ikkinchi darajali `#8a8a8a`.
- Aksent: `Telegram.WebApp.themeParams.button_color` (yo'q bo'lsa `#2ea6ff`); muvaffaqiyat `#22c55e`, xato `#ef4444`.
- `Telegram.WebApp.setHeaderColor('#000000')`, `setBackgroundColor('#000000')`, `expand()`, `BackButton`, `MainButton`, `HapticFeedback` (tanlashda `selectionChanged`, yuborishda `notificationOccurred('success')`).
- Kutubxonalar (CDN, aniq versiyalar bilan): Telegram `telegram-web-app.js`, Tailwind Play CDN, KaTeX + auto-render.
- Matritsa jadvali — gorizontal scroll, birinchi ustun `position: sticky`.

---

## 8. Xavfsizlik nazorat ro'yxati
- [ ] Webhook: `X-Telegram-Bot-Api-Secret-Token == WEBHOOK_SECRET`, aks holda 403.
- [ ] Mini App: initData HMAC-SHA256 (`WebAppData` kaliti), `auth_date` ≤ 24 soat.
- [ ] Har bir ustoz endpointida `owner_id == current_user` tekshiruvi.
- [ ] `GET /tests/by-code` javobida kalit **yo'q** (test bilan tasdiqlanadi).
- [ ] O'quvchi xatolarni faqat yuborgandan **keyin** va `show_mistakes = true` bo'lsa ko'radi.
- [ ] Firestore rules: hammasi yopiq (faqat Admin SDK).
- [ ] JSON import: hajm limiti (≤ 1 MB), savol matni ≤ 4 000 belgi, KaTeX `trust: false` (XSS yo'q), HTML `textContent` orqali chiqariladi.
- [ ] Bot xabarlarida foydalanuvchi matni `html.escape` qilinadi.
- [x] Savol matnlari faqat testni yecha oladiganlarga (guruh a'zosi / ochiq test) beriladi.
- [x] So'rovlar cheklovi: Mini App — 60/daqiqa (og'ir endpointlar 15/daqiqa), bot — 20 update / 30 s (webhook kirishida, Firestore'ga yetmasdan). Xotirada, Vercel instansiyasi ichida.
- [x] Zaxira nusxa: har kuni cron → barcha kolleksiyalar `backup_*.json.gz` qilib super-admin'ga Telegram orqali; `/backup` — qo'lda; `scripts/restore_backup.py` — tiklash.
- [x] Pentest (2026-12-06) bo'yicha: startup guard (zaif/namunaviy kalit → ilova ishga tushmaydi), CSP + HSTS + Permissions-Policy (`frame-ancestors` faqat Telegram — Telegram Web uchun `X-Frame-Options: DENY` ishlatilmaydi), ixtiyoriy Upstash taqsimlangan cheklov, har bir marshrutda auth qamrovi testi, xatolar haqida admin ogohlantirishi, pre-commit/CI kalit skaneri.
- [x] O'quvchi test yakunlangach (va `reveal_key` ON bo'lsa) «Natijalarim»da o'z javoblari + to'g'ri javoblarni ko'radi (`/api/my/results/{test_id}`).

---

## 9. Ishlab chiqish bosqichlari

| Bosqich | Natija | Tekshiruv |
|---------|--------|-----------|
| **1. Skelet** | `vercel.json`, `api/index.py`, config, Firestore client, `/api/health`, `/api/webhook`, `/api/set-webhook`, FirestoreStorage | Vercel'ga deploy → bot `/start`ga javob beradi |
| **2. Core logika** | `key_parser`, `json_import`, `normalize`, `grading` + pytest | `pytest` yashil |
| **3. Ro'yxat + rollar + guruhlar** | /start, ism, RBAC, /admin, /gen_teacher, /settings, 🏫 Guruhlarim, invite link | Ikki akkaunt bilan guruhga qo'shilish |
| **4. Bot orqali testlar** | `Nom+abcd`, JSON matn/fayl, `13*abcd`, natija xabarlari, test paneli | To'liq sikl faqat bot orqali |
| **5. Mini App — o'quvchi** | auth, yechish sahifasi, KaTeX, matematik klaviatura, yuborish | Telefonda Telegram ichida |
| **6. Mini App — ustoz** | ⚡ Test tuzish, 📥 JSON import, test paneli | — |
| **7. Dashboard + Inspector** | Matritsa, saralash, CSV/XLSX eksport bot orqali, 🔍 O'quvchi profili | 30×10 matritsa ma'lumotlari bilan |
| **8. Sayqal** | Deadline + cron, yakunlash, xatolar statistikasi, AI prompt shabloni, README (deploy qo'llanma) | — |

---

## 10. Deploy qadamlari (qisqacha)
1. Firebase Console → loyiha → Firestore (production mode) → Service account kaliti → base64 → `FIREBASE_SERVICE_ACCOUNT_B64`.
2. `firebase deploy --only firestore:rules,firestore:indexes` (yoki konsolda qo'lda).
3. GitHub → Vercel import → Environment Variables → Deploy.
4. Brauzerda: `https://<project>.vercel.app/api/set-webhook?key=<SETUP_KEY>`.
5. BotFather → `/setmenubutton` (yoki set-webhook avtomatik o'rnatadi) → Mini App URL: `https://<project>.vercel.app/webapp/`.

---

## 11. ✅ Qabul qilingan qarorlar
1. **Rollar:** RBAC — `super_admin` (`.env` `SUPER_ADMIN_ID`), `teacher` (bir martalik link yoki `/admin`), `student` (standart). Batafsil: 2.1.
2. **Ochiq testlar:** kodni bilgan istalgan foydalanuvchi yecha oladi.
3. **Uyga vazifa testlari:** faqat shu guruh a'zolari (va test egasi — sinab ko'rish uchun).
4. **Deadline:** test sozlamasi `accept_late` — standart OFF (qabul qilinmaydi); ON bo'lsa `⏰ Kechikkan` belgisi bilan qabul qilinadi.
5. **Ustozga bildirishnomalar:** standart ON; `/settings` (umumiy) va har bir test panelida (`🔔`) o'chirib-yoqish.
6. **Testni yakunlash:** yechgan barchaga avtomatik — yakuniy ball + o'rni; `reveal_key = ON` bo'lsa + to'liq kalit va xatolari. Xabarlar orasida `asyncio.sleep(0.05)`, vaqt byudjeti tugasa davom ettirish (0-bo'lim, 19-qaror).
7. **Til:** faqat o'zbek (lotin).
8. **Qo'shimcha:** 🔍 Student Inspector (3.3).
