"""Ishga tushirishdan oldingi tekshiruv (production): ilova, xavfsizlik, Telegram profili, baza.

    set -a && . ./.env && set +a
    .venv/bin/python scripts/preflight.py https://<domen>          # yoki PUBLIC_URL muhit o'zgaruvchisi
Chiqish kodi 1 — kamida bitta ❌ bor. ⚠️ — e'tibor talab qiladi, lekin to'sib qo'ymaydi.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import get_settings, weak_secrets  # noqa: E402
from src.services import bot_profile  # noqa: E402

results: list[tuple[str, str, str]] = []


def add(level: str, name: str, detail: str = "") -> None:
    results.append((level, name, detail))
    icon = {"ok": "✅", "warn": "⚠️ ", "fail": "❌", "info": "ℹ️ "}[level]
    print(f"{icon} {name}" + (f" — {detail}" if detail else ""))


def http(method: str, url: str, headers: dict | None = None, data: bytes | None = None) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def tg(token: str, method: str, **params) -> dict:
    body = json.dumps(params).encode() if params else None
    _, _, raw = http("POST", f"https://api.telegram.org/bot{token}/{method}", {"Content-Type": "application/json"}, body)
    return json.loads(raw)


def main() -> int:
    base = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PUBLIC_URL", "")).rstrip("/")
    if not base:
        sys.exit("Domen kerak: python scripts/preflight.py https://<domen>")
    s = get_settings()

    print(f"\n── Ilova ({base}) ──")
    code, _, body = http("GET", f"{base}/api/health")
    add("ok" if code == 200 and b'"ok"' in body else "fail", "Health endpoint", f"HTTP {code}")
    code, _, _ = http("GET", f"{base}/api/warm")
    add("ok" if code == 200 else "warn", "Warm endpoint", f"HTTP {code}")
    code, h, _ = http("GET", f"{base}/webapp/")
    add("ok" if code == 200 else "fail", "Mini App sahifasi", f"HTTP {code}")
    for key, label in (("content-security-policy", "CSP"), ("strict-transport-security", "HSTS")):
        add("ok" if key in h else "fail", f"/webapp/ {label} sarlavhasi")
    _, h, _ = http("GET", f"{base}/api/health")
    add("ok" if h.get("x-frame-options") == "DENY" else "warn", "/api X-Frame-Options: DENY")

    print("\n── Himoya ──")
    for name, method, path, want in (("Webhook (maxfiy kalitsiz)", "POST", "/api/webhook", 403),
                                     ("set-webhook (kalitsiz)", "GET", "/api/set-webhook", 403),
                                     ("Cron (kalitsiz)", "GET", "/api/cron/close-expired", 401),
                                     ("Mini App API (imzosiz)", "GET", "/api/me", 401)):
        code, _, _ = http(method, base + path, data=b"{}" if method == "POST" else None)
        add("ok" if code == want else "fail", name, f"HTTP {code}, kutilgan {want}")
    weak = weak_secrets(s)
    add("ok" if not weak else "fail", "Maxfiy kalitlar kuchli (.env)", ", ".join(weak))

    print("\n── Telegram ──")
    me = tg(s.bot_token, "getMe")
    if not me.get("ok"):
        add("fail", "Bot tokeni", str(me.get("description")))
        return summary()
    add("ok", "Bot tokeni", "@" + me["result"]["username"])
    if me["result"].get("can_join_groups"):
        add("warn", "Bot guruhlarga qo'shila oladi", "BotFather → /setjoingroups → Disable (bot guruhda baribir jim turadi)")
    info = tg(s.bot_token, "getWebhookInfo")["result"]
    add("ok" if info.get("url") == f"{base}/api/webhook" else "fail", "Webhook manzili", info.get("url") or "o'rnatilmagan")
    err_date = info.get("last_error_date")
    if err_date and datetime.now(timezone.utc).timestamp() - err_date < 3600:
        add("fail", "Webhook oxirgi xatosi (1 soat ichida)", str(info.get("last_error_message")))
    else:
        add("ok", "Webhook'da yaqinda xato yo'q")
    add("ok" if info.get("pending_update_count", 0) < 20 else "warn", "Kutayotgan update'lar", str(info.get("pending_update_count")))
    cmds = {c["command"] for c in tg(s.bot_token, "getMyCommands")["result"]}
    add("ok" if {"start", "help", "settings"} <= cmds else "fail", "Buyruqlar ro'yxati", ", ".join(sorted(cmds)))
    desc = tg(s.bot_token, "getMyDescription")["result"]["description"]
    add("ok" if desc == bot_profile.DESCRIPTION else "warn", "Bot tavsifi (description)", "mos" if desc == bot_profile.DESCRIPTION else "kodagidan farq qiladi — scripts/setup_bot_profile.py")
    short = tg(s.bot_token, "getMyShortDescription")["result"]["short_description"]
    add("ok" if short == bot_profile.SHORT_DESCRIPTION else "warn", "Qisqa tavsif (about)", "mos" if short == bot_profile.SHORT_DESCRIPTION else "kodagidan farq qiladi")
    mb = tg(s.bot_token, "getChatMenuButton")["result"]
    add("ok" if mb.get("type") == "web_app" else "fail", "Menyu tugmasi (📱 Ilova)", mb.get("type", ""))
    photos = tg(s.bot_token, "getUserProfilePhotos", user_id=me["result"]["id"], limit=1)
    has_photo = bool(photos.get("ok") and photos["result"]["total_count"])
    add("ok" if has_photo else "warn", "Bot profil rasmi", "bor" if has_photo else "yo'q — BotFather → /setuserpic (assets/bot/ dagi PNG)")

    print("\n── Baza (Firestore) ──")
    try:
        from src.db import repo
        from src.db.client import db

        users = list(db().collection("users").select(["role", "full_name"]).stream())
        teachers = [u for u in users if (u.to_dict() or {}).get("role") == "teacher"]
        add("ok", "Firestore o'qish", f"{len(users)} foydalanuvchi, {len(teachers)} ustoz")
        admin = db().collection("users").document(str(s.super_admin_id)).get()
        add("ok" if admin.exists else "warn", "Super-admin profili", "bor" if admin.exists else "botda /start bosing")
        asyncio.run(repo.list_owner_groups(s.super_admin_id)); asyncio.run(repo.list_owner_tests(s.super_admin_id))
        asyncio.run(repo.list_expired_active(repo.now())); asyncio.run(repo.list_student_submissions(1))
        add("ok", "Indekslar (so'rovlar xatosiz)")
    except Exception as e:  # noqa: BLE001
        add("fail", "Firestore", f"{type(e).__name__}: {str(e)[:120]}")

    print("\n── Qo'lda tekshiring ──")
    add("info", "Telegram ichida: /start → ism → menyu; test kodi; 📱 Ilova ochilishi (yorug' va qorong'i mavzu)")
    add("info", "Vercel → Storage: Redis ulangan; GitHub Actions: Keep warm yashil")
    add("info", "Zaxira nusxa: kunlik cron yuboradi; /backup bilan qo'lda sinab ko'ring")
    return summary()


def summary() -> int:
    fails = [r for r in results if r[0] == "fail"]
    warns = [r for r in results if r[0] == "warn"]
    print(f"\nNatija: ❌ {len(fails)} · ⚠️  {len(warns)} · ✅ {sum(1 for r in results if r[0] == 'ok')}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
