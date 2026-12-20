"""Demo ma'lumotlar: guruh, soxta o'quvchilar, testlar va natijalar (ko'rsatish/tekshirish uchun).

    set -a && . ./.env && set +a && .venv/bin/python scripts/demo_seed.py --owner <ustoz_tg_id>
    set -a && . ./.env && set +a && .venv/bin/python scripts/demo_seed.py --clean

Barcha yozuvlar `demo: true` bilan belgilanadi. Natijalar to'g'ridan-to'g'ri bazaga yoziladi —
Telegram'ga hech qanday xabar yuborilmaydi. O'quvchilar ID'lari soxta (9100000001...).
"""
from __future__ import annotations

import argparse
import asyncio
import random
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.grading import grade  # noqa: E402
from src.core.test_draft import from_manual, from_quick_key, parse_test_json  # noqa: E402
from src.db import repo  # noqa: E402
from google.cloud.firestore_v1.base_query import FieldFilter  # noqa: E402

from src.db.client import db  # noqa: E402
from src.services.test_flow import create_test  # noqa: E402

STUDENTS = ["Ali Valiyev", "Zarina Karimova", "Bobur Toshmatov", "Madina Rahimova", "Jasur Qodirov",
            "Nilufar Ismoilova", "Sardor Yusupov", "Dilnoza Ahmedova", "Otabek Nazarov", "Shahnoza Ergasheva"]
STUDENTS2 = ["Feruza Rahimova", "Feruza Rahimova", "Sevinch Qodirova", "Jahongir Aliyev", "Bekzod Hamidov"]   # ismdosh juftlik — takror-ism ogohlantirishini ko'rsatish uchun (to'qima ismlar)
BASE_ID = 9_100_000_001
BASE_ID2 = 9_100_000_101
# Har bir o'quvchining "kuchi" (to'g'ri javob ehtimoli) — natijalar turlicha chiqishi uchun
SKILL = [0.95, 0.9, 0.55, 0.8, 0.35, 0.7, 0.85, 0.6, 0.45, 1.0]
SKILL2 = [0.8, 0.8, 1.0, 0.95, 0.9]

ALGEBRA = {
    "title": "Algebra: Kvadrat tenglamalar", "keyboard_type": "math",
    "questions": [
        {"type": "choice", "text": "$x^2 - 5x + 6 = 0$ tenglamaning ildizlari yig'indisi nechaga teng?",
         "options": {"A": "$5$", "B": "$6$", "C": "$-5$", "D": "$1$"}, "answer": "A"},
        {"type": "choice", "text": "Diskriminant formulasi qaysi?",
         "options": {"A": "$b^2-4ac$", "B": "$b^2+4ac$", "C": "$4ac-b^2$", "D": "$\\sqrt{b^2-4ac}$"}, "answer": "A"},
        {"type": "choice", "text": "$x^2 = 49$ tenglamaning musbat ildizi:",
         "options": {"A": "$5$", "B": "$7$", "C": "$9$", "D": "$49$"}, "answer": "B"},
        {"type": "open", "text": "$x^2 - 9 = 0$ tenglamaning musbat ildizini yozing", "answer": ["3"]},
        {"type": "open", "text": "Hisoblang: $\\frac{1}{2} + \\frac{1}{4}$", "answer": ["3/4", "0.75"]},
        {"type": "choice", "text": "$(x-2)(x+3)=0$ tenglamaning ildizlari:",
         "options": {"A": "$2; 3$", "B": "$-2; 3$", "C": "$2; -3$", "D": "$-2; -3$"}, "answer": "C"},
    ],
}
MANTIQ = {
    "title": "Mantiqiy savollar (ochiq test)", "keyboard_type": "math",
    "questions": [
        {"type": "choice", "text": "Ketma-ketlikni davom ettiring: $2, 4, 8, 16, \\dots$",
         "options": {"A": "$24$", "B": "$32$", "C": "$30$", "D": "$20$"}, "answer": "B"},
        {"type": "choice", "text": "Agar $3x + 2 = 11$ bo'lsa, $x$ = ?",
         "options": {"A": "$2$", "B": "$3$", "C": "$4$", "D": "$5$"}, "answer": "B"},
        {"type": "open", "text": "$\\sqrt{144}$ ni hisoblang", "answer": ["12"]},
        {"type": "open", "text": "$0.25$ ni oddiy kasr ko'rinishida yozing", "answer": ["1/4", "0.25"]},
        {"type": "choice", "text": "Uchburchak ichki burchaklari yig'indisi:",
         "options": {"A": "$90^\\circ$", "B": "$180^\\circ$", "C": "$270^\\circ$", "D": "$360^\\circ$"}, "answer": "B"},
    ],
}
KASRLAR = {
    "title": "Kasrlar va foizlar", "keyboard_type": "math",
    "questions": [{"type": "open", "answers": a} for a in
                  (["1/2", "0.5"], ["3/4", "0.75"], ["20"], ["1/5", "0.2"], ["150"])],
}
GEOMETRIYA_KEY = "bcadbacdba"


def wrong_choice(correct: str, count: int, rnd: random.Random) -> str:
    return rnd.choice([c for c in "abcde"[:count] if c != correct])


def answers_for(test: dict, key: dict, skill: float, rnd: random.Random) -> dict[str, str]:
    out = {}
    for n, qt in enumerate(test["question_types"], 1):
        if rnd.random() < 0.05:
            continue  # ba'zan javobsiz qoldiradi
        right = key[str(n)][0]
        if rnd.random() < skill:
            out[str(n)] = right
        elif qt == "c":
            out[str(n)] = wrong_choice(right, int(test["options_count"][n - 1]), rnd)
        else:
            out[str(n)] = rnd.choice(["2", "1/3", "0.4", "5"])
    return out


async def add_submission(test: dict, key: dict, uid: int, name: str, skill: float, rnd: random.Random,
                         when, late: bool = False, bonus: float = 0, attempts: int = 1) -> None:
    """Natija yozadi (Telegram'ga xabar yubormaydi). attempts>1 — qayta urinishlar: eng yaxshisi saqlanadi."""
    from src.core.grading import calc_percent
    for no in range(1, attempts + 1):
        answers = answers_for(test, key, min(1.0, skill + (no - 1) * 0.12), rnd)
        g = grade(answers, key, test["question_types"])
        spent = timedelta(minutes=rnd.randint(6, 48), seconds=rnd.randint(0, 59))
        at = when + timedelta(hours=2 * (no - 1))
        await repo.create_submission({
            "test_id": test["id"], "test_code": test["code"], "test_title": test["title"],
            "group_id": test.get("group_id"), "owner_id": test["owner_id"], "student_id": uid, "student_name": name,
            "answers": answers, "wrong": g.wrong, "correct": g.correct, "total": g.total, "bonus": bonus,
            "percent": calc_percent(g.correct, bonus, g.total), "source": "webapp", "submitted_at": at,
            "started_at": at - spent, "is_late": late, "demo": True,
        }, max_attempts=max(attempts, 1))


def mark_demo(collection: str, doc_id: str) -> None:
    db().collection(collection).document(doc_id).update({"demo": True})


async def seed(owner: int) -> None:
    rnd = random.Random(42)
    now = repo.now()
    owner_doc = await repo.get_user(owner)
    if not owner_doc:
        sys.exit(f"Ustoz {owner} topilmadi — avval botda /start bosilgan bo'lishi kerak.")

    group = await repo.create_group(owner, "11-A Matematika (demo)")
    mark_demo("groups", group["id"])
    students = []
    for i, name in enumerate(STUDENTS):
        uid = BASE_ID + i
        await repo.register_user(uid, name, None)
        db().collection("users").document(str(uid)).update({"demo": True})
        await repo.add_member(group["id"], uid, name)
        students.append((uid, name, SKILL[i]))

    async def mk(draft, group_id, **kw):
        t = await create_test(draft, owner_id=owner, group_id=group_id, **kw)
        mark_demo("tests", t["id"])
        db().collection("tests").document(t["id"]).update({"missed_notified": True})   # soxta o'quvchilarga ogohlantirish ketmasin
        return t, await repo.get_key(t["id"])

    # 1) Uyga vazifa, muddati o'tgan — kimdir topshirmagan (❌), kimdir kechikkan (⏰)
    t1, k1 = await mk(parse_test_json(ALGEBRA), group["id"], deadline=now + timedelta(minutes=1),
                      options={"accept_late": True})
    for j, (uid, name, sk) in enumerate(students):
        if j in (4, 8):
            continue
        await add_submission(t1, k1, uid, name, sk, rnd, now - timedelta(days=3, hours=j), late=(j == 6),
                             bonus=1 if j == 2 else 0)
    await repo.update_test(t1["id"], {"deadline": now - timedelta(days=1)})

    # 2) Uyga vazifa, faqat javob varaqasi (tezkor kalit), muddatsiz
    t2, k2 = await mk(from_quick_key("Geometriya: Uchburchaklar", {i + 1: c for i, c in enumerate(GEOMETRIYA_KEY)}),
                      group["id"])
    for j, (uid, name, sk) in enumerate(students):
        if j in (4,):
            continue
        await add_submission(t2, k2, uid, name, sk, rnd, now - timedelta(days=2, hours=j))

    # 3) Uyga vazifa, ochiq javobli, muddati hali bor — ko'pchilik hali topshirmagan (⏳)
    t3, k3 = await mk(from_manual({"title": KASRLAR["title"], "keyboard_type": "math",
                                   "questions": KASRLAR["questions"]}), group["id"],
                      deadline=now + timedelta(days=3))
    for j, (uid, name, sk) in enumerate(students[:4]):
        await add_submission(t3, k3, uid, name, sk, rnd, now - timedelta(hours=5 - j))

    # 4) Ochiq test — kodni bilgan har kim yecha oladi (tekshiruvchi uchun)
    t4, k4 = await mk(parse_test_json(MANTIQ), None)
    for j, (uid, name, sk) in enumerate(students[:6]):
        await add_submission(t4, k4, uid, name, sk, rnd, now - timedelta(hours=20 - j))

    # 5) Ikkinchi guruh (sinf): ismdosh ikki akkaunt + 3 martalik urinishli test
    group2 = await repo.create_group(owner, "3-sinf (demo)")
    mark_demo("groups", group2["id"])
    students2 = []
    for i, name in enumerate(STUDENTS2):
        uid = BASE_ID2 + i
        await repo.register_user(uid, name, None)
        db().collection("users").document(str(uid)).update({"demo": True})
        await repo.add_member(group2["id"], uid, name)
        students2.append((uid, name, SKILL2[i]))
    t5, k5 = await mk(parse_test_json(ALGEBRA), group2["id"], deadline=now + timedelta(days=2), options={"max_attempts": 3})
    for j, (uid, name, sk) in enumerate(students2):
        if j == 1:
            continue   # ismdosh ikkinchi akkaunt hali topshirmagan
        await add_submission(t5, k5, uid, name, sk, rnd, now - timedelta(hours=30 - j), attempts=(1, 1, 2, 3, 2)[j])
    t6, k6 = await mk(from_quick_key("Matematika: tezkor nazorat", {1: "a", 2: "c", 3: "b", 4: "d", 5: "a"}), group2["id"],
                      deadline=now - timedelta(hours=6))
    for j, (uid, name, sk) in enumerate(students2[:3]):
        await add_submission(t6, k6, uid, name, sk, rnd, now - timedelta(hours=40 - j))

    print(f"Guruh: {group['name']}  ({group['id']})")
    print(f"Guruh: {group2['name']}  ({group2['id']}) — {len(students2)} ta o'quvchi")
    for t in (t5, t6):
        print(f"  #{t['code']:<4} {t['title']}")
    for t in (t1, t2, t3, t4):
        print(f"  #{t['code']:<4} {t['title']}")
    print(f"O'quvchilar: {len(students)} ta (demo)")


async def add_test(owner: int) -> None:
    """Mavjud demo guruhlarga yangi (faol) uyga vazifa beradi: ba'zilar topshirgan, ba'zilar boshlagan, qolganlari hali yo'q."""
    rnd = random.Random(7)
    now = repo.now()
    groups = {g.to_dict()["name"]: g.id for g in db().collection("groups").where(filter=FieldFilter("demo", "==", True)).stream()}
    g1, g2 = groups.get("11-A Matematika (demo)"), groups.get("3-sinf (demo)")
    if not g1 or not g2:
        sys.exit("Demo guruhlar topilmadi — avval --owner bilan yarating.")

    async def mk(draft, gid, **kw):
        t = await create_test(draft, owner_id=owner, group_id=gid, **kw)
        mark_demo("tests", t["id"])
        db().collection("tests").document(t["id"]).update({"missed_notified": True})   # soxta o'quvchilarga ogohlantirish ketmasin
        return t, await repo.get_key(t["id"])

    key10 = {i + 1: c for i, c in enumerate("badcbadcba")}
    t, k = await mk(from_quick_key("Ko'paytirish jadvali (yangi vazifa)", key10), g1,
                    deadline=now + timedelta(days=1), options={"max_attempts": 2})
    members = [(int(u), m["name"]) for u, m in (await repo.get_group(g1))["members"].items() if int(u) != owner]
    members.sort()
    for j, (uid, name) in enumerate(members):
        sk = SKILL[uid - BASE_ID] if 0 <= uid - BASE_ID < len(SKILL) else 0.6
        if j < 6:
            await add_submission(t, k, uid, name, sk, rnd, now - timedelta(hours=6 - j), attempts=2 if j == 3 else 1)
        elif j == 6:   # boshlagan, vaqti tugab topshirmagan (urinish sarflangan)
            old = now - timedelta(hours=3)
            db().collection("tests").document(t["id"]).collection("attempts").document(str(uid)).set(
                {"student_id": uid, "no": 1, "started_at": old, "expires_at": old + timedelta(minutes=60), "demo": True})
        elif j == 7:   # hozir yechyapti
            db().collection("tests").document(t["id"]).collection("attempts").document(str(uid)).set(
                {"student_id": uid, "no": 1, "started_at": now - timedelta(minutes=12), "expires_at": now + timedelta(minutes=48), "demo": True})
        # qolganlari hali boshlamagan
    t2, k2 = await mk(from_quick_key("Qo'shish va ayirish (yangi vazifa)", {1: "a", 2: "c", 3: "b", 4: "d", 5: "a", 6: "b"}), g2,
                      deadline=now + timedelta(days=2))
    m2 = sorted((int(u), m["name"]) for u, m in (await repo.get_group(g2))["members"].items() if int(u) != owner)
    for j, (uid, name) in enumerate(m2[:3]):
        await add_submission(t2, k2, uid, name, SKILL2[uid - BASE_ID2] if 0 <= uid - BASE_ID2 < len(SKILL2) else 0.8, rnd, now - timedelta(hours=4 - j))
    print(f"11-A: #{t['code']} {t['title']} — {len(members)} o'quvchi: 6 topshirgan, 1 vaqti tugagan, 1 yechyapti, qolgani kutmoqda")
    print(f"3-sinf: #{t2['code']} {t2['title']} — {len(m2)} o'quvchidan 3 tasi topshirgan")


async def clean() -> None:
    c = db()
    counts = {}
    for col in ("submissions", "tests", "groups", "users"):
        docs = list(c.collection(col).where(filter=FieldFilter("demo", "==", True)).stream())
        for s in docs:
            if col == "tests":
                for sub in ("private", "content", "attempts"):
                    for d in s.reference.collection(sub).stream():
                        d.reference.delete()
            s.reference.delete()
        counts[col] = len(docs)
    print("O'chirildi:", counts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", type=int, help="Demo ma'lumotlar egasi (ustoz) Telegram ID")
    ap.add_argument("--add-test", action="store_true", help="Demo guruhlarga yangi faol uyga vazifa berish (--owner bilan)")
    ap.add_argument("--clean", action="store_true", help="Barcha demo ma'lumotlarni o'chirish")
    a = ap.parse_args()
    if a.clean:
        asyncio.run(clean())
    elif a.add_test and a.owner:
        asyncio.run(add_test(a.owner))
    elif a.owner:
        asyncio.run(seed(a.owner))
    else:
        ap.error("--owner yoki --clean kerak")
