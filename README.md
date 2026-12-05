# Test va Uyga Vazifa Nazorati — Telegram Bot + Mini App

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
