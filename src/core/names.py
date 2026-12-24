"""Ism-familiya tekshiruvi: o'quvchilar «Nega yozish kerak» kabi o'ydirma ism qo'ymasin."""
from __future__ import annotations

import re

APOS = "'’ʼʻ`‘"
_VOWELS = set("aeiouAEIOUаеёиоуыэюяўАЕЁИОУЫЭЮЯЎ")
# savol/gap so'zlari — haqiqiy ism-familiyada uchramaydi (butun so'z sifatida tekshiriladi)
_JUNK = {
    "nega", "yozish", "kerak", "bilmayman", "bilmadim", "ismim", "familiyam", "yoq", "yo'q", "yoʻq", "salom", "assalomu",
    "alaykum", "anonim", "nomalum", "noma'lum", "hello", "shart", "emas", "xohlamayman", "yozmayman", "nima",
    "qaysi", "men", "mening", "bot", "test", "ism", "familiya", "name", "rahmat", "keyin", "hozir", "bilmasam", "yozmasam",
}
_WORD_RE = re.compile(rf"^[^\W\d_](?:[^\W\d_]|[{re.escape(APOS)}-])*$")


def normalize(name: str) -> str:
    return " ".join((name or "").split())


def name_problem(name: str) -> str | None:
    """None — ism yaroqli; aks holda muammo kodi: 'format' | 'words' | 'junk'."""
    name = normalize(name)
    if not (5 <= len(name) <= 60):
        return "format"
    words = name.split(" ")
    if not 2 <= len(words) <= 4:
        return "words"          # familiya va ism kamida 2 ta so'z
    for w in words:
        letters = [c for c in w if c.isalpha()]
        if not _WORD_RE.match(w) or len(letters) < 2 or not any(c in _VOWELS for c in letters):
            return "format"
        if re.search(r"(.)\1\1", w.lower()):
            return "format"     # «aaa», «xxxx»
        if w.lower().strip(APOS + "-") in _JUNK:
            return "junk"
    if len({w.lower() for w in words}) < len(words):
        return "format"         # «Ali Ali»
    return None


CHANGE_LIMIT = 5   # bir soatda ism o'zgartirishlar soni (har biri barcha natijalarni qayta yozadi)


def is_valid_name(name: str) -> bool:
    return name_problem(name) is None
