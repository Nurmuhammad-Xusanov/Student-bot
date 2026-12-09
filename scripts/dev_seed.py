"""Emulyatorga sinov ma'lumotlarini yozadi va Mini App uchun imzolangan dev-havolalarni chiqaradi."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
import urllib.request
from datetime import timedelta
from urllib.parse import quote, urlencode

from dev_server import DEV_TOKEN, loader  # noqa: F401  (env + soxta bot)
from src.core.test_draft import from_quick_key, parse_test_json
from src.db import repo
from src.services.submission_flow import submit
from src.services.test_flow import create_test

ADMIN, TEACHER, STUDENTS = 1, 2, [(3, "Ali Valiyev"), (4, "Zarina Karimova"), (5, "Bobur Toshmatov")]


def init_data(uid: int, name: str) -> str:
    fields = {"auth_date": str(int(time.time())), "query_id": "dev",
              "user": json.dumps({"id": uid, "first_name": name, "username": f"user{uid}"})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", DEV_TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


MATH_JSON = {
    "title": "Kvadrat tenglamalar", "keyboard_type": "math",
    "questions": [
        {"type": "choice", "text": "$x^2 - 5x + 6 = 0$ tenglamaning ildizlari yig'indisi nechaga teng?",
         "options": {"A": "$5$", "B": "$6$", "C": "$-5$", "D": "$1$"}, "answer": "A"},
        {"type": "open", "text": "Hisoblang: $\\frac{1}{2} + \\frac{1}{4}$", "answer": ["3/4", "0.75"]},
        {"type": "choice", "text": "Diskriminant formulasi:",
         "options": {"A": "$b^2-4ac$", "B": "$b^2+4ac$", "C": "$4ac-b^2$", "D": "$\\sqrt{b^2-4ac}$"}, "answer": "A"},
        {"type": "open", "text": "$\\sqrt{16} \\cdot \\pi$ ni $\\pi$ orqali yozing", "answer": ["4π", "4pi"]},
    ],
}


async def main() -> None:
    host = __import__("os").environ["FIRESTORE_EMULATOR_HOST"]
    urllib.request.urlopen(urllib.request.Request(
        f"http://{host}/emulator/v1/projects/demo-testbot/databases/(default)/documents", method="DELETE"))

    await repo.register_user(ADMIN, "Admin Bek", "admin")
    await repo.register_user(TEACHER, "Ustoz Aliyev", "ustoz")
    await repo.set_role(TEACHER, "teacher")
    group = await repo.create_group(TEACHER, "11-A Matematika")
    for uid, name in STUDENTS:
        await repo.register_user(uid, name, f"user{uid}")
        await repo.add_member(group["id"], uid, name)

    t1 = await create_test(from_quick_key("Algebra 1-dars", {i + 1: c for i, c in enumerate("abcdeabcde")}),
                           owner_id=TEACHER, group_id=group["id"])
    t2 = await create_test(parse_test_json(MATH_JSON), owner_id=TEACHER, group_id=group["id"],
                           deadline=repo.now() + timedelta(days=2))
    t3 = await create_test(from_quick_key("Ochiq test", {1: "a", 2: "b", 3: "c"}), owner_id=TEACHER, group_id=None)

    users = {u: await repo.get_user(u) for u, _ in STUDENTS}
    bot = loader.make_bot()
    await submit(bot, uid=3, user=users[3], role="student", code=t1["code"], source="bot_text",
                 raw_answers=dict(zip(map(str, range(1, 11)), "abcdeabcda")))
    await submit(bot, uid=4, user=users[4], role="student", code=t1["code"], source="bot_text",
                 raw_answers=dict(zip(map(str, range(1, 11)), "abccebbcde")))
    await repo.start_attempt(t2["id"], 3, 60)   # Mini App oqimi: avval «Boshlash»
    await submit(bot, uid=3, user=users[3], role="student", code=t2["code"], source="webapp",
                 raw_answers={"1": "a", "2": "0,75", "3": "b", "4": "4π"})

    base = "http://localhost:8000/webapp/"
    print("\nGuruh:", group["id"], "| testlar:", t1["code"], t2["code"], t3["code"])
    for uid, name, r in [(TEACHER, "Ustoz", "dashboard"), (5, "Bobur (o'quvchi)", f"solve/{t2['code']}"),
                         (ADMIN, "Admin", "")]:
        print(f"{name}: {base}?r={r}&dev_init={quote(init_data(uid, name))}")


asyncio.run(main())
