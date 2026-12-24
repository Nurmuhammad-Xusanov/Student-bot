"""Test yaratishning 3 usuli (JSON, Mini App qo'lda, matnli kalit) → bitta `TestDraft`.

`TestDraft` dan Firestore'ga yoziladigan hamma narsa olinadi:
  question_types / options_count — tests hujjatida (yengil, javob varaqasini chizish uchun)
  key                             — tests/{id}/private/key
  questions                       — tests/{id}/content/part_N (faqat savol matni bo'lsa; javobsiz!)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

LETTERS = "ABCDE"
MAX_QUESTIONS = 1000
MAX_TITLE = 100
MAX_TEXT = 4000
MAX_OPTION = 1000
MAX_OPEN_ANSWER = 100
MAX_EQUIVALENTS = 10
MAX_JSON_BYTES = 1_000_000


class DraftError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors[:15]
        super().__init__("\n".join(self.errors))


@dataclass
class TestDraft:
    title: str
    keyboard_type: str          # "normal" | "math"
    question_types: str         # 'c'/'o' har savol uchun
    options_count: str          # har savol uchun variantlar soni ('0' — ochiq savol)
    key: dict[str, list[str]]
    questions: list[dict] | None
    source: str                 # "json" | "manual" | "text"

    @property
    def total(self) -> int:
        return len(self.question_types)

    @property
    def has_text(self) -> bool:
        return bool(self.questions)

    def summary(self) -> dict:
        return {
            "title": self.title,
            "keyboard_type": self.keyboard_type,
            "total": self.total,
            "choice": self.question_types.count("c"),
            "open": self.question_types.count("o"),
            "has_text": self.has_text,
        }

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in
                ("title", "keyboard_type", "question_types", "options_count", "key", "questions", "source")}

    @classmethod
    def from_dict(cls, d: dict) -> "TestDraft":
        return cls(**{k: d[k] for k in
                      ("title", "keyboard_type", "question_types", "options_count", "key", "questions", "source")})


def _clean_title(title: Any, errors: list[str]) -> str:
    t = " ".join(str(title or "").split())
    if not t:
        errors.append("Test nomi (title) bo'sh.")
    elif len(t) > MAX_TITLE:
        errors.append(f"Test nomi {MAX_TITLE} belgidan oshmasligi kerak.")
    return t[:MAX_TITLE]


def _kb(value: Any) -> str:
    return "math" if str(value or "").strip().lower() in {"math", "matematik"} else "normal"


def _open_answers(raw: Any, where: str, errors: list[str]) -> list[str]:
    items = raw if isinstance(raw, list) else [raw]
    out = []
    for a in items:
        if a is None:
            continue
        s = str(a).strip()
        if s and s not in out:
            out.append(s[:MAX_OPEN_ANSWER])
    if not out:
        errors.append(f"{where}: ochiq savol uchun javob (answer) yo'q.")
    if len(out) > MAX_EQUIVALENTS:
        errors.append(f"{where}: ekvivalent javoblar {MAX_EQUIVALENTS} tadan oshmasin.")
    return out[:MAX_EQUIVALENTS]


def _choice_letter(raw: Any) -> str:
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    m = re.match(r"\s*([A-Za-z])", str(raw or ""))
    return m.group(1).upper() if m else ""


# ───────────────────────────── 3) matnli kalit ─────────────────────────────

def from_quick_key(title: str, key: dict[int, str]) -> TestDraft:
    errors: list[str] = []
    t = _clean_title(title, errors)
    if errors:
        raise DraftError(errors)
    n = len(key)
    return TestDraft(title=t, keyboard_type="normal", question_types="c" * n, options_count="5" * n,
                     key={str(i): [key[i]] for i in range(1, n + 1)}, questions=None, source="text")


# ───────────────────────────── 2) Mini App qo'lda ─────────────────────────────

def from_manual(payload: dict) -> TestDraft:
    """payload: {title, keyboard_type, questions: [{type:'choice', answer:'A'} | {type:'open', answers:[...]}]}"""
    errors: list[str] = []
    title = _clean_title(payload.get("title"), errors)
    qs = payload.get("questions") or []
    if not isinstance(qs, list) or not 1 <= len(qs) <= MAX_QUESTIONS:
        raise DraftError([f"Savollar soni 1 dan {MAX_QUESTIONS} gacha bo'lishi kerak."])
    types, opts, key = [], [], {}
    for i, q in enumerate(qs, 1):
        q = q or {}
        if q.get("type") == "open":
            key[str(i)] = _open_answers(q.get("answers", q.get("answer")), f"{i}-savol", errors)
            types.append("o"); opts.append("0")
        else:
            letter = _choice_letter(q.get("answer"))
            if not letter or letter not in LETTERS:
                errors.append(f"{i}-savol: to'g'ri javob tanlanmagan.")
            key[str(i)] = [letter.lower()]
            types.append("c"); opts.append("5")
    if errors:
        raise DraftError(errors)
    return TestDraft(title=title, keyboard_type=_kb(payload.get("keyboard_type")), question_types="".join(types),
                     options_count="".join(opts), key=key, questions=None, source="manual")


# ───────────────────────────── 1) JSON import ─────────────────────────────

_FENCE_RE = re.compile(r"^\s*```[a-zA-Z]*\s*|\s*```\s*$")
_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")


def clean_json_text(raw: str) -> str:
    """AI javoblaridagi ko'p uchraydigan "axlat"ni tozalash: BOM, ```json o'ramlari, oxirgi vergullar."""
    s = raw.lstrip("﻿").strip()
    s = _FENCE_RE.sub("", s)
    starts = [i for i in (s.find("{"), s.find("[")) if i >= 0]
    if starts:
        start = min(starts)
        end = max(s.rfind("}"), s.rfind("]"))
        if end > start:
            s = s[start:end + 1]
    return _TRAILING_COMMA_RE.sub(r"\1", s)


def load_json(raw: str | bytes | dict) -> Any:
    if isinstance(raw, (dict, list)):   # Mini App obyekt ko'rinishida yuborsa ham hajm chegarasi amal qiladi
        if len(json.dumps(raw, ensure_ascii=False).encode("utf-8", errors="replace")) > MAX_JSON_BYTES:
            raise DraftError(["JSON hajmi 1 MB dan oshmasligi kerak."])
        return raw
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig", errors="replace")
    if len(raw.encode("utf-8")) > MAX_JSON_BYTES:
        raise DraftError(["JSON hajmi 1 MB dan oshmasligi kerak."])
    try:
        return json.loads(clean_json_text(raw))
    except json.JSONDecodeError as e:
        raise DraftError([f"JSON o'qib bo'lmadi: {e.msg} ({e.lineno}-qator, {e.colno}-ustun)."]) from e


def _options(raw: Any, where: str, errors: list[str]) -> dict[str, str]:
    if isinstance(raw, list):
        raw = {LETTERS[i]: v for i, v in enumerate(raw[:5])}
    if not isinstance(raw, dict):
        errors.append(f"{where}: options obyekt bo'lishi kerak: {{\"A\": ..., \"B\": ...}}.")
        return {}
    opts: dict[str, str] = {}
    for k, v in raw.items():
        letter = str(k).strip().upper().rstrip(").")
        if letter not in LETTERS:
            errors.append(f"{where}: variant kaliti «{k}» — faqat A–E.")
            continue
        opts[letter] = str(v if v is not None else "")[:MAX_OPTION]
    letters = "".join(sorted(opts))
    if len(opts) < 2:
        errors.append(f"{where}: kamida 2 ta variant bo'lishi kerak.")
    elif letters != LETTERS[:len(letters)]:
        errors.append(f"{where}: variantlar A dan ketma-ket bo'lishi kerak (hozir: {', '.join(letters)}).")
    return {k: opts[k] for k in sorted(opts)}


def parse_test_json(raw: str | bytes | dict) -> TestDraft:
    data = load_json(raw)
    if isinstance(data, list):
        data = {"questions": data}
    if not isinstance(data, dict):
        raise DraftError(["JSON ildizi obyekt bo'lishi kerak: {\"title\": ..., \"questions\": [...]}."])

    errors: list[str] = []
    title = _clean_title(data.get("title") or "Nomsiz test", errors)
    qs = data.get("questions")
    if not isinstance(qs, list) or not qs:
        raise DraftError(["\"questions\" massivi topilmadi yoki bo'sh."])
    if len(qs) > MAX_QUESTIONS:
        raise DraftError([f"Savollar soni {MAX_QUESTIONS} tadan oshmasligi kerak (hozir {len(qs)})."])
    if not all(isinstance(q, dict) for q in qs):
        raise DraftError(["Har bir savol obyekt bo'lishi kerak."])

    nums = [q.get("num") for q in qs]
    if all(n is not None for n in nums):
        try:
            nums_i = [int(n) for n in nums]
        except (TypeError, ValueError):
            raise DraftError(["\"num\" butun son bo'lishi kerak."])
        if sorted(nums_i) != list(range(1, len(qs) + 1)):
            dup = sorted({n for n in nums_i if nums_i.count(n) > 1})
            msg = f"takrorlangan: {', '.join(map(str, dup[:10]))}" if dup else "1 dan ketma-ket emas"
            raise DraftError([f"Savol raqamlari (num) noto'g'ri — {msg}."])
        qs = [q for _, q in sorted(zip(nums_i, qs), key=lambda p: p[0])]
    elif any(n is not None for n in nums):
        raise DraftError(["\"num\" yo barcha savollarda bo'lsin, yo hech birida (avtomatik raqamlanadi)."])

    types, opts_count, key, public = [], [], {}, []
    for i, q in enumerate(qs, 1):
        where = f"{i}-savol"
        qtype = str(q.get("type") or ("choice" if q.get("options") else "open")).strip().lower()
        text = str(q.get("text") or q.get("question") or "").strip()
        if len(text) > MAX_TEXT:
            errors.append(f"{where}: matn {MAX_TEXT} belgidan oshmasin.")
            text = text[:MAX_TEXT]
        item: dict[str, Any] = {"num": i, "type": "open" if qtype == "open" else "choice", "text": text}
        if qtype == "open":
            key[str(i)] = _open_answers(q.get("answer", q.get("answers")), where, errors)
            types.append("o"); opts_count.append("0")
        elif qtype == "choice":
            opts = _options(q.get("options"), where, errors)
            letter = _choice_letter(q.get("answer"))
            if opts and letter not in opts:
                errors.append(f"{where}: \"answer\" = «{letter or q.get('answer')}», lekin variantlar faqat "
                              f"{'–'.join([min(opts), max(opts)])}.")
            item["options"] = opts
            key[str(i)] = [letter.lower()]
            types.append("c"); opts_count.append(str(max(2, len(opts))))
        else:
            errors.append(f"{where}: type «{qtype}» — faqat \"choice\" yoki \"open\".")
            continue
        public.append(item)

    if errors:
        raise DraftError(errors)
    has_text = any(p["text"] or p.get("options") for p in public)
    return TestDraft(title=title, keyboard_type=_kb(data.get("keyboard_type")), question_types="".join(types),
                     options_count="".join(opts_count), key=key, questions=public if has_text else None,
                     source="json")


_PROMPT_COMMON = """Javobni FAQAT bitta JSON obyekti ko'rinishida qaytar: oldidan ham, keyidan ham hech qanday izoh, salomlashuv yoki ``` belgilari bo'lmasin.

Mavzu: <MAVZU>
Sinf / daraja: <SINF>
Savollar soni: <SON>
Qiyinlik: <oson / o'rta / qiyin / aralash>
Til: o'zbek (lotin)"""

_PROMPT_RULES = """

Umumiy qoidalar:
- "num" 1 dan boshlab ketma-ket butun sonlar (1, 2, 3, ...), takrorlanmasin.
- Matematika, fizika, kimyo bo'lsa "keyboard_type": "math", boshqa fanlarda "normal".
- Formulalarni LaTeX'da $...$ ichida yoz: $\\frac{1}{2}$, $x^2$, $\\sqrt{3}$. JSON ichida teskari chiziq har doim IKKITA bo'lsin (\\\\frac, \\\\sqrt), aks holda JSON buziladi.
- Matn ichida qo'shtirnoq (") ishlatma — o'rniga «...» yoki '...' yoz. Qator almashtirish kerak bo'lsa \\n yoz.
- Savollar faktik jihatdan to'g'ri, bir ma'noli va bitta aniq javobli bo'lsin. Shubhali yoki talqinga bog'liq savol yozma.
- Savollar bir-birini takrorlamasin va javobi boshqa savol matnidan ko'rinib qolmasin.
- Oxirgi elementdan keyin vergul qo'yma. Faqat to'g'ri JSON qaytar."""

AI_PROMPT_ABC = _PROMPT_COMMON + """

Test turi: faqat VARIANTLI (A, B, C, D) savollar.

JSON formati:
{
  "title": "Test nomi (100 belgigacha)",
  "keyboard_type": "math",
  "questions": [
    {"num": 1, "type": "choice", "text": "Savol matni", "options": {"A": "...", "B": "...", "C": "...", "D": "..."}, "answer": "B"},
    {"num": 2, "type": "choice", "text": "Savol matni", "options": {"A": "...", "B": "...", "C": "...", "D": "..."}, "answer": "D"}
  ]
}

Variantli savollar qoidalari:
- Barcha savolda "type": "choice" bo'lsin; har birida aynan 4 ta variant (A, B, C, D), "answer" — bitta harf.
- To'g'ri javob variantlar orasida teng taqsimlansin (hammasi A yoki B bo'lib qolmasin).
- Noto'g'ri variantlar ishonarli (tipik xatolardan kelib chiqqan) bo'lsin, lekin aniq noto'g'ri; "yuqoridagilarning hammasi" / "hech biri" variantlaridan qoch.
- Variantlar taxminan bir xil uzunlikda va bir xil shaklda bo'lsin; bir xil ma'noli ikki variant bo'lmasin.""" + _PROMPT_RULES

AI_PROMPT_FULL = _PROMPT_COMMON + """

Test turi: faqat YOZILADIGAN (ochiq) savollar — o'quvchi javobni o'zi yozadi, variantlar yo'q.

JSON formati:
{
  "title": "Test nomi (100 belgigacha)",
  "keyboard_type": "math",
  "questions": [
    {"num": 1, "type": "open", "text": "Savol matni", "answer": ["1/2", "0.5"]},
    {"num": 2, "type": "open", "text": "Savol matni", "answer": ["15"]}
  ]
}

Yoziladigan savollar qoidalari:
- Barcha savolda "type": "open" bo'lsin; "options" bo'lmasin.
- "answer" — massiv: faqat YAKUNIY javob (yechim emas), qisqa (100 belgigacha). Ko'pi bilan 10 ta teng kuchli yozuv.
- Javob bitta aniq son, ifoda yoki so'z bo'lsin — o'quvchi uni bir xil yoza oladigan bo'lsin. "Isbotla", "tushuntir" kabi erkin javobli savollar yozma.
- Sonli javobda barcha teng yozuvlarni qo'sh: kasr va o'nli ("1/2", "0.5"), ildiz ("2\\\\sqrt{3}", "2sqrt3"). Tizim registr, bo'sh joy va vergul/nuqtani (0,5 = 0.5) e'tiborsiz qoldiradi va sonlarni qiymati bo'yicha solishtiradi.
- Birlik so'ralmasa javobga birlik yozma (masalan "15", "15 sm" emas); savolda birlikni aniq ko'rsat ("... sm da hisoblang").
- So'zli javobda imlo variantlari bo'lsa (masalan "Toshkent", "Tashkent") ikkalasini ham qo'sh.""" + _PROMPT_RULES

AI_PROMPTS = {"abc": AI_PROMPT_ABC, "full": AI_PROMPT_FULL}
AI_PROMPT = AI_PROMPT_ABC  # eski nom (moslik uchun)
