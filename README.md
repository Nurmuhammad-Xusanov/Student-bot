# Test va Uyga Vazifa Nazorati — Telegram Bot + Mini App

🇺🇿 **O'zbekcha** · [🇬🇧 English](README.en.md)

Ustozlar guruhlarga testlar va uyga vazifalar beradi, o'quvchilar ularni Telegram ichida yechadi, natijalar esa darhol ustozga boradi.
Bot (aiogram 3) va Mini App (vanilla JS) **Vercel**'da, ma'lumotlar **Firebase Firestore**'da ishlaydi — hammasi bepul tarifga mos.

## Imkoniyatlar

- **Rollar:** super-admin (`SUPER_ADMIN_ID`), ustoz (bir martalik havola yoki ID bilan; 7 kunlik yoki umrbod), o'quvchi.
- **Guruhlar** va taklif havolalari; **testlar** 3 usulda yaratiladi: Mini App'da qo'lda, JSON/AI import, `Nom+abcd` matni.
- **Yechish:** Mini App, test kodi (6 xonali) yoki `kod*abcd` ko'rinishidagi javoblar. Mini App'da har bir o'quvchiga «Boshlash» bosilgan paytdan **1 soat** beriladi; vaqt tugasa javoblar avtomatik yuboriladi.
- **AI prompt:** import uchun 2 xil tayyor prompt — variantli (ABCD) va yoziladigan (ochiq) savollar.
- **Natijalar:** o'quvchiga darhol, ustozga real vaqtda; reyting, xatolar tahlili, kalit, muddat, bonus ball.
- **Qayta urinish:** ustoz test uchun 1–3 urinish belgilaydi; eng yaxshi natija hisobga olinadi.
- **Muddat o'tganda:** topshirmagan o'quvchilarga qat'iy ogohlantirish, ustozga ro'yxat (har test uchun 1 marta).
- **PDF hisobot:** reyting, taqsimot, eng yaxshi uchtalik va barcha natijalar jadvali (test paneli → «📄 PDF hisobot»).
- **Brend:** Ibratli Study ranglari (bordo, laym-yashil, oltin).
- **Ota-onalar:** ustoz o'quvchiga ota-ona havolasini beradi (ko'pi bilan 4 ta); ota-ona vazifa berilganda, bajarilmaganda, natija chiqqanda va reyting yakunlanganda xabar oladi (sozlanadi), ilovada farzandining natijalarini ko'radi; ustoz ularga bot orqali yozadi va bajarmaganlarning ota-onalariga eslatma yuboradi.
- **Halollik nazorati:** test paytida ilovadan chiqish qayd etiladi, matnni nusxalash o'chirilgan; bir xil xato javobli juftliklar va g'ayritabiiy tez yechish ustozga belgilanadi (test paneli → «Nazorat»).
- **Test yakuni:** natijalar va kalitlar guruhga avtomatik yuboriladi.
- **Guruh jurnali** (matritsa) + CSV/Excel eksport; **o'quvchi profili** (ustoz faqat o'z guruhi va testlarini ko'radi).
- **Super-admin:** barcha foydalanuvchilarni to'liq ma'lumot bilan ko'rish bo'limi (Mini App → Foydalanuvchilar).
- Faqat o'zbek tili (lotin).

To'liq reja va arxitektura: [PLAN.md](PLAN.md).

## Lokal sinov

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.txt pytest httpx
.venv/bin/python -m pytest tests -q        # asosiy logika (Firestore kerak emas)
```

To'liq sikl (bot + API) Firestore emulyatorida:

```bash
npx -y firebase-tools@13.29.1 emulators:start --only firestore --project demo-testbot
FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/python -m pytest tests -q
```

Mini App'ni brauzerda sinash (emulyator ishlab turganda):

```bash
cd scripts && FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 ../.venv/bin/python dev_seed.py   # sinov ma'lumotlari + havolalar
cd .. && FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/uvicorn scripts.dev_server:app --port 8000
```

`dev_seed.py` chiqargan havolalarni (ustoz / o'quvchi) brauzerda oching. Telegram'ga hech narsa yuborilmaydi.

## Deploy (Vercel + Firebase)

1. **Firebase Console** → yangi loyiha → Firestore Database (production mode).
2. Project settings → Service accounts → *Generate new private key* → JSON faylni base64 qiling:
   `base64 -w0 service-account.json` → `FIREBASE_SERVICE_ACCOUNT_B64`.
3. Qoidalar va indekslar:
   `npx firebase-tools deploy --only firestore:rules,firestore:indexes --project <loyiha-id>`
4. **BotFather** → yangi bot → token. O'z Telegram ID'ingiz: @userinfobot → `SUPER_ADMIN_ID`.
5. **Vercel** → GitHub repo'ni import qiling → Environment Variables (`.env.example` dagilarning hammasi) → Deploy.
6. Brauzerda bir marta oching: `https://<project>.vercel.app/api/set-webhook?key=<SETUP_KEY>`
7. Botga `/start` yozing — siz super-admin bo'lasiz. `/gen_teacher` bilan ustozlarga havola bering.

## Xavfsizlik

- **Startup guard:** Vercel production'da `WEBHOOK_SECRET`, `SETUP_KEY`, `CRON_SECRET` 24 belgidan qisqa, bir-biriga teng yoki
  `.env.example` dagi namunaviy qiymat bo'lsa — ilova ishga tushmaydi (xato xabarida qaysi o'zgaruvchi ekani yoziladi).
- **Maxfiy kalitlar:** `cp scripts/pre-commit .git/hooks/pre-commit` — commit oldidan tekshiradi (`scripts/check_secrets.py`);
  GitHub Actions (`.github/workflows/ci.yml`) ham shuni va testlarni ishga tushiradi.
- **So'rovlar cheklovi:** `UPSTASH_REDIS_REST_URL` va `UPSTASH_REDIS_REST_TOKEN` berilsa — barcha Vercel instansiyalari uchun
  yagona hisob; berilmasa xotiradagi (instansiya ichidagi) cheklov.
- **Brauzer sinovi:** emulyator + `dev_seed.py` + `dev_server.py` ishlab turganda `node scripts/security_smoke.mjs seed.txt`
  (CSP buzilmaganini, har bir `/api` so'rovida imzolangan initData borligini tekshiradi).
- **Xatolar haqida ogohlantirish:** bot yoki webhook'da kutilmagan xato bo'lsa, super-admin'ga Telegram xabari boradi
  (bir xil xato 5 daqiqada 1 marta).

## Tezlik (cold start / "uxlab qolish")

- **Hudud:** `vercel.json` da `regions: ["fra1"]` — Firestore (eur3) va Telegram serverlariga yaqin.
- **Keep-warm:** `.github/workflows/keepwarm.yml` har 5 daqiqada `/api/warm` ni chaqiradi (repo o'zgaruvchisi `KEEPWARM_URL`).
  GitHub 60 kun faolsiz repo'larda jadvalni o'chirib qo'yadi — shunda repo'ga commit qiling yoki Actions tabida qayta yoqing.
  Qo'shimcha ishonch uchun UptimeRobot / cron-job.org (bepul) bilan ham `https://<domen>/api/warm` ni 5 daqiqada chaqirish mumkin.
- **Uxlagan funksiya:** Vercel funksiyani to'xtatganda Firestore bilan ochiq gRPC ulanishi o'lik bo'lib qoladi. `src/db/client.py`:
  keepalive javob kutish 2 s (standart 20 s) va 120 s jim turgandan keyin klient yangidan yaratiladi.
- `firebase-admin` olib tashlandi (paket 211 MB → 79 MB), `openpyxl` faqat Excel eksportda yuklanadi.

## Mini App dizayni

- **Mavzu:** yorug' va qorong'i, `css/app.css` dagi CSS o'zgaruvchilar (`--bg`, `--card`, `--accent` ...). `js/theme-boot.js` Telegram
  `colorScheme` / `themeParams` ga moslashadi (Telegram tashqarisida — brauzer mavzusiga).
- **Shriftlar** loyihaning o'zida (`webapp/fonts/`): Plus Jakarta Sans (asosiy) va JetBrains Mono (kod, ball, taymer) — SIL OFL.
- **Ikonkalar:** Lucide (ISC), `js/icons.js` da inline SVG. Yangi ikonka kerak bo'lsa: `scripts/build_icons.mjs` dagi ro'yxatga qo'shib
  (`npm i lucide-static@0.469.0` qilingan papkada) `node scripts/build_icons.mjs <loyiha>` ni ishga tushiring.
- **UI komponentlar:** `js/ui.js` (skeleton, halqa, konfetti, avatar, bo'sh holat illyustratsiyalari, taymer), `js/otp.js` (6 xonali kod kiritish).
- **Tailwind** brauzerda emas, oldindan yig'ilgan `webapp/css/tw.css` (16 KB). Yangi klass qo'shsangiz qayta yig'ing: sozlama `tailwind.config.cjs` ichida (buyruq shu faylning boshida).
- Teginish maydonlari ≥ 46 px; `prefers-reduced-motion` hurmat qilinadi.

## Ishga tushirish ro'yxati (launch)

```bash
set -a && . ./.env && set +a && export PUBLIC_URL=https://<domen>
.venv/bin/python scripts/setup_bot_profile.py      # tavsif, qisqa tavsif, buyruqlar, 📱 Ilova tugmasi
.venv/bin/python scripts/preflight.py "$PUBLIC_URL"  # ✅/⚠️/❌ hisobot (ilova, himoya, Telegram, baza)
```

- **Bot profil rasmi:** `assets/bot/` ichida 2 variant (SVG + 640/1024 PNG). Bot API `setMyProfilePhoto` orqali yoki BotFather → `/setuserpic`.
- **Guruhga qo'shilishni o'chirish** (Bot API'da yo'q): BotFather → `/setjoingroups` → Disable. Bot guruhda baribir jim turadi.
- **Bot matnlari:** `src/bot/copy.py` (kirish, yordam), `src/services/texts.py` (natijalar), `src/services/bot_profile.py` (profil).
- Qo'lda sinov: Telegram'da `/start` (o'quvchi va ustoz), test kodi, 📱 Ilova (yorug' + qorong'i), `/backup`.
