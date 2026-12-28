"""Data for the admin home page (templates/admin/index.html)."""
from django.contrib import admin
import json
from datetime import datetime, time, timedelta

from django.db.models import Count, Max, Min, Q
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from . import real_exam
from .admin_access import groups_for, students_for
from .models import LoginEvent, Question, TestSession, User, UserAnswer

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


def activity_periods(today):
    """The periods of the «Faol akkauntlar» filter: key → (label, first day, last day), both days included."""
    monday = today - timedelta(days=today.weekday())
    return {
        "today": ("Bugun", today, today),
        "yesterday": ("Kecha", today - timedelta(days=1), today - timedelta(days=1)),
        "d3": ("Oxirgi 3 kun", today - timedelta(days=2), today),
        "d7": ("Oxirgi 7 kun", today - timedelta(days=6), today),
        "week": ("Shu hafta", monday, today),
        "lastweek": ("O‘tgan hafta", monday - timedelta(days=7), monday - timedelta(days=1)),
    }


def _period_activity(students, today):
    """What each student really did in every period.

    Activity = answered questions (with the answer's own time, or the test's start for old answers),
    finished tests and sign-ins, counted per local day and then summed per period. A student counts as
    «yechgan» only with at least one answered question; a sign-in alone is «faqat kirgan».
    """
    periods = activity_periods(today)
    first = min(start for _, start, _ in periods.values())
    since = timezone.make_aware(datetime.combine(first, time.min))
    ids = [u.pk for u in students]
    days = {}  # (user, date) -> [answers, correct, tests, logins]

    # Return one row per student/day instead of transferring every answer to Python.
    answers = (UserAnswer.objects
               .filter(session__user_id__in=ids, selected_answer__isnull=False)
               .annotate(moment=Coalesce("answered_at", "session__started_at"))
               .filter(moment__gte=since)
               .annotate(day=TruncDate("moment"))
               .order_by().values("session__user_id", "day")
               .annotate(total=Count("pk"), correct=Count("pk", filter=Q(is_correct=True))))
    for row in answers:
        days[(row["session__user_id"], row["day"])] = [row["total"], row["correct"], 0, 0]
    for model, field, index in ((TestSession, "finished_at", 2), (LoginEvent, "at", 3)):
        rows = (model.objects.filter(user_id__in=ids, **{f"{field}__gte": since})
                .annotate(day=TruncDate(field)).order_by().values("user_id", "day")
                .annotate(total=Count("pk")))
        for row in rows:
            cell = days.setdefault((row["user_id"], row["day"]), [0, 0, 0, 0])
            cell[index] = row["total"]

    last_answer = dict(UserAnswer.objects.filter(session__user_id__in=ids, selected_answer__isnull=False)
                       .values_list("session__user_id").annotate(m=Max(Coalesce("answered_at", "session__started_at"))))
    last_login = dict(LoginEvent.objects.filter(user_id__in=ids).values_list("user_id").annotate(m=Max("at")))

    for u in students:
        per = {}
        for key, (_, start, end) in periods.items():
            total = [0, 0, 0, 0]
            day = start
            while day <= end:
                cell = days.get((u.pk, day))
                if cell:
                    total = [a + b for a, b in zip(total, cell)]
                day += timedelta(days=1)
            per[key] = total
        u.activity_json = json.dumps(per)
        u.last_answer = last_answer.get(u.pk)
        u.last_seen = max([m for m in (last_login.get(u.pk), u.last_login) if m], default=None)
    return [
        {"key": key, "label": label,
         "range": start.strftime("%d.%m") if start == end else f"{start:%d.%m} – {end:%d.%m}"}
        for key, (label, start, end) in periods.items()
    ]


def joined_periods(today):
    """Tabs of the «Yangi talabalar» card: key → (label, first day, last day)."""
    return {
        "today": ("Bugun", today, today),
        "yesterday": ("Kecha", today - timedelta(days=1), today - timedelta(days=1)),
        "d7": ("Oxirgi 7 kun", today - timedelta(days=6), today),
        "month": ("Shu oy", today.replace(day=1), today),
    }


def _joined(students, today, staff):
    """Accounts created in the widest period, newest first: who, when, by whom, and whether they have signed in."""
    periods = joined_periods(today)
    first = min(start for _, start, _ in periods.values())
    since = timezone.make_aware(datetime.combine(first, time.min))
    rows = list(
        students.filter(date_joined__gte=since)
        .select_related("group", "created_by")
        .annotate(first_login=Min("login_events__at"), last_test=Max(
            "testsession__finished_at", filter=Q(testsession__finished_at__isnull=False)))
        .order_by("-date_joined")
    )
    for u in rows:
        day = timezone.localtime(u.date_joined).date()
        u.in_periods = " ".join(key for key, (_, start, end) in periods.items() if start <= day <= end)
        u.first_seen = u.first_login or (u.last_login if u.last_login and u.last_login >= u.date_joined else None)
        u.added_by_me = u.created_by_id == staff.pk
    tabs = [{
        "key": key, "label": label,
        "range": start.strftime("%d.%m") if start == end else f"{start:%d.%m} – {end:%d.%m}",
        "count": sum(1 for u in rows if key in u.in_periods.split()),
    } for key, (label, start, end) in periods.items()]
    return rows, tabs


def _test_rows(sessions, limit=PROOF_LIMIT):
    """Finished tests with their score, newest first: who solved what, when, and how well."""
    if limit is not None:
        # Pick the visible tests before joining their answers; LIMIT after the
        # aggregation would score the entire history just to display 100 rows.
        sessions = sessions.filter(pk__in=sessions.order_by("-finished_at").values("pk")[:limit])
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
    counts = dict(finished_tests.filter(finished_at__date__gte=since)
                  .annotate(day=TruncDate("finished_at")).order_by()
                  .values("day").annotate(total=Count("pk")).values_list("day", "total"))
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
    periods = _period_activity(lists["active"], timezone.localdate())
    joined, joined_tabs = _joined(students.filter(archived_at__isnull=True), timezone.localdate(), staff)
    today = finished.filter(finished_at__date=timezone.localdate())
    real = finished.filter(test_kind="real")
    real_rows = _test_rows(real, limit=None)
    return {
        "now": now,
        "students": _student_stats(lists),
        "joined_today": joined_tabs[0]["count"],
        "proof": {
            "students": lists,
            "periods": periods,
            "joined": joined,
            "joined_tabs": joined_tabs,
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
