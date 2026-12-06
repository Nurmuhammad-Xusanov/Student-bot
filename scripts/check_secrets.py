"""Maxfiy kalitlar repoga tushib qolmasligi uchun tekshiruv (pre-commit va CI).

    python scripts/check_secrets.py            # faqat staged (git add qilingan) fayllar — pre-commit uchun
    python scripts/check_secrets.py --all      # barcha kuzatilayotgan fayllar — CI uchun
Topilsa chiqish kodi 1.
"""
from __future__ import annotations

import re
import subprocess
import sys

PATTERNS = {
    "Telegram bot tokeni": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    "Maxfiy (private) kalit": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "Firebase service account": re.compile(r'"type"\s*:\s*"service_account"'),
    "Uzun base64 kalit (FIREBASE_SERVICE_ACCOUNT_B64=...)": re.compile(r"FIREBASE_SERVICE_ACCOUNT_B64\s*=\s*[A-Za-z0-9+/=]{200,}"),
    "Upstash/Redis tokeni": re.compile(r"UPSTASH_REDIS_REST_TOKEN\s*=\s*[A-Za-z0-9=_-]{30,}"),
}
FORBIDDEN_FILES = re.compile(r"(^|/)\.env(\.(?!example$)[\w.-]+)?$|(^|/)\.env\.local$|firebase.*\.json$|service[-_]?account.*\.json$", re.I)
ALLOWED_FILES = {"firebase.json"}  # Firebase CLI sozlamasi (kalit emas)
SKIP_SELF = {"scripts/check_secrets.py", "tests/test_security.py"}


def is_forbidden(path: str) -> bool:
    return bool(FORBIDDEN_FILES.search(path)) and path not in ALLOWED_FILES


def git(*args: str) -> list[str]:
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout
    return [x for x in out.split("\0") if x]


def scan_text(path: str, text: str) -> list[str]:
    return [f"{path}: {name}" for name, rx in PATTERNS.items() if rx.search(text)]


def main() -> int:
    files = git("ls-files", "-z") if "--all" in sys.argv else git("diff", "--cached", "--name-only", "--diff-filter=ACM", "-z")
    problems: list[str] = []
    for f in files:
        if f in SKIP_SELF:
            continue
        if is_forbidden(f):
            problems.append(f"{f}: maxfiy fayl nomi — repoga qo'shilmasligi kerak")
            continue
        try:
            raw = open(f, "rb").read() if "--all" in sys.argv else \
                subprocess.run(["git", "show", f":{f}"], capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            continue
        if b"\0" in raw[:2048]:
            continue
        problems += scan_text(f, raw.decode("utf-8", errors="ignore"))
    if problems:
        print("❌ Maxfiy ma'lumot topildi:\n  " + "\n  ".join(problems))
        print("\nCommit to'xtatildi. Kalitni olib tashlang (va agar allaqachon yuborilgan bo'lsa — uni yangilang).")
        return 1
    print(f"✅ Maxfiy kalitlar topilmadi ({len(files)} ta fayl tekshirildi).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
