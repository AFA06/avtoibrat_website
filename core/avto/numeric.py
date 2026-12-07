"""«Raqamli testlar»: every question whose answer is a number (90 km/soat, 1,6 mm, 25 %, 18 yosh …),
split into two parts of the same size and the same difficulty.

Which questions: the correct answer and all but at most one option state a quantity (a number with a unit,
or a bare number when the question asks «necha / qancha»), at least two different values are offered, and
the options are short or differ only in the number. Picture labels («1», «2-rasm», «1 va 4»), sign codes
(5.22) and category codes (M1, N2) are not quantities. Exact repeats of a question are asked once.

How the parts stay equal: each question gets a difficulty score from things that make a number hard to
recall — many options, values close to each other (1,5 / 1,6 mm), decimals, a correct value in the middle
of the range rather than at an edge. Questions are grouped by what they measure (speed, distance, tyre
tread, age …); inside each group they are dealt hardest-first in a snake order (1-2-2-1 …), so both parts get
half of every group and the same mix of hard and easy questions. A final swap pass evens the average
difficulty. The split only depends on the questions themselves, so a part stays the same between visits.

The parts actually shown are the fixed lists of avtotest-begzod.uz (numeric_reference.py); the automatic
split is only used when the bank has none of those questions.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

SOURCE = "raqamli"
PARTS = (1, 2)
MINUTES_PER_QUESTION = 1

_NUMBER = r"\d+(?:[.,]\d+)?"
_UNIT = re.compile(
    rf"({_NUMBER})(?:\s*-\s*({_NUMBER}))?\s*"
    r"(km/s(?:oat)?|kilometr\w*|mm|sm|metr\w*|m\b|%|gradus\w*|daraja\w*|yosh\w*|soat\w*|soniya\w*|"
    r"sekund\w*|minut\w*|daqiqa\w*|tonna\w*|t\b|mpa|kg|ta\b)",
    re.I,
)
_BARE = re.compile(rf"\s*({_NUMBER})\s*\.?\s*")
_ASKS_COUNT = re.compile(r"necha|qancha", re.I)

# What a quantity measures, for grouping. Order = order on the page.
THEMES = (
    ("speed", _("Tezlik"), "ti-gauge"),
    ("distance", _("Masofa va o‘lcham"), "ti-ruler"),
    ("tread", _("Shina va rul"), "ti-steering-wheel"),
    ("age", _("Yosh"), "ti-user"),
    ("time", _("Vaqt"), "ti-clock"),
    ("other", _("Foiz, vazn va boshqalar"), "ti-percentage"),
)
THEME_LABELS = {key: (label, icon) for key, label, icon in THEMES}


def _unit_theme(unit: str) -> str:
    unit = unit.lower()
    if unit.startswith(("km", "kilometr")):
        return "speed"
    if unit == "mm" or unit.startswith(("gradus", "daraja")):
        return "tread"
    if unit in ("m", "sm") or unit.startswith("metr"):
        return "distance"
    if unit.startswith("yosh"):
        return "age"
    if unit.startswith(("soat", "soniya", "sekund", "minut", "daqiqa")):
        return "time"
    return "other"


def _value(text: str) -> float:
    return float(text.replace(",", "."))


@dataclass(frozen=True)
class Quantity:
    values: tuple[float, ...]   # «0,3-0,5 metr» → (0.3, 0.5)
    theme: str
    decimal: bool


def quantity(answer: str, question: str) -> Quantity | None:
    """The quantity an answer states, or None when the answer is not a number."""
    text = (answer or "").strip()
    match = _UNIT.search(text)
    if match:
        values = tuple(_value(v) for v in match.group(1, 2) if v)
        decimal = any(re.search(r"[.,]", v) for v in match.group(1, 2) if v)
        return Quantity(values, _unit_theme(match.group(3)), decimal)
    bare = _BARE.fullmatch(text)
    if bare and _ASKS_COUNT.search(question or ""):
        return Quantity((_value(bare.group(1)),), "age" if "yosh" in question.lower() else "other", "," in text)
    return None


def _template(answer: str) -> str:
    return re.sub(_NUMBER, "#", answer.strip().lower())


@dataclass
class Candidate:
    id: int
    text: str
    options: list[tuple[str, bool]]   # (Uzbek text, correct)
    topic: int | None = None


@dataclass
class NumericQuestion:
    id: int
    theme: str
    difficulty: float


def classify(c: Candidate) -> NumericQuestion | None:
    options = [(t.strip(), ok) for t, ok in c.options if t and t.strip()]
    if len(options) < 2:
        return None
    found = [(quantity(t, c.text), t, ok) for t, ok in options]
    numeric = [(q, t, ok) for q, t, ok in found if q]
    if len(numeric) < max(2, len(options) - 1):
        return None
    if not any(ok for _, _, ok in numeric):
        return None
    if len({q.values for q, _, _ in numeric}) < 2:
        return None
    short = sorted(len(t.split()) for _, t, _ in numeric)[len(numeric) // 2] <= 6
    same_wording = len({_template(t) for _, t, _ in numeric}) == 1
    if not (short or same_wording):
        return None
    correct = next(q for q, _, ok in numeric if ok)
    return NumericQuestion(c.id, correct.theme, difficulty(numeric))


def difficulty(numeric) -> float:
    """Roughly 1 (easy) … 5 (hard): how easily the right number is confused with the others."""
    values = sorted({q.values[0] for q, _, _ in numeric})
    correct = next(q for q, _, ok in numeric if ok).values[0]
    spread = (values[-1] - values[0]) or 1.0
    gaps = [b - a for a, b in zip(values, values[1:])]
    closest = min(abs(correct - v) for v in values if v != correct) if len(values) > 1 else spread
    score = 1.0
    score += 0.35 * (len(numeric) - 2)                       # 3 options +0.35 … 5 options +1.05
    score += 1.2 * (1 - min(1.0, closest / spread * len(values) / 2))  # a neighbour is very near
    score += 0.6 * (1 - min(1.0, min(gaps) / spread * len(values)))     # options crowded together
    score += 0.6 if any(q.decimal for q, _, _ in numeric) else 0.0     # 1,5 / 1,6 mm
    score += 0.5 if values[0] < correct < values[-1] else 0.0          # not the smallest or largest
    return round(min(score, 5.0), 3)


def _key(c: Candidate) -> tuple:
    from .similar import normalized_content

    return normalized_content(c.text), tuple(sorted((normalized_content(t), ok) for t, ok in c.options if t.strip()))


def select(candidates: list[Candidate]) -> list[NumericQuestion]:
    """Numeric questions, an exact repeat (same wording and options) kept once (the oldest)."""
    seen = set()
    out = []
    for c in sorted(candidates, key=lambda c: c.id):
        q = classify(c)
        if q is None:
            continue
        key = _key(c)
        if key in seen:
            continue
        seen.add(key)
        out.append(q)
    return out


def split(questions: list[NumericQuestion]) -> dict[int, list[NumericQuestion]]:
    """Two parts of equal size, equal difficulty and the same mix of themes."""
    parts = {1: [], 2: []}
    for key, _label, _icon in THEMES:
        group = sorted((q for q in questions if q.theme == key), key=lambda q: (-q.difficulty, q.id))
        # The part that is behind (fewer questions, then easier) gets this theme's hardest question.
        first = min(parts, key=lambda n: (len(parts[n]), sum(q.difficulty for q in parts[n]), n))
        second = 2 if first == 1 else 1
        for turn, q in enumerate(group):
            # Snake order: first, second, second, first, first, second …
            parts[first if turn % 4 in (0, 3) else second].append(q)
    _even_out(parts)
    for number in parts:
        order = {key: i for i, (key, _l, _i) in enumerate(THEMES)}
        parts[number].sort(key=lambda q: (order[q.theme], q.difficulty, q.id))
    return parts


def _even_out(parts):
    """Swap same-theme pairs while that brings the two average difficulties closer."""
    for _ in range(100):
        a, b = parts[1], parts[2]
        if not a or not b:
            return
        sa, sb = sum(q.difficulty for q in a), sum(q.difficulty for q in b)
        gap = abs(sa / len(a) - sb / len(b))
        best = None
        for i, x in enumerate(a):
            for j, y in enumerate(b):
                if x.theme != y.theme or x.difficulty == y.difficulty:
                    continue
                d = y.difficulty - x.difficulty
                new_gap = abs((sa + d) / len(a) - (sb - d) / len(b))
                if new_gap + 1e-9 < gap and (best is None or new_gap < best[0]):
                    best = (new_gap, i, j)
        if best is None:
            return
        _, i, j = best
        a[i], b[j] = b[j], a[i]


# ------------------------------------------------------------------ database
def question_pool():
    from .models import Question

    return Question.objects.filter(is_archived=False, kategoriya__aktiv=True)


def load_candidates() -> list[Candidate]:
    return [
        Candidate(q.id, q.matn_uzb, [(a.matn_uzb, a.togri) for a in q.javoblar.all()], q.mavzu_id)
        for q in question_pool().prefetch_related("javoblar").order_by("id")
    ]


def _text_key(text: str) -> str:
    text = (text or "").lower().replace("’", "‘").replace("'", "‘").replace("ʻ", "‘").replace("`", "‘")
    return re.sub(r"\s+", " ", text).strip()


def reference_parts(candidates: list[Candidate]) -> dict[int, list[NumericQuestion]]:
    """The fixed parts of avtotest-begzod.uz (see numeric_reference), in their order; a text that is not in the
    bank is skipped, and a text that occurs more than once means its oldest question."""
    from .numeric_reference import PART_1, PART_2

    by_text = {}
    for c in sorted(candidates, key=lambda c: c.id):
        by_text.setdefault(_text_key(c.text), c)
    parts = {}
    for number, texts in ((1, PART_1), (2, PART_2)):
        parts[number] = []
        for text in texts:
            c = by_text.get(_text_key(text))
            if c is None:
                continue
            q = classify(c)
            parts[number].append(NumericQuestion(c.id, q.theme if q else "other", q.difficulty if q else 1.0))
    return parts


def build_parts() -> dict[int, list[NumericQuestion]]:
    candidates = load_candidates()
    parts = reference_parts(candidates)
    if any(parts.values()):
        return parts
    return split(select(candidates))  # a bank without those questions (tests): the automatic split


def part_ids(number: int) -> list[int]:
    return [q.id for q in build_parts().get(number, [])]


def summary(part: list[NumericQuestion]) -> dict:
    themes = defaultdict(int)
    for q in part:
        themes[q.theme] += 1
    total = len(part)
    avg = sum(q.difficulty for q in part) / total if total else 0
    return {
        "total": total,
        "difficulty": round(avg, 1),
        "themes": [
            {"key": key, "label": label, "icon": icon, "count": themes[key]}
            for key, label, icon in THEMES if themes[key]
        ],
    }
