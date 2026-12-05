"""Baholash.

Kalit formati (Firestore `tests/{id}/private/key.answers`):
    {"1": ["a"], "2": ["3/4", "0.75"]}
Savol turlari: `tests.question_types` — har savol uchun bitta belgi: 'c' (choice) yoki 'o' (open).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src.core.normalize import answers_match

MAX_OPEN_ANSWER_LEN = 100


@dataclass
class GradeResult:
    correct: int
    total: int
    wrong: list[int] = field(default_factory=list)  # noto'g'ri yoki javobsiz qoldirilgan savollar
    percent: float = 0.0


def calc_percent(correct: float, bonus: float, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (correct + bonus) / total * 100)), 1)


def is_correct(qtype: str, given: str, accepted: list[str]) -> bool:
    if not given:
        return False
    if qtype == "c":
        return given.strip().lower() in {a.strip().lower() for a in accepted}
    return answers_match(given, accepted)


def clean_answers(raw: dict, question_types: str, options_count: str) -> dict[str, str]:
    """Kiruvchi javoblarni tozalash: faqat mavjud savollar, choice — mavjud variant harfi."""
    total = len(question_types)
    out: dict[str, str] = {}
    for k, v in (raw or {}).items():
        try:
            n = int(k)
        except (TypeError, ValueError):
            continue
        if not 1 <= n <= total or v is None:
            continue
        val = str(v).strip()
        if not val:
            continue
        if question_types[n - 1] == "c":
            letter = val.lower()[:1]
            max_opts = int(options_count[n - 1]) if n - 1 < len(options_count) else 5
            if letter not in "abcde"[:max_opts]:
                continue
            out[str(n)] = letter
        else:
            out[str(n)] = val[:MAX_OPEN_ANSWER_LEN]
    return out


def grade(answers: dict[str, str], key: dict[str, list[str]], question_types: str) -> GradeResult:
    total = len(question_types)
    wrong: list[int] = []
    correct = 0
    for n in range(1, total + 1):
        if is_correct(question_types[n - 1], answers.get(str(n), ""), key.get(str(n), [])):
            correct += 1
        else:
            wrong.append(n)
    return GradeResult(correct=correct, total=total, wrong=wrong, percent=calc_percent(correct, 0, total))


def rank(subs: list[dict]) -> list[tuple[int, dict]]:
    """Musobaqa tartibi: teng ballilar bir xil o'rin (1, 2, 2, 4). Ball → vaqt bo'yicha saralanadi."""
    ordered = sorted(subs, key=lambda s: (-s.get("percent", 0), s.get("submitted_at") or 0))
    out: list[tuple[int, dict]] = []
    prev, place = None, 0
    for i, s in enumerate(ordered, 1):
        if s.get("percent") != prev:
            place, prev = i, s.get("percent")
        out.append((place, s))
    return out
