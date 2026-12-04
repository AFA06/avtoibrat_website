"""The countdown card on the student dashboard: the student's exam, how close it is, and a daily plan.

Heat grows as the day comes closer: ember (more than 30 days), flame (8–30), blaze (2–7),
inferno (tomorrow or today). The plan is honest arithmetic: bilets not yet solved 100% divided by
the days left, never less than one a day while any remain.
"""
import math

from django.utils import timezone
from django.utils.translation import gettext as _

from .exam_date_models import ExamDate


def heat(days_left):
    if days_left <= 1:
        return "inferno"
    if days_left <= 7:
        return "blaze"
    if days_left <= 30:
        return "flame"
    return "ember"


def bilet_mastery(user):
    """(bilets on the Shablon page, bilets whose latest run was 100% right)."""
    from .models import TestCategory
    from .views import _latest_practice_runs

    categories = list(TestCategory.objects.filter(aktiv=True, show_in_shablon=True))
    perfect = 0
    for session, (correct, _wrong) in _latest_practice_runs(user, categories).values():
        size = len(session.question_order) or 0
        if size and correct >= size:
            perfect += 1
    return len(categories), perfect


def _message(level, days_left, remaining):
    if days_left == 0:
        return _("Bugun imtihon! Chuqur nafas oling — siz tayyorsiz. Omad!")
    if days_left == 1:
        return _("Ertaga imtihon. Bugun xatolaringizni takrorlang va erta uxlang.")
    if remaining == 0:
        return _("Barcha biletlar 100% to‘g‘ri! Endi real imtihon bilan o‘zingizni sinang.")
    return {
        "ember": _("Vaqt bor, lekin u tez o‘tadi. Har kuni oz-ozdan — va imtihon kuni xotirjam bo‘lasiz."),
        "flame": _("Olov yondi! Har kuni reja bo‘yicha yeching — natija o‘zi keladi."),
        "blaze": _("Oxirgi hafta! Xatolar ustida ishlang va real imtihonni takrorlang."),
    }.get(level, "")


def build(user, now=None):
    """Context for the dashboard card, or None when the student has no upcoming exam."""
    exam = ExamDate.for_student(user, now)
    if not exam:
        return None
    now = now or timezone.now()
    days_left = exam.days_left(now)
    level = heat(days_left)
    total, perfect = bilet_mastery(user)
    remaining = max(total - perfect, 0)
    per_day = math.ceil(remaining / days_left) if remaining and days_left > 0 else 0
    return {
        "exam": exam,
        "local_at": timezone.localtime(exam.exam_at),
        "target_ms": int(exam.exam_at.timestamp() * 1000),
        "now_ms": int(now.timestamp() * 1000),
        "days_left": days_left,
        "is_today": days_left == 0,
        "started": exam.exam_at <= now,  # exam day, after the start time
        "level": level,
        "total": total,
        "perfect": perfect,
        "remaining": remaining,
        "per_day": per_day,
        "ready_percent": round(perfect * 100 / total) if total else 0,
        "message": _message(level, days_left, remaining),
    }
