# Test & Homework Control — Telegram Bot + Mini App

[🇺🇿 O'zbekcha](README.md) · 🇬🇧 **English**

Teachers assign tests and homework to groups, students solve them inside Telegram, and results reach the teacher instantly.
The bot (aiogram 3) and the Mini App (vanilla JS) run on **Vercel**, data lives in **Firebase Firestore** — everything fits the free tiers.
The user interface and bot messages are in Uzbek (Latin) only.

## Features

- **Roles:** super-admin (`SUPER_ADMIN_ID`), teacher (one-time invite link or added by ID; 7-day or lifetime), student.
- **Groups** with invite links; **tests** can be created 3 ways: manually in the Mini App, JSON/AI import, or `Title+abcd` text.
- **Solving:** in the Mini App, by a 6-digit test code, or with text answers like `code*abcd`. In the Mini App every student gets **1 hour** from the moment they press “Start”; when time is up, their answers are auto-submitted.
- **AI prompts:** two ready-made prompts for import — multiple-choice (ABCD) and written (open) questions.
- **Results:** instantly to the student, real-time to the teacher; ranking, mistakes, answer key, deadline, bonus points.
- **Retakes:** the teacher allows 1–3 attempts per test; the best result counts.
- **Missed deadline:** students who did not submit get a firm warning, the teacher gets the list (once per test).
- **PDF report:** ranking, distribution, top three and the full results table (test panel → “📄 PDF hisobot”).
- **Branding:** Ibratli Study colours (burgundy, lime green, gold).
- **Parents:** the teacher gives a student a parent link (up to 4 parents); parents get messages when homework is assigned, missed, solved and when rankings are final (configurable), see their child's results in the app; teachers can message them via the bot and nudge the parents of students who did not submit.
- **Integrity checks:** app exits during a test are recorded, text copying is disabled; pairs with identical wrong answers and implausibly fast solving are flagged to the teacher (test panel → “Nazorat”).
- **Finishing a test:** results and keys are broadcast to the group automatically.
- **Group journal** (matrix) + CSV/Excel export; **student inspector** (a teacher sees only their own groups and tests).
- **Super-admin:** a section listing every user with full details (Mini App → Foydalanuvchilar / Users).

Full plan and architecture: [PLAN.md](PLAN.md) (Uzbek).

## Local testing

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.txt pytest httpx
.venv/bin/python -m pytest tests -q        # core logic (no Firestore needed)
```

Full cycle (bot + API) against the Firestore emulator:

```bash
npx -y firebase-tools@13.29.1 emulators:start --only firestore --project demo-testbot
FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/python -m pytest tests -q
```

Try the Mini App in a browser (while the emulator is running):

```bash
cd scripts && FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 ../.venv/bin/python dev_seed.py   # demo data + links
cd .. && FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/uvicorn scripts.dev_server:app --port 8000
```

Open the teacher / student links printed by `dev_seed.py` in a browser. Nothing is sent to Telegram.

## Deploy (Vercel + Firebase)

1. **Firebase Console** → new project → Firestore Database (production mode).
2. Project settings → Service accounts → *Generate new private key* → base64-encode the JSON:
   `base64 -w0 service-account.json` → `FIREBASE_SERVICE_ACCOUNT_B64`.
3. Rules and indexes:
   `npx firebase-tools deploy --only firestore:rules,firestore:indexes --project <project-id>`
4. **BotFather** → new bot → token. Your own Telegram ID (via @userinfobot) → `SUPER_ADMIN_ID`.
5. **Vercel** → import the GitHub repo → Environment Variables (everything listed in `.env.example`) → Deploy.
6. Open once in a browser: `https://<project>.vercel.app/api/set-webhook?key=<SETUP_KEY>`
7. Send `/start` to the bot — you become the super-admin. Use `/gen_teacher` to invite teachers.

## Security

- **Startup guard:** in Vercel production the app refuses to start if `WEBHOOK_SECRET`, `SETUP_KEY` or `CRON_SECRET` is shorter than
  24 characters, equal to another, or equal to the sample value in `.env.example` (the error names the variable).
- **Secrets:** `cp scripts/pre-commit .git/hooks/pre-commit` checks every commit (`scripts/check_secrets.py`);
  GitHub Actions (`.github/workflows/ci.yml`) runs the same scan plus the tests.
- **Rate limiting:** with `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` set, one shared counter is used across all Vercel
  instances; without them, an in-memory (per-instance) limit applies.
- **Browser check:** with the emulator + `dev_seed.py` + `dev_server.py` running, `node scripts/security_smoke.mjs seed.txt`
  verifies the CSP is intact and every `/api` request carries signed initData.
- **Error alerts:** unexpected bot/webhook errors are sent to the super-admin on Telegram (the same error at most once per 5 minutes).

## Speed (cold start / "sleeping bot")

- **Region:** `regions: ["fra1"]` in `vercel.json` — close to Firestore (eur3) and Telegram servers.
- **Keep-warm:** `.github/workflows/keepwarm.yml` calls `/api/warm` every 5 minutes (repo variable `KEEPWARM_URL`).
  GitHub disables schedules in repos inactive for 60 days — commit something or re-enable it in the Actions tab.
  For extra safety, UptimeRobot / cron-job.org (free) can also hit `https://<domain>/api/warm` every 5 minutes.
- **Sleeping function:** when Vercel freezes the function, the open gRPC connection to Firestore goes stale. `src/db/client.py`
  sets the keepalive timeout to 2 s (default 20 s) and recreates the client after 120 s of silence.
- `firebase-admin` was removed (package 211 MB → 79 MB); `openpyxl` is loaded only for Excel export.

## Mini App design

- **Theme:** light and dark, driven by CSS variables in `css/app.css` (`--bg`, `--card`, `--accent` ...). `js/theme-boot.js` follows
  Telegram's `colorScheme` / `themeParams` (outside Telegram — the browser theme).
- **Fonts** are self-hosted (`webapp/fonts/`): Plus Jakarta Sans (main) and JetBrains Mono (code, scores, timer) — SIL OFL.
- **Icons:** Lucide (ISC) as inline SVG in `js/icons.js`. To add one, put it in the list in `scripts/build_icons.mjs`
  and run `node scripts/build_icons.mjs <project>` in a folder where `npm i lucide-static@0.469.0` was done.
- **UI components:** `js/ui.js` (skeleton, ring, confetti, avatar, empty states, timer), `js/otp.js` (6-digit code input).
- **Tailwind** is prebuilt into `webapp/css/tw.css` (16 KB) instead of compiling in the browser. Rebuild after adding new classes: config and command are at the top of `tailwind.config.cjs`.
- Touch targets ≥ 46 px; `prefers-reduced-motion` is respected.

## Launch checklist

```bash
set -a && . ./.env && set +a && export PUBLIC_URL=https://<domain>
.venv/bin/python scripts/setup_bot_profile.py      # description, short description, commands, 📱 menu button
.venv/bin/python scripts/preflight.py "$PUBLIC_URL"  # ✅/⚠️/❌ report (app, protection, Telegram, database)
```

- **Bot profile picture:** `assets/bot/` has the variants (SVG + 640/1024 PNG). Set via the Bot API `setMyProfilePhoto` or BotFather → `/setuserpic`.
- **Disable joining groups** (not available in the Bot API): BotFather → `/setjoingroups` → Disable. The bot stays silent in groups anyway.
- **Bot texts:** `src/bot/copy.py` (entry, help), `src/services/texts.py` (results), `src/services/bot_profile.py` (profile).
- Manual check: `/start` in Telegram (student and teacher), a test code, 📱 App (light + dark), `/backup`.
