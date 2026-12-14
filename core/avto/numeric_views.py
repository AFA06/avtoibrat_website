"""«Raqamli testlar» (/raqamli/): questions whose answer is a number, in two parts of equal difficulty.

Each part works like a marathon section: the card shows the percent of the latest full run, the questions still
answered wrong (their latest answer, in a full run or a mistakes run) can be solved again on their own, and an
unfinished run is continued instead of started anew.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import numeric
from .models import Question, TestSession, UserAnswer


def _sessions(user, part):
    """The student's runs of this part since they last cleared their statistics."""
    return TestSession.objects.filter(user=user, source=numeric.SOURCE, numeric_part=part, cleared_at__isnull=True)


def _active(user, part):
    """The student's unfinished run of this part that still has time left (a full run or a mistakes run)."""
    now = timezone.now()
    for session in _sessions(user, part).filter(finished_at__isnull=True).select_related("category").order_by("-started_at"):
        if session.elapsed_seconds(now) < session.time_limit_seconds:
            return session
    return None


def _answer_states(user, part, question_ids):
    """{question id: was its latest answer right?} over every run of this part; unanswered questions are absent."""
    wanted = set(question_ids)
    states = {}
    for qid, correct in (UserAnswer.objects
                         .filter(session__user=user, session__source=numeric.SOURCE, session__numeric_part=part,
                                 session__cleared_at__isnull=True, selected_answer__isnull=False)
                         .order_by("id").values_list("question_id", "is_correct")):
        if qid in wanted:
            states[qid] = correct
    return states


def mistake_ids(user, part, question_ids=None):
    question_ids = numeric.part_ids(part) if question_ids is None else question_ids
    states = _answer_states(user, part, question_ids)
    return [qid for qid in question_ids if states.get(qid) is False]


def part_card(user, number, question_ids):
    total = len(question_ids)
    states = _answer_states(user, number, question_ids)
    active = _active(user, number)
    latest = _sessions(user, number).filter(marathon_retry=False).order_by("-started_at", "-id").first()
    card = {
        "number": number,
        "total": total,
        "minutes": total * numeric.MINUTES_PER_QUESTION,
        "state": "new",
        "session": latest,
        "answered": 0, "correct": 0, "percent": 0, "progress": 0,
        "mistakes": sum(states.get(qid) is False for qid in question_ids),
        "learned": sum(states.get(qid) is True for qid in question_ids),
        "attempted": bool(states),
        "mastered": bool(total) and all(states.get(qid) is True for qid in question_ids),
        "active": active if active and not active.marathon_retry else None,
        "retry_session": active if active and active.marathon_retry else None,
    }
    if latest:
        answers = UserAnswer.objects.filter(session=latest, selected_answer__isnull=False)
        run_total = len(latest.question_order) or total
        card["answered"] = answers.count()
        card["correct"] = answers.filter(is_correct=True).count()
        card["percent"] = round(card["correct"] * 100 / run_total) if run_total else 0
        card["progress"] = round(card["answered"] * 100 / run_total) if run_total else 0
        if card["active"] and card["active"].pk == latest.pk:
            card["state"] = "active"
        elif latest.finished_at:
            card["state"] = "done"
        else:
            card["state"] = "paused"  # time ran out before the student finished it
    return card


@login_required
def numeric_page(request):
    parts = numeric.build_parts()
    cards = [part_card(request.user, n, [q.id for q in parts[n]]) for n in numeric.PARTS]
    total = sum(c["total"] for c in cards)
    learned = sum(c["learned"] for c in cards)
    return render(request, "dashboard/raqamli-testlar.html", {
        "parts": cards,
        "question_count": total,
        # Both parts together: a question counts as learned while its latest answer is right.
        "overall": {
            "attempted": any(c["attempted"] for c in cards),
            "learned": learned,
            "total": total,
            "percent": round(learned * 100 / total) if total else 0,
        },
    })


def _open(user, part, question_ids, retry=False):
    # One run of a part at a time: an unfinished one is closed when a new one starts.
    TestSession.objects.filter(user=user, source=numeric.SOURCE, numeric_part=part, finished_at__isnull=True).update(
        finished_at=timezone.now())
    first = Question.objects.only("kategoriya_id").get(id=question_ids[0])
    session = TestSession.objects.create(
        user=user, category_id=first.kategoriya_id, test_kind="shablon", source=numeric.SOURCE,
        numeric_part=part, marathon_retry=retry, started_at=timezone.now(),
        duration_minutes=len(question_ids) * numeric.MINUTES_PER_QUESTION,
    )
    session.questions.set(question_ids)
    session.question_order = question_ids
    session.save(update_fields=["question_order"])
    return session


@login_required
def start_numeric_test(request, part):
    if part not in numeric.PARTS:
        raise Http404
    question_ids = numeric.part_ids(part)
    if not question_ids:
        return redirect("raqamli_testlar")
    return redirect("test_page", session_id=_open(request.user, part, question_ids).id)


@login_required
@require_POST
def start_numeric_mistakes(request, part):
    """A run over this part's questions whose latest answer is still wrong."""
    if part not in numeric.PARTS:
        raise Http404
    question_ids = mistake_ids(request.user, part)
    if not question_ids:
        messages.info(request, _("Bu qismda xato savollar qolmagan."))
        return redirect("raqamli_testlar")
    return redirect("test_page", session_id=_open(request.user, part, question_ids, retry=True).id)
