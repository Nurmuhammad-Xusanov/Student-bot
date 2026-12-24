"""Claude (telefondagi ilova) uchun MCP serveri: ustoz Claude orqali test yaratadi va guruhga Telegram orqali yuboradi.

Ulash: botda ⚙️ Sozlamalar → «🤖 Claude bilan ulash» maxfiy havola beradi (https://…/api/mcp/<token>).
Claude'da: Sozlamalar → Konnektorlar → «Maxsus konnektor qo'shish» → shu havola. Token — ustozning shaxsiy kaliti
(bazada faqat xesh saqlanadi), «Yangi havola» eskisini bekor qiladi. Protokol: MCP (Streamable HTTP, JSON-RPC, holatsiz)."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from src.bot.handlers.teacher_tests import parse_deadline
from src.bot.loader import bot_session
from src.config import get_settings
from src.core.grading import rank
from src.core.ratelimit import DistributedLimiter
from src.core.test_draft import DraftError, parse_test_json
from src.db import repo
from src.services.roles import effective_role, is_teacher
from src.services.test_flow import announce_homework, clamp_attempts, create_test
from src.web.limits import client_ip

log = logging.getLogger(__name__)
router = APIRouter()
LIMITER = DistributedLimiter("mcp", capacity=60, per_seconds=3600)   # ustoz tokeni bo'yicha soatiga 60 ta amal
FAIL = DistributedLimiter("mcpfail", capacity=20, per_seconds=60)    # noto'g'ri havola bilan urinishlar (IP bo'yicha)

_BLOCKED: dict[str, float] = {}   # IP → shu vaqtgacha bazaga umuman murojaat qilinmaydi (bepul o'qish limitini himoya)
TOKEN_TTL = timedelta(days=90)
SUPPORTED = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,80}$")

INSTRUCTIONS = (
    "Ibratli Study: ustoz uchun test yaratish va o'quvchilar guruhiga Telegram orqali yuborish.\n"
    "- Avval list_groups bilan guruhlarni ko'ring. Testni FAQAT ustoz aniq so'raganda va guruh aniq bo'lganda yuboring; "
    "yuborishdan oldin ustozdan guruh va muddatni tasdiqlating.\n"
    "- Savollarda formulalar uchun LaTeX ishlating: $x^2-5x+6=0$. Tanlovli savolda options (A, B, C, D...) va answer (masalan \"B\"), "
    "ochiq savolda answer — to'g'ri javoblar ro'yxati (masalan [\"3/4\", \"0.75\"]).\n"
    "- Matn o'zbek tilida (lotin).")

TOOLS = [
    {"name": "list_groups", "description": "Ustozning guruhlari (id, nom, o'quvchilar soni). Testni yuborish uchun guruhni shu yerdan tanlang.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "create_test",
     "description": ("Yangi test yaratadi. group berilsa — shu guruhning har bir o'quvchisiga Telegramda «Yangi uyga vazifa» xabari ketadi "
                     "(ustoz tasdiqlagandan keyingina bering). group berilmasa — ochiq test: faqat kod qaytadi, hech kimga xabar bormaydi."),
     "inputSchema": {"type": "object", "required": ["title", "questions"], "properties": {
         "title": {"type": "string", "description": "Test nomi"},
         "group": {"type": "string", "description": "Guruh nomi yoki id (list_groups dan). Bo'sh qoldirilsa — ochiq test"},
         "deadline": {"type": "string", "description": "Tugash vaqti, Toshkent vaqti bilan: '25.12.2026 18:00' (ixtiyoriy)"},
         "max_attempts": {"type": "integer", "minimum": 1, "maximum": 3, "description": "Urinishlar soni (standart 1)"},
         "keyboard_type": {"type": "string", "enum": ["math", "text"], "description": "Ochiq javob klaviaturasi (standart math)"},
         "questions": {"type": "array", "minItems": 1, "maxItems": 100, "items": {"type": "object", "required": ["type", "text", "answer"], "properties": {
             "type": {"type": "string", "enum": ["choice", "open"]},
             "text": {"type": "string", "description": "Savol matni (LaTeX: $...$)"},
             "options": {"type": "object", "description": "choice uchun: {\"A\": \"...\", \"B\": \"...\"}"},
             "answer": {"description": "choice: \"B\"; open: [\"3/4\", \"0.75\"]"}}}}}}},
    {"name": "list_tests", "description": "Ustozning oxirgi testlari: kod, nom, guruh, holat, nechta o'quvchi yechgan, o'rtacha.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 20}}}},
    {"name": "get_results", "description": "Test natijalari reytingi (har kimning eng yaxshi urinishi) va hali yechmaganlar. Kod bo'yicha.",
     "inputSchema": {"type": "object", "required": ["code"], "properties": {"code": {"type": "integer", "description": "Test kodi (6 xonali)"}}}},
]


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _ok(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": False}


def _err(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": True}


async def _resolve_group(uid: int, ref: str) -> tuple[dict | None, str | None]:
    groups = await repo.list_owner_groups(uid)
    ref = (ref or "").strip()
    by_id = [g for g in groups if g["id"] == ref]
    if by_id:
        return by_id[0], None
    exact = [g for g in groups if g["name"].strip().casefold() == ref.casefold()]
    part = exact or [g for g in groups if ref.casefold() in g["name"].casefold()]
    if len(part) == 1:
        return part[0], None
    names = ", ".join(f"«{g['name']}»" for g in (part or groups)) or "guruh yo'q"
    return None, (f"«{ref}» guruhi topilmadi. Mavjud guruhlar: {names}." if not part else f"«{ref}» bir nechta guruhga mos: {names}. Aniqroq yozing.")


async def _create(uid: int, args: dict) -> dict:
    group = None
    if (args.get("group") or "").strip():
        group, why = await _resolve_group(uid, args["group"])
        if not group:
            return _err(why)
    deadline = None
    if (args.get("deadline") or "").strip():
        now_local = datetime.now(get_settings().tz)
        try:
            deadline = parse_deadline(str(args["deadline"]), now_local)
        except ValueError:
            return _err("Muddat formati noto'g'ri. Misol: 25.12.2026 18:00")
        if deadline <= now_local:
            return _err("Tugash vaqti kelajakda bo'lishi kerak.")
    try:
        draft = parse_test_json({"title": args.get("title"), "keyboard_type": args.get("keyboard_type") or "math",
                                 "questions": args.get("questions")})
    except DraftError as e:
        return _err("Test tuzilmasida xato:\n- " + "\n- ".join(e.errors[:15]))
    t = await create_test(draft, owner_id=uid, group_id=group["id"] if group else None, deadline=deadline,
                          options={"max_attempts": clamp_attempts(args.get("max_attempts"))})
    sent = {"sent": 0, "total": 0}
    if group:
        try:
            async with bot_session() as bot:
                sent = await announce_homework(bot, t, group)
        except Exception:  # noqa: BLE001
            log.exception("mcp announce failed")
    where = f"«{group['name']}» guruhiga yuborildi ({sent['sent']}/{sent['total']} o'quvchi)" if group else "ochiq test (hech kimga yuborilmadi)"
    return _ok(f"✅ Test yaratildi: «{t['title']}» · {t['question_count']} savol · kod {t['code']}\n{where}\n"
               f"Havola: {get_settings().bot_link('t_' + str(t['code']))}")


async def _call_tool(uid: int, name: str, args: dict) -> dict:
    if name == "list_groups":
        groups = await repo.list_owner_groups(uid)
        if not groups:
            return _ok("Guruh yo'q.")
        return _ok("\n".join(f"- {g['name']} (id: {g['id']}) · {g.get('member_count', 0)} o'quvchi" for g in groups))
    if name == "create_test":
        return await _create(uid, args)
    if name == "list_tests":
        tests = await repo.list_owner_tests(uid)
        tests = sorted(tests, key=lambda t: t["created_at"], reverse=True)[: max(1, min(20, int(args.get("limit") or 10)))]
        if not tests:
            return _ok("Hali test yo'q.")
        groups = {g["id"]: g["name"] for g in await repo.list_owner_groups(uid)}
        return _ok("\n".join(f"- #{t['code']} «{t['title']}» · {groups.get(t.get('group_id'), 'ochiq')} · "
                             f"{'faol' if t['status'] == 'active' else 'yakunlangan'} · yechgan {t['stats']['submissions']}" for t in tests))
    if name == "get_results":
        try:
            code = int(args.get("code"))
        except (TypeError, ValueError):
            return _err("Test kodi raqam bo'lishi kerak.")
        t = await repo.get_test_by_code(code)
        if not t or t["owner_id"] != uid:
            return _err("Bunday test topilmadi.")
        subs, group = await asyncio.gather(repo.list_test_submissions(t["id"]),
                                           repo.get_group(t["group_id"]) if t.get("group_id") else asyncio.sleep(0, None))
        lines = [f"«{t['title']}» · {len(subs)} ta natija"]
        lines += [f"{pl}. {s['student_name']} — {s['percent']:g}% ({s['correct']}/{s['total']})" for pl, s in rank(subs)]
        if group:
            solved = {s["student_id"] for s in subs}
            miss = [m.get("name") or "" for u, m in (group.get("members") or {}).items() if int(u) not in solved and int(u) != uid]
            if miss:
                lines.append("Yechmaganlar: " + ", ".join(miss))
        return _ok("\n".join(lines))
    return _err("Noma'lum amal.")


async def _handle(uid: int, msg: dict) -> dict | None:
    method, mid, params = msg.get("method"), msg.get("id"), msg.get("params")
    params = params if isinstance(params, dict) else {}
    if mid is None:   # bildirishnoma (masalan notifications/initialized) — javob kerak emas
        return None

    def result(r: Any) -> dict:
        return {"jsonrpc": "2.0", "id": mid, "result": r}

    if method == "initialize":
        want = str(params.get("protocolVersion") or "")
        return result({"protocolVersion": want if want in SUPPORTED else SUPPORTED[2], "capabilities": {"tools": {}},
                       "serverInfo": {"name": "ibratli-study", "version": "1.0"}, "instructions": INSTRUCTIONS})
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if not any(t["name"] == name for t in TOOLS):
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "Noma'lum amal"}}
        if not await LIMITER.hit(f"u{uid}"):
            return result(_err("Juda ko'p so'rov. Birozdan keyin qayta urinib ko'ring."))
        try:
            args = params.get("arguments")
            return result(await _call_tool(uid, name, args if isinstance(args, dict) else {}))
        except Exception:  # noqa: BLE001
            log.exception("mcp tool %s failed", name)
            return result(_err("Serverda xatolik. Birozdan keyin qayta urinib ko'ring."))
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Metod topilmadi"}}


@router.post("/api/mcp/{token}")
async def mcp(token: str, request: Request) -> Response:
    ip = client_ip(request)
    if _BLOCKED.get(ip, 0) > time.monotonic():
        raise HTTPException(429, "Juda ko'p urinish.")
    user = await repo.get_user_by_mcp_hash(_token_hash(token)) if TOKEN_RE.match(token) else None
    created = (user or {}).get("mcp_created")
    expired = bool(created) and (repo.now() - created) > TOKEN_TTL   # havola 90 kundan keyin o'zi bekor bo'ladi (yangisini yaratish kerak)
    if not user or expired or not is_teacher(effective_role(int(user["id"]), user)):
        if not await FAIL.hit(ip):
            if len(_BLOCKED) >= 10_000:
                _BLOCKED.clear()
            _BLOCKED[ip] = time.monotonic() + 60
            raise HTTPException(429, "Juda ko'p urinish.")
        raise HTTPException(404, "Topilmadi")   # noto'g'ri/bekor qilingan havola yoki ustozlik tugagan
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return Response('{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}', media_type="application/json", status_code=400)
    uid = int(user["id"])
    if isinstance(body, list):
        out = [r for r in [await _handle(uid, m) for m in body[:20] if isinstance(m, dict)] if r]
        return Response(__import__("json").dumps(out), media_type="application/json") if out else Response(status_code=202)
    if not isinstance(body, dict):
        return Response(status_code=400)
    res = await _handle(uid, body)
    return Response(status_code=202) if res is None else Response(__import__("json").dumps(res), media_type="application/json")


@router.get("/api/mcp/{token}")
async def mcp_get(token: str) -> Response:
    return Response(status_code=405, headers={"Allow": "POST"})   # SSE oqimi kerak emas (holatsiz server)
