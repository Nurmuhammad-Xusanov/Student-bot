"""Matnli formatlar:
  Test yaratish:   "Algebra+abcdabcd"   yoki  "Algebra+1a2b3c4d"
  Javob yuborish:  "13*abcd"            yoki  "13*1a2b3c"
Katta-kichik harf va bo'sh joylar ahamiyatsiz.
"""
from __future__ import annotations

import re

LETTERS = "abcde"

_QUICK_TEST_RE = re.compile(r"^\s*(?P<title>[^+*\n]{1,100}?)\s*\+\s*(?P<key>[A-Za-z0-9\s]+?)\s*$")
_QUICK_SUBMIT_RE = re.compile(r"^\s*(?P<code>\d{1,9})\s*\*\s*(?P<ans>[A-Za-z0-9\s]+?)\s*$")
_PAIR_RE = re.compile(r"([0-9]+)([a-z])")
MAX_NUMBER = 1000   # savol raqami chegarasi: «1a999999999b» milliard elementli to'plam qurib, xotirani tugatardi


class KeyParseError(ValueError):
    pass


def parse_key(raw: str, *, require_contiguous: bool) -> dict[int, str]:
    """'abcd' → {1:'a',2:'b',...};  '1a2b10c' → {1:'a',2:'b',10:'c'}."""
    s = re.sub(r"\s+", "", raw).lower()
    if not s:
        raise KeyParseError("Javoblar bo'sh.")

    if s[0] in "0123456789":
        pairs = _PAIR_RE.findall(s)
        if "".join(n + l for n, l in pairs) != s:
            raise KeyParseError("Format noto'g'ri. Namuna: 1a2b3c")
        result: dict[int, str] = {}
        for n_str, letter in pairs:
            if len(n_str) > 4 or int(n_str) > MAX_NUMBER:
                raise KeyParseError(f"Savol raqami {MAX_NUMBER} dan oshmasin.")
            n = int(n_str)
            if n < 1:
                raise KeyParseError("Savol raqami 1 dan boshlanadi.")
            if letter not in LETTERS:
                raise KeyParseError(f"{n}-savol: «{letter.upper()}» — faqat A–E bo'lishi mumkin.")
            if n in result:
                raise KeyParseError(f"{n}-savol ikki marta yozilgan.")
            result[n] = letter
        if require_contiguous and sorted(result) != list(range(1, len(result) + 1)):
            missing = sorted(set(range(1, max(result) + 1)) - set(result))
            raise KeyParseError(f"Savollar ketma-ket emas. Tushib qolgan: {', '.join(map(str, missing[:10]))}")
        return result

    if not s.isalpha():
        raise KeyParseError("Raqam va harflar aralashib ketgan. Namuna: abcd yoki 1a2b3c")
    bad = [f"{i}-«{c.upper()}»" for i, c in enumerate(s, 1) if c not in LETTERS]
    if bad:
        raise KeyParseError(f"Faqat A–E harflari mumkin. Xato: {', '.join(bad[:5])}")
    return {i: c for i, c in enumerate(s, 1)}


def parse_quick_test(text: str) -> tuple[str, dict[int, str]] | None:
    """'Nom+abcd' → (nom, kalit). Format umuman mos kelmasa None, mos kelib xato bo'lsa KeyParseError."""
    m = _QUICK_TEST_RE.match(text or "")
    if not m:
        return None
    title = " ".join(m["title"].split())
    if not title:
        raise KeyParseError("Test nomi bo'sh.")
    key = parse_key(m["key"], require_contiguous=True)
    if len(key) > 1000:
        raise KeyParseError("Savollar soni 1000 tadan oshmasligi kerak.")
    return title, key


def parse_quick_submission(text: str) -> tuple[int, dict[int, str]] | None:
    """'13*abcd' → (13, javoblar)."""
    m = _QUICK_SUBMIT_RE.match(text or "")
    if not m:
        return None
    return int(m["code"]), parse_key(m["ans"], require_contiguous=False)
