"""Eski (ketma-ket, taxmin qilish oson) test kodlarini tasodifiy 6 xonali kodlarga almashtiradi.

    set -a && . ./.env && set +a
    .venv/bin/python scripts/recode_tests.py             # faqat nima o'zgarishini ko'rsatadi (quruq ishga tushirish)
    .venv/bin/python scripts/recode_tests.py --apply     # almashtiradi
    ... --include-demo                                    # demo testlarni ham (odatda tegilmaydi)
Diqqat: eski kod bilan ulashilgan havolalar (t.me/...?start=t_<kod>) ishlamay qoladi — yangi kodni qayta ulashing.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import repo  # noqa: E402
from src.db.client import db  # noqa: E402


def main() -> None:
    apply, demo = "--apply" in sys.argv, "--include-demo" in sys.argv
    todo = []
    for s in db().collection(repo.TESTS).stream():
        d = s.to_dict()
        if d["code"] < repo.CODE_MIN and (demo or not d.get("demo")):
            todo.append((s.id, d))
    todo.sort(key=lambda x: x[1]["code"])
    if not todo:
        print("✅ Almashtirish kerak bo'lgan test yo'q.")
        return
    for tid, d in todo:
        owner = d.get("owner_id")
        if apply:
            old, new = asyncio.run(repo.recode_test(tid))
            print(f"  #{old} → {new}   {d['title']}  (ega {owner})")
        else:
            print(f"  #{d['code']} → (yangi tasodifiy kod)   {d['title']}  (ega {owner})")
    print(("\n✅ Almashtirildi." if apply else "\nHech narsa o'zgartirilmadi. Almashtirish uchun --apply qo'shing."))


if __name__ == "__main__":
    main()
