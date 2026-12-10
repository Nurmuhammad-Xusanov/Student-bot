"""Bazani tozalash: faqat ko'rsatilgan foydalanuvchilar qoladi, qolgan hamma narsa o'chadi.

    set -a && . ./.env && set +a
    .venv/bin/python scripts/reset_data.py --keep 7810790836,6415028749              # quruq ishga tushirish (nima o'chishi)
    .venv/bin/python scripts/reset_data.py --keep 7810790836,6415028749 --apply --production

O'chadi: guruhlar, testlar (kalit va savollari bilan), natijalar, ustozlik havolalari, test kodlari, bot holati (fsm),
hisoblagichlar va qolmaydigan foydalanuvchilar. QAYTARIB BO'LMAYDI — avval `/backup` yoki skriptdagi dump bilan zaxira oling.
Production'da --production majburiy (tasodifan emulyator o'rniga haqiqiy bazani o'chirib yubormaslik uchun).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db.client import db  # noqa: E402

WIPE = ("submissions", "tests", "groups", "teacher_invites", "test_codes", "fsm", "meta")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", required=True, help="Qoladigan foydalanuvchilar ID'lari (vergul bilan)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--production", action="store_true")
    a = ap.parse_args()
    keep = {x.strip() for x in a.keep.split(",") if x.strip()}
    emu = bool(os.environ.get("FIRESTORE_EMULATOR_HOST"))
    if a.apply and not emu and not a.production:
        sys.exit("Production bazasini o'chirish uchun --production qo'shing.")

    client = db()
    print("Baza:", "EMULYATOR" if emu else "PRODUCTION")
    users = {s.id: s.to_dict() for s in client.collection("users").stream()}
    missing = keep - set(users)
    if missing:
        sys.exit(f"Qoldirish so'ralgan foydalanuvchi topilmadi: {sorted(missing)}")
    drop_users = [u for u in users if u not in keep]
    print("Qoladi:", [(u, users[u].get("full_name"), users[u].get("role")) for u in sorted(keep)])
    print("O'chadigan foydalanuvchilar:", len(drop_users))
    counts = {c: len(list(client.collection(c).stream())) for c in WIPE}
    print("O'chadigan hujjatlar:", counts)
    if not a.apply:
        print("\nHech narsa o'chirilmadi. O'chirish uchun --apply [--production] qo'shing.")
        return

    for col in WIPE:
        for snap in client.collection(col).stream():
            client.recursive_delete(snap.reference)  # testlarning private/content ichki hujjatlari bilan
    for uid in drop_users:
        client.collection("users").document(uid).delete()
    # Qoladigan foydalanuvchilar guruhlarsiz qoladi
    for uid in keep:
        client.collection("users").document(uid).update({"group_ids": [], "parent_ids": [], "children": []})
    print("\n✅ Tozalandi.")


if __name__ == "__main__":
    main()
