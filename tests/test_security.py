"""Xavfsizlik testlari (Firestore emulyatorisiz): auth qamrovi, startup guard, cheklov, ogohlantirish, skaner.
Diqqat: bu faylda HAQIQIY kalitlar bo'lmasligi kerak — faqat soxta, shaklan o'xshash namunalar."""
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys

import pytest

os.environ.setdefault("BOT_TOKEN", "123456:TEST-token")
FAKE_BOT_TOKEN = "1234567890:" + "Zz" * 17 + "Z"   # 35 belgi — shakli bot tokeniga o'xshash, lekin soxta


# ── F-03: har bir API marshrutida autentifikatsiya bor ──
def _deps(dep, acc=None):
    acc = acc if acc is not None else []
    for d in dep.dependencies:
        acc.append(d.call)
        _deps(d, acc)
    return acc


SELF_AUTH = {"/api/webhook": 403, "/api/set-webhook": 403, "/api/cron/close-expired": 401,   # o'z maxfiy kaliti bor
             "/api/mcp/{token}": {"POST": 404, "GET": 405}}   # Claude havolasi: noto'g'ri kalit — 404
PUBLIC = {"/api/health", "/api/warm"}  # ochiq: javobda hech qanday ma'lumot yo'q; /warm Firestore'ga 60 s da 1 marta tegadi


def _routes():
    from fastapi.routing import APIRoute
    from src.main import app
    from tests.routes_util import api_routes
    return app, [r for r in api_routes(app) if r.path.startswith("/api")]


def test_every_route_declares_auth():
    from src.web.auth import current_actor, super_actor, teacher_actor
    _, routes = _routes()
    assert len(routes) >= 20
    for r in routes:
        if r.path in PUBLIC or r.path in SELF_AUTH:
            continue
        calls = _deps(r.dependant)
        assert current_actor in calls or teacher_actor in calls or super_actor in calls, f"{r.path} — autentifikatsiyasiz marshrut!"


def test_all_routes_reject_unauthenticated():
    from fastapi.testclient import TestClient
    from src.web import limits
    app, routes = _routes()
    c = TestClient(app)
    for r in routes:
        if r.path in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "1", r.path)
        for method in r.methods - {"HEAD", "OPTIONS"}:
            limits.UNAUTH.local._buckets.clear(); limits.HEAVY.local._buckets.clear(); limits.GENERAL.local._buckets.clear()
            from src.web import routes_mcp
            routes_mcp.FAIL.local._buckets.clear()
            routes_mcp._BLOCKED.clear()
            from src.web import routes_webhook
            routes_webhook.AUTH_FAIL.local._buckets.clear()
            resp = c.request(method, url, json={}, headers={"X-Telegram-Init-Data": "", "X-Telegram-Bot-Api-Secret-Token": "x"})
            want = SELF_AUTH.get(r.path, 401)
            if isinstance(want, dict):
                want = want[method]
            assert resp.status_code == want, f"{method} {r.path} → {resp.status_code}, {want} kutilgan edi"


def test_forged_init_data_rejected():
    from fastapi.testclient import TestClient
    from src.web import limits
    app, _ = _routes()
    c = TestClient(app)
    for bad in ("", "hash=abc", "user=%7B%22id%22%3A1%7D&auth_date=9999999999&hash=" + "0" * 64,
                "user=%7B%22id%22%3A1%7D&hash=" + "a" * 64):
        limits.UNAUTH.local._buckets.clear()
        assert c.get("/api/me", headers={"X-Telegram-Init-Data": bad}).status_code == 401


def test_expired_init_data_rejected():
    import hashlib, hmac, json, time
    from urllib.parse import urlencode
    from src.web.auth import InitDataError, validate_init_data
    tok = "123456:TEST-token"
    f = {"auth_date": str(int(time.time()) - 3 * 86400), "user": json.dumps({"id": 5})}
    chk = "\n".join(f"{k}={v}" for k, v in sorted(f.items()))
    f["hash"] = hmac.new(hmac.new(b"WebAppData", tok.encode(), hashlib.sha256).digest(), chk.encode(), hashlib.sha256).hexdigest()
    with pytest.raises(InitDataError, match="eskirgan"):
        validate_init_data(urlencode(f), tok)
    assert validate_init_data(urlencode(f), tok, max_age=10 * 86400)["id"] == 5


# ── F-01: startup guard ──
def _settings(**kw):
    from src.config import Settings
    base = dict(bot_token=FAKE_BOT_TOKEN, bot_username="b", webhook_secret="w" * 40, setup_key="s" * 40,
                cron_secret="c" * 40, public_url="https://x", firebase_sa_b64="e" * 300, super_admin_id=7, tz_name="Asia/Tashkent")
    return Settings(**{**base, **kw})


def test_startup_guard():
    from src.config import enforce_production_secrets, weak_secrets
    assert weak_secrets(_settings()) == []
    for field, bad in [("setup_key", "change-me-random"), ("webhook_secret", "change-me-random-32-chars"),
                       ("cron_secret", "short"), ("bot_token", "123456:ABC-your-token"), ("super_admin_id", 0),
                       ("firebase_sa_b64", "base64-of-service-account-json")]:
        assert weak_secrets(_settings(**{field: bad})), field
    assert "bir xil" in " ".join(weak_secrets(_settings(setup_key="w" * 40)))
    with pytest.raises(RuntimeError, match="zaif"):
        enforce_production_secrets(_settings(setup_key="change-me-random"), env="production")
    enforce_production_secrets(_settings(setup_key="change-me-random"), env="development")  # lokal — ruxsat
    enforce_production_secrets(_settings(), env="production")


# ── F-02: taqsimlangan cheklovchi ──
def test_distributed_limiter_shared_counter_and_fallback(monkeypatch):
    from src.core.ratelimit import DistributedLimiter
    import src.config as cfg
    monkeypatch.setattr(cfg, "get_settings", lambda: _settings(redis_url="https://r.example", redis_token="tok"))
    store: dict[str, int] = {}

    def transport(url, token, cmds):
        assert len(cmds) == 1 and cmds[0][0] == "EVAL"          # so'rov boshiga FAQAT 1 ta Redis buyrug'i
        k = cmds[0][3]; store[k] = store.get(k, 0) + 1
        return [{"result": store[k]}]

    # Ikki "instansiya" bitta hisobni ulashadi
    a = DistributedLimiter("t", 3, 60, transport=transport, local_free=0); b = DistributedLimiter("t", 3, 60, transport=transport, local_free=0)
    res = [asyncio.run(x.hit("u1", now=1000)) for x in (a, b, a, b, a)]
    assert res == [True, True, True, False, False]
    assert asyncio.run(a.hit("u1", now=1061))  # yangi oyna

    def broken(url, token, cmds):
        raise TimeoutError
    c = DistributedLimiter("t2", 2, 60, transport=broken)
    assert [asyncio.run(c.hit("u", now=5)) for _ in range(3)] == [True, True, False]  # Redis yo'q → lokal cheklov


def test_limiter_without_redis_is_local(monkeypatch):
    from src.core.ratelimit import DistributedLimiter
    import src.config as cfg
    monkeypatch.setattr(cfg, "get_settings", lambda: _settings())
    d = DistributedLimiter("x", 2, 60)
    assert [asyncio.run(d.hit("k")) for _ in range(3)] == [True, True, False]


def test_client_ip_prefers_vercel_headers():
    from starlette.requests import Request
    from src.web.limits import client_ip
    mk = lambda h: Request({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in h.items()], "client": ("9.9.9.9", 1)})
    assert client_ip(mk({"x-vercel-forwarded-for": "1.2.3.4", "x-forwarded-for": "6.6.6.6"})) == "1.2.3.4"
    assert client_ip(mk({"x-real-ip": "5.5.5.5"})) == "5.5.5.5"
    assert client_ip(mk({})) == "9.9.9.9"


# ── F-05: ogohlantirish ──
def test_alert_admin_throttled_and_escaped(monkeypatch):
    import src.services.alerts as alerts
    monkeypatch.setattr(alerts, "get_settings", lambda: _settings(super_admin_id=5))
    alerts._last.clear()
    sent = []

    class FakeBot:
        async def send_message(self, chat_id, text, **kw):
            sent.append((chat_id, text))

    bot = FakeBot()
    run = asyncio.run
    assert run(alerts.alert_admin(bot, "webhook", ValueError("boom <b>x</b>"))) is True
    assert run(alerts.alert_admin(bot, "webhook", ValueError("boom again"))) is False       # 5 daqiqada 1 marta
    assert run(alerts.alert_admin(bot, "webhook", KeyError("other"))) is True               # boshqa xato turi
    assert sent[0][0] == 5 and "ValueError" in sent[0][1] and "&lt;b&gt;" in sent[0][1]     # HTML escape


# ── F-06: skaner ──
def test_secret_scanner_patterns():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
    import check_secrets as cs
    assert cs.scan_text("a.py", f'TOKEN = "{FAKE_BOT_TOKEN}"')
    assert cs.scan_text("k.json", '{"type": "service_account"}')
    assert cs.scan_text("k.pem", "-----BEGIN PRIVATE KEY-----\nMIIE")
    assert cs.scan_text("e", "FIREBASE_SERVICE_ACCOUNT_B64=" + "A" * 300)
    assert not cs.scan_text("ok.py", "BOT_TOKEN=123456:ABC-your-token")   # namuna — xavfsiz
    assert cs.is_forbidden(".env") and cs.is_forbidden("x/.env.local") and cs.is_forbidden("firebase-json-student-bot.json")
    assert not cs.is_forbidden(".env.example") and not cs.is_forbidden("firebase.json")


def test_repo_has_no_secrets():
    r = subprocess.run([sys.executable, "scripts/check_secrets.py", "--all"], capture_output=True, text=True,
                       cwd=os.path.join(os.path.dirname(__file__), ".."))
    assert r.returncode == 0, r.stdout


def test_redis_env_aliases(monkeypatch):
    import src.config as cfg
    for k in ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN", "KV_REST_API_URL", "KV_REST_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("KV_REST_API_URL", "https://kv.example/"); monkeypatch.setenv("KV_REST_API_TOKEN", "kvtok")
    cfg.get_settings.cache_clear()
    try:
        s = cfg.get_settings()
        assert (s.redis_url, s.redis_token) == ("https://kv.example", "kvtok")
        monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://up.example"); monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "uptok")
        cfg.get_settings.cache_clear()
        assert cfg.get_settings().redis_url == "https://up.example"   # to'g'ridan-to'g'ri nom ustun
    finally:
        cfg.get_settings.cache_clear()


def test_telegram_session_retries_connect_errors():
    """Ulanish bosqichidagi uzilish (Connection reset) — qayta uriniladi; boshqa tarmoq xatolari — yo'q."""
    import asyncio
    from unittest.mock import patch
    from aiogram.client.session.aiohttp import AiohttpSession
    from aiogram.exceptions import TelegramNetworkError
    from aiohttp import ClientConnectorError
    from src.bot import session as sess

    class Method:
        pass

    def connect_err():
        try:
            raise ClientConnectorError.__new__(ClientConnectorError)
        except ClientConnectorError as inner:
            try:
                raise TelegramNetworkError(method=Method(), message="ClientConnectorError: Connection reset by peer") from inner
            except TelegramNetworkError as e:
                return e

    calls = {"n": 0}

    async def flaky(self, bot, method, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise connect_err()
        return "ok"

    real_sleep = asyncio.sleep

    async def run(fn):
        with patch.object(AiohttpSession, "make_request", fn), patch.object(sess.asyncio, "sleep", lambda s: real_sleep(0)):
            return await sess.RetrySession().make_request(None, Method())

    assert asyncio.run(run(flaky)) == "ok" and calls["n"] == 3              # 2 marta uzildi, 3-sida o'tdi

    calls["n"] = 0

    async def timeout_err(self, bot, method, timeout=None):
        calls["n"] += 1
        raise TelegramNetworkError(method=Method(), message="Request timeout error")

    try:
        asyncio.run(run(timeout_err))
        raise AssertionError("timeout qayta urinmasligi kerak")
    except TelegramNetworkError:
        pass
    assert calls["n"] == 1                                                   # javob kutishdagi xato — qayta yuborilmaydi

    calls["n"] = 0

    async def always(self, bot, method, timeout=None):
        calls["n"] += 1
        raise connect_err()

    try:
        asyncio.run(run(always))
        raise AssertionError("limitdan keyin xato ko'tarilishi kerak")
    except TelegramNetworkError:
        pass
    assert calls["n"] == sess.RETRIES


def test_limiter_skips_redis_for_light_traffic(monkeypatch):
    """Yengil trafikda Redis'ga murojaat yo'q (tezlik); limitga yaqinlashganda — taqsimlangan hisob."""
    from src.core.ratelimit import DistributedLimiter
    import src.config as cfg
    monkeypatch.setattr(cfg, "get_settings", lambda: _settings(redis_url="https://r.example", redis_token="tok"))
    calls = {"n": 0}

    def transport(url, token, cmds):
        calls["n"] += 1
        return [{"result": calls["n"]}]

    d = DistributedLimiter("lf", 10, 60, transport=transport)          # limitning 40% igacha (3 ta so'rov) lokal
    res = [asyncio.run(d.hit("u")) for _ in range(3)]
    assert res == [True] * 3 and calls["n"] == 0                       # tarmoq chaqiruvi bo'lmadi
    for _ in range(4):
        asyncio.run(d.hit("u"))
    assert calls["n"] >= 1                                              # ulushdan oshdi — Redis'ga murojaat
