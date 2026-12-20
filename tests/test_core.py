import pytest

from src.core.grading import calc_percent, clean_answers, grade, rank
from src.core.key_parser import KeyParseError, parse_key, parse_quick_submission, parse_quick_test
from src.core.normalize import answers_match, normalize
from src.core.test_draft import DraftError, from_manual, from_quick_key, parse_test_json


# ── key_parser ──
def test_quick_test_letters():
    assert parse_quick_test("Algebra+ABCDab") == ("Algebra", {1: "a", 2: "b", 3: "c", 4: "d", 5: "a", 6: "b"})

def test_quick_test_numbered_and_title_with_digits():
    title, key = parse_quick_test("11-A Algebra + 1a 2B 3c")
    assert title == "11-A Algebra" and key == {1: "a", 2: "b", 3: "c"}

def test_quick_test_not_matching():
    assert parse_quick_test("salom") is None

def test_quick_test_gap_rejected():
    with pytest.raises(KeyParseError, match="Tushib qolgan: 2"):
        parse_quick_test("T+1a3b")

def test_bad_letter():
    with pytest.raises(KeyParseError, match="F"):
        parse_key("abf", require_contiguous=True)

def test_submission_formats():
    assert parse_quick_submission("13*abcd") == (13, {1: "a", 2: "b", 3: "c", 4: "d"})
    assert parse_quick_submission(" 13 * 1a 5C ") == (13, {1: "a", 5: "c"})
    assert parse_quick_submission("13+abcd") is None


# ── normalize ──
@pytest.mark.parametrize("given,accepted", [
    ("0.5", ["1/2"]), ("1/2", ["0.5"]), ("2/4", ["1/2"]), ("0,75", ["3/4"]),
    ("√2", ["sqrt(2)"]), ("x²", ["x^2"]), ("\\frac{3}{4}", ["0.75"]), ("π", ["pi"]),
    (" -3 ", ["−3"]), ("X ≥ 2", ["x>=2"]), ("$\\sqrt{3}$", ["√3"]),
])
def test_answers_match(given, accepted):
    assert answers_match(given, accepted)

@pytest.mark.parametrize("given,accepted", [("0.33", ["1/3"]), ("2", ["-2"]), ("", ["0"]), ("1/0", ["1"])])
def test_answers_no_match(given, accepted):
    assert not answers_match(given, accepted)

def test_superscript_not_flattened():
    assert normalize("x²") == "x^2" and normalize("x²") != normalize("x2")


# ── grading ──
def test_grade_mixed():
    key = {"1": ["a"], "2": ["3/4", "0.75"], "3": ["c"]}
    r = grade({"1": "A", "2": "0,75"}, key, "coc")
    assert (r.correct, r.total, r.wrong, r.percent) == (2, 3, [3], 66.7)

def test_clean_answers_filters():
    out = clean_answers({"1": "E", "2": "zz", "3": "  ", "9": "a", "x": "a", "4": "b"}, "cocc", "5054")
    assert out == {"1": "e", "2": "zz", "4": "b"}
    assert clean_answers({"1": "e"}, "c", "4") == {}  # 4 variantli savolda E yo'q

def test_percent_bonus_capped():
    assert calc_percent(29, 5, 30) == 100.0 and calc_percent(0, -2, 10) == 0.0

def test_rank_order():
    """Ball teng bo'lsa: kamroq urinishda olgan yuqori; urinish ham teng bo'lsa — kamroq vaqt sarflagan; keyin ertaroq topshirgan."""
    from datetime import datetime, timedelta
    t0 = datetime(2026, 1, 1, 12, 0)

    def sub(name, pct, best_no, minutes, at):
        end = t0 + timedelta(minutes=at)
        return {"student_name": name, "percent": pct, "best_no": best_no, "submitted_at": end,
                "started_at": end - timedelta(minutes=minutes)}

    subs = [sub("3-urinish", 100, 3, 10, 1), sub("1-urinish sekin", 100, 1, 40, 5), sub("1-urinish tez", 100, 1, 15, 9),
            sub("90%", 90, 1, 5, 0), sub("2-urinish", 100, 2, 1, 2)]
    out = rank(subs)
    assert [s["student_name"] for _, s in out] == ["1-urinish tez", "1-urinish sekin", "2-urinish", "3-urinish", "90%"]
    assert [p for p, _ in out] == [1, 2, 3, 4, 5]
    # eski yozuvlarda best_no yo'q — tarixdan aniqlanadi
    legacy = {"percent": 100, "history": [{"no": 1, "percent": 60}, {"no": 3, "percent": 100}], "submitted_at": t0}
    from src.core.grading import best_attempt_no
    assert best_attempt_no(legacy) == 3 and best_attempt_no({"percent": 50}) == 1


# ── drafts ──
SAMPLE = """Mana test:
```json
{
  "title": "Kvadrat tenglamalar",
  "keyboard_type": "math",
  "questions": [
    {"num": 2, "type": "open", "text": "$\\\\frac{1}{2}+\\\\frac{1}{4}$", "answer": ["3/4", "0.75"]},
    {"num": 1, "type": "choice", "text": "$x^2-5x+6=0$", "options": {"A": "5", "B": "6", "C": "-5", "D": "1"}, "answer": "a"},
  ]
}
```"""

def test_json_import_ok():
    d = parse_test_json(SAMPLE)
    assert d.title == "Kvadrat tenglamalar" and d.keyboard_type == "math"
    assert d.question_types == "co" and d.options_count == "40"
    assert d.key == {"1": ["a"], "2": ["3/4", "0.75"]}
    assert d.questions[0]["options"]["D"] == "1" and "answer" not in d.questions[0]

def test_json_import_errors():
    bad = '{"title":"T","questions":[{"type":"choice","options":{"A":"1","B":"2"},"answer":"F"},{"type":"open"}]}'
    with pytest.raises(DraftError) as e:
        parse_test_json(bad)
    assert any("1-savol" in m and "F" in m for m in e.value.errors)
    assert any("2-savol" in m for m in e.value.errors)

def test_json_import_duplicate_num():
    with pytest.raises(DraftError, match="takrorlangan"):
        parse_test_json('{"questions":[{"num":1,"answer":"x"},{"num":1,"answer":"y"}]}')

def test_json_answer_sheet_only():
    d = parse_test_json('{"title":"T","questions":[{"type":"open","answer":"5"}]}')
    assert d.questions is None and d.has_text is False

def test_manual_and_quick():
    d = from_manual({"title": "M", "keyboard_type": "math",
                     "questions": [{"type": "choice", "answer": "B"}, {"type": "open", "answers": ["1/2", "0.5"]}]})
    assert d.question_types == "co" and d.key["1"] == ["b"]
    with pytest.raises(DraftError):
        from_manual({"title": "M", "questions": [{"type": "choice"}]})
    q = from_quick_key("Q", {1: "a", 2: "e"})
    assert q.key == {"1": ["a"], "2": ["e"]} and q.options_count == "55"


# ── rate limit ──
def test_rate_limiter():
    from src.core.ratelimit import RateLimiter
    lim = RateLimiter(capacity=3, per_seconds=60)
    assert [lim.hit("a", now=0) for _ in range(4)] == [True, True, True, False]
    assert lim.hit("b", now=0)                 # boshqa foydalanuvchiga ta'sir qilmaydi
    assert lim.hit("a", now=20)                # 20 s → 1 ta token tiklandi
    assert not lim.hit("a", now=21)


def test_backup_encode_roundtrip():
    from datetime import datetime, timezone
    from src.services.backup import decode, encode
    v = {"a": datetime(2026, 1, 2, 3, 4, tzinfo=timezone.utc), "b": [{"c": datetime(2026, 5, 5, tzinfo=timezone.utc)}], "d": 1}
    assert decode(encode(v)) == v


def test_ranking_block_shows_everyone():
    """Reytingda hamma o'quvchi ko'rinadi (13, 14, 15-o'rinlar tushib qolmasin)."""
    from datetime import datetime
    from src.core.grading import rank
    from src.services.texts import ranking_block
    subs = [{"student_id": i, "student_name": f"Familiya{i} Ism", "percent": 100 - i, "submitted_at": datetime(2026, 1, 1, 12, i % 60)} for i in range(1, 31)]
    rows = ranking_block(rank(subs), me_id=8)
    assert len(rows) == 30 and not any(r == "…" for r in rows)
    assert rows[7].startswith("<b>8. ▶") and rows[12].startswith("13.") and rows[13].startswith("14.") and rows[14].startswith("15.")
    assert len(ranking_block(rank(subs * 5))) < 150     # juda katta guruhda ham xabar cheksiz o'smaydi


def test_user_controlled_text_is_html_escaped_in_messages():
    """Test nomi / guruh nomi / ism Telegram xabarlarida HTML sifatida talqin qilinmasin (teg inyeksiyasi yo'q)."""
    from datetime import datetime
    from src.services import texts
    evil = '<a href="tg://user?id=1">bos</a><b>'
    test = {"title": evil, "code": 123456, "question_types": "cc", "deadline": None, "owner_id": 1, "status": "active"}
    group = {"name": evil}
    sub = {"student_id": 1, "student_name": evil, "percent": 50.0, "correct": 1, "total": 2, "bonus": 0, "attempts_used": 1,
           "wrong": [2], "answers": {}, "submitted_at": datetime(2026, 1, 1), "is_late": False, "attempt_no": 1}
    for out in (texts.new_homework(test, group), "\\n".join(texts.final_student_lines(test, sub, 1, 1, None, [(1, sub)], group["name"])),
                texts.teacher_notify(test, sub, group)):
        assert '<a href' not in out and "&lt;a href" in out, out[:120]


def test_hardest_questions_summary():
    from src.services.texts import hardest_block
    test = {"title": "T", "code": 1, "question_types": "cccc"}
    subs = [{"wrong": [2, 3]}, {"wrong": [2]}, {"wrong": [2, 4]}, {"wrong": []}, {"wrong": [3]}]
    out = "\n".join(hardest_block(test, subs, [{"num": 2, "text": "$2+2$ nechaga teng?"}]))
    assert "2-savol" in out and "3/5" in out and "60%" in out and "takrorlash" in out and "4-savol" not in out   # 4-savolda faqat 20% xato
    assert "2+2 nechaga teng" in out                                                                           # savol matni qisqa ko'rsatiladi (LaTeX belgisiz)
    assert "Qiyin savollar yo'q" in "\n".join(hardest_block(test, [{"wrong": []}] * 5))
    assert hardest_block(test, subs[:2]) == []                                                                 # 3 tadan kam yechgan bo'lsa xulosa yo'q


def _matrix():
    """4 ta uyga vazifa (eng yangisi #4); a — hammasini o'z vaqtida; b — oxirgi 2 tasini bajarmagan; c — biri kechikkan."""
    def cell(st, pct=None, late=False):
        return {"status": st, "percent": pct, "late": late} if st == "done" else {"status": st}
    tests = [{"id": f"t{i}", "homework": True, "deadline": f"2026-12-{10 + i:02d}T12:00:00+00:00", "created_at": f"2026-12-{9 + i:02d}T12:00:00+00:00"} for i in range(1, 5)]
    students = [
        {"id": 1, "name": "A Alo", "cells": {f"t{i}": cell("done", 90) for i in range(1, 5)}},
        {"id": 2, "name": "B Bajarmagan", "cells": {"t1": cell("done", 80), "t2": cell("done", 80), "t3": cell("missing"), "t4": cell("missing")}},
        {"id": 3, "name": "C Kech", "cells": {"t1": cell("done", 100), "t2": cell("done", 70), "t3": cell("done", 70, late=True), "t4": cell("done", 60)}},
        {"id": 4, "name": "D Kutayotgan", "cells": {"t1": cell("done", 50), "t2": cell("done", 50), "t3": cell("done", 50), "t4": {"status": "pending"}}},
    ]
    return {"tests": tests, "students": students}


def test_streak_risk_board_and_badges():
    from datetime import datetime, timezone
    from src.services import progress as pr
    m = _matrix()
    hw = pr._hw_sorted(m)
    s = {x["id"]: x for x in m["students"]}
    assert [t["id"] for t in hw] == ["t4", "t3", "t2", "t1"]
    assert pr.streak_of(s[1], hw) == 4 and pr.streak_of(s[2], hw) == 0
    assert pr.streak_of(s[3], hw) == 1            # t4 vaqtida, t3 kechikkan — shu yerda uziladi
    assert pr.streak_of(s[4], hw) == 3            # pending (t4) hisobga olinmaydi
    assert pr.missed_in_row(s[2], hw) == 2 and pr.missed_in_row(s[1], hw) == 0 and pr.missed_in_row(s[4], hw) == 0
    board = pr.month_board(m, hw, datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert [r["id"] for r in board] == [1, 3, 2, 4] or [r["id"] for r in board][0] == 1
    assert board[0]["place"] == 1 and board[0]["avg"] == 90.0
    assert any("100%" in b for b in pr.badges_of(s[3], 1, 2, 4, hw, True)) and pr.badges_of(s[1], 4, 1, 4, hw, False)[0].startswith("🔥 3")
    assert pr.badges_of(s[1], 4, 1, 4, hw, False)[-1].startswith("🥇")
