"""Data for the admin home page (templates/admin/index.html)."""
from django.contrib import admin
from django.db.models import Count, Max, Q
from django.utils import timezone

from . import real_exam
from .admin_access import groups_for, students_for
from .models import Question, TestSession, User, UserAnswer

EXPIRING_DAYS = 7
CHART_DAYS = 7
RECENT_LIMIT = 5
PROOF_LIMIT = 100  # rows of tests shown under a stat card; the header says when there are more


def _span(seconds):
    """«3 kun 4 soat», «5 soat 20 daqiqa», «12 daqiqa» — the two biggest units of a time span."""
    seconds = max(int(seconds), 0)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days} kun {hours} soat" if hours else f"{days} kun"
    if hours:
        return f"{hours} soat {minutes} daqiqa" if minutes else f"{hours} soat"
    return f"{max(minutes, 1)} daqiqa"


def _mark_times(students, now):
    for u in students:
        u.expires_in = _span((u.account_expires_at - now).total_seconds()) \
            if u.account_expires_at and u.account_expires_at > now else ""
        u.expired_ago = _span((now - u.account_expires_at).total_seconds()) \
            if u.account_expires_at and u.account_expires_at <= now else ""
    return students


def _student_lists(now, students):
    """The students behind each account card. Counts are the lengths of these lists, so they always agree."""
    live = Q(unlimited=True) | Q(account_started_at__lte=now, account_expires_at__gt=now)
    students = students.select_related("group").annotate(last_test=Max(
        "testsession__finished_at", filter=Q(testsession__finished_at__isnull=False)))
    lists = {
        "all": list(students.order_by("first_name", "last_name", "username")),
        "active": list(students.filter(is_active=True).filter(live).order_by("unlimited", "account_expires_at", "first_name")),
        "expiring": list(students.filter(
            unlimited=False,
            account_expires_at__gt=now,
            account_expires_at__lte=now + timezone.timedelta(days=EXPIRING_DAYS),
        ).order_by("account_expires_at")),
        "expired": list(students.filter(unlimited=False, account_expires_at__lte=now).order_by("-account_expires_at")),
    }
    for group in lists.values():
        _mark_times(group, now)
    return lists


def _student_stats(lists):
    return {
        "total": len(lists["all"]),
        "active": len(lists["active"]),
        "expired": len(lists["expired"]),
        "expiring_count": len(lists["expiring"]),
        "expiring": lists["expiring"][:RECENT_LIMIT],
    }


def _test_rows(sessions, limit=PROOF_LIMIT):
    """Finished tests with their score, newest first: who solved what, when, and how well."""
    rows = list(
        sessions.select_related("user", "user__group", "category", "topic", "similar_group")
        .annotate(
            answered=Count("useranswer"),
            correct=Count("useranswer", filter=Q(useranswer__is_correct=True)),
        )
        .order_by("-finished_at")[:limit]
    )
    for s in rows:
        s.total = len(s.question_order) or s.category.question_count
        s.wrong = s.answered - s.correct
        s.skipped = max(s.total - s.answered, 0)
        s.percent = round(s.correct * 100 / s.total) if s.total else 0
        s.result = (
            ("passed" if real_exam.passed(s.total, s.wrong, s.answered) else "failed")
            if s.test_kind == "real" else "done"
        )
    return rows


def _accuracy_rows(students, answers):
    """Per student: answers given and how many were right. Their sums give the overall share."""
    tally = {
        row["session__user"]: row
        for row in answers.values("session__user").annotate(
            total=Count("id"), correct=Count("id", filter=Q(is_correct=True)))
    }
    rows = []
    for student in students:
        t = tally.get(student.pk)
        if not t:
            continue
        rows.append({
            "student": student, "total": t["total"], "correct": t["correct"],
            "wrong": t["total"] - t["correct"], "percent": round(t["correct"] * 100 / t["total"]),
        })
    return sorted(rows, key=lambda r: (-r["percent"], -r["total"]))


def _activity_chart(today, finished_tests):
    """Finished tests per day for the last CHART_DAYS days, with bar heights in percent."""
    since = today - timezone.timedelta(days=CHART_DAYS - 1)
    counts = {}
    for finished in finished_tests.filter(finished_at__date__gte=since).values_list("finished_at", flat=True):
        day = timezone.localtime(finished).date()
        counts[day] = counts.get(day, 0) + 1
    days = [since + timezone.timedelta(days=i) for i in range(CHART_DAYS)]
    peak = max([counts.get(d, 0) for d in days] + [1])
    return [
        {"day": d, "count": counts.get(d, 0), "height": round(counts.get(d, 0) * 100 / peak)}
        for d in days
    ]


def dashboard_context(staff):
    now = timezone.now()
    students = students_for(staff)
    sessions = TestSession.objects.filter(user__in=students)
    finished = sessions.filter(finished_at__isnull=False)
    answers = UserAnswer.objects.filter(session__in=sessions)
    total_answers = answers.count()
    correct = answers.filter(is_correct=True).count()
    lists = _student_lists(now, students.filter(archived_at__isnull=True))
    today = finished.filter(finished_at__date=timezone.localdate())
    real = finished.filter(test_kind="real")
    real_rows = _test_rows(real, limit=None)
    return {
        "now": now,
        "students": _student_stats(lists),
        "proof": {
            "students": lists,
            "tests": _test_rows(finished),
            "today": _test_rows(today, limit=None),
            "real": real_rows[:PROOF_LIMIT],
            "real_passed": sum(1 for s in real_rows if s.result == "passed"),
            "real_failed": sum(1 for s in real_rows if s.result == "failed"),
            "accuracy": _accuracy_rows(students.select_related("group"), answers),
            "limit": PROOF_LIMIT,
        },
        "correct_answers": correct,
        "wrong_answers": total_answers - correct,
        "total_answers": total_answers,
        "staff_count": User.objects.filter(is_staff=True).count() if staff.is_superuser else None,
        "group_count": groups_for(staff).count(),
        "question_count": Question.objects.count(),
        "tests_total": finished.count(),
        "tests_today": today.count(),
        "real_exams": real.count(),
        "accuracy": round(correct * 100 / total_answers) if total_answers else None,
        "chart": _activity_chart(timezone.localdate(), finished),
        "recent_tests": finished.select_related("user", "category", "topic", "similar_group").order_by("-finished_at")[:RECENT_LIMIT],
    }


def install():
    """Feed the stats to the admin index without replacing the default AdminSite."""
    original_index = admin.site.index

    def index(request, extra_context=None):
        return original_index(request, {**dashboard_context(request.user), **(extra_context or {})})

    admin.site.index = index
