"""«Raqamli testlar» (/raqamli/): questions whose answer is a number, in two parts of equal difficulty."""
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from . import numeric
from .models import Question, TestSession, UserAnswer


def _last_results(user):
    """{part: {correct, wrong, empty, percent, total}} of the student's last finished run of each part."""
    latest = {}
    for session in (TestSession.objects
                    .filter(user=user, source=numeric.SOURCE, numeric_part__in=numeric.PARTS, finished_at__isnull=False)
                    .order_by("-finished_at", "-id").only("id", "numeric_part", "question_order")):
        latest.setdefault(session.numeric_part, session)
    counts = {
        row["session_id"]: (row["correct"], row["wrong"])
        for row in UserAnswer.objects.filter(session__in=latest.values()).values("session_id").annotate(
            correct=Count("id", filter=Q(is_correct=True)),
            wrong=Count("id", filter=Q(is_correct=False, selected_answer__isnull=False)),
        )
    }
    out = {}
    for part, session in latest.items():
        total = len(session.question_order)
        correct, wrong = counts.get(session.id, (0, 0))
        out[part] = {
            "total": total, "correct": correct, "wrong": wrong,
            "empty": max(total - correct - wrong, 0),
            "percent": round(correct * 100 / total) if total else 0,
        }
    return out


@login_required
def numeric_page(request):
    parts = numeric.build_parts()
    results = _last_results(request.user)
    cards = []
    for number in numeric.PARTS:
        info = numeric.summary(parts[number])
        last = results.get(number)
        cards.append({
            "number": number,
            **info,
            "minutes": info["total"] * numeric.MINUTES_PER_QUESTION,
            # 1 … 5 bars, the same scale on both cards.
            "level": max(1, min(5, round(info["difficulty"]))),
            "last": last,
        })
    done = [c["last"]["percent"] for c in cards if c["last"]]
    return render(request, "dashboard/raqamli-testlar.html", {
        "parts": cards,
        "question_count": sum(c["total"] for c in cards),
        "done_count": len(done),
        "avg_percent": round(sum(done) / len(done)) if done else None,
        "themes": numeric.summary([q for p in parts.values() for q in p])["themes"],
    })


@login_required
def start_numeric_test(request, part):
    if part not in numeric.PARTS:
        raise Http404
    question_ids = numeric.part_ids(part)
    if not question_ids:
        return redirect("raqamli_testlar")
    first = Question.objects.only("kategoriya_id").get(id=question_ids[0])
    session = TestSession.objects.create(
        user=request.user, category_id=first.kategoriya_id, test_kind="shablon", source=numeric.SOURCE,
        numeric_part=part, started_at=timezone.now(),
        duration_minutes=len(question_ids) * numeric.MINUTES_PER_QUESTION,
    )
    session.questions.set(question_ids)
    session.question_order = question_ids
    session.save(update_fields=["question_order"])
    return redirect("test_page", session_id=session.id)
