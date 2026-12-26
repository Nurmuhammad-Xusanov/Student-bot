# Ibratli Study — Test & Homework Control for Telegram

A Telegram bot and Mini App that lets teachers assign tests and homework to groups, lets students solve them inside Telegram, and gives the teacher results, rankings and analytics the moment students submit.

Running in production for a real learning centre since December 2026. Everything runs on free tiers: **Vercel** (FastAPI + aiogram webhook), **Firebase Firestore**, and an optional Upstash Redis for rate limiting.

> The user interface and every bot message are in Uzbek (Latin script). The codebase, documentation and tests are in English.

<p align="center">
  <img src="docs/screenshots/teacher-home.jpg" width="23%" alt="Teacher home">
  <img src="docs/screenshots/test-panel.jpg" width="23%" alt="Test control panel">
  <img src="docs/screenshots/student-home.jpg" width="23%" alt="Student home with streak and ranking">
  <img src="docs/screenshots/student-result.jpg" width="23%" alt="Student result screen">
</p>

## In production

Aggregated, anonymous numbers from the live database (20 December 2026, 15 days after launch):

| Metric | Value |
|---|---|
| Registered users | **87** (86 students, 1 teacher) |
| Student groups | **8** (up to 21 students each) |
| Tests created | **22** (629 questions, about 29 per test) |
| Submissions | **101** from 8 – 20 Dec |
| Answers graded | **3,022** |
| Average score | **72.8 %** (16 perfect scores, 63 at 80 % or more) |
| Retakes | **33** submissions used more than one attempt |
| Median solving time | **24 min** |
| Submitted after the deadline | 26 (late work is tracked separately, never hidden) |

Running cost: **$0 / month**.

## What it does

### For teachers
- **Roles:** super-admin, teacher (invited by a one-time link or added by ID), student.
- **Groups** with invite links; a teacher only ever sees their own groups, tests and students.
- **Create a test** from JSON or an AI-generated prompt (two ready-made prompts: multiple choice and written answers) with an optional answer key, point weights and math (KaTeX).
- **Assign** by a 6-digit code, a deep link, or one click to the whole group. **Copy a finished test to another group** in one tap.
- **Deadlines that make sense:** the deadline and the closing time are separate. Late submissions can be allowed until a chosen time (default: deadline + 4 hours). Expired tests close and publish results automatically.
- **Live results:** ranking, per-question mistakes, answer key, score distribution, average and median time, best and slowest solver.
- **Group journal** (students × homework matrix) with CSV and Excel export.
- **At-risk students:** anyone who missed two or more tasks in a row is flagged on the journal.
- **Hardest-questions summary** appended to the results of every finished test, with a "review this topic" hint.
- **Weekly digest** every Monday: completion rate, average score, monthly leaderboard and at-risk students per group.
- **PDF report** for each test (ranking, distribution, top three, full results table).
- **Integrity signals:** app exits during a test are logged, copying is disabled, and pairs with identical wrong answers or implausibly fast solving are flagged to the teacher.
- **Claude connector (MCP):** teachers can connect Claude and ask it to list groups, create tests and read results in natural language. The token is stored only as a SHA-256 hash and expires after 90 days.

### For students
- Solve inside the Mini App in an exam-style interface with a question map, timer, a maths keyboard and automatic submission when time runs out.
- **Attempts:** the teacher allows 1 – 3 attempts per test; the best one counts. Ties are broken by best-attempt number, then time spent.
- **Deadline reminders:** 3 hours and 1 hour before the deadline, with a "Work now" button. Missing the deadline triggers a clear warning and a late-submission button when allowed.
- **Final results:** when a test closes, the whole group receives the full ranking, including who did not do it.
- **Mistake practice:** students re-solve the questions they got wrong in finished tests, with instant feedback. Solved ones leave the list; scores and rankings never change.
- **Progress:** current streak of on-time submissions, monthly leaderboard and badges (streaks, perfect scores, month leaders).

<p align="center">
  <img src="docs/screenshots/group-journal.jpg" width="30%" alt="Group journal with statistics">
</p>

## Architecture

```
Telegram ──webhook──▶  Vercel (FastAPI + aiogram 3)  ◀── Mini App (vanilla JS, Tailwind prebuilt)
                              │
                              ├── Firestore (users, groups, tests, submissions, attempts)
                              └── Upstash Redis (optional, shared rate limits)
```

| Path | Purpose |
|---|---|
| `api/index.py` | Vercel entry point |
| `src/bot/` | aiogram handlers, FSM, bot copy |
| `src/web/` | REST API for the Mini App, webhook, cron, MCP endpoint |
| `src/services/` | grading, deadlines, reminders, progress, reports, integrity checks |
| `src/db/` | Firestore access layer (async via threads) |
| `webapp/` | Mini App: pages, CSS, self-hosted fonts and KaTeX |
| `tests/` | 90+ tests: core logic, API integration against the Firestore emulator, security |
| `scripts/` | seed data, local dev server, preflight, backup restore |

Background work (deadline warnings, reminders, closing expired tests, weekly digest) is driven by `/api/warm`, which an external pinger calls every 5 minutes, plus a daily Vercel cron for cleanup.

## Quick start

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.txt pytest httpx
.venv/bin/python -m pytest tests -q          # core logic, no database needed
```

Full suite and a local Mini App against the Firestore emulator:

```bash
npx -y firebase-tools@13.29.1 emulators:start --only firestore --project demo-testbot
export FIRESTORE_EMULATOR_HOST=127.0.0.1:8085
.venv/bin/python -m pytest tests -q
cd scripts && ../.venv/bin/python dev_seed.py               # demo data and browser links
cd .. && .venv/bin/uvicorn scripts.dev_server:app --port 8000
```

Open the links printed by `dev_seed.py`; nothing is sent to Telegram.

## Deploy

1. **Firebase:** create a project, enable Firestore, generate a service-account key and encode it:
   `base64 -w0 service-account.json` → `FIREBASE_SERVICE_ACCOUNT_B64`.
2. Deploy rules and indexes: `npx firebase-tools deploy --only firestore:rules,firestore:indexes --project <id>`.
3. **BotFather:** create the bot and copy the token. Get your Telegram ID (for example from @userinfobot) → `SUPER_ADMIN_ID`.
4. **Vercel:** import the repository, set the variables from `.env.example`, deploy.
5. Register the webhook once: `curl -H "Authorization: Bearer $SETUP_KEY" https://<project>.vercel.app/api/set-webhook` (the key goes in a header so it never lands in URL logs).
6. Send `/start` to the bot: you become the super-admin. Use `/gen_teacher` to invite teachers.
7. Create a free pinger (cron-job.org or UptimeRobot) that calls `https://<project>.vercel.app/api/warm` every 5 minutes. Reminders, deadline notices and automatic closing depend on it.
8. Run the launch checks:

```bash
set -a && . ./.env && set +a && export PUBLIC_URL=https://<domain>
.venv/bin/python scripts/setup_bot_profile.py       # description, commands, menu button
.venv/bin/python scripts/preflight.py "$PUBLIC_URL" # app, protection, Telegram and database report
```

## Security

Full policy in [SECURITY.md](SECURITY.md). Highlights:

- **Authentication:** every Mini App request carries Telegram `initData`, verified with HMAC-SHA256 and rejected after 24 hours. Webhook, cron and setup endpoints use separate secrets, and failed attempts are rate limited per IP.
- **Authorisation:** every route checks role and object ownership; cross-tenant isolation has dedicated tests.
- **Input handling:** Pydantic limits, a 2 MB body cap, HTML-escaped user text in bot messages and in the app.
- **Browser hardening:** strict CSP (`self` and telegram.org only, KaTeX self-hosted), HSTS, COOP/CORP and related headers.
- **Secrets:** nothing sensitive in the repository; a pre-commit hook and CI scan every commit, and production refuses to start with weak or duplicated secrets.
- **Supply chain:** all dependencies pinned, `pip-audit` in CI, Dependabot updates.
- **Errors:** unexpected failures are reported to the super-admin on Telegram, deduplicated to once per 5 minutes.

## Performance on a free tier

- Function region `fra1`, next to Firestore (`eur3`) and Telegram.
- Firestore keepalive is shortened and the client is rebuilt after idle periods, so frozen functions do not leave stale connections.
- `firebase-admin` was dropped (211 MB → 79 MB package) and Excel export is loaded lazily.
- Tailwind is prebuilt (16 KB), fonts and icons are self-hosted, and activity tracking writes at most once per hour per user.

## Mini App design

Light and dark themes follow Telegram's theme parameters through CSS variables. Brand colours are burgundy, lime green and gold. Fonts are Plus Jakarta Sans and JetBrains Mono, icons are Lucide inline SVG, and touch targets are at least 46 px. Rebuild the stylesheet after adding Tailwind classes using the command at the top of `tailwind.config.cjs`.
