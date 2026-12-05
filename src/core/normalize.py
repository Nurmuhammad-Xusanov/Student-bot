"""Ochiq javoblarni solishtirish.

Ikkala tomon bir xil normallashtiriladi, keyin:
  * ikkalasi ham son/kasr bo'lsa → aniq solishtirish (1/2 = 0.5 = 2/4)
  * aks holda → normallashtirilgan satrlar teng bo'lishi kerak.
"""
from __future__ import annotations

import re
import unicodedata
from fractions import Fraction

# NFKC dan OLDIN almashtiriladi (aks holda NFKC "²" ni oddiy "2" ga aylantirib yuboradi)
_PRE = [
    ("²", "^2"), ("³", "^3"), ("√", "sqrt"), ("π", "pi"), ("∞", "inf"),
    ("≤", "<="), ("≥", ">="), ("≠", "!="), ("×", "*"), ("·", "*"), ("÷", "/"),
    ("−", "-"), ("–", "-"), ("—", "-"), ("，", ","),
]
_LATEX = [
    (re.compile(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}"), r"(\1)/(\2)"),
    (re.compile(r"\\sqrt\s*\{([^{}]*)\}"), r"sqrt(\1)"),
    (re.compile(r"\\(cdot|times)"), "*"),
    (re.compile(r"\\div"), "/"),
    (re.compile(r"\\pi"), "pi"),
    (re.compile(r"\\(le|leq)\b"), "<="),
    (re.compile(r"\\(ge|geq)\b"), ">="),
    (re.compile(r"\\infty"), "inf"),
    (re.compile(r"\\left|\\right|\\,|\\;|\\!"), ""),
]
_PAREN_ATOM = re.compile(r"\(([+-]?[a-z0-9.]+)\)")
_SQRT_ATOM = re.compile(r"sqrt\(([a-z0-9.]+)\)")
_NUM = r"[+-]?(?:\d+\.?\d*|\.\d+)"
_NUM_RE = re.compile(rf"^{_NUM}$")
_FRAC_RE = re.compile(rf"^({_NUM})/({_NUM})$")


def normalize(value: str) -> str:
    s = str(value or "")
    for a, b in _PRE:
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.replace("$", "")
    for rx, rep in _LATEX:
        s = rx.sub(rep, s)
    s = s.replace("{", "(").replace("}", ")")
    s = re.sub(r"\s+", "", s)
    s = s.replace(",", ".")
    # (3)/(4) → 3/4,  sqrt(2) → sqrt2,  ^(2) → ^2 — oddiy "atom" atrofidagi qavslarni olib tashlash
    for _ in range(3):
        s2 = _SQRT_ATOM.sub(r"sqrt\1", _PAREN_ATOM.sub(r"\1", s))
        if s2 == s:
            break
        s = s2
    return s


def to_number(s: str) -> Fraction | None:
    """Normallashtirilgan satrni songa aylantirishga urinish."""
    try:
        if _NUM_RE.match(s):
            return Fraction(s)
        m = _FRAC_RE.match(s)
        if m:
            den = Fraction(m[2])
            return Fraction(m[1]) / den if den != 0 else None
    except (ValueError, ZeroDivisionError):
        return None
    return None


def answers_match(given: str, accepted: list[str]) -> bool:
    g = normalize(given)
    if not g:
        return False
    g_num = to_number(g)
    for acc in accepted:
        a = normalize(acc)
        if not a:
            continue
        if g == a:
            return True
        if g_num is not None:
            a_num = to_number(a)
            if a_num is not None and a_num == g_num:
                return True
    return False
