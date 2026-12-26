"""Bot + API'ning to'liq sikli Firestore emulyatorida.

Ishga tushirish:
    npx firebase-tools emulators:start --only firestore --project demo-testbot
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 .venv/bin/python -m pytest tests/test_integration.py -q
Telegram API chaqiruvlari soxta sessiya orqali ushlanadi (tarmoqqa hech narsa ketmaydi).
"""
from __future__ import annotations

import asyncio
import hashlib
import html
import hmac
import json
import os
import re
import time
from urllib.parse import urlencode

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("FIRESTORE_EMULATOR_HOST"), reason="Firestore emulyatori kerak")

TOKEN = "123456:TEST-token"
os.environ.update(BOT_TOKEN=TOKEN, BOT_USERNAME="test_bot", PUBLIC_URL="https://x.vercel.app",
                  SUPER_ADMIN_ID="1", WEBHOOK_SECRET="whsecret", CRON_SECRET="cron", SETUP_KEY="setup")

from aiogram import Bot  # noqa: E402
from aiogram.client.session.base import BaseSession  # noqa: E402
from aiogram.methods import AnswerCallbackQuery, TelegramMethod  # noqa: E402
from aiogram.types import Chat, Message  # noqa: E402

ADMIN, TEACHER, STUDENT, OUTSIDER, TEACHER2 = 1, 2, 3, 4, 5


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict] = []
        self._mid = 100

    async def make_request(self, bot, method: TelegramMethod, timeout=None):
        data = method.model_dump()
        self.calls.append({"method": type(method).__name__, **data})
        if isinstance(method, AnswerCallbackQuery) or type(method).__name__ in {"EditMessageReplyMarkup"}:
            return True
        self._mid += 1
        return Message(message_id=self._mid, date=int(time.time()),
                       chat=Chat(id=data.get("chat_id") or 0, type="private"), text=data.get("text"))

    async def stream_content(self, *a, **kw):
        yield b""

    async def close(self) -> None:
        pass

    def texts(self, chat_id: int) -> list[str]:
        return [html.unescape(c.get("text") or c.get("caption") or "") for c in self.calls if c.get("chat_id") == chat_id]

    def alltext(self, chat_id: int) -> str:
        return "\n".join(self.texts(chat_id))

    def last(self, chat_id: int) -> str:
        t = self.texts(chat_id)
        return t[-1] if t else ""

    def clear(self) -> None:
        self.calls.clear()


@pytest.fixture(scope="module")
def env():
    import src.bot.loader as loader
    from src.db import client

    # Emulyatorni tozalash
    import urllib.request
    host = os.environ["FIRESTORE_EMULATOR_HOST"]
    req = urllib.request.Request(f"http://{host}/emulator/v1/projects/{os.environ.get('GCLOUD_PROJECT', 'demo-testbot')}/databases/(default)/documents",
                                 method="DELETE")
    urllib.request.urlopen(req)
    client._db = None

    session = FakeSession()
    bot = Bot(TOKEN, session=session)
    loader.make_bot = lambda: bot  # API endpointlari ham shu soxta botni ishlatadi
    return loader.dp, bot, session


_uid = 1000


def _user(uid: int) -> dict:
    return {"id": uid, "is_bot": False, "first_name": f"U{uid}", "username": f"user{uid}"}


def msg_update(uid: int, text: str | None = None, document: dict | None = None) -> dict:
    global _uid
    _uid += 1
    m = {"message_id": _uid, "date": int(time.time()), "chat": {"id": uid, "type": "private"}, "from": _user(uid)}
    if text is not None:
        m["text"] = text
        if text.startswith("/"):
            m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    if document:
        m["document"] = document
    return {"update_id": _uid, "message": m}


def cb_update(uid: int, data: str) -> dict:
    global _uid
    _uid += 1
    return {"update_id": _uid, "callback_query": {
        "id": str(_uid), "from": _user(uid), "chat_instance": "x", "data": data,
        "message": {"message_id": 1, "date": int(time.time()), "chat": {"id": uid, "type": "private"},
                    "from": {"id": 123456, "is_bot": True, "first_name": "bot"}, "text": "..."}}}


def feed(env, update: dict) -> None:
    from aiogram.types import Update
    dp, bot, _ = env
    asyncio.run(dp.feed_update(bot, Update.model_validate(update, context={"bot": bot})))


def buttons(session: FakeSession, chat_id: int) -> list[tuple[str, str]]:
    """Oxirgi tugmali xabardagi (matn, callback_data) juftliklari."""
    for c in reversed(session.calls):
        if c.get("chat_id") == chat_id and c.get("reply_markup") and "inline_keyboard" in c["reply_markup"]:
            return [(b["text"], b.get("callback_data") or "") for row in c["reply_markup"]["inline_keyboard"]
                    for b in row]
    return []


def init_data(uid: int) -> str:
    fields = {"auth_date": str(int(time.time())), "query_id": "q", "user": json.dumps(_user(uid))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture(scope="module")
def api(env):
    from fastapi.testclient import TestClient
    from src.main import app
    c = TestClient(app)

    def call(method: str, path: str, uid: int, **kw):
        return c.request(method, path, headers={"X-Telegram-Init-Data": init_data(uid)}, **kw)
    return call


def web_submit(api, code, uid, body):
    """Mini App oqimi: avval «Boshlash» (taymer), keyin yuborish."""
    api("POST", f"/api/tests/by-code/{code}/start", uid)
    return api("POST", f"/api/tests/by-code/{code}/submit", uid, json=body)


def register(env, uid: int, name: str, payload: str = "") -> None:
    feed(env, msg_update(uid, f"/start {payload}".strip()))
    feed(env, msg_update(uid, name))


def test_full_flow(env, api):
    from src.db import repo
    dp, bot, s = env
    run = asyncio.run

    # 1) Super-admin ro'yxatdan o'tadi
    feed(env, msg_update(ADMIN, "salom"))  # ro'yxatdan o'tmagan → ism so'raladi
    assert "Ism va familiyangizni" in s.last(ADMIN)
    feed(env, msg_update(ADMIN, "Admin Bek"))
    assert "Super-admin" in s.alltext(ADMIN)

    # 2) /gen_teacher → bir martalik havola → ustoz
    feed(env, msg_update(ADMIN, "/gen_teacher"))
    assert "qancha muddatga" in s.last(ADMIN)
    feed(env, cb_update(ADMIN, "a:gen:0:0"))  # umrbod
    token = re.search(r"start=teach_([\w-]+)", s.last(ADMIN)).group(1)
    register(env, TEACHER, "Ustoz Aliyev", f"teach_{token}")
    assert "ustoz huquqi berildi" in s.alltext(TEACHER)
    assert run(repo.get_user(TEACHER))["role"] == "teacher"
    register(env, OUTSIDER, "Begona Odam", f"teach_{token}")
    assert "allaqachon ishlatilgan" in s.last(OUTSIDER)
    assert run(repo.get_user(OUTSIDER))["role"] == "student"

    # O'quvchi ustoz buyrug'ini bajara olmaydi
    feed(env, msg_update(OUTSIDER, "/admin"))
    assert "Tushunmadim" in s.last(OUTSIDER)

    # 3) Guruh yaratish → o'quvchi havola orqali qo'shiladi
    feed(env, cb_update(TEACHER, "g:new:-:0"))
    feed(env, msg_update(TEACHER, "11-A Matematika"))
    assert "Guruh yaratildi" in s.last(TEACHER)
    group = run(repo.list_owner_groups(TEACHER))[0]
    register(env, STUDENT, "Ali Valiyev", f"grp_{group['invite_code']}")
    assert "guruhiga qo'shildingiz" in s.alltext(STUDENT)
    feed(env, msg_update(STUDENT, f"/start grp_{group['invite_code']}"))
    assert "allaqachon" in s.alltext(STUDENT)

    # 4) Tezkor kalit → guruhga biriktirish
    feed(env, msg_update(TEACHER, "Algebra+abcd"))
    btns = dict(buttons(s, TEACHER))
    feed(env, cb_update(TEACHER, btns["🏫 11-A Matematika (uyga vazifa)"]))
    t1 = run(repo.list_owner_tests(TEACHER))[0]
    assert t1["group_id"] == group["id"] and t1["question_types"] == "cccc"

    # 5) Guruhda bo'lmagan o'quvchi yecha olmaydi; a'zo yechadi; ikkinchi marta — yo'q
    feed(env, msg_update(OUTSIDER, f"{t1['code']}*abcd"))
    assert "guruh a'zolari uchun" in s.last(OUTSIDER)
    s.clear()
    feed(env, msg_update(STUDENT, f"{t1['code']}*abca"))
    assert "3/4 — 75%" in s.last(STUDENT) and "4. siz: A ❌" in s.last(STUDENT)
    assert "Ali Valiyev" in s.last(TEACHER) and "Yechganlar: 1/1" in s.last(TEACHER)
    feed(env, msg_update(STUDENT, f"{t1['code']}*abcd"))
    assert "allaqachon yechgansiz" in s.last(STUDENT)

    # 6) Bildirishnomani test panelidan o'chirish
    feed(env, cb_update(TEACHER, f"t:tg_notify:{t1['id']}:0"))
    assert run(repo.get_test(t1["id"]))["notify"] is False

    # 7) JSON import (ochiq test) → boshqa o'quvchi Mini App orqali yechadi
    js = json.dumps({"title": "Kasrlar", "keyboard_type": "math", "questions": [
        {"type": "choice", "text": "$1+1$", "options": {"A": "2", "B": "3"}, "answer": "A"},
        {"type": "open", "text": "$\\frac12+\\frac14$", "answer": ["3/4"]}]})
    feed(env, msg_update(TEACHER, js))
    feed(env, cb_update(TEACHER, dict(buttons(s, TEACHER))["🌐 Ochiq test (kodni bilgan har kim)"]))
    t2 = run(repo.list_owner_tests(TEACHER))[0]
    assert t2["title"] == "Kasrlar" and t2["has_text"]

    r = api("GET", f"/api/tests/by-code/{t2['code']}", OUTSIDER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access"]["ok"] and body["needs_start"] and body["questions"] == []       # boshlamaguncha savollar yopiq
    body = api("POST", f"/api/tests/by-code/{t2['code']}/start", OUTSIDER).json()
    assert body["questions"][1]["text"].startswith("$") and body["attempt"]["expires_at"]
    assert "answer" not in json.dumps(body["questions"]) and "key" not in body  # kalit chiqib ketmaydi
    r = web_submit(api, t2['code'], OUTSIDER, {"answers": {"1": "a", "2": "0,75"}})
    assert r.status_code == 200, r.text
    assert r.json()["submission"]["percent"] == 100.0
    r = web_submit(api, t2['code'], OUTSIDER, {"answers": {"1": "a"}})
    assert r.status_code == 409

    # 8) Mini App: o'quvchi ustoz endpointlariga kira olmaydi; imzosiz so'rov rad etiladi
    assert api("GET", "/api/tests/mine", STUDENT).status_code == 403
    from fastapi.testclient import TestClient
    from src.main import app
    assert TestClient(app).get("/api/me", headers={"X-Telegram-Init-Data": "user=%7B%22id%22%3A2%7D&hash=bad"}).status_code == 401

    # 9) Jurnal matritsasi
    m = api("GET", f"/api/groups/{group['id']}/matrix", TEACHER).json()
    row = m["students"][0]
    assert row["name"] == "Ali Valiyev" and row["cells"][t1["id"]]["percent"] == 75.0 and row["done"] == 1
    # Guruh a'zosi ochiq testni ham yechsa — jurnalda qo'shimcha ustun (uyga vazifa hisoblanmaydi)
    assert [t["homework"] for t in m["tests"]] == [True]
    assert web_submit(api, t2['code'], STUDENT, {"answers": {"1": "a"}}).status_code == 200
    m = api("GET", f"/api/groups/{group['id']}/matrix", TEACHER).json()
    assert [(t["id"], t["homework"]) for t in m["tests"]] == [(t1["id"], True), (t2["id"], False)]
    row = m["students"][0]
    assert row["cells"][t2["id"]]["percent"] == 50.0 and row["assigned"] == 1 and row["solved"] == 2
    assert row["avg"] == 62.5 and m["tests"][1]["done"] == 1

    # 10) Student Inspector: ruxsat qoidalari
    register(env, TEACHER2, "Ikkinchi Ustoz")
    run(repo.set_role(TEACHER2, "teacher"))
    assert api("GET", f"/api/students/{STUDENT}", TEACHER).status_code == 200
    assert api("GET", f"/api/students/{OUTSIDER}", TEACHER).status_code == 200  # ochiq testini yechgan
    assert api("GET", f"/api/students/{STUDENT}", TEACHER2).status_code == 403  # begona ustoz
    assert api("GET", f"/api/students/{STUDENT}", ADMIN).status_code == 200     # super-admin hammasini
    found = api("GET", "/api/students/search?q=vali", TEACHER).json()["students"]
    assert [f["id"] for f in found] == [STUDENT]
    assert api("GET", "/api/students/search?q=vali", TEACHER2).json()["students"] == []
    det = api("GET", f"/api/students/{STUDENT}/tests/{t1['id']}", TEACHER).json()
    assert [q["ok"] for q in det["questions"]] == [True, True, True, False]

    # 11) Ball qo'shish
    sid = repo.submission_id(t1["id"], STUDENT)
    r = api("POST", f"/api/submissions/{sid}/bonus", TEACHER, json={"delta": 1})
    assert r.json()["submission"]["percent"] == 100.0
    assert api("POST", f"/api/submissions/{sid}/bonus", TEACHER2, json={"delta": 1}).status_code == 404

    # 12) Testni yakunlash → o'quvchiga ball, o'rin va kalit
    s.clear()
    feed(env, cb_update(TEACHER, f"t:fin_ok:{t1['id']}:0"))
    final = s.last(STUDENT)
    assert "Test yakunlandi" in final and "O'rningiz: <b>1</b> / 1" in final and "4. ❌ siz: A → to'g'ri: <b>D</b>" in final
    assert run(repo.get_test(t1["id"]))["broadcast"]["status"] == "done"
    feed(env, msg_update(STUDENT, f"{t1['code']}"))
    assert "allaqachon yechgansiz" in s.last(STUDENT)

    # 13) Admin ustozlikni olib tashlaydi
    feed(env, cb_update(ADMIN, f"a:demote:{TEACHER}:0"))
    assert run(repo.get_user(TEACHER))["role"] == "student"
    assert "bekor qilindi" in " ".join(s.texts(TEACHER))


def test_webhook_and_cron(env):
    from fastapi.testclient import TestClient
    from src.main import app
    _, _, s = env
    c = TestClient(app)
    upd = msg_update(OUTSIDER, "/start")
    assert c.post("/api/webhook", json=upd, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
    s.clear()
    r = c.post("/api/webhook", json=upd, headers={"X-Telegram-Bot-Api-Secret-Token": "whsecret"})
    assert r.status_code == 200 and "Bosh menyu" in s.alltext(OUTSIDER)
    # Buzilgan update ham 200 qaytaradi (Telegram qayta yubormasligi uchun)
    assert c.post("/api/webhook", json={"update_id": 1, "message": {"bad": 1}},
                  headers={"X-Telegram-Bot-Api-Secret-Token": "whsecret"}).status_code == 200
    assert c.get("/api/cron/close-expired").status_code == 401
    r = c.get("/api/cron/close-expired", headers={"Authorization": "Bearer cron"})
    assert r.status_code == 200 and r.json()["ok"]


def test_teacher_term(env, api):
    """7 kunlik ustozlik: havola orqali beriladi, muddat tugagach avtomatik o'quvchiga aylanadi."""
    from datetime import timedelta
    from src.db import repo
    _, _, s = env
    feed(env, cb_update(ADMIN, "a:gen:0:7"))
    token = re.search(r"start=teach_([\w-]+)", s.last(ADMIN)).group(1)
    assert "7 kun" in s.last(ADMIN)
    uid = 77
    register(env, uid, "Vaqtinchalik Ustoz", f"teach_{token}")
    assert "gacha" in s.alltext(uid)
    u = asyncio.run(repo.get_user(uid))
    assert u["role"] == "teacher" and timedelta(days=6) < u["teacher_until"] - repo.now() <= timedelta(days=7)
    assert api("GET", "/api/me", uid).json()["role"] == "teacher"
    asyncio.run(repo.set_role(uid, "teacher", repo.now() - timedelta(minutes=1)))  # muddat tugadi
    assert api("GET", "/api/me", uid).json()["role"] == "student"
    assert api("GET", "/api/tests/mine", uid).status_code == 403
    feed(env, cb_update(ADMIN, f"a:forever:{uid}:0"))
    assert asyncio.run(repo.get_user(uid))["teacher_until"] is None
    assert api("GET", "/api/me", uid).json()["role"] == "teacher"
    # ID orqali 7 kunlik qo'shish
    feed(env, cb_update(ADMIN, "a:add_ok:88:7"))
    assert asyncio.run(repo.get_user(88))["teacher_until"] is not None


def test_security_and_review(env, api):
    """Guruh testi savollari begonaga ko'rinmaydi; o'quvchi kalitni faqat yakunlangach ko'radi; zaxira; 429."""
    import gzip
    from src.core.test_draft import parse_test_json
    from src.db import repo
    from src.services.backup import decode, dump
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Xavfsizlik"))
    run(repo.add_member(g["id"], STUDENT, "Ali Valiyev"))
    draft = parse_test_json({"title": "Yopiq", "questions": [
        {"type": "choice", "text": "Maxfiy savol $x$", "options": {"A": "1", "B": "2"}, "answer": "B"},
        {"type": "open", "text": "Ikkinchi", "answer": ["7"]}]})
    t = run(create_test(draft, owner_id=ADMIN, group_id=g["id"]))
    t_closed = run(create_test(draft, owner_id=ADMIN, group_id=g["id"], options={"reveal_key": False}))

    out = api("GET", f"/api/tests/by-code/{t['code']}", OUTSIDER).json()
    assert out["access"]["ok"] is False and out["questions"] == []          # begona — savollarsiz
    pre = api("GET", f"/api/tests/by-code/{t['code']}", STUDENT).json()    # a'zo: boshlamaguncha savollar yopiq
    assert pre["needs_start"] is True and pre["questions"] == [] and "Maxfiy" not in str(pre)
    assert api("POST", f"/api/tests/by-code/{t['code']}/start", OUTSIDER).status_code == 400   # begona boshlay olmaydi
    started = api("POST", f"/api/tests/by-code/{t['code']}/start", STUDENT).json()
    assert "Maxfiy" in str(started["questions"])                           # boshlagach — ko'radi

    for tt in (t, t_closed):
        assert web_submit(api, tt['code'], STUDENT, {"answers": {"1": "a", "2": "7"}}).status_code == 200
    r = api("GET", f"/api/my/results/{t['id']}", STUDENT)
    assert r.status_code == 403 and "yakunlagandan keyin" in r.json()["detail"]
    mine = {x["test_id"]: x for x in api("GET", "/api/my/results", STUDENT).json()["results"]}
    assert mine[t["id"]]["review"] is False

    for tt in (t, t_closed):
        assert api("POST", f"/api/tests/{tt['id']}/finish", ADMIN).status_code == 200
    d = api("GET", f"/api/my/results/{t['id']}", STUDENT).json()
    assert [(q["ok"], q["correct"]) for q in d["questions"]] == [(False, ["b"]), (True, ["7"])]
    assert d["questions"][0]["options"] == {"A": "1", "B": "2"} and d["questions"][0]["given"] == "a"
    assert api("GET", f"/api/my/results/{t_closed['id']}", STUDENT).status_code == 403   # kalit yopiq
    assert api("GET", f"/api/my/results/{t['id']}", OUTSIDER).status_code == 404         # boshqaning natijasi
    by = api("GET", f"/api/tests/by-code/{t['code']}", STUDENT).json()
    assert by["review"] is True and by["questions"] == []

    # Zaxira nusxa: hammasi bor va sana/vaqt qaytadan tiklanadi
    blob, counts = run(dump())
    data = json.loads(gzip.decompress(blob))
    assert counts["tests"] >= 2 and t["id"] in data["collections"]["tests"]
    assert data["subcollections"][f"tests/{t['id']}/private"]["key"]["answers"]["1"] == ["b"]
    assert decode(data["collections"]["tests"][t["id"]])["created_at"].year >= 2026
    s.clear()
    feed(env, msg_update(ADMIN, "/backup"))
    assert any(c["method"] == "SendDocument" and c["chat_id"] == ADMIN for c in s.calls)

    # So'rovlar cheklovi: bitta foydalanuvchi daqiqada 60 tadan ortiq — 429
    codes = [api("GET", "/api/me", 4242).status_code for _ in range(62)]
    assert codes[0] == 403 and codes[-1] == 429


def test_student_cannot_reach_any_teacher_route(env, api):
    """F-03: teacher_actor'ga bog'liq HAR BIR marshrut o'quvchiga 403 qaytaradi (marshrutlar avtomatik topiladi)."""
    from fastapi.routing import APIRoute
    from src.main import app
    from src.web import limits
    from src.web.auth import teacher_actor

    def deps(d, acc):
        for x in d.dependencies:
            acc.append(x.call); deps(x, acc)
        return acc

    from tests.routes_util import api_routes
    routes = [r for r in api_routes(app) if teacher_actor in deps(r.dependant, [])]
    assert len(routes) >= 15
    for r in routes:
        url = re.sub(r"\{[^}]+\}", "1", r.path)
        for method in r.methods - {"HEAD", "OPTIONS"}:
            limits.GENERAL.local._buckets.clear(); limits.HEAVY.local._buckets.clear()
            assert api(method, url, STUDENT, json={}).status_code == 403, f"{method} {r.path}"


def test_random_codes_and_recode(env, api):
    """Test kodlari tasodifiy 6 xonali va unikal; recode natijalardagi kodni ham yangilaydi."""
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test
    run = asyncio.run
    draft = from_quick_key("Tasodifiy", {1: "a", 2: "b"})
    tests = [run(create_test(draft, owner_id=ADMIN, group_id=None)) for _ in range(12)]
    codes = [t["code"] for t in tests]
    assert len(set(codes)) == 12 and all(repo.CODE_MIN <= c <= repo.CODE_MAX for c in codes)
    assert sorted(codes) != list(range(min(codes), min(codes) + 12))          # ketma-ket emas
    assert run(repo.get_test_by_code(codes[0]))["id"] == tests[0]["id"]
    # Band qilingan kod qayta berilmaydi
    from src.db.client import db
    from google.api_core.exceptions import AlreadyExists
    with pytest.raises(AlreadyExists):
        db().collection(repo.CODES).document(str(codes[0])).create({"x": 1})

    t = tests[1]
    assert web_submit(api, t['code'], STUDENT, {"answers": {"1": "a", "2": "b"}}).status_code == 200
    old, new = run(repo.recode_test(t["id"]))
    assert old == t["code"] and new != old and repo.CODE_MIN <= new <= repo.CODE_MAX
    assert run(repo.get_test_by_code(old)) is None                              # eski kod endi ishlamaydi
    assert api("GET", f"/api/tests/by-code/{new}", STUDENT).json()["access"]["code"] == "duplicate"
    assert run(repo.get_submission(repo.submission_id(t["id"], STUDENT)))["test_code"] == new


def test_role_visibility_in_bot(env, api):
    """/admin, /gen_teacher, /backup — faqat super-admin. O'quvchi ustoz buyruqlarini ham, ustoz admin buyruqlarini ham ishlata olmaydi."""
    from src.db import repo
    _, _, s = env
    run = asyncio.run
    run(repo.set_role(TEACHER, "teacher"))   # oddiy ustoz (super-admin emas)
    admin_cmds = ["/admin", "/gen_teacher", "/backup", "🛡 Admin panel"]
    teacher_inputs = ["⚡ Test tuzish", "📥 JSON import", "🏫 Guruhlarim", "📋 Testlarim", "📊 Guruh jurnali",
                      "🔍 O'quvchi qidirish", "Algebra+abcdabcd", '{"title":"x","questions":[{"type":"open","answer":"1"}]}']
    for who, label in ((STUDENT, "o'quvchi"), (TEACHER, "oddiy ustoz")):
        for text in admin_cmds + (teacher_inputs if who == STUDENT else []):
            s.clear()
            feed(env, msg_update(who, text))
            assert not any(c["method"] in ("SendDocument",) for c in s.calls), f"{label}: {text} fayl oldi"
            reply = s.last(who)
            assert "Admin panel" not in reply and "ustozlik havolasi" not in reply.lower() and "Test yaratildi" not in reply \
                and "Guruhlarim" not in reply.split("\n")[0], f"{label} '{text}' ga ruxsat berildi: {reply[:60]}"
            assert "Tushunmadim" in reply, f"{label} '{text}' → {reply[:60]!r}"
    # Soxta callback tugmalar (eski/qo'lda yuborilgan) ham ishlamaydi
    for who in (STUDENT, TEACHER):
        before = run(repo.get_user(OUTSIDER))["role"]
        feed(env, cb_update(who, f"a:add_ok:{OUTSIDER}:0"))     # ustoz qilib belgilash urinishi
        feed(env, cb_update(who, f"a:gen:0:0"))
        assert run(repo.get_user(OUTSIDER))["role"] == before == "student"
    # O'quvchi ustoz callback'lariga ham ruxsatsiz
    feed(env, cb_update(STUDENT, "g:new:-:0"))
    assert not run(repo.list_owner_groups(STUDENT))
    # Menyu: o'quvchida ustoz tugmalari yo'q
    s.clear(); feed(env, msg_update(STUDENT, "/start"))
    kb = [b["text"] for c in s.calls if c.get("reply_markup") and "keyboard" in c["reply_markup"] for row in c["reply_markup"]["keyboard"] for b in row]
    assert kb and not {"⚡ Test tuzish", "🏫 Guruhlarim", "🛡 Admin panel"} & set(kb), kb
    # Super-admin esa hammasini ko'radi
    s.clear(); feed(env, msg_update(ADMIN, "/admin"))
    assert "Admin panel" in s.last(ADMIN)


def test_bot_entry_experience(env, api):
    """/start: o'quvchiga bajarilmagan uyga vazifalar + tugmalar; ustozga holat/yo'l-yo'riq; /help; guruhda jim."""
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    # Yangi guruh va ikkita uyga vazifa (bittasi muddatli, bittasi yakunlangan)
    owner = ADMIN
    g = run(repo.create_group(owner, "Kirish sinovi"))
    st_id = 61
    register(env, st_id, "Yangi O'quvchi")
    assert "Qanday ishlaydi" in s.alltext(st_id)                     # birinchi kirishda yo'l-yo'riq
    run(repo.add_member(g["id"], st_id, "Yangi O'quvchi"))
    soon = repo.now() + __import__("datetime").timedelta(days=2)
    t1 = run(create_test(from_quick_key("Algebra HW", {1: "a", 2: "b"}), owner_id=owner, group_id=g["id"], deadline=soon))
    t2 = run(create_test(from_quick_key("Yakunlangan HW", {1: "a"}), owner_id=owner, group_id=g["id"]))
    run(repo.update_test(t2["id"], {"status": "finished"}))
    s.clear(); feed(env, msg_update(st_id, "/start"))
    txt = s.alltext(st_id)
    assert "Bosh menyu" in txt and "Bajarilmagan uyga vazifalar: 1" in txt and "Algebra HW" in txt and "Yakunlangan" not in txt
    kb = [b for c in s.calls if c.get("chat_id") == st_id and c.get("reply_markup") and "inline_keyboard" in c["reply_markup"]
          for row in c["reply_markup"]["inline_keyboard"] for b in row]
    assert any(b.get("web_app", {}).get("url", "").endswith(f"?r=solve/{t1['code']}") for b in kb)   # bosib — to'g'ridan-to'g'ri yechish
    # Yechgach ro'yxatdan chiqadi
    assert web_submit(api, t1['code'], st_id, {"answers": {"1": "a", "2": "b"}}).status_code == 200
    s.clear(); feed(env, msg_update(st_id, "/start"))
    assert "Hozircha bajarilmagan uyga vazifa yo'q" in s.alltext(st_id)

    # Reply klaviatura: o'quvchida ℹ️ Yordam bor, placeholder o'rnatilgan
    reply_kb = [c["reply_markup"] for c in s.calls if c.get("chat_id") == st_id and c.get("reply_markup") and "keyboard" in c["reply_markup"]][-1]
    assert "ℹ️ Yordam" in [b["text"] for row in reply_kb["keyboard"] for b in row] and reply_kb["input_field_placeholder"]

    # /help rolga qarab
    s.clear(); feed(env, msg_update(st_id, "/help"))
    assert "123456*abcd" in s.alltext(st_id) and "Maxfiylik" in s.alltext(st_id) and "Super-admin" not in s.alltext(st_id)
    s.clear(); feed(env, msg_update(TEACHER, "ℹ️ Yordam"))
    assert "Yordam (ustoz)" in s.alltext(TEACHER) and "/admin" not in s.alltext(TEACHER)     # oddiy ustozga admin buyruqlari ko'rsatilmaydi
    s.clear(); feed(env, msg_update(ADMIN, "/help"))
    assert "/gen_teacher" in s.alltext(ADMIN)

    # Ustoz: guruhi bor — holat + tezkor tugmalar
    s.clear(); feed(env, msg_update(ADMIN, "/start"))
    assert "Faol testlar" in s.alltext(ADMIN)

    # Guruhda bot jim turadi
    s.clear()
    upd = msg_update(st_id, "/start"); upd["message"]["chat"] = {"id": -100123, "type": "supergroup", "title": "G"}
    feed(env, upd)
    assert not s.calls


def test_bot_profile_fits_telegram_limits():
    from src.services import bot_profile
    assert bot_profile.problems() == []
    assert {c.command for c in bot_profile.COMMANDS} == {"start", "help", "settings"}


def test_super_admin_users_section(env, api):
    """Super-admin barcha foydalanuvchilarni to'liq ma'lumot bilan ko'radi; boshqalar — 403."""
    for uid in (TEACHER, STUDENT, OUTSIDER):
        assert api("GET", "/api/admin/users", uid).status_code == 403
        assert api("GET", f"/api/admin/users/{STUDENT}", uid).status_code == 403
    d = api("GET", "/api/admin/users", ADMIN).json()
    ids = {u["id"] for u in d["users"]}
    assert {ADMIN, TEACHER, STUDENT} <= ids
    assert d["counts"]["all"] >= 3 and d["counts"]["teacher"] >= 1
    by_id = {u["id"]: u for u in d["users"]}
    assert by_id[ADMIN]["role"] == "super_admin" and by_id[TEACHER]["role"] == "teacher"
    teachers = api("GET", "/api/admin/users?role=teacher", ADMIN).json()["users"]
    assert teachers and all(u["role"] == "teacher" for u in teachers)
    found = api("GET", f"/api/admin/users?q={STUDENT}", ADMIN).json()["users"]
    assert [u["id"] for u in found] == [STUDENT]
    det = api("GET", f"/api/admin/users/{TEACHER}", ADMIN).json()
    assert det["user"]["role"] == "teacher" and det["owned_groups"] and det["owned_tests"]
    sd = api("GET", f"/api/admin/users/{STUDENT}", ADMIN).json()
    assert sd["joined_groups"] and sd["solved"]["count"] >= 1 and sd["can_profile"]
    assert api("GET", "/api/admin/users/999999", ADMIN).status_code == 404


def test_homework_announcement_and_pending(env, api):
    """Ustoz guruhga vazifa bersa — a'zolarga xabar boradi; ilovada 'uyga vazifalar' ro'yxatida chiqadi."""
    from src.db import repo
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "Xabar guruhi"))
    sid = 71
    register(env, sid, "Xabar O'quvchi")
    run(repo.add_member(g["id"], sid, "Xabar O'quvchi"))
    s.clear()
    feed(env, msg_update(TEACHER, "Xabarnoma+abc"))
    btns = dict(buttons(s, TEACHER))
    feed(env, cb_update(TEACHER, btns["🏫 Xabar guruhi (uyga vazifa)"]))
    test = run(repo.list_owner_tests(TEACHER))[0]
    got = s.alltext(sid)
    assert "Yangi uyga vazifa" in got and "Xabarnoma" in got and str(test["code"]) in got
    assert "Guruh o'quvchilariga xabar yuborildi: <b>1/1</b>" in s.alltext(TEACHER)
    # Ilovada: yechilmagan vazifa ro'yxatda
    p = api("GET", "/api/my/pending", sid).json()
    assert p["has_group"] and [t["code"] for t in p["pending"]] == [test["code"]]
    assert p["pending"][0]["group"] == "Xabar guruhi"
    # Yechgach — ro'yxatdan chiqadi
    feed(env, msg_update(sid, f"{test['code']}*abc"))
    assert api("GET", "/api/my/pending", sid).json()["pending"] == []


def test_per_student_one_hour_timer(env, api):
    """«Boshlash» bosilgan zahoti 1 soat sanaladi; qayta ochilsa taymer davom etadi; vaqt tugasa — qabul qilinmaydi."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.db.client import db
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Taymer guruhi"))
    ids = (81, 82)
    for i, uid in enumerate(ids):
        register(env, uid, ["Taymer Birinchi", "Taymer Ikkinchi"][i])
        run(repo.add_member(g["id"], uid, ["Taymer Birinchi", "Taymer Ikkinchi"][i]))
    t = run(create_test(from_quick_key("Taymer test", {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"]))
    code = t["code"]
    # Boshlamasdan yuborib bo'lmaydi
    r = api("POST", f"/api/tests/by-code/{code}/submit", ids[0], json={"answers": {"1": "a"}})
    assert r.status_code == 400 and "boshlang" in r.json()["detail"]
    # Boshlash: 60 daqiqa, qayta chaqirilsa taymer qayta boshlanmaydi
    a1 = api("POST", f"/api/tests/by-code/{code}/start", ids[0]).json()["attempt"]
    a2 = api("POST", f"/api/tests/by-code/{code}/start", ids[0]).json()["attempt"]
    assert a1["started_at"] == a2["started_at"]
    from datetime import datetime
    dur = datetime.fromisoformat(a1["expires_at"]) - datetime.fromisoformat(a1["started_at"])
    assert dur == timedelta(minutes=60)
    again = api("GET", f"/api/tests/by-code/{code}", ids[0]).json()
    assert again["attempt"]["expires_at"] == a1["expires_at"] and again["questions"] is not None and not again["needs_start"]
    # Har o'quvchining taymeri alohida
    b = api("POST", f"/api/tests/by-code/{code}/start", ids[1]).json()["attempt"]
    assert b["started_at"] != "" and b["expires_at"] != a1["expires_at"]
    # Vaqt tugagan (boshlanishini 2 soat orqaga suramiz) — yuborish rad etiladi, qayta boshlab bo'lmaydi
    ref = db().collection("tests").document(t["id"]).collection("attempts").document(str(ids[1]))
    old = repo.now() - timedelta(hours=2)
    ref.update({"started_at": old, "expires_at": old + timedelta(minutes=60)})
    r = api("POST", f"/api/tests/by-code/{code}/submit", ids[1], json={"answers": {"1": "a"}})
    assert r.status_code == 400 and "Vaqt tugadi" in r.json()["detail"]
    feed(env, msg_update(ids[1], f"{code}*ab"))
    assert "Vaqt tugadi" in s.last(ids[1])                                   # botdan ham aylanib o'tib bo'lmaydi
    # 1 urinishli testda vaqti tugagan «Boshlash» urinishni sarflaydi — qayta boshlab bo'lmaydi, lekin sababi aytiladi
    g2 = api("GET", f"/api/tests/by-code/{code}", ids[1]).json()
    assert not g2["access"]["ok"] and g2["access"]["code"] == "attempts_used"
    assert api("POST", f"/api/tests/by-code/{code}/start", ids[1]).status_code == 409
    # Vaqtida yuborgan — qabul, startedAt saqlanadi
    ok = api("POST", f"/api/tests/by-code/{code}/submit", ids[0], json={"answers": {"1": "a", "2": "b"}})
    assert ok.status_code == 200 and run(repo.get_submission(repo.submission_id(t["id"], ids[0])))["started_at"] is not None


def test_expired_start_consumes_one_attempt(env, api):
    """2 urinishli test: 1-«Boshlash» vaqti tugab topshirilmasa — 1 urinish sarflangan, 2-urinish beriladi;
    u ham tugasa — hammasi sarflangan; natija 2-urinish raqami bilan yoziladi."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.db.client import db
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    t = run(create_test(from_quick_key("Ikki urinish", {1: "a", 2: "b", 3: "c", 4: "d"}), owner_id=ADMIN, group_id=None,
                        options={"max_attempts": 2}))
    code, tid, uid = t["code"], t["id"], 7101
    register(env, uid, "Vaqtsiz Bola")
    ref = db().collection("tests").document(tid).collection("attempts").document(str(uid))

    def expire():
        old = repo.now() - timedelta(hours=2)
        ref.update({"started_at": old, "expires_at": old + timedelta(minutes=60)})

    assert api("POST", f"/api/tests/by-code/{code}/start", uid).json()["attempt"]
    expire()
    g = api("GET", f"/api/tests/by-code/{code}", uid).json()
    assert g["access"]["ok"] and g["needs_start"] and g["expired_before"] and g["retake"]["used"] == 1
    assert api("POST", f"/api/tests/by-code/{code}/submit", uid, json={"answers": {"1": "a"}}).status_code == 400
    res = api("GET", f"/api/tests/{tid}/results", ADMIN).json()
    assert [(u["name"], u["no"], u["expired"]) for u in res["unfinished"]] == [("Vaqtsiz Bola", 1, True)]
    a2 = api("POST", f"/api/tests/by-code/{code}/start", uid).json()["attempt"]
    assert ref.get().to_dict()["no"] == 2 and a2
    ok = api("POST", f"/api/tests/by-code/{code}/submit", uid, json={"answers": {"1": "a", "2": "b"}})
    assert ok.status_code == 200 and ok.json()["submission"]["attempt_no"] == 2 and ok.json()["submission"]["attempts_left"] == 0
    assert api("POST", f"/api/tests/by-code/{code}/start", uid).status_code == 409
    assert api("GET", f"/api/tests/{tid}/results", ADMIN).json()["unfinished"] == []
    # ustoz: o'quvchining barcha urinishlari (tugagan + topshirilgan), reytingda eng yaxshisi + urinishlar soni
    at = api("GET", f"/api/tests/{tid}/students/{uid}/attempts", ADMIN).json()
    assert [(a["no"], a["state"]) for a in at["attempts"]] == [(1, "lapsed"), (2, "done")] and at["attempts"][1]["best"]
    assert at["attempts"][1]["answers"] == {"1": "a", "2": "b"} and at["student"]["id"] == uid
    row = api("GET", f"/api/tests/{tid}/results", ADMIN).json()["ranking"][0]
    assert row["attempts"] == 2 and "duration_s" in row
    assert api("GET", f"/api/tests/{tid}/students/{uid}/attempts", STUDENT).status_code in (403, 404)


def test_students_list_for_teacher(env, api):
    from src.db import repo
    run = asyncio.run
    g1, g2 = run(repo.create_group(ADMIN, "Royxat A")), run(repo.create_group(ADMIN, "Royxat B"))
    for gid in (g1["id"], g2["id"]):
        register(env, 7301, "Qaytalanuvchi Bola"); run(repo.add_member(gid, 7301, "Qaytalanuvchi Bola"))
    r = api("GET", "/api/students", ADMIN).json()["students"]
    me = [x for x in r if x["id"] == 7301]
    assert len(me) == 1 and sorted(me[0]["groups"]) == ["Royxat A", "Royxat B"]
    assert api("GET", "/api/students", STUDENT).status_code == 403


def test_mcp_claude_connector(env, api):
    """Claude (MCP): ustoz havolasi bilan test yaratadi va guruhga yuboradi; begona/noto'g'ri havola — 404."""
    from fastapi.testclient import TestClient
    from src.db import repo
    from src.main import app
    _, _, s = env
    run = asyncio.run
    c = TestClient(app)
    token = run(repo.set_mcp_token(ADMIN, True))
    url = f"/api/mcp/{token}"
    rpc = lambda method, params=None, i=1: c.post(url, json={"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}})  # noqa: E731
    assert c.post("/api/mcp/" + "x" * 30, json={}).status_code == 404 and c.get(url).status_code == 405
    ini = rpc("initialize", {"protocolVersion": "2025-06-18"}).json()["result"]
    assert ini["protocolVersion"] == "2025-06-18" and "tools" in ini["capabilities"]
    assert c.post(url, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    names = [t["name"] for t in rpc("tools/list").json()["result"]["tools"]]
    assert names == ["list_groups", "create_test", "list_tests", "get_results"]
    g = run(repo.create_group(ADMIN, "Claude guruhi"))
    register(env, 7401, "Claude O'quvchi"); run(repo.add_member(g["id"], 7401, "Claude O'quvchi"))
    assert "Claude guruhi" in rpc("tools/call", {"name": "list_groups"}).json()["result"]["content"][0]["text"]
    q = [{"type": "choice", "text": "$2+2$ nechaga teng?", "options": {"A": "3", "B": "4"}, "answer": "B"},
         {"type": "open", "text": "$3 \\times 3$", "answer": ["9"]}]
    s.clear()
    r = rpc("tools/call", {"name": "create_test", "arguments": {"title": "Claude testi", "group": "claude guruhi", "questions": q,
                                                                "deadline": "01.01.2099 18:00", "max_attempts": 2}}).json()["result"]
    assert not r["isError"] and "kod" in r["content"][0]["text"] and "1/1" in r["content"][0]["text"]
    assert "Claude testi" in s.alltext(7401) and "Kod:" in s.alltext(7401)           # o'quvchiga Telegram xabari bordi
    bad = rpc("tools/call", {"name": "create_test", "arguments": {"title": "X", "group": "Yo'q guruh", "questions": q}}).json()["result"]
    assert bad["isError"] and "topilmadi" in bad["content"][0]["text"]
    bad2 = rpc("tools/call", {"name": "create_test", "arguments": {"title": "X", "questions": [{"type": "choice", "text": "a"}]}}).json()["result"]
    assert bad2["isError"]
    code = int(__import__("re").search(r"kod (\d+)", r["content"][0]["text"]).group(1))
    assert "Claude testi" in rpc("tools/call", {"name": "list_tests"}).json()["result"]["content"][0]["text"]
    assert "Yechmaganlar" in rpc("tools/call", {"name": "get_results", "arguments": {"code": code}}).json()["result"]["content"][0]["text"]
    # oddiy o'quvchi havolasi ishlamaydi; yangi havola eskisini bekor qiladi
    stu_tok = run(repo.set_mcp_token(7401, True))
    assert c.post(f"/api/mcp/{stu_tok}", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 404
    run(repo.set_mcp_token(ADMIN, True))
    assert c.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 404


def test_real_name_required(env, api):
    """Ro'yxatdan o'tishda o'ydirma ism («Nega yozish kerak», bitta so'z, raqam) rad etiladi; haqiqiy ism qabul qilinadi."""
    from src.core.names import name_problem
    from src.db import repo
    _, _, s = env
    uid = 7501
    feed(env, msg_update(uid, "/start"))
    for bad in ("Nega yozish kerak", "Ali", "Ali123 Valiyev", "salom dostlar", "???"):
        s.clear(); feed(env, msg_update(uid, bad))
        assert "Haqiqiy ism-familiyangizni" in s.last(uid) or "matn" in s.last(uid), bad
        assert asyncio.run(repo.get_user(uid)) is None or not asyncio.run(repo.get_user(uid)).get("full_name")
    s.clear(); feed(env, msg_update(uid, "Karimov Sardor"))
    assert asyncio.run(repo.get_user(uid))["full_name"] == "Karimov Sardor"
    assert all(name_problem(n) is None for n in ("Karimov Aziz", "G'ulom Ro'ziyev", "Азиз Каримов", "Kim Anna"))
    assert name_problem("Nega yozish kerak") == "junk" and name_problem("Ali") and name_problem("Bilmayman") == "words" and name_problem("Ali Ali") == "format"
    # o'zgartirishda ham shu qoida
    feed(env, msg_update(uid, "⚙️ Sozlamalar"))


def test_teacher_renames_student(env, api):
    from src.db import repo
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Ism tuzatish"))
    register(env, 7701, "Eski Ismli"); run(repo.add_member(g["id"], 7701, "Eski Ismli"))
    r = api("PUT", "/api/students/7701/name", ADMIN, json={"name": "  Yangi   Ismli "})
    assert r.status_code == 200 and r.json()["name"] == "Yangi Ismli"
    assert run(repo.get_user(7701))["full_name"] == "Yangi Ismli"
    assert run(repo.get_group(g["id"]))["members"]["7701"]["name"] == "Yangi Ismli"
    assert api("PUT", "/api/students/7701/name", ADMIN, json={"name": "Nega yozish kerak"}).status_code == 422
    assert api("PUT", "/api/students/7701/name", ADMIN, json={"name": "Ali"}).status_code == 422
    assert api("PUT", "/api/students/7701/name", STUDENT, json={"name": "Yangi Ismli"}).status_code == 403
    me = api("PUT", "/api/me/name", 7701, json={"name": "O'zi Tuzatdi"})              # o'quvchi o'z ismini o'zi o'zgartiradi
    assert me.status_code == 200 and run(repo.get_user(7701))["full_name"] == "O'zi Tuzatdi"
    assert api("PUT", "/api/me/name", 7701, json={"name": "salom"}).status_code == 422


def test_expired_tests_auto_close(env, api):
    """Muddati o'tgan testlar o'zi yakunlanadi: oddiy — darhol; kechikib topshirishga ruxsatli — 24 soatdan keyin;
    5 kundan eski — jimgina; muddati o'tmagani tegilmaydi. Natija xabari o'quvchilarga boradi."""
    from datetime import timedelta
    from src.bot.loader import bot_session
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.deadlines import close_expired_tests
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Avto yakunlash"))
    register(env, 7901, "Avto Yakun"); run(repo.add_member(g["id"], 7901, "Avto Yakun"))
    now = repo.now()

    def mk(title, dl, **opt):
        t = run(create_test(from_quick_key(title, {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"], options=opt))
        run(repo.update_test(t["id"], {"deadline": dl, "missed_notified": True}))
        return t
    plain = mk("Oddiy muddat", now - timedelta(hours=1))
    api("POST", f"/api/tests/by-code/{plain['code']}/start", 7901)
    # (muddat o'tgach yechish qabul qilinmaydi — natijani to'g'ridan-to'g'ri yozamiz)
    run(repo.create_submission({"test_id": plain["id"], "test_code": plain["code"], "test_title": "Oddiy muddat", "group_id": g["id"],
                                "owner_id": ADMIN, "student_id": 7901, "student_name": "Avto Yakun", "answers": {"1": "a"}, "wrong": [2],
                                "correct": 1, "total": 2, "bonus": 0, "percent": 50.0, "source": "webapp", "submitted_at": now}))
    late_new = mk("Kechikish yangi", now - timedelta(hours=2), accept_late=True)
    late_old = mk("Kechikish eski", now - timedelta(hours=30), accept_late=True)
    ancient = mk("Juda eski", now - timedelta(days=8))
    future = mk("Hali ochiq", now + timedelta(days=1))
    s.clear()
    async def go():
        async with bot_session() as b:
            return await close_expired_tests(b)
    done = run(go())
    st = lambda t: run(repo.get_test(t["id"]))["status"]  # noqa: E731
    assert sorted(done) == sorted([plain["code"], late_old["code"], ancient["code"]])
    assert st(plain) == "finished" and st(late_old) == "finished" and st(ancient) == "finished"
    assert st(late_new) == "active" and st(future) == "active"
    assert "Test yakunlandi" in s.alltext(7901) and "Oddiy muddat" in s.alltext(7901)
    assert "Juda eski" not in s.alltext(7901)                                   # eski test uchun xabar yuborilmaydi
    assert run(go()) == []                                                       # qayta ishga tushirish hech narsani takrorlamaydi


def test_cross_tenant_isolation(env, api):
    """Bir ustoz boshqa ustozning guruhi, testi, o'quvchisi va natijalariga TEGA OLMAYDI (IDOR yo'q)."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "Begona guruh"))
    sid = 8001
    register(env, sid, "Himoyalangan Bola"); run(repo.add_member(g["id"], sid, "Himoyalangan Bola"))
    t = run(create_test(from_quick_key("Himoyalangan test", {1: "a", 2: "b"}), owner_id=TEACHER, group_id=g["id"]))
    api("POST", f"/api/tests/by-code/{t['code']}/start", sid)
    api("POST", f"/api/tests/by-code/{t['code']}/submit", sid, json={"answers": {"1": "a", "2": "b"}})
    subid = repo.submission_id(t["id"], sid)
    attackers = [TEACHER2, STUDENT, OUTSIDER]
    calls = [
        ("GET", f"/api/groups/{g['id']}/matrix", None), ("POST", f"/api/groups/{g['id']}/export?fmt=csv", None),
        ("DELETE", f"/api/groups/{g['id']}/members/{sid}", None), ("DELETE", f"/api/groups/{g['id']}", None),
        ("GET", f"/api/students/{sid}", None), ("GET", f"/api/students/{sid}/tests/{t['id']}", None),
        ("PUT", f"/api/students/{sid}/name", {"name": "Buzilgan Ism"}), ("POST", f"/api/submissions/{subid}/bonus", {"delta": 5}),
        ("PATCH", f"/api/tests/{t['id']}", {"title": "Buzilgan"}), ("POST", f"/api/tests/{t['id']}/finish", None),
        ("POST", f"/api/tests/{t['id']}/broadcast", None), ("POST", f"/api/tests/{t['id']}/report", None),
        ("POST", f"/api/tests/{t['id']}/resend-results", None), ("GET", f"/api/tests/{t['id']}/results", None),
        ("GET", f"/api/tests/{t['id']}/students/{sid}/attempts", None), ("GET", f"/api/tests/{t['id']}/ranking", None),
    ]
    for who in attackers:
        for method, url, body in calls:
            r = api(method, url, who, json=body) if body is not None else api(method, url, who)
            assert r.status_code in (403, 404), f"{who} {method} {url} → {r.status_code}"
    # hech narsa o'zgarmagan
    assert run(repo.get_test(t["id"]))["status"] == "active" and run(repo.get_test(t["id"]))["title"] == "Himoyalangan test"
    assert run(repo.get_user(sid))["full_name"] == "Himoyalangan Bola" and str(sid) in run(repo.get_group(g["id"]))["members"]
    assert (run(repo.get_submission(subid)) or {}).get("bonus", 0) == 0


def test_hardening_limits(env, api):
    """Ulkan so'rov tanasi rad etiladi; noto'g'ri initData 401; MCP havolasi 90 kundan keyin o'zi bekor bo'ladi."""
    from datetime import timedelta
    from fastapi.testclient import TestClient
    from src.db import repo
    from src.db.client import db
    from src.main import app
    c = TestClient(app)
    big = c.post("/api/tests/import", content=b"x" * 2_500_000, headers={"Content-Type": "application/json", "X-Telegram-Init-Data": ""})
    assert big.status_code == 413
    assert c.get("/api/me", headers={"X-Telegram-Init-Data": "auth_date=abc&hash=" + "0" * 64}).status_code == 401
    token = asyncio.run(repo.set_mcp_token(ADMIN, True))
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    assert c.post(f"/api/mcp/{token}", json=ping).status_code == 200
    db().collection("users").document(str(ADMIN)).update({"mcp_created": repo.now() - timedelta(days=91)})
    assert c.post(f"/api/mcp/{token}", json=ping).status_code == 404


def test_late_window_and_close_time(env, api):
    """Muddat (ogohlantirish) ≠ yopilish: kechikishga ruxsatli testda muddatdan keyin qabul qilish ochiq, close_at'dan keyin yopiq."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.submission_flow import close_at
    from src.services.test_flow import create_test
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Kechikish oynasi"))
    u = 7961
    register(env, u, "Kechikkan Bola"); run(repo.add_member(g["id"], u, "Kechikkan Bola"))
    now = repo.now()
    t = run(create_test(from_quick_key("Oyna testi", {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"], options={"accept_late": True}))
    run(repo.update_test(t["id"], {"deadline": now - timedelta(hours=1)}))
    tt = run(repo.get_test(t["id"]))
    assert abs((close_at(tt) - (tt["deadline"] + timedelta(hours=4))).total_seconds()) < 1          # standart: muddat + 4 soat
    assert api("POST", f"/api/tests/by-code/{t['code']}/start", u).status_code == 200                # muddatdan keyin ham qabul qilinadi
    run(repo.update_test(t["id"], {"late_until": now - timedelta(minutes=10)}))                      # ustoz bergan oyna 10 daqiqa oldin tugagan
    r = api("POST", f"/api/tests/by-code/{t['code']}/start", u)
    assert r.status_code == 400 and "yopilgan" in r.json()["detail"]
    run(repo.update_test(t["id"], {"deadline": now - timedelta(hours=6), "late_until": now - timedelta(hours=7)}))   # oyna muddatdan OLDIN — e'tiborsiz: muddat+4 soat (ham o'tgan)
    assert api("POST", f"/api/tests/by-code/{t['code']}/start", u).status_code == 400
    # ustoz yopilish vaqtini o'zi belgilaydi
    p = api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"late_until": (now - timedelta(hours=7)).isoformat()})
    assert p.status_code == 400                                                                      # muddatdan oldin bo'lishi mumkin emas
    ok = api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"late_until": (now + timedelta(hours=1)).isoformat()})
    assert ok.status_code == 200 and ok.json()["test"]["close_at"] is not None
    assert api("POST", f"/api/tests/by-code/{t['code']}/start", u).status_code == 200


def test_deadline_reminders(env, api):
    """Muddatiga 3 soat / 1 soat qolganda faqat topshirmaganlarga «Hozir ishlash» tugmali eslatma; takrorlanmaydi; kech yaratilgan test uchun o'tkazib yuboriladi."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.deadlines import process_reminders
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Eslatma guruhi"))
    done, todo = 7971, 7972
    for u, nm in ((done, "Topshirgan Eslatma"), (todo, "Topshirmagan Eslatma")):
        register(env, u, nm); run(repo.add_member(g["id"], u, nm))
    now = repo.now()

    def mk(title, left_h, created_ago_h):
        t = run(create_test(from_quick_key(title, {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"],
                            deadline=now + timedelta(hours=left_h)))
        run(repo.update_test(t["id"], {"created_at": now - timedelta(hours=created_ago_h), "missed_notified": True}))
        return t
    t3 = mk("Uch soatlik", 2.5, 24)
    api("POST", f"/api/tests/by-code/{t3['code']}/start", done)
    api("POST", f"/api/tests/by-code/{t3['code']}/submit", done, json={"answers": {"1": "a", "2": "b"}})
    t1 = mk("Bir soatlik", 0.7, 24)
    late_created = mk("Kech yaratilgan", 2.0, 0.1)          # 3 soatlik bosqich vaqtidan keyin yaratilgan
    far = mk("Uzoq muddat", 10, 24)
    s.clear()
    res = run(process_reminders(force=True))
    txt = s.alltext(todo)
    assert "Uch soatlik" in txt and "Bir soatlik" in txt and "Uzoq muddat" not in txt and "Kech yaratilgan" not in txt
    assert "Uch soatlik" not in s.alltext(done) and "Bir soatlik" in s.alltext(done) and res["reminded"] == 3   # topshirgan 3 soatlikni olmaydi
    assert "hali topshirmagansiz" in txt and "qoldi" in txt
    s.clear()
    assert run(process_reminders(force=True))["reminded"] == 0                    # qayta yuborilmaydi
    # 1 soatlik bosqich yuborilganda 3 soatlik ham belgilanadi (kech «uyg'ongan» bot ikki marta yozmaydi)
    assert run(repo.get_test(t1["id"])).get("remind_3h") and run(repo.get_test(t1["id"])).get("remind_1h")


def test_copy_test_to_another_group(env, api):
    """Testni boshqa guruhga bir bosishda berish: yangi kod, bir xil savollar/kalit, alohida natijalar, guruhga xabar; begona ustoz qila olmaydi."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g1, g2 = run(repo.create_group(ADMIN, "Nusxa A")), run(repo.create_group(ADMIN, "Nusxa B"))
    stu = 8101
    register(env, stu, "Nusxa Oquvchi"); run(repo.add_member(g2["id"], stu, "Nusxa Oquvchi"))
    t = run(create_test(from_quick_key("Asl test", {1: "a", 2: "b", 3: "c"}), owner_id=ADMIN, group_id=g1["id"], options={"max_attempts": 2}))
    dl = (repo.now() + timedelta(days=2)).isoformat()
    assert api("POST", f"/api/tests/{t['id']}/copy", TEACHER2, json={"group_id": g2["id"]}).status_code in (403, 404)
    assert api("POST", f"/api/tests/{t['id']}/copy", ADMIN, json={"group_id": g1["id"]}).status_code == 400      # o'sha guruhga qayta berib bo'lmaydi
    s.clear()
    r = api("POST", f"/api/tests/{t['id']}/copy", ADMIN, json={"group_id": g2["id"], "deadline": dl})
    assert r.status_code == 200 and r.json()["notified"]["total"] == 1
    new = r.json()["test"]
    assert new["id"] != t["id"] and new["code"] != t["code"] and new["title"] == "Asl test" and new["max_attempts"] == 2 and new["group_id"] == g2["id"]
    assert run(repo.get_key(new["id"])) == run(repo.get_key(t["id"])) and run(repo.get_test(new["id"]))["stats"]["submissions"] == 0
    assert "Asl test" in s.alltext(stu) and str(new["code"]) in s.alltext(stu)
    assert new["id"] in run(repo.get_group(g2["id"]))["test_ids"] and new["id"] not in run(repo.get_group(g1["id"]))["test_ids"]


def test_progress_risk_streak_and_weekly_digest(env, api):
    """Xavfdagi o'quvchilar (ketma-ket 2+ bajarmagan), streak, oylik reyting va ustozga haftalik xulosa."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.progress import process_weekly_digest
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Taraqqiyot guruhi"))
    good, bad = 8201, 8202
    for u, nm in ((good, "Yaxshi Oquvchi"), (bad, "Xavfdagi Oquvchi")):
        register(env, u, nm); run(repo.add_member(g["id"], u, nm))
    from google.cloud.firestore_v1.field_path import FieldPath
    from src.db.client import db
    now = repo.now()
    old = now - timedelta(days=20)
    db().collection("groups").document(g["id"]).update({FieldPath("members", str(u), "joined_at").to_api_repr(): old for u in (good, bad)})
    tests = []
    for i, days in enumerate((3, 2, 1)):
        t = run(create_test(from_quick_key(f"Vazifa {i + 1}", {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"]))
        run(repo.update_test(t["id"], {"deadline": now - timedelta(days=days), "created_at": now - timedelta(days=days + 1), "missed_notified": True}))
        tests.append(t)

    def submit(t, uid, nm, pct, late=False):
        run(repo.create_submission({"test_id": t["id"], "test_code": t["code"], "test_title": t["title"], "group_id": g["id"], "owner_id": ADMIN,
                                    "student_id": uid, "student_name": nm, "answers": {"1": "a"}, "wrong": [], "correct": 2, "total": 2,
                                    "bonus": 0, "percent": pct, "source": "webapp", "submitted_at": now - timedelta(days=1), "is_late": late}))
    for t in tests:
        submit(t, good, "Yaxshi Oquvchi", 100.0)
    submit(tests[0], bad, "Xavfdagi Oquvchi", 50.0)                      # keyingi ikkitasini bajarmagan → xavfda
    r = api("GET", f"/api/groups/{g['id']}/progress", ADMIN).json()
    assert [(x["name"], x["missed"]) for x in r["at_risk"]] == [("Xavfdagi Oquvchi", 2)] and r["week"]["tests"] >= 2
    assert api("GET", f"/api/groups/{g['id']}/progress", STUDENT).status_code == 403
    mine = [x for x in api("GET", "/api/my/progress", good).json()["groups"] if x["id"] == g["id"]][0]
    assert mine["streak"] == 3 and mine["place"] == 1 and any("🔥" in b for b in mine["badges"]) and any("100%" in b for b in mine["badges"])
    assert [x["id"] for x in api("GET", "/api/my/progress", bad).json()["groups"] if x["id"] == g["id"]][0] == g["id"]
    # haftalik xulosa ustozga: xavfdagi ko'rsatiladi, haftasiga 1 marta
    s.clear()
    assert run(process_weekly_digest(force=True)) >= 1
    txt = s.alltext(ADMIN)
    assert "Haftalik xulosa" in txt and "Xavfdagi Oquvchi" in txt and "Xavfda" in txt
    s.clear()
    assert run(process_weekly_digest(force=True)) == 0 and s.alltext(ADMIN) == ""


def test_final_ranking_for_students(env, api):
    """Test yakunlanganda o'quvchi: eng yaxshi natijasi + o'rni + butun guruh reytingi; reyting tartibi (urinish → vaqt);
    ilovada to'liq natijalar; ustoz qayta yuborishi."""
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test, finish_test
    from src.bot.loader import bot_session
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Yakuniy reyting"))
    kid, other, outsider, lazy = 7801, 7802, 7803, 7804
    for u, nm in ((kid, "Bola Birinchi"), (other, "Bola Ikkinchi"), (lazy, "Dangasa Bola")):
        register(env, u, nm); run(repo.add_member(g["id"], u, nm))
    register(env, outsider, "Begona Bola")
    t = run(create_test(from_quick_key("Yakunlangan vazifa", {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"], options={"max_attempts": 2}))
    # kid 1-urinishda 100%; other 2-urinishda 100% → kid yuqorida
    api("POST", f"/api/tests/by-code/{t['code']}/start", kid)
    assert api("POST", f"/api/tests/by-code/{t['code']}/submit", kid, json={"answers": {"1": "a", "2": "b"}}).status_code == 200
    api("POST", f"/api/tests/by-code/{t['code']}/start", other)
    api("POST", f"/api/tests/by-code/{t['code']}/submit", other, json={"answers": {"1": "c", "2": "c"}})
    api("POST", f"/api/tests/by-code/{t['code']}/start", other)
    assert api("POST", f"/api/tests/by-code/{t['code']}/submit", other, json={"answers": {"1": "a", "2": "b"}}).status_code == 200
    res = api("GET", f"/api/tests/{t['id']}/results", ADMIN).json()["ranking"]
    assert [r["student_id"] for r in res] == [kid, other] and [r["place"] for r in res] == [1, 2]
    assert api("GET", f"/api/tests/{t['id']}/ranking", kid).status_code == 404            # test hali yakunlanmagan
    s.clear()
    async def fin():
        async with bot_session() as b:
            return await finish_test(b, await repo.get_test(t["id"]))
    run(fin())
    txt = s.alltext(other)
    assert "Test yakunlandi" in txt and "Guruh natijalari" in txt and "2 urinish" in txt and "O'rningiz: <b>2</b> / 2" in txt
    assert "Bola B." in s.alltext(kid) and "▶" in s.alltext(kid)                           # o'zi ajratilgan, boshqalar qisqartirilgan
    # topshirmagan: qizil «BAJARMADINGIZ»; topshirganlarda ham «Bajarmaganlar» ro'yxati
    assert "SIZ BU TESTNI BAJARMADINGIZ" in s.alltext(lazy) and "▶ Dangasa B. — BAJARMADI" in s.alltext(lazy)
    assert "BAJARMAGANLAR (1)" in s.alltext(kid) and "Dangasa B. — BAJARMADI" in s.alltext(kid)
    # ilovada to'liq natijalar: guruh a'zosi ko'radi, begona ko'rmaydi
    rk = api("GET", f"/api/tests/{t['id']}/ranking", kid).json()
    assert rk["n"] == 2 and [r["me"] for r in rk["ranking"]] == [True, False] and rk["ranking"][1]["attempts"] == 2
    assert [x["name"] for x in rk["non_solvers"]] == ["Dangasa Bola"]
    assert api("GET", f"/api/tests/{t['id']}/ranking", lazy).json()["non_solvers"][0]["me"] is True
    assert api("GET", f"/api/tests/{t['id']}/ranking", outsider).status_code == 403
    # ustoz qayta yuboradi
    s.clear()
    r = api("POST", f"/api/tests/{t['id']}/resend-results", ADMIN)
    assert r.status_code == 200 and r.json()["sent"] == 3 and "Guruh natijalari" in s.alltext(kid)
    assert api("POST", f"/api/tests/{t['id']}/resend-results", ADMIN).status_code == 429
    assert api("POST", f"/api/tests/{t['id']}/resend-results", kid).status_code == 403


def test_ai_prompts(env, api):
    from src.core.test_draft import AI_PROMPTS
    p = api("GET", "/api/me", ADMIN).json()["ai_prompts"]
    assert set(p) == {"abc", "full"} and p == AI_PROMPTS
    assert "VARIANTLI" in p["abc"] and '"type": "choice"' in p["abc"] and '"type": "open"' not in p["abc"].split("Umumiy")[0].split("JSON formati")[1]
    assert "YOZILADIGAN" in p["full"] and '"type": "open"' in p["full"] and '"type": "choice"' not in p["full"]
    assert api("GET", "/api/me", STUDENT).json()["ai_prompts"] is None


def test_retake_attempts(env, api):
    """Ustoz 1–3 urinish belgilaydi; eng yaxshi natija hisobga olinadi; limitdan keyin yopiladi."""
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(ADMIN, "Urinish guruhi"))
    sid = 91
    register(env, sid, "Urinish Oquvchi")
    run(repo.add_member(g["id"], sid, "Urinish Oquvchi"))
    # limit 1..3 ga qisqartiriladi
    t = run(create_test(from_quick_key("Qayta test", {1: "a", 2: "b", 3: "c", 4: "d"}), owner_id=ADMIN, group_id=g["id"],
                        options={"max_attempts": 9}))
    assert t["max_attempts"] == 3
    t = run(create_test(from_quick_key("Qayta test", {1: "a", 2: "b", 3: "c", 4: "d"}), owner_id=ADMIN, group_id=g["id"],
                        options={"max_attempts": 2}))
    code = t["code"]
    assert api("GET", f"/api/tests/by-code/{code}", sid).json()["test"]["max_attempts"] == 2
    # 1-urinish: 50%
    r = web_submit(api, code, sid, {"answers": {"1": "a", "2": "b"}}).json()["submission"]
    assert r["percent"] == 50.0 and r["attempt_no"] == 1 and r["max_attempts"] == 2 and r["attempts_left"] == 1
    assert "Urinish: <b>1/2</b>" in s.alltext(sid) and "Yana <b>1 ta</b>" in s.alltext(sid)
    g1 = api("GET", f"/api/tests/by-code/{code}", sid).json()
    assert g1["submission"] and g1["retake"] == {"allowed": True, "used": 1, "max": 2} and g1["needs_start"] is True
    # Boshlamasdan 2-urinishni yuborib bo'lmaydi (eski «Boshlash» yozuvi hisobga olinmaydi)
    bad = api("POST", f"/api/tests/by-code/{code}/submit", sid, json={"answers": {"1": "a"}})
    assert bad.status_code == 400 and "boshlang" in bad.json()["detail"]
    # 2-urinish: 100% — yaxshilandi
    r2 = web_submit(api, code, sid, {"answers": {"1": "a", "2": "b", "3": "c", "4": "d"}}).json()["submission"]
    assert r2["percent"] == 100.0 and r2["attempt_no"] == 2 and r2["attempts_left"] == 0
    sub = run(repo.get_submission(repo.submission_id(t["id"], sid)))
    assert sub["percent"] == 100.0 and sub["attempts_used"] == 2 and [h["percent"] for h in sub["history"]] == [50.0, 100.0]
    tt = run(repo.get_test(t["id"]))
    assert tt["stats"]["submissions"] == 1 and tt["stats"]["sum_percent"] == 100.0      # bitta o'quvchi, eng yaxshi natija
    assert "qayta yechdi" in s.alltext(ADMIN)
    # Limit tugadi
    assert api("POST", f"/api/tests/by-code/{code}/start", sid).status_code == 409
    gl = api("GET", f"/api/tests/by-code/{code}", sid).json()
    assert gl["access"]["ok"] is False and gl["retake"]["allowed"] is False
    feed(env, msg_update(sid, f"{code}*abcd"))
    assert "allaqachon yechgansiz" in s.last(sid)
    # Ustoz limitni oshiradi → yana bitta urinish
    assert api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"max_attempts": 3}).json()["test"]["max_attempts"] == 3
    r3 = web_submit(api, code, sid, {"answers": {"1": "d"}}).json()["submission"]
    assert r3["attempt_no"] == 3 and r3["best_percent"] == 100.0
    sub = run(repo.get_submission(repo.submission_id(t["id"], sid)))
    assert sub["percent"] == 100.0 and sub["attempts_used"] == 3                       # past natija eng yaxshini buzmaydi
    assert api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"max_attempts": 4}).status_code == 422


def test_missed_deadline_warning(env, api):
    """Muddat o'tdi: topshirmagan a'zolarga qat'iy ogohlantirish (1 marta), ustozga ro'yxat; topshirgan va keyin qo'shilgan — yo'q."""
    from datetime import timedelta
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.deadlines import process_missed_deadlines
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "Muddat guruhi"))
    a, b, c = 101, 102, 103
    for uid, nm in ((a, "Topshirgan Oquvchi"), (b, "Topshirmagan Oquvchi"), (c, "Kech Qoshilgan")):
        register(env, uid, nm)
    for uid, nm in ((a, "Topshirgan Oquvchi"), (b, "Topshirmagan Oquvchi")):
        run(repo.add_member(g["id"], uid, nm))
    t = run(create_test(from_quick_key("Muddatli vazifa", {1: "a", 2: "b"}), owner_id=TEACHER, group_id=g["id"],
                        deadline=repo.now() + timedelta(days=1)))
    feed(env, msg_update(a, f"{t['code']}*ab"))                      # a — o'z vaqtida topshirdi
    from google.cloud.firestore_v1.field_path import FieldPath
    from src.db.client import db
    old = repo.now() - timedelta(hours=1)                            # a va b muddatdan oldin qo'shilgan edi
    db().collection("groups").document(g["id"]).update({FieldPath("members", str(u), "joined_at").to_api_repr(): old for u in (a, b)})
    run(repo.update_test(t["id"], {"deadline": repo.now() - timedelta(minutes=5)}))
    run(repo.add_member(g["id"], c, "Kech Qoshilgan"))               # muddatdan KEYIN qo'shildi
    s.clear()
    res = run(process_missed_deadlines(force=True))
    assert res["tests"] >= 1 and res["warned"] >= 1
    assert "MUDDAT O'TDI" in s.alltext(b) and "Muddatli vazifa" in s.alltext(b)
    assert "MUDDAT O'TDI" not in s.alltext(a) and "MUDDAT O'TDI" not in s.alltext(c)
    # Topshirgan ham xabar oladi: o'rni + kim bajarmagan; topshirmagan — «bajarmadi» + hamma bajarmaganlar ro'yxati
    assert "Muddat tugadi" in s.alltext(a) and "O'rningiz: <b>1</b> / 1" in s.alltext(a) and "Topshirmagan O." in s.alltext(a) and "bajarmadi" in s.alltext(a)
    assert "MUDDAT O'TDI" in s.alltext(b) and "Topshirgan O." not in s.alltext(b) and "Bajarmaganlar" not in s.alltext(b)   # topshirmaganga ro'yxat kerak emas
    assert s.alltext(c) == "" or "Muddat" not in s.alltext(c)                  # muddatdan keyin qo'shilgan o'quvchiga yuborilmaydi
    assert "Topshirmagan Oquvchi" in s.alltext(TEACHER) and "1/3" in s.alltext(TEACHER)
    # Ikkinchi marta yuborilmaydi
    s.clear()
    assert run(process_missed_deadlines(force=True)) == {"tests": 0, "warned": 0}
    assert s.alltext(b) == ""
    # Ustoz muddatni uzaytirsa — belgi tozalanadi (yangi muddat o'tganda yana ogohlantiriladi)
    fut = (repo.now() + timedelta(days=2)).isoformat()
    api("PATCH", f"/api/tests/{t['id']}", TEACHER, json={"deadline": fut})
    assert run(repo.get_test(t["id"]))["missed_notified"] is False


def test_pdf_report(env, api):
    """Reyting PDF hisoboti: faqat test egasi/super-admin; bot orqali hujjat sifatida yuboriladi."""
    from src.db import repo
    from src.services.report_flow import build_pdf
    _, _, s = env
    run = asyncio.run
    t = run(repo.list_owner_tests(TEACHER))[0]
    data, name = run(build_pdf(t))
    assert data[:5] == b"%PDF-" and name.endswith("_natijalar.pdf") and len(data) > 5000
    s.clear()
    r = api("POST", f"/api/tests/{t['id']}/report", TEACHER)
    assert r.status_code == 200 and r.json()["ok"]
    docs = [c for c in s.calls if c["method"] == "SendDocument" and c["chat_id"] == TEACHER]
    assert len(docs) == 1 and docs[0]["document"].filename == name and "natijalar hisoboti" in docs[0]["caption"]
    assert api("POST", f"/api/tests/{t['id']}/report", TEACHER2).status_code == 404     # begona ustoz
    assert api("POST", f"/api/tests/{t['id']}/report", STUDENT).status_code == 403
    feed(env, cb_update(TEACHER, f"t:pdf:{t['id']}:0"))
    assert any(c["method"] == "SendDocument" for c in s.calls[-3:])


def test_delete_group_and_kick_member(env, api):
    """Ustoz guruhni o'chiradi (yumshoq) va o'quvchini chiqaradi; begona ustoz — mumkin emas."""
    from src.db import repo
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "O'chiriladigan guruh"))
    a, b = 111, 112
    for uid, nm in ((a, "Birinchi Azo"), (b, "Ikkinchi Azo")):
        register(env, uid, nm)
        run(repo.add_member(g["id"], uid, nm))
    gid = g["id"]
    assert api("DELETE", f"/api/groups/{gid}", TEACHER2).status_code == 404      # begona ustoz
    assert api("DELETE", f"/api/groups/{gid}", STUDENT).status_code == 403
    # a'zoni chiqarish
    assert api("DELETE", f"/api/groups/{gid}/members/{a}", TEACHER).status_code == 200
    assert gid not in run(repo.get_user(a))["group_ids"]
    assert api("DELETE", f"/api/groups/{gid}/members/{a}", TEACHER).status_code == 404
    # guruhni o'chirish
    old_code = run(repo.get_group(gid))["invite_code"]
    assert api("DELETE", f"/api/groups/{gid}", TEACHER).status_code == 200
    gg = run(repo.get_group(gid))
    assert gg["is_archived"] and gg["invite_code"] != old_code
    assert gid not in run(repo.get_user(b))["group_ids"]
    assert gid not in [x["id"] for x in api("GET", "/api/groups", TEACHER).json()["groups"]]
    assert api("DELETE", f"/api/groups/{gid}", TEACHER).status_code == 404       # allaqachon o'chirilgan


def test_duplicate_name_warning_and_full_export(env, api):
    """Bir xil ismli ikkinchi akkaunt qo'shilsa — ustozga ogohlantirish; Excel/CSV to'liq ma'lumotli."""
    import io
    from datetime import timedelta
    from openpyxl import load_workbook
    from src.core.export import to_csv, to_xlsx
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services import matrix as mx
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "Takror ism guruhi"))
    a, b, c = 121, 122, 123
    register(env, a, "Takror Ismli")
    register(env, b, "Boshqa Oquvchi")
    feed(env, msg_update(a, f"/start grp_{g['invite_code']}"))
    s.clear()
    feed(env, msg_update(b, f"/start grp_{g['invite_code']}"))
    assert "bir xil ismli" not in s.alltext(TEACHER)                      # ismlar har xil — ogohlantirish yo'q
    register(env, c, "takror   ismli")                                   # registr va bo'shliq e'tiborsiz
    feed(env, msg_update(c, f"/start grp_{g['invite_code']}"))
    t = s.alltext(TEACHER)
    assert "bir xil ismli" in t and str(a) in t and str(c) in t
    # To'liq eksport: boshlanish yozuvi bilan topshirilgan (sarflangan vaqt) + 2 urinish
    test = run(create_test(from_quick_key("Eksport testi", {1: "a", 2: "b"}), owner_id=TEACHER, group_id=g["id"],
                           options={"max_attempts": 2}))
    web_submit(api, test["code"], a, {"answers": {"1": "a"}})
    web_submit(api, test["code"], a, {"answers": {"1": "a", "2": "b"}})
    m = run(mx.build_matrix(run(repo.get_group(g["id"]))))
    cell = next(st for st in m["students"] if st["id"] == a)["cells"][test["id"]]
    assert cell["attempts"] == 2 and cell["duration_s"] is not None and cell["attempt_percents"] == [50.0, 100.0]
    wb = load_workbook(io.BytesIO(to_xlsx(m)))
    assert wb.sheetnames == ["Jurnal", "Natijalar"]
    det = [[c.value for c in row] for row in wb["Natijalar"].iter_rows()]
    head = det[0]
    for col in ("Ball", "Foiz %", "Topshirilgan sana", "Topshirilgan vaqt", "Sarflangan vaqt", "Sarflangan (daqiqa)", "Urinishlar"):
        assert col in head
    row = next(r for r in det[1:] if r[1] == "Takror Ismli" and r[2] == "Eksport testi")
    d = dict(zip(head, row))
    assert d["Ball"] == 2 and d["Foiz %"] == 100.0 and d["Urinishlar"] == "2/2" and d["Topshirilgan sana"] and d["Sarflangan vaqt"] != "—"
    miss = next(r for r in det[1:] if r[1] == "Boshqa Oquvchi" and r[2] == "Eksport testi")
    assert dict(zip(head, miss))["Holat"] in ("Bajarilmagan", "Kutilmoqda")
    csv_text = to_csv(m).decode("utf-8-sig")
    assert csv_text.splitlines()[0].startswith("№;O'quvchi;Test;Kod") and "Eksport testi" in csv_text


def test_integrity_pairs_away_and_payload(env, api):
    """Ilovadan chiqish saqlanadi; bir xil xato javobli juftlik va ko'p chiqish ustozga belgilanadi."""
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.integrity import analyze
    from src.services.test_flow import create_test
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "Nazorat guruhi"))
    ids = (131, 132, 133)
    for uid, nm in zip(ids, ("Birinchi Shubha", "Ikkinchi Shubha", "Uchinchi Toza")):
        register(env, uid, nm)
        run(repo.add_member(g["id"], uid, nm))
    key = {i: "a" for i in range(1, 11)}
    t = run(create_test(from_quick_key("Nazorat testi", key), owner_id=TEACHER, group_id=g["id"]))
    code = t["code"]
    wrong_same = {str(i): ("b" if i <= 6 else "a") for i in range(1, 11)}              # 6 ta bir xil xato
    s.clear()
    r1 = web_submit(api, code, ids[0], {"answers": wrong_same, "away": {"count": 4, "seconds": 200}})
    assert r1.status_code == 200
    web_submit(api, code, ids[1], {"answers": wrong_same, "away": {"count": 0, "seconds": 0}})
    web_submit(api, code, ids[2], {"answers": {str(i): ("c" if i <= 3 else "a") for i in range(1, 11)}})
    sub = run(repo.get_submission(repo.submission_id(t["id"], ids[0])))
    assert sub["away_count"] == 4 and sub["away_s"] == 200
    assert "4 marta" in s.alltext(TEACHER) and "ilovadan" in s.alltext(TEACHER)            # ustozga xabarda
    # noto'g'ri qiymatlar rad etiladi
    bad = api("POST", f"/api/tests/by-code/{code}/submit", ids[2], json={"answers": {"1": "a"}, "away": {"count": -1, "seconds": 0}})
    assert bad.status_code == 422
    res = api("GET", f"/api/tests/{t['id']}/results", TEACHER).json()
    it = res["integrity"]
    assert len(it["pairs"]) == 1 and {it["pairs"][0]["a"], it["pairs"][0]["b"]} == {"Birinchi Shubha", "Ikkinchi Shubha"}
    assert it["pairs"][0]["same"] == [1, 2, 3, 4, 5, 6] and it["pairs"][0]["level"] == "high"
    assert [a["name"] for a in it["away"]] == ["Birinchi Shubha"] and it["flagged"] >= 2
    row = next(x for x in res["ranking"] if x["name"] == "Birinchi Shubha")
    assert row["away_count"] == 4 and row["away_s"] == 200
    # Tahlil birliklari: kam xato — juftlik emas; tez yechish belgilanadi
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    base = {"question_count": 10}
    mk = lambda uid, nm, wrong, answers, dur=None, pct=80: {"student_id": uid, "student_name": nm, "wrong": wrong, "answers": answers,
                                                          "submitted_at": now, "percent": pct, "duration_s": dur}
    few = analyze(base, [mk(1, "A", [1, 2], {"1": "b", "2": "b"}), mk(2, "B", [1, 2], {"1": "b", "2": "b"})])
    assert few["pairs"] == []                                                         # 2 ta xato — tasodif bo'lishi mumkin
    fast = analyze(base, [mk(3, "Tez", [], {}, dur=10, pct=90), mk(4, "Oddiy", [], {}, dur=400, pct=90)])
    assert [f["name"] for f in fast["fast"]] == ["Tez"]


def test_fuzz_bot_inputs(env, api, caplog):
    """Qo'pol/g'alati kiritishlar: hech bir handler istisno otmasligi kerak («Kutilmagan xatolik» chiqmasin)."""
    import logging
    from src.db import repo
    from src.core.test_draft import from_quick_key
    from src.services.test_flow import create_test
    _, bot, s = env
    run = asyncio.run
    caplog.set_level(logging.ERROR)
    # Real test va guruh (callback'larga haqiqiy ID'lar ham berish uchun)
    g = run(repo.create_group(TEACHER, "Fuzz guruhi"))
    t = run(create_test(from_quick_key("Fuzz testi", {1: "a", 2: "b", 3: "c"}), owner_id=TEACHER, group_id=g["id"]))
    run(repo.add_member(g["id"], STUDENT, "Fuzz O'quvchi"))
    pr = 151
    register(env, pr, "Fuzz Ota")
    users = {"admin": ADMIN, "teacher": TEACHER, "teacher2": TEACHER2, "student": STUDENT, "outsider": OUTSIDER, "parent": pr, "stranger": 999999}
    texts_in = ["/start", "/start grp_", "/start grp_zzzz", "/start teach_", "/start teach_xxx", "/start t_", "/start t_999999999999",
                "/start t_1", "/start par_", "/start par_zz", "/start " + "a" * 500, "/start %s" % g["invite_code"], "/help", "/settings",
                "/admin", "/gen_teacher", "/backup", "/unknowncommand", "⚡ Test tuzish", "📥 JSON import", "🏫 Guruhlarim", "📋 Testlarim",
                "📊 Guruh jurnali", "🔍 O'quvchi qidirish", "📝 Test yechish", "📈 Natijalarim", "⚙️ Sozlamalar", "ℹ️ Yordam", "🛡 Admin panel",
                "👪 Farzandlarim", "123456", "123456*", "123456*abcd", "0*a", "99999999*zzz", f"{t['code']}", f"{t['code']}*", f"{t['code']}*abc",
                f"{t['code']}*9z", f"{t['code']}*1a2b3c4d5e", f"{t['code']} * a b c", "Test+", "+abc", "Test+abc", "Test+1a3c", "A" * 200 + "+abcd",
                "x+y+z", "{", "[", "```json\n{}\n```", '{"title": 1}', '{"title": "x", "questions": [{}]}', "[1,2,3]", "5", "ß", "😀" * 50,
                "\u0000", "x" * 5000, "<b>", "&lt;", "null", "-1", "1e999", "0", "  ", "\n\n"]
    for name, uid in users.items():
        for tx in texts_in:
            feed(env, msg_update(uid, tx))
        # hujjatlar
        for doc in ({"file_id": "f", "file_unique_id": "u", "file_name": "x.json", "mime_type": "application/json", "file_size": 10},
                    {"file_id": "f", "file_unique_id": "u", "file_size": 5 * 1024 * 1024}, {"file_id": "f", "file_unique_id": "u", "file_name": "a.txt"}):
            feed(env, msg_update(uid, document=doc))
    cbs = []
    gids = ["-", "g_nonexistent", g["id"]]
    for a in ("view", "kick", "kick_ok", "arch", "arch_ok", "mem", "relink", "new", "list", "bogus"):
        for gid in gids:
            cbs.append(f"g:{a}:{gid}:0"); cbs.append(f"g:{a}:{gid}:{STUDENT}")
    for a in ("view", "tg_notify", "tg_reveal_key", "tg_show_mistakes", "tg_accept_late", "tg_bogus", "rank", "pdf", "mist", "key", "dl", "bonus",
              "bonus_s", "fin", "fin_ok", "bc", "prompt", "bogus"):
        for tid in ("t_nonexistent", t["id"], "abc", "full"):
            cbs.append(f"t:{a}:{tid}:0"); cbs.append(f"t:{a}:{tid}:{STUDENT}")
    cbs += ["as:-", "as:x", f"as:{g['id']}", "as:g_zzz"]
    for a in ("refresh", "genmenu", "gen", "demote", "forever", "add", "add_ok", "bogus"):
        for uid2, days in ((0, 0), (TEACHER2, 7), (999, 0)):
            cbs.append(f"a:{a}:{uid2}:{days}")
    cbs += [f"s:{a}" for a in ("name", "notify", "pk_missed", "pk_bogus", "pleave", "pleave_ok", "pleave_no", "bogus")]
    cbs += ["", "t:", "g:", "zzz", "t:view", "t:view:t_x:notint", "g:view:g:notint"]
    for name, uid in users.items():
        for d in cbs:
            feed(env, cb_update(uid, d))
    # FSM holatlarida g'alati matnlar
    inputs = ["abc", "31.02.2026 25:61", "0", "-5", "x" * 500, "25.12.2099 18:00", "1,5", "1e9", "  ", "😀", "/start", "📋 Testlarim"]
    for state_cb, owner in ((f"t:dl:{t['id']}:0", TEACHER), (f"t:bonus_s:{t['id']}:{STUDENT}", TEACHER), ("g:new:-:0", TEACHER), ("a:add:0:0", ADMIN), ("s:name", STUDENT)):
        for tx in inputs:
            feed(env, cb_update(owner, state_cb))
            feed(env, msg_update(owner, tx))
    # Ro'yxatdan o'tish ismi
    for tx in ("1", "<b>x</b>", "ab", "x" * 100, "Ali", "😀😀😀", "Ali Valiyev@"):
        feed(env, msg_update(777001, "/start")); feed(env, msg_update(777001, tx))
    bad = [c for c in s.calls if "Kutilmagan xatolik" in str(c.get("text") or "")]
    errs = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
    uniq = sorted({(r.getMessage(), str(r.exc_info[1])[:160] if r.exc_info else "") for r in caplog.records if r.levelno >= logging.ERROR})
    assert not bad and not errs, (len(bad), uniq)


def test_fuzz_api_routes(env):
    """Har bir /api marshrutiga g'alati yo'l parametrlari va tanalar: 5xx (kutilmagan xato) bo'lmasligi kerak."""
    import itertools
    from fastapi.routing import APIRoute
    from fastapi.testclient import TestClient
    from src.db import repo
    from src.core.test_draft import from_quick_key
    from src.main import app
    from src.services.test_flow import create_test
    from src.web import limits
    run = asyncio.run
    c = TestClient(app, raise_server_exceptions=False)
    g = run(repo.create_group(TEACHER, "API fuzz guruhi"))
    t = run(create_test(from_quick_key("API fuzz", {1: "a", 2: "b"}), owner_id=TEACHER, group_id=g["id"]))
    pr = 161
    register(env, pr, "API Fuzz Ota")
    ints = [0, -5, 10 ** 30, STUDENT, TEACHER, t["code"]]
    strs = ["x", "t_nonexistent", "a b", "..", "é", "%00", "<b>", t["id"], g["id"], "9" * 40]
    bodies = [None, {}, [], "str", {"text": "x" * 2000}, {"answers": {"1": "a" * 500, "zz": 5, "99999": "b"}}, {"answers": {}},
              {"title": "x"}, {"json": "{"}, {"json": {"questions": "no"}}, {"delta": 1e308}, {"delta": "NaN"}, {"name": ""}, {"note": "n" * 600},
              {"max_attempts": 99}, {"deadline": "yesterday"}, {"group_id": "g_x", "title": "t", "questions": [{}]}, {"away": {"count": -1}}]
    skip = ("/api/webhook", "/api/cron/", "/api/set-webhook", "/api/health", "/api/warm")
    bad = []
    from tests.routes_util import api_routes
    for r in api_routes(app):
        if not isinstance(r, APIRoute) or r.path.startswith(skip):
            continue
        params = re.findall(r"\{(\w+)\}", r.path)
        pools = []
        for p in params:
            is_int = any(x in p for x in ("code", "sid", "uid", "pid", "student_id")) and p not in ("sid_str",)
            ann = {pp.name: pp for pp in r.dependant.path_params}.get(p)
            is_int = ann is not None and any(getattr(x, "annotation", None) is int for x in (ann, getattr(ann, "field_info", None))) or (ann is not None and getattr(ann, "type_", None) is int)
            pools.append(ints if is_int else strs)
        for combo in itertools.islice(itertools.product(*pools), 8):
            path = r.path
            for p, v in zip(params, combo):
                path = path.replace("{%s}" % p, str(v))
            for method in r.methods - {"HEAD", "OPTIONS"}:
                for uid in (TEACHER, STUDENT, pr):
                    for body in (bodies if method in ("POST", "PUT", "PATCH", "DELETE") else [None]):
                        limits.UNAUTH.local._buckets.clear(); limits.HEAVY.local._buckets.clear(); limits.GENERAL.local._buckets.clear()
                        kw = {"json": body} if body is not None else {}
                        resp = c.request(method, path, headers={"X-Telegram-Init-Data": init_data(uid)}, **kw)
                        if resp.status_code >= 500:
                            bad.append((method, path, uid, str(body)[:60], resp.status_code))
    assert not bad, (len(bad), sorted(set((b[0], re.sub(r"[0-9a-z_]{10,}", "ID", b[1]), b[4]) for b in bad))[:12])


def test_bug_regressions(env, api, monkeypatch):
    """Bug-hunt'da topilgan xatolar: qaytib kelmasligi uchun."""
    import gzip, json as _json
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    from fastapi.testclient import TestClient
    from src.bot.handlers.teacher_tests import parse_deadline
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.db.client import db
    from src.main import app
    from src.services import backup, matrix as mx, texts
    from src.services.test_flow import create_test
    from src.web import routes_webhook
    _, _, s = env
    run = asyncio.run
    g = run(repo.create_group(TEACHER, "Bug guruhi"))
    stu = 171
    register(env, stu, "Bug Oquvchi")
    run(repo.add_member(g["id"], stu, "Bug Oquvchi"))

    # 1) Bir «Boshlash» ikki marta topshirilsa — qayta urinish «yeb qo'yilmaydi»
    t = run(create_test(from_quick_key("Qo'sh bosish", {1: "a", 2: "b"}), owner_id=TEACHER, group_id=g["id"], options={"max_attempts": 3}))
    assert web_submit(api, t["code"], stu, {"answers": {"1": "a", "2": "b"}}).status_code == 200
    stored = run(repo.get_submission(repo.submission_id(t["id"], stu)))
    again = {k: v for k, v in stored.items() if k not in ("id", "attempts_used", "history")}
    with pytest.raises(repo.DuplicateSubmission):
        run(repo.create_submission(again, 3, expected_no=1))                  # 1-«Boshlash» allaqachon ishlatilgan
    assert run(repo.get_submission(repo.submission_id(t["id"], stu)))["attempts_used"] == 1

    # 2) Botdagi muddat o'zgarishi «muddat o'tdi» belgisini tozalaydi; yilsiz sana o'tgan bo'lsa — keyingi yil
    run(repo.update_test(t["id"], {"missed_notified": True}))
    feed(env, cb_update(TEACHER, f"t:dl:{t['id']}:0")); feed(env, msg_update(TEACHER, "25.12.2099 18:00"))
    assert run(repo.get_test(t["id"]))["missed_notified"] is False
    now = datetime(2026, 12, 10, 12, 0, tzinfo=ZoneInfo("Asia/Tashkent"))
    assert parse_deadline("01.01 10:00", now).year == 2027 and parse_deadline("15.12 10:00", now).year == 2026

    # 3) Uzun qatorlar: bitta blok Telegram limitidan oshmaydi
    rows = ["x" * 1500 for _ in range(10)]
    assert all(len(b) < 4096 for b in texts.qblock(rows, per=25, expandable=True))
    assert all(len(c) < 4096 for c in texts.chunk(texts.qblock(rows, per=25)))
    assert sum(b.count("x") for b in texts.qblock(rows, per=25)) == 15000     # hech narsa yo'qolmaydi

    # 4) Guruhga muddatdan KEYIN qo'shilgan o'quvchi — «bajarilmagan» emas
    old = run(create_test(from_quick_key("Eski vazifa", {1: "a"}), owner_id=TEACHER, group_id=g["id"], deadline=repo.now() + timedelta(days=1)))
    run(repo.update_test(old["id"], {"deadline": repo.now() - timedelta(days=2)}))
    from google.cloud.firestore_v1.field_path import FieldPath
    db().collection("groups").document(g["id"]).update({FieldPath("members", str(stu), "joined_at").to_api_repr(): repo.now() - timedelta(days=10)})
    late_member = 172
    register(env, late_member, "Kech Qoshilgan Bola")
    run(repo.add_member(g["id"], late_member, "Kech Qoshilgan Bola"))
    m = run(mx.build_matrix(run(repo.get_group(g["id"]))))
    row = next(x for x in m["students"] if x["id"] == late_member)
    assert row["cells"][old["id"]]["status"] == "na" and row["missing"] == 0 and row["assigned"] == len(m["tests"]) - 1
    prof = run(mx.student_profile(TEACHER, "teacher", late_member))
    assert prof["stats"]["homework_missing"] == 0 and all(x["id"] != old["id"] for x in prof["missing"])
    assert next(x for x in m["students"] if x["id"] == stu)["cells"][old["id"]]["status"] == "missing"   # eski a'zo — bajarmagan

    # 5) Zaxira nusxada test kodlari va urinishlar ham bor
    blob, counts = run(backup.dump())
    data = _json.loads(gzip.decompress(blob))
    assert "test_codes" in data["collections"] and counts["test_codes"] >= 1
    assert any(k.endswith("/attempts") for k in data["subcollections"])

    # 6) Cron: bitta testni yakunlashdagi xato qolganlariga to'sqinlik qilmaydi
    exp = []
    for title in ("Cron A", "Cron B"):
        x = run(create_test(from_quick_key(title, {1: "a"}), owner_id=TEACHER, group_id=g["id"], deadline=repo.now() + timedelta(days=1)))
        run(repo.update_test(x["id"], {"deadline": repo.now() - timedelta(hours=3), "missed_notified": True}))
        exp.append(x)
    from src.services import test_flow
    real_finish = test_flow.finish_test
    calls = {"n": 0}

    async def flaky_finish(bot, test, *budget):
        if test["id"] == exp[0]["id"]:
            calls["n"] += 1
            raise RuntimeError("sinov xatosi")
        return await real_finish(bot, test, *budget)
    monkeypatch.setattr(test_flow, "finish_test", flaky_finish)
    resp = TestClient(app).get("/api/cron/close-expired", headers={"Authorization": "Bearer cron"})
    assert resp.status_code == 200 and calls["n"] == 1
    assert exp[1]["code"] in resp.json()["finished"] and exp[0]["code"] not in resp.json()["finished"]
    assert run(repo.get_test(exp[1]["id"]))["status"] == "finished"

    # 7) Katta guruhni o'chirish (500 yozuv chegarasi)
    big = run(repo.create_group(TEACHER, "Katta guruh"))
    ids = list(range(500000, 500450))
    batch = db().batch()
    for uid in ids:
        batch.set(db().collection("users").document(str(uid)), {"tg_id": uid, "full_name": f"U{uid}", "group_ids": [big["id"]], "role": "student"})
    batch.set(db().collection("groups").document(big["id"]), {"members": {str(u): {"name": f"U{u}"} for u in ids}, "member_count": 450}, merge=True)
    batch.commit()
    run(repo.archive_group(big["id"]))
    assert run(repo.get_group(big["id"]))["is_archived"] is True
    assert run(repo.get_user(ids[-1]))["group_ids"] == []


def test_benign_telegram_errors_are_silent(env, monkeypatch):
    """«message is not modified» kabi zararsiz xatolar foydalanuvchiga «Kutilmagan xatolik» ko'rsatmasligi kerak."""
    from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
    from aiogram.methods import EditMessageText
    from src.bot.loader import is_benign
    m = EditMessageText(text="x")
    assert is_benign(TelegramBadRequest(method=m, message="Bad Request: message is not modified: specified new message content..."))
    assert is_benign(TelegramBadRequest(method=m, message="Bad Request: query is too old and response timeout expired"))
    assert is_benign(TelegramForbiddenError(method=m, message="Forbidden: bot was blocked by the user"))
    assert not is_benign(TelegramBadRequest(method=m, message="Bad Request: can't parse entities"))
    assert not is_benign(TelegramNetworkError(method=m, message="x")) and not is_benign(RuntimeError("x"))
    # Haqiqiy oqim: handler «not modified» otsa — jim yutiladi
    _, bot, s = env
    import src.bot.handlers.admin as adm

    async def boom(*a, **k):
        raise TelegramBadRequest(method=m, message="Bad Request: message is not modified")
    monkeypatch.setattr(adm, "_panel", boom)
    s.clear(); feed(env, msg_update(ADMIN, "/admin"))
    assert "Kutilmagan xatolik" not in s.alltext(ADMIN)
    feed(env, cb_update(ADMIN, "a:refresh:0:0"))
    assert not [c for c in s.calls if "Kutilmagan" in str(c.get("text") or "")]


def test_export_formula_injection_is_neutralised(env):
    """O'quvchi ismi/test sarlavhasi «=...» bilan boshlansa — Excel/CSV'da formula bo'lib ishlamasligi kerak."""
    import io
    from openpyxl import load_workbook
    from src.core.export import to_csv, to_xlsx
    m = {"group": {"name": "G"}, "tests": [{"id": "t", "code": 1, "title": "=1+1", "total": 3, "homework": True, "deadline": None, "max_attempts": 1}],
         "students": [{"id": 1, "name": "=cmd|' /C calc'!A0", "done": 0, "assigned": 1, "missing": 1, "avg": None, "cells": {"t": {"status": "missing"}}},
                      {"id": 2, "name": "+SUM(1)", "done": 0, "assigned": 1, "missing": 1, "avg": None, "cells": {"t": {"status": "missing"}}},
                      {"id": 3, "name": "@x", "done": 0, "assigned": 1, "missing": 1, "avg": None, "cells": {"t": {"status": "missing"}}}]}
    rows = [line.split(";")[1] for line in to_csv(m).decode("utf-8-sig").splitlines()[1:]]
    assert rows == ["'=cmd|' /C calc'!A0", "'+SUM(1)", "'@x"]
    wb = load_workbook(io.BytesIO(to_xlsx(m)))
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", (ws.title, c.coordinate, c.value)


def test_fix_report_section(env, api):
    """🛠 Xato / taklif: faqat super-admin va ruxsat berilganlar; matn+ovoz+rasm bitta hisobotga; navbat; PR tugmalari; kunlik limit."""
    from src.db import client, repo
    from src.services import fixreports as fx
    _, _, s = env
    run = asyncio.run

    def media(uid, **kw):
        u = msg_update(uid, None)
        u["message"].update(kw)
        return u

    # ruxsatsiz: o'quvchi va oddiy ustoz
    for who in (STUDENT, TEACHER):
        s.clear(); feed(env, msg_update(who, "🛠 Xato / taklif"))
        assert "siz uchun emas" in s.last(who)
        feed(env, msg_update(who, "/fix_ruxsat 5"))
        assert run(fx.access_ids()) == set()
    # super-admin: qoralama yig'ish (emoji variant belgisi bilan ham ishlashi kerak)
    s.clear(); feed(env, msg_update(ADMIN, "🛠\ufe0f Xato / taklif"))
    assert "Xato / taklif" in s.last(ADMIN)
    feed(env, msg_update(ADMIN, "Natija chiqmadi"))
    feed(env, media(ADMIN, voice={"file_id": "VOICE1", "file_unique_id": "u1", "duration": 4}))
    feed(env, media(ADMIN, photo=[{"file_id": "P_small", "file_unique_id": "a", "width": 9, "height": 9},
                                  {"file_id": "P_big", "file_unique_id": "b", "width": 99, "height": 99}], caption="skrinshot"))
    assert "1 ta matn, 1 ta ovoz, 1 ta rasm" in s.last(ADMIN)
    assert ("🛠 Fix qil", "fxd:go") in buttons(s, ADMIN)
    feed(env, cb_update(ADMIN, "fxd:go"))
    rep = run(fx.get(1))
    assert rep and rep["status"] == "queued" and rep["pending"] and rep["reporter_id"] == ADMIN
    assert [i["kind"] for i in rep["items"]] == ["text", "voice", "image"] and rep["items"][2]["file_id"] == "P_big"
    assert "#1" in s.alltext(ADMIN) and "Navbatga" in s.alltext(ADMIN)
    # bekor qilish
    feed(env, msg_update(ADMIN, "🛠 Xato / taklif")); feed(env, msg_update(ADMIN, "keraksiz"))
    feed(env, cb_update(ADMIN, "fxd:cancel"))
    assert run(fx.get(2)) is None
    # ruxsat berish → ustoz ham yubora oladi
    feed(env, msg_update(ADMIN, f"/fix_ruxsat {TEACHER}"))
    assert run(fx.access_ids()) == {TEACHER}
    s.clear(); feed(env, msg_update(TEACHER, "/fix")); feed(env, msg_update(TEACHER, "Tugma noto'g'ri"))
    feed(env, cb_update(TEACHER, "fxd:go"))
    assert run(fx.get(2))["reporter_id"] == TEACHER
    # PR tugmalari: begona rad etiladi, ruxsatli — bir marta
    client.db().collection("fix_reports").document("1").update({"status": "pr-ready", "pending": False})
    feed(env, cb_update(STUDENT, "fx:merge:1"))
    assert not run(fx.get(1)).get("action_req")
    feed(env, cb_update(TEACHER, "fx:merge:1"))
    d = run(fx.get(1))
    assert d["action_req"] == "merge" and d["action_by"] == TEACHER and d["pending"]
    feed(env, cb_update(ADMIN, "fx:close:1"))
    assert run(fx.get(1))["action_req"] == "merge"      # ikkinchi so'rov o'tmaydi
    # ruxsatni olib tashlash
    feed(env, msg_update(ADMIN, f"/fix_ruxsat -{TEACHER}"))
    assert run(fx.access_ids()) == set()
    # kunlik limit
    for _ in range(fx.MAX_DAILY):
        if not run(fx.can_queue_more()):
            break
        run(fx.create_report(ADMIN, [{"kind": "text", "text": "x"}]))
    assert not run(fx.can_queue_more())
    feed(env, msg_update(ADMIN, "/fix")); feed(env, msg_update(ADMIN, "limitdan keyin"))
    before = len(run(fx.recent(None, 99)))
    feed(env, cb_update(ADMIN, "fxd:go"))
    assert len(run(fx.recent(None, 99))) == before


def test_fix_draft_concurrency_and_edges(env, api):
    """Albom (parallel xabarlar) yo'qolmaydi; «Fix qil» ikki marta — bitta hisobot; boshqa fayl turi — tushunarli javob;
    eski «Bekor» tugmasi boshqa oqimni buzmaydi; hisoblagich tozalansa ham eski hisobot ustiga yozilmaydi."""
    from src.db import client, repo
    from src.services import fixreports as fx
    _, _, s = env
    run = asyncio.run
    client.db().recursive_delete(client.db().collection("fix_reports"))

    async def album():
        await fx.draft_reset(ADMIN)
        res = await asyncio.gather(*[fx.draft_add(ADMIN, 500 + i, {"kind": "image", "text": "", "file_id": f"F{i}"}) for i in range(10)])
        assert all(err is None for _, err in res)
        first, second = await asyncio.gather(fx.draft_take(ADMIN), fx.draft_take(ADMIN))
        assert [x["file_id"] for x in first or second] == [f"F{i}" for i in range(10)]   # tartib saqlanadi
        return sorted([len(first), len(second)])

    assert run(album()) == [0, 10]
    # ikki marta bosish
    s.clear(); feed(env, msg_update(ADMIN, "/fix")); feed(env, msg_update(ADMIN, "bir marta"))
    feed(env, cb_update(ADMIN, "fxd:go")); feed(env, cb_update(ADMIN, "fxd:go"))
    assert len(run(fx.recent(None, 99))) == 1
    # boshqa turdagi fayl
    s.clear(); feed(env, msg_update(ADMIN, "/fix"))
    u = msg_update(ADMIN, None); u["message"]["document"] = {"file_id": "D", "file_unique_id": "d", "mime_type": "application/pdf"}
    feed(env, u)
    assert "Faqat matn" in s.last(ADMIN)
    # menyuga o'tgandan keyin eski qoralama tugmasi: yuborilmaydi
    feed(env, msg_update(ADMIN, "eski")); feed(env, msg_update(ADMIN, "/help"))
    feed(env, cb_update(ADMIN, "fxd:go"))
    assert len(run(fx.recent(None, 99))) == 1
    # hisoblagich yo'qolsa ham eski hujjat saqlanadi
    client.db().collection(repo.META).document(fx.META_COUNTER).delete()
    first = run(fx.recent(None, 99))[0]
    rid = run(fx.create_report(ADMIN, [{"kind": "text", "text": "yangi"}]))
    assert rid != first["id"] and run(fx.get(first["id"]))["title"] == first["title"]


def test_admin_deletes_student(env, api):
    """🗑 Faqat super-admin; tasdiqsiz o'chmaydi; natija/statistika/guruh tozalanadi, nusxa qoladi; ustoz o'chirilmaydi."""
    from src.db import client, repo
    from src.services import user_delete
    _, _, s = env
    run = asyncio.run
    gid = run(repo.create_group(TEACHER, "O'chirish guruhi"))["id"]
    victim = 777001
    run(repo.register_user(victim, "Aliyev Vali", None))
    run(repo.add_member(gid, victim, "Aliyev Vali"))
    client.db().collection("tests").document("t_del").set({"owner_id": TEACHER, "stats": {"submissions": 1, "sum_percent": 80.0}})
    client.db().collection("submissions").document(f"t_del_{victim}").set({"test_id": "t_del", "student_id": victim, "percent": 80.0})
    client.db().collection("tests").document("t_del").collection("attempts").document(str(victim)).set({"no": 1})

    ref = client.db().collection("users").document(str(victim))
    for who in (STUDENT, TEACHER):   # begona: tugma ishlamaydi
        feed(env, cb_update(who, f"a:del_ok:{victim}:0"))
    assert ref.get().exists
    s.clear(); feed(env, msg_update(ADMIN, "/admin"))
    assert ("🗑 O'quvchini o'chirish", "a:del:0:0") in buttons(s, ADMIN)
    feed(env, cb_update(ADMIN, "a:del:0:0")); feed(env, msg_update(ADMIN, "aliyev vali"))
    assert any(d == f"a:del_ask:{victim}:0" for _, d in buttons(s, ADMIN))
    feed(env, cb_update(ADMIN, f"a:del_ask:{victim}:0"))
    assert "butunlay o'chirilsinmi" in s.alltext(ADMIN) or any("butunlay" in str(c.get("text")) for c in s.calls)
    assert ref.get().exists          # tasdiqsiz o'chmaydi
    feed(env, cb_update(ADMIN, f"a:del_ok:{victim}:0"))
    assert not ref.get().exists
    assert not client.db().collection("submissions").document(f"t_del_{victim}").get().exists
    assert not client.db().collection("tests").document("t_del").collection("attempts").document(str(victim)).get().exists
    assert client.db().collection("tests").document("t_del").get().to_dict()["stats"] == {"submissions": 0, "sum_percent": 0.0}
    g = run(repo.get_group(gid))
    assert str(victim) not in g["members"] and g["member_count"] == 0
    arch = list(client.db().collection(user_delete.ARCHIVE).stream())
    assert len(arch) == 1 and arch[0].to_dict()["user"]["full_name"] == "Aliyev Vali"
    assert len(list(arch[0].reference.collection("submissions").stream())) == 1
    # ustoz va super-admin o'chirilmaydi
    for who in (TEACHER, ADMIN):
        assert run(user_delete.delete_student(who, ADMIN)) is None
    client.db().collection("tests").document("t_del").delete()
    run(repo.archive_group(gid))


def test_bot_profile_synced_after_text_change(env, monkeypatch):
    """Profil matni o'zgarsa bir marta qo'llanadi, o'zgarmasa Telegram'ga tegilmaydi; production'dan boshqada ishlamaydi."""
    from src.db import client, repo
    from src.services import bot_profile as bp
    import src.web.routes_webhook as rw
    _, bot, s = env
    client.db().collection(repo.META).document(bp.META_DOC).delete()
    monkeypatch.setattr(rw, "_profile_done", False)
    monkeypatch.setattr(rw, "_profile_at", -1e9)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    s.clear(); asyncio.run(rw.sync_profile_once(bot))
    assert not s.calls
    monkeypatch.setenv("VERCEL_ENV", "production")
    asyncio.run(rw.sync_profile_once(bot))
    assert {"SetMyDescription", "SetMyShortDescription"} <= {c["method"] for c in s.calls}
    s.clear(); assert asyncio.run(bp.sync_profile(bot)) is False and not s.calls
    monkeypatch.setattr(bp, "DESCRIPTION", "Yangi tavsif")
    assert asyncio.run(bp.sync_profile(bot)) is True
    assert [c["description"] for c in s.calls if c["method"] == "SetMyDescription"] == ["Yangi tavsif"]


def test_warm_restores_missing_webhook(env, monkeypatch):
    """Webhook bo'sh/boshqa bo'lsa /api/warm uni o'zi tiklaydi (bot jim qolmasin); to'g'ri bo'lsa tegmaydi."""
    from aiogram.types import WebhookInfo
    import src.web.routes_webhook as rw
    _, bot, s = env
    calls = []

    async def info_empty(*a, **k):
        return WebhookInfo(url="", has_custom_certificate=False, pending_update_count=3)

    async def info_ok(*a, **k):
        return WebhookInfo(url="https://example.test/api/webhook", has_custom_certificate=False, pending_update_count=0)

    async def fake_set(url, **kw):
        calls.append((url, kw))
        return True

    monkeypatch.setattr(bot, "get_webhook_info", info_empty)
    monkeypatch.setattr(bot, "set_webhook", fake_set)
    from types import SimpleNamespace
    monkeypatch.setattr(rw, "get_settings", lambda: SimpleNamespace(public_url="https://example.test", webhook_secret="s" * 30))
    assert asyncio.run(rw.ensure_webhook()) is True
    assert calls and calls[0][0].endswith("/api/webhook") and calls[0][1]["drop_pending_updates"] is False
    monkeypatch.setattr(bot, "get_webhook_info", info_ok)
    calls.clear()
    assert asyncio.run(rw.ensure_webhook()) is False and not calls


# ───────────── bug hunt regressiyalari ─────────────

def _group_test(owner_id: int, students: list[tuple[int, str]], env, name: str, **kw):
    from src.core.test_draft import from_quick_key
    from src.db import repo
    from src.services.test_flow import create_test
    g = asyncio.run(repo.create_group(owner_id, name))
    for u, nm in students:
        register(env, u, nm)
        asyncio.run(repo.add_member(g["id"], u, nm))
    t = asyncio.run(create_test(from_quick_key(name, {1: "a", 2: "b"}), owner_id=owner_id, group_id=g["id"], **kw))
    return g, t


def test_parallel_finish_sends_each_result_once(env, api):
    """Ikki marta bosish / parallel cron: har o'quvchiga natija va ustozga reyting FAQAT bir marta."""
    from src.bot.loader import bot_session
    from src.db import repo
    from src.services.test_flow import finish_test, run_broadcast
    _, _, s = env
    a, b = 8801, 8802
    _, t = _group_test(ADMIN, [(a, "Parallel Birinchi"), (b, "Parallel Ikkinchi")], env, "Parallel yakun")
    assert api("POST", f"/api/tests/by-code/{t['code']}/start", a).status_code == 200
    assert web_submit(api, t["code"], a, {"answers": {"1": "a"}}).status_code == 200
    s.clear()

    async def race():
        async with bot_session() as bot:
            docs = [await repo.get_test(t["id"]) for _ in range(3)]
            return await asyncio.gather(*[finish_test(bot, d) for d in docs])

    res = asyncio.run(race())
    assert sum(1 for r in res if not r.get("busy") and r.get("sent") == 2) >= 1
    for uid in (a, b):
        assert len([x for x in s.texts(uid) if "Test yakunlandi" in x]) == 1
    assert len([x for x in s.texts(ADMIN) if "Yakuniy natijalar" in x]) == 1

    # yuborish davom etayotgan paytda (ijara bor) ikkinchi jarayon hech narsa yubormaydi
    asyncio.run(repo.update_test(t["id"], {"broadcast": {"status": "partial", "cursor": 0, "total": 2}}))
    assert asyncio.run(repo.claim_broadcast(t["id"]))[0] is True
    s.clear()

    async def again():
        async with bot_session() as bot:
            return await run_broadcast(bot, await repo.get_test(t["id"]))

    assert asyncio.run(again())["busy"] is True and not s.calls
    asyncio.run(repo.update_test(t["id"], {"broadcast": {"status": "done", "cursor": 2, "total": 2}}))
    # qayta yuborish: parallel ikki so'rovdan bittasi o'tadi
    assert asyncio.run(repo.claim_resend(t["id"], 600)) is True and asyncio.run(repo.claim_resend(t["id"], 600)) is False


def test_deleted_group_gets_no_missed_messages(env, api):
    from src.bot.loader import bot_session
    from src.db import repo
    from src.services.test_flow import finish_test
    _, _, s = env
    lazy = 8811
    g, t = _group_test(ADMIN, [(lazy, "Arxiv Bola")], env, "Arxivlanadigan")
    asyncio.run(repo.archive_group(g["id"]))
    s.clear()

    async def fin():
        async with bot_session() as bot:
            return await finish_test(bot, await repo.get_test(t["id"]))

    asyncio.run(fin())
    assert not s.texts(lazy)


def test_deadline_change_rearms_reminders(env, api):
    from datetime import timedelta
    from src.db import repo
    _, t = _group_test(ADMIN, [(8821, "Eslatma Bola")], env, "Eslatma qayta")
    flags = {"missed_notified": True, "remind_1h": True, "remind_3h": True}
    asyncio.run(repo.update_test(t["id"], flags))
    new = (repo.now() + timedelta(days=2)).isoformat()
    assert api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"deadline": new}).status_code == 200
    doc = asyncio.run(repo.get_test(t["id"]))
    assert not any(doc.get(k) for k in flags)
    # bot orqali o'zgartirish ham
    asyncio.run(repo.update_test(t["id"], flags))
    from src.bot.keyboards import TestCb
    feed(env, cb_update(ADMIN, TestCb(action="dl", tid=t["id"]).pack()))
    feed(env, msg_update(ADMIN, "31.12.2099 18:00"))
    doc = asyncio.run(repo.get_test(t["id"]))
    assert doc["deadline"].year == 2099 and not any(doc.get(k) for k in flags)


def test_big_group_deadline_message_is_chunked(env, api):
    from src.services import deadlines, texts
    ranked = [(i, {"student_id": i, "student_name": f"Familiyasiuzun{i} Ismi", "percent": 50}) for i in range(1, 121)]
    missing = [(1000 + i, f"Bajarmagan{i} Ismi") for i in range(60)]
    t = {"title": "Katta <guruh>", "code": 111111, "deadline": None}
    text = deadlines.student_deadline_text(t, {"name": "Katta"}, 180, ranked, missing, 5, False)
    parts = texts.chunk(text.split("\n"))
    assert len(text) > 4096 and len(parts) > 1
    for p in parts:
        assert len(p) <= 4096 and p.count("<b>") == p.count("</b>") and p.count("<blockquote") == p.count("</blockquote>")


def test_setup_key_only_in_header(env):
    from fastapi.testclient import TestClient
    from src.main import create_app
    with TestClient(create_app()) as c:
        assert c.get("/api/set-webhook?key=setup").status_code == 403
        assert c.get("/api/set-webhook", headers={"Authorization": "Bearer wrong"}).status_code in (403, 429)


def test_mcp_bad_tokens_stop_reading_database(env, monkeypatch):
    from fastapi.testclient import TestClient
    from src.db import repo
    from src.main import create_app
    from src.web import routes_mcp
    routes_mcp.FAIL.local._buckets.clear(); routes_mcp._BLOCKED.clear()
    reads = []

    async def spy(h):
        reads.append(h)
        return None

    monkeypatch.setattr(repo, "get_user_by_mcp_hash", spy)
    with TestClient(create_app()) as c:
        codes = [c.post("/api/mcp/" + "x" * 30, json={}).status_code for _ in range(60)]
    assert codes[-1] == 429 and len(reads) <= 25
    routes_mcp.FAIL.local._buckets.clear(); routes_mcp._BLOCKED.clear()


def test_outsider_sees_only_title(env, api):
    _, t = _group_test(ADMIN, [(8831, "Ichki Bola")], env, "Yopiq vazifa")
    register(env, 8832, "Tashqi Bola")
    d = api("GET", f"/api/tests/by-code/{t['code']}", 8832).json()
    assert d["access"]["code"] == "not_member" and set(d["test"]) == {"code", "title"} and not d["questions"]


def test_export_and_import_limits(env, api):
    from src.core.export import safe
    from src.core.test_draft import MAX_JSON_BYTES, DraftError, parse_test_json
    assert safe("=1+1\x01") == "'=1+1" and safe("Ali\x00 Vali") == "Ali Vali"
    big = {"title": "Katta", "questions": [{"type": "open", "text": "x" * 4000, "answer": "1"}] * (MAX_JSON_BYTES // 3900)}
    with pytest.raises(DraftError):
        parse_test_json(big)
    g, t = _group_test(ADMIN, [(8841, "Eksport Bola")], env, "Belgi\x01li nom")
    assert api("POST", f"/api/groups/{g['id']}/export?fmt=xlsx", ADMIN).status_code == 200


def test_rename_updates_results_and_is_limited(env, api):
    from src.core.ratelimit import RENAMES
    from src.db import repo
    from src.bot.keyboards import SetCb
    kid = 8851
    _, t = _group_test(ADMIN, [(kid, "Eski Ismli")], env, "Ism almashtirish")
    assert api("POST", f"/api/tests/by-code/{t['code']}/start", kid).status_code == 200
    assert web_submit(api, t["code"], kid, {"answers": {"1": "a"}}).status_code == 200
    RENAMES.local._buckets.clear()
    feed(env, cb_update(kid, SetCb(action="name").pack()))
    feed(env, msg_update(kid, "Yangi Ismli"))
    sub = asyncio.run(repo.get_submission(repo.submission_id(t["id"], kid)))
    assert sub["student_name"] == "Yangi Ismli"
    codes = [api("PUT", "/api/me/name", kid, json={"name": f"Nomer {w}"}).status_code
             for w in ("Alisher", "Botir", "Sardor", "Jasur", "Anvar", "Doston")]
    assert 429 in codes and codes[0] == 200
    RENAMES.local._buckets.clear()


def test_static_redirect_rule_hides_sources():
    """Vercel repo ildizidagi fayllarni ham beradi — manba kodi ochilmasligi kerak (vercel.json redirects)."""
    import pathlib
    cfg = json.loads((pathlib.Path(__file__).parent.parent / "vercel.json").read_text())
    rx = re.compile("^" + cfg["redirects"][0]["source"] + "$")
    for path in ("/src/config.py", "/requirements.txt", "/firestore.rules", "/.env.example", "/scripts/x.py", "/docs/a.md"):
        assert rx.match(path), path
    for path in ("/", "/api/health", "/webapp/", "/webapp", "/webapp/js/core.js", "/404"):
        assert not rx.match(path), path


def test_hostile_numbers_do_not_crash(env):
    """Fuzz topgan holatlar: juda katta son, «²» belgisi, soxta muddat, milliardlik savol raqami."""
    from src.bot.keyboards import AdminCb
    from src.core.key_parser import KeyParseError, parse_key
    from src.db import repo
    _, _, s = env
    for raw in ("1a999999999b", "9" * 4400 + "a", "²a"):
        with pytest.raises(KeyParseError):
            parse_key(raw, require_contiguous=True)
    s.clear()
    feed(env, msg_update(ADMIN, "/fix_ruxsat 99999999999999999999"))
    feed(env, cb_update(ADMIN, AdminCb(action="del").pack()))
    feed(env, msg_update(ADMIN, "²"))
    feed(env, msg_update(ADMIN, "/cancel"))
    feed(env, cb_update(ADMIN, AdminCb(action="add_ok", uid=9901, days=10**9).pack()))
    assert "Kutilmagan xatolik" not in s.alltext(ADMIN)
    assert not (asyncio.run(repo.get_user(9901)) or {}).get("role") == "teacher"


def test_hostile_requests_never_500(env, api):
    """API fuzz topgan holatlar: band Firestore ID'lari, NaN, 9999-yil, buzuq webhook tanasi."""
    from fastapi.testclient import TestClient
    from src.main import app
    _, t = _group_test(ADMIN, [(8861, "Fuzz Bola")], env, "Fuzz holatlari")
    assert api("GET", "/api/my/results/__x__", 8861).status_code == 404
    assert api("DELETE", "/api/groups/__x__", ADMIN).status_code == 404
    assert api("GET", "/api/tests/%2e%2e/results", ADMIN).status_code == 404
    assert api("POST", f"/api/tests/by-code/{t['code']}/submit", 8861, content=b'{"answers":NaN}',
               ).status_code in (400, 422)
    far = {"deadline": "9999-12-31T23:59:59-12:00"}
    assert api("PATCH", f"/api/tests/{t['id']}", ADMIN, json=far).status_code == 400
    for gid in ("__x__", "a/b", ".."):
        assert api("POST", f"/api/tests/{t['id']}/copy", ADMIN, json={"group_id": gid}).status_code in (400, 403, 404), gid
    with TestClient(app) as c:
        for body in (b"", b"[]", b"{", b"[" * 100000):
            r = c.post("/api/webhook", content=body, headers={"X-Telegram-Bot-Api-Secret-Token": "whsecret"})
            assert r.status_code == 200, body[:10]
    _, _, s = env
    s.clear()
    feed(env, cb_update(ADMIN, "t:view:__x__:0"))
    assert "Kutilmagan xatolik" not in s.alltext(ADMIN) and [c["method"] for c in s.calls] == ["AnswerCallbackQuery"]


def test_fix_status_is_plain_for_client(env):
    """Oddiy foydalanuvchiga /fix_status havolasiz va texnik matnsiz; super-adminga to'liq."""
    from src.db import repo
    from src.db.client import db
    from src.services import fixreports as fx
    _, _, s = env
    client_id = 8871
    register(env, client_id, "Mijoz Ustoz")
    asyncio.run(fx.set_access(client_id, True))
    rid = asyncio.run(fx.create_report(client_id, [{"kind": "text", "text": "Tugma ishlamayapti"}]))
    db().collection(fx.FIX).document(str(rid)).update({"status": "pr-ready", "pr_url": "https://github.com/x/y/pull/9"})
    s.clear()
    feed(env, msg_update(client_id, "/fix_status"))
    mine = s.alltext(client_id)
    assert "tasdig'ingizni kutyapti" in mine and "http" not in mine and "PR" not in mine
    feed(env, msg_update(ADMIN, "/fix_status"))
    assert "pull/9" in s.alltext(ADMIN) and "PR tayyor" in s.alltext(ADMIN)
    asyncio.run(fx.set_access(client_id, False))


def test_fix_flow_keeps_one_status_message(env):
    """Qoralama xabari bitta; «Fix qil» uni holat xabariga aylantiradi va raqamini ishchi uchun saqlaydi."""
    from src.bot.keyboards import FixCb
    from src.services import fixreports as fx
    _, _, s = env
    who = 8881
    register(env, who, "Bitta Xabar")
    asyncio.run(fx.set_access(who, True))
    feed(env, msg_update(who, "/fix"))
    s.clear()
    feed(env, msg_update(who, "birinchi"))
    feed(env, msg_update(who, "ikkinchi"))
    assert [c["method"] for c in s.calls] == ["SendMessage", "DeleteMessage", "SendMessage"]
    s.clear()
    feed(env, cb_update(who, FixCb(action="go").pack()))
    assert [c["method"] for c in s.calls] == ["EditMessageText", "AnswerCallbackQuery"]
    r = asyncio.run(fx.recent(who, 1))[0]
    assert r["msgs"] == {str(who): 1} and f"Hisobot #{r['id']}" in html.unescape(s.calls[0]["text"]).replace("<b>", "").replace("</b>", "")
    asyncio.run(fx.set_status_msg(r["id"], who, 77))
    assert asyncio.run(fx.get(r["id"]))["msgs"] == {str(who): 77}
    asyncio.run(fx.set_access(who, False))


# ───────────── to'liq tekshiruv (dekabr) regressiyalari ─────────────

def test_bonus_survives_better_retake(env, api):
    """Bonus olgan o'quvchi keyingi urinishda yaxshiroq yechsa: bonus yangi natijaga ham qo'shiladi va statistika mos qoladi."""
    from src.db import repo
    _, t = _group_test(ADMIN, [(9101, "Bonusli Oquvchi")], env, "Bonus qayta", options={"max_attempts": 3})
    run = asyncio.run
    sid = repo.submission_id(t["id"], 9101)
    web_submit(api, t["code"], 9101, {"answers": {"1": "d", "2": "d"}})                                  # 0/2
    assert api("POST", f"/api/submissions/{sid}/bonus", ADMIN, json={"delta": 1}).json()["submission"]["percent"] == 50.0
    r = web_submit(api, t["code"], 9101, {"answers": {"1": "a", "2": "d"}}).json()["submission"]          # 1/2 + 1 bonus
    sub = run(repo.get_submission(sid))
    assert sub["correct"] == 1 and sub["bonus"] == 1 and sub["percent"] == 100.0 and sub["best_no"] == 2 and r["best_percent"] == 100.0
    assert run(repo.get_test(t["id"]))["stats"]["sum_percent"] == 100.0
    web_submit(api, t["code"], 9101, {"answers": {"1": "a", "2": "d"}})                                   # teng natija almashtirmaydi
    sub = run(repo.get_submission(sid))
    assert sub["best_no"] == 2 and sub["percent"] == 100.0 and run(repo.get_test(t["id"]))["stats"]["sum_percent"] == 100.0


def test_search_reads_pool_once(env, api, monkeypatch):
    """Qidiruv: har harfda hamma natijalar qayta o'qilmaydi; guruh o'zgarsa kesh yangilanadi; boshqa ustozga oqib chiqmaydi."""
    from src.db import repo
    from src.services import matrix
    g, _ = _group_test(ADMIN, [(9111, "Qidiruvchan Bola")], env, "Qidiruv guruhi")
    real, n = repo.list_owner_students, {"n": 0}

    async def counted(owner, *a):
        n["n"] += 1
        return await real(owner, *a)
    monkeypatch.setattr(repo, "list_owner_students", counted)
    monkeypatch.setattr(matrix, "_POOL", {})

    async def many():
        return [await matrix.search_students(ADMIN, "teacher", q) for q in ("qi", "qidir", "qidiruvchan")]
    assert all(any(x["id"] == 9111 for x in r) for r in asyncio.run(many())) and n["n"] == 1
    register(env, 9112, "Qidiruvchan Ikkinchi")
    asyncio.run(repo.add_member(g["id"], 9112, "Qidiruvchan Ikkinchi"))
    assert {9111, 9112} <= {x["id"] for x in asyncio.run(matrix.search_students(ADMIN, "teacher", "qidiruvchan"))}
    assert not asyncio.run(matrix.search_students(TEACHER2, "teacher", "qidiruvchan"))


def test_pending_shows_group_name(env, api):
    _group_test(ADMIN, [(9121, "Vazifali Bola")], env, "Nomli guruh")
    p = api("GET", "/api/my/pending", 9121).json()["pending"]
    assert [(x["title"], x["group"]) for x in p] == [("Nomli guruh", "Nomli guruh")]


def test_housekeeping_budget_and_isolation(env, monkeypatch):
    """Fon ishlari: bosqich yiqilsa qolganlari davom etadi; vaqt kam qolsa yangi bosqich boshlanmaydi; webhook orqali faqat production'da, 5 daqiqada 1 marta."""
    import src.web.routes_webhook as rw
    ran: list[str] = []

    def fake(name, result, fail=False):
        async def f(*a, budget_s: float = 0, **kw):
            assert 0 < budget_s < 60
            ran.append(name)
            if fail:
                raise RuntimeError("sinov")
            return result
        return f
    monkeypatch.setattr(rw, "process_missed_deadlines", fake("missed", {}, fail=True))
    monkeypatch.setattr(rw, "process_reminders", fake("remind", {}))
    monkeypatch.setattr(rw, "close_expired_tests", fake("close", ["1"]))
    from src.services import deadlines
    monkeypatch.setattr(deadlines, "_last_close", -1e9)
    for k in ("_digest_at", "_hook_at"):
        monkeypatch.setattr(rw, k, time.monotonic())
    monkeypatch.setattr(rw, "_house_at", -1e9)
    monkeypatch.setattr(rw, "_profile_done", True)
    assert asyncio.run(rw.housekeeping()) == {"warned": 0, "closed": 1} and ran == ["missed", "remind", "close"]
    ran.clear(); asyncio.run(rw.housekeeping(rw.HOUSE_MIN_LEFT_S + 0.0))
    assert ran == []                                                                # vaqt yetmasa hech biri boshlanmaydi
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.setattr(rw, "_house_at", -1e9)
    asyncio.run(rw._housekeeping_after_update(time.monotonic())); assert ran == []
    monkeypatch.setenv("VERCEL_ENV", "production")
    asyncio.run(rw._housekeeping_after_update(time.monotonic() - 30)); assert ran == []      # update'ning o'zi uzoq ishlagan
    asyncio.run(rw._housekeeping_after_update(time.monotonic())); assert ran == ["missed", "remind", "close"]
    asyncio.run(rw._housekeeping_after_update(time.monotonic())); assert len(ran) == 3       # 5 daqiqa o'tmagan


def test_far_dates_are_rejected(env, api):
    from src.bot.handlers.teacher_tests import parse_deadline
    from src.db.repo import now as repo_now
    _, t = _group_test(ADMIN, [(9131, "Uzoq Sana")], env, "Uzoq sana")
    api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"deadline": "2030-01-01T10:00:00Z"})
    assert api("PATCH", f"/api/tests/{t['id']}", ADMIN, json={"late_until": "9999-12-31T23:59:00Z"}).status_code == 400
    with pytest.raises(ValueError):
        parse_deadline("31.12.9999 23:59", repo_now())


def test_practice_mistakes(env, api):
    """Xatolar ustida ishlash: faqat yakunlangan va kaliti ochiq testlar; to'g'ri yechilgani ro'yxatdan chiqadi; natija o'zgarmaydi."""
    from src.core.test_draft import from_quick_key, parse_test_json
    from src.db import repo
    from src.services.test_flow import create_test
    run, kid, other = asyncio.run, 9141, 9142
    g = run(repo.create_group(ADMIN, "Mashq guruhi"))
    for u, nm in ((kid, "Mashqchi Bola"), (other, "Boshqa Bola")):
        register(env, u, nm)
        run(repo.add_member(g["id"], u, nm))
    draft = parse_test_json({"title": "Mashq testi", "questions": [
        {"type": "choice", "text": "1+1?", "options": {"A": "1", "B": "2"}, "answer": "B"},
        {"type": "open", "text": "1/2 + 1/4?", "answer": ["3/4", "0.75"]},
        {"type": "choice", "text": "2+2?", "options": {"A": "4", "B": "5", "C": "6"}, "answer": "A"}]})
    t = run(create_test(draft, owner_id=ADMIN, group_id=g["id"]))
    sheet = run(create_test(from_quick_key("Matnsiz varaqa", {1: "a", 2: "b"}), owner_id=ADMIN, group_id=g["id"]))
    for x, answers in ((t, {"1": "a", "3": "a"}), (sheet, {"1": "b"})):
        assert api("POST", f"/api/tests/by-code/{x['code']}/start", kid).status_code == 200
        assert api("POST", f"/api/tests/by-code/{x['code']}/submit", kid, json={"answers": answers}).status_code == 200

    def check(uid, num, answer="", tid=t["id"]):
        return api("POST", "/api/my/practice/check", uid, json={"test_id": tid, "num": num, "answer": answer})

    # Test hali davom etyapti — savol ham, javob ham berilmaydi
    assert api("GET", "/api/my/practice", kid).json() == {"tests": [], "left": 0, "total": 0}
    assert api("GET", f"/api/my/practice/questions?test_id={t['id']}", kid).json()["questions"] == []
    assert check(kid, 1).status_code == 404
    for x in (t, sheet):
        run(repo.update_test(x["id"], {"status": "finished"}))

    before = run(repo.get_submission(repo.submission_id(t["id"], kid)))
    ov = api("GET", "/api/my/practice", kid).json()
    assert [(x["test_id"], x["left"], x["total"]) for x in ov["tests"]] == [(t["id"], 2, 2)]     # matnsiz varaqa kirmaydi
    assert {r["test_id"]: r["mistakes"] for r in api("GET", "/api/my/results", kid).json()["results"]} == {t["id"]: 2, sheet["id"]: 0}
    assert api("GET", f"/api/my/results/{t['id']}", kid).json()["mistakes"] == 2
    qs = api("GET", "/api/my/practice/questions", kid).json()
    assert sorted(q["num"] for q in qs["questions"]) == [1, 2] and qs["left"] == 2
    assert all(set(q) == {"test_id", "title", "num", "type", "options_count", "text", "options"} for q in qs["questions"])

    assert check(kid, 1, "a").json() == {"correct": False, "answer": ["b"]}
    assert check(kid, 2).json() == {"correct": False, "answer": ["3/4", "0.75"]}      # «bilmayman»
    assert api("GET", "/api/my/practice", kid).json()["left"] == 2
    assert check(kid, 2, "0,75").json()["correct"] is True and check(kid, 2, "3/4").json()["correct"] is True
    assert [q["num"] for q in api("GET", f"/api/my/practice/questions?test_id={t['id']}", kid).json()["questions"]] == [1]
    assert check(kid, 1, "B").json()["correct"] is True
    assert api("GET", "/api/my/practice", kid).json()["left"] == 0
    after = run(repo.get_submission(repo.submission_id(t["id"], kid)))
    assert sorted(after.pop("fixed")) == [1, 2] and after == before                    # ball, foiz, xatolar o'zgarmaydi

    # To'g'ri yechilgan savol, yechmagan o'quvchi, matnsiz test, yopilgan kalit, g'alati ID — 404/422
    assert check(kid, 3, "a").status_code == 404 and check(other, 1, "b").status_code == 404
    assert check(kid, 2, "b", sheet["id"]).status_code == 404
    for tid in ("__x__", "a/b", "..", "", "t_" + "x" * 99):
        assert check(kid, 1, "b", tid).status_code == 422, tid
    assert api("GET", "/api/my/practice/questions?test_id=__x__", kid).status_code == 422
    assert check(kid, 10 ** 9).status_code == 422 and check(kid, 1, "x" * 501).status_code == 422
    run(repo.update_test(t["id"], {"reveal_key": False}))
    assert check(kid, 1, "b").status_code == 404 and api("GET", "/api/my/practice", kid).json()["tests"] == []
    run(repo.mark_fixed("yoq_1", 1))                                                     # o'chirilgan natija — xatosiz


def test_practice_session_is_capped(env, api):
    from src.core.test_draft import parse_test_json
    from src.db import repo
    from src.services import practice
    from src.services.test_flow import create_test
    register(env, 9151, "Ko'p Xatoli")
    draft = parse_test_json({"title": "Katta test", "questions": [
        {"type": "choice", "text": f"{i}?", "options": {"A": "1", "B": "2"}, "answer": "A"} for i in range(30)]})
    t = asyncio.run(create_test(draft, owner_id=ADMIN, group_id=None))
    web_submit(api, t["code"], 9151, {"answers": {"1": "a"}})
    asyncio.run(repo.update_test(t["id"], {"status": "finished"}))
    d = api("GET", "/api/my/practice/questions", 9151).json()
    assert d["left"] == 29 and len(d["questions"]) == practice.SESSION_MAX == len({q["num"] for q in d["questions"]})
