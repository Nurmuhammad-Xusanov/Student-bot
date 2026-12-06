"""Zaxira nusxadan (backup_*.json.gz) Firestore'ni tiklash.

    set -a && . ./.env && set +a && .venv/bin/python scripts/restore_backup.py backup_2026-12-06_00-00.json.gz
    ... --apply        # haqiqatan yozish (busiz faqat nima yozilishini ko'rsatadi)

Mavjud hujjatlar zaxiradagi qiymat bilan USTIDAN yoziladi; zaxirada yo'q hujjatlarga tegilmaydi.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db.client import db  # noqa: E402
from src.services.backup import decode  # noqa: E402

BATCH = 400


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--apply", action="store_true", help="Bazaga haqiqatan yozish")
    a = ap.parse_args()

    data = json.loads(gzip.decompress(Path(a.file).read_bytes()))
    target = os.environ.get("FIRESTORE_EMULATOR_HOST") and "EMULYATOR" or "PRODUCTION"
    writes: list[tuple[str, dict]] = []
    for col, docs in data["collections"].items():
        writes += [(f"{col}/{doc_id}", body) for doc_id, body in docs.items()]
    for path, docs in data.get("subcollections", {}).items():
        writes += [(f"{path}/{doc_id}", body) for doc_id, body in docs.items()]

    print(f"Zaxira: {data['created_at']} → {target}")
    for col, docs in data["collections"].items():
        print(f"  {col}: {len(docs)}")
    print(f"  ichki hujjatlar: {sum(len(d) for d in data.get('subcollections', {}).values())}")
    if not a.apply:
        print("\nHech narsa yozilmadi. Yozish uchun --apply qo'shing.")
        return

    client = db()
    for i in range(0, len(writes), BATCH):
        batch = client.batch()
        for path, body in writes[i:i + BATCH]:
            batch.set(client.document(path), decode(body))
        batch.commit()
    print(f"✅ {len(writes)} ta hujjat yozildi.")


if __name__ == "__main__":
    main()
