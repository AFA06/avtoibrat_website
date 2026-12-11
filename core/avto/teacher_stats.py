"""Who added which students, when, and how much those students use the platform.

«Kim qo‘shgan» is User.created_by: the staff member who created the account in the panel. Accounts made
before that was recorded have no creator and show as «Noma’lum». A student «uses the platform» when they
signed in or started a test within the last ACTIVE_DAYS days.
"""
from datetime import date, datetime, time, timedelta

from django.db.models import BooleanField, Count, Exists, ExpressionWrapper, OuterRef, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone

from .device_requests import DeviceLimitRequest
from .models import LoginEvent, TestSession, User

ACTIVE_DAYS = 30
UNKNOWN_CREATOR = "none"
MONTHS = ("Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun",
          "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr")


def month_label(day):
    return f"{MONTHS[day.month - 1]} {day.year}"


def _aware(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def parse_month(value):
    """«2026-02» → the first day of that month, or None for anything else."""
    try:
        year, month = (int(part) for part in value.split("-"))
        return date(year, month, 1)
    except (ValueError, AttributeError):
        return None


def joined_in_month(first_day):
    """Accounts created in that calendar month, in the school's time zone."""
    following = (first_day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return Q(date_joined__gte=_aware(first_day), date_joined__lt=_aware(following))


def month_options(students):
    """Months that have new accounts, newest first: [{key, label, count}]."""
    rows = (students.order_by().annotate(m=TruncMonth("date_joined"))
            .values("m").annotate(n=Count("pk")).order_by("-m"))
    return [{"key": f"{r['m']:%Y-%m}", "label": month_label(r["m"]), "count": r["n"]} for r in rows if r["m"]]


def creators(students):
    """Staff who created at least one of these students: [{pk, name, is_admin, count}], most first."""
    counts = dict(students.exclude(created_by=None).order_by().values_list("created_by").annotate(n=Count("pk")))
    people = User.objects.filter(pk__in=counts).order_by("first_name", "last_name", "username")
    rows = [{"pk": u.pk, "name": u.get_full_name() or u.username, "is_admin": u.is_superuser, "count": counts[u.pk]}
            for u in people]
    return sorted(rows, key=lambda r: -r["count"])


def filter_by_creator(students, value):
    if value == UNKNOWN_CREATOR:
        return students.filter(created_by=None)
    if value.isdigit():
        return students.filter(created_by_id=int(value))
    return students


def using_platform(since):
    """Annotation: signed in or started a test since `since`."""
    signed_in = LoginEvent.objects.filter(user=OuterRef("pk"), at__gte=since)
    tested = TestSession.objects.filter(user=OuterRef("pk"), started_at__gte=since)
    return ExpressionWrapper(Q(Exists(signed_in)) | Q(Exists(tested)), output_field=BooleanField())


def creator_stats(students, now=None):
    """Per creator id: added, added this month, not archived, active accounts, using the platform, tests.

    usage_pct is the share of their not-archived students who used the platform lately: an expired student who
    still signed in counts as using, so the base is every current student, not only the active ones."""
    from .student_views import status_filters

    now = now or timezone.now()
    since = now - timedelta(days=ACTIVE_DAYS)
    month = joined_in_month(timezone.localdate(now).replace(day=1))
    rows = (students.exclude(created_by=None).order_by().annotate(uses=using_platform(since))
            .values("created_by").annotate(
                added=Count("pk"),
                added_month=Count("pk", filter=month),
                current=Count("pk", filter=Q(archived_at__isnull=True)),
                active=Count("pk", filter=status_filters(now)["active"]),
                using=Count("pk", filter=Q(uses=True, archived_at__isnull=True)),
            ))
    stats = {r.pop("created_by"): r for r in rows}
    tests = (TestSession.objects.filter(user__in=students, user__created_by__isnull=False, finished_at__gte=since)
             .order_by().values_list("user__created_by").annotate(n=Count("pk")))
    for creator, n in tests:
        stats[creator]["tests"] = n
    for row in stats.values():
        row.setdefault("tests", 0)
        row["usage_pct"] = round(100 * row["using"] / row["current"]) if row["current"] else 0
    return stats


EMPTY = {"added": 0, "added_month": 0, "current": 0, "active": 0, "using": 0, "tests": 0, "usage_pct": 0}


def monthly_additions(students, months=12, today=None):
    """The last `months` calendar months, oldest first: [{label, count, pct}] with pct of the busiest month."""
    today = today or timezone.localdate()
    first = today.replace(day=1)
    keys = []
    for _ in range(months):
        keys.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    keys.reverse()
    counts = {r["key"]: r["count"] for r in month_options(students.filter(date_joined__gte=_aware(keys[0])))}
    peak = max(counts.values(), default=0)
    return [{"label": f"{MONTHS[k.month - 1][:3]} {k:%y}", "title": month_label(k), "key": f"{k:%Y-%m}",
             "count": counts.get(f"{k:%Y-%m}", 0),
             "pct": round(100 * counts.get(f"{k:%Y-%m}", 0) / peak) if peak else 0} for k in keys]


def request_counts(requests):
    counts = dict(requests.order_by().values_list("status").annotate(n=Count("pk")))
    return {status: counts.get(status, 0) for status, _ in DeviceLimitRequest.STATUS_CHOICES}
