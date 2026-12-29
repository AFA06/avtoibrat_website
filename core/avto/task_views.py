"""Students see and solve the exact content assigned to their audience."""
import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .assignments import progress, student_items
from .models import Assignment, User
from . import topic_tests


def addressed_tasks(user):
    if user.is_staff or user.is_superuser or user.archived_at:
        return Assignment.objects.none()
    audience = Q(audience="group", group_id=user.group_id) if user.group_id else Q(pk__in=[])
    if user.is_express:
        express = Q(audience="express", recipient_scope="all")
        express |= Q(audience="express", recipient_scope="selected", recipients=user) & (
            Q(created_by__is_superuser=True) | Q(created_by__isnull=True) | Q(created_by_id=user.group.teacher_id if user.group_id else None)
        )
        audience |= express
    if not user.group_id and not user.is_express:
        audience |= Q(audience="individual", recipients=user)
    return Assignment.objects.filter(is_active=True).filter(audience).select_related("group", "created_by").distinct()


def tasks_for(user, today):
    return [a for a in addressed_tasks(user).filter(start_date__lte=today) if a.runs_on(today)]


def _my_task(user, pk):
    assignment = get_object_or_404(addressed_tasks(user), pk=pk)
    # Share the same authoritative audience boundary as staff progress and the roster.
    if not assignment.students().filter(pk=user.pk).exists():
        raise Http404
    return assignment


@login_required
def student_tasks(request):
    today = timezone.localdate()
    cards = []
    # Completed/overdue selections stay readable. Existing daily plans keep their original schedule.
    for assignment in addressed_tasks(request.user).filter(start_date__lte=today).prefetch_related("bilets", "topics"):
        if not assignment.is_selection and not assignment.runs_on(today):
            continue
        (mine,) = progress(assignment, students=[request.user], today=today)
        done = mine.completed if assignment.is_selection else mine.today
        cards.append({"assignment": assignment, "progress": mine, "left": max(mine.target - done, 0),
                      "overdue": assignment.is_overdue() if assignment.is_selection else bool(assignment.end_date and assignment.end_date < today),
                      "items": student_items(assignment, request.user) if assignment.is_selection else []})
    cards.sort(key=lambda card: (card["progress"].done_today, card["overdue"]))
    return render(request, "dashboard/tasks.html", {
        "cards": cards, "pending": sum(1 for card in cards if not card["progress"].done_today and not card["overdue"]),
    })


@login_required
def student_task_detail(request, pk):
    assignment = _my_task(request.user, pk)
    if not assignment.is_selection:
        return redirect("tasks")
    (mine,) = progress(assignment, students=[request.user])
    return render(request, "dashboard/task_detail.html", {
        "assignment": assignment, "progress": mine, "items": student_items(assignment, request.user),
        "running": assignment.runs_on(timezone.localdate()),
        "overdue": assignment.is_overdue(),
    })


@login_required
@require_POST
@transaction.atomic
def start_task_item(request, pk, item_id):
    # Concurrent clicks resume one attempt instead of creating two on PostgreSQL.
    User.objects.select_for_update().get(pk=request.user.pk)
    assignment = _my_task(request.user, pk)
    if not assignment.is_selection:
        raise Http404
    if not assignment.runs_on(timezone.localdate()):
        messages.error(request, "Vazifani boshlash muddati tugagan yoki hali boshlanmagan.")
        return redirect("task_detail", pk=assignment.pk)
    # A bilet and a topic can share an id, so the button also says which of the two it starts.
    kind = request.POST.get("kind")
    item = next((item for item in student_items(assignment, request.user)
                 if item["id"] == item_id and kind in (None, item["kind"])), None)
    if item is None:
        raise Http404
    if item["locked"]:
        messages.info(request, _("Avval oldingi testni to‘liq yakunlang."))
        return redirect("task_detail", pk=assignment.pk)
    if not item["available"]:
        messages.error(request, "Bu test savollari hozir mavjud emas. O‘qituvchingizga murojaat qiling.")
        return redirect("task_detail", pk=assignment.pk)
    session = item["ongoing"]
    if session is None:
        if item["kind"] == "topic":
            session = topic_tests.start(request.user, assignment.topics.get(pk=item_id), "all", assignment=assignment)
        else:
            from .views import _create_test_session
            session = _create_test_session(request.user, assignment.bilets.get(pk=item_id), "shablon", assignment=assignment)
        if session is None:
            messages.error(request, "Bu testda hozir savollar yo‘q. O‘qituvchingizga murojaat qiling.")
            return redirect("task_detail", pk=assignment.pk)
    return redirect("test_page", session_id=session.pk)


STATE_ORDER = {"ongoing": 0, "todo": 1, "locked": 2, "done": 3}


def assigned_map(user, content_type, item_id=None):
    """Bilets ("bilet") or topics ("topic") the student must solve in their running tasks.

    {item_id: {"state": "todo" | "ongoing" | "locked" | "done", "assignment", "session", "end_date", "title"}}.
    An item in several tasks shows the one that still needs work, the nearest deadline first.
    """
    today = timezone.localdate()
    found = {}
    tasks = tasks_for(user, today) if item_id is None else addressed_tasks(user).filter(
        start_date__lte=today, content_type__in=(content_type, "mixed"),
        **{"topics__pk" if content_type == "topic" else "bilets__pk": item_id},
    ).prefetch_related("bilets", "topics")
    for assignment in tasks:
        if content_type not in assignment.content_kinds or not assignment.students().filter(pk=user.pk).exists():
            continue
        for item in student_items(assignment, user):
            if item["kind"] != content_type or not item["available"]:
                continue
            state = "done" if item["completion"] else "locked" if item["locked"] else ("ongoing" if item["ongoing"] else "todo")
            entry = {"state": state, "assignment": assignment, "session": item["ongoing"],
                     "end_date": assignment.due_at, "title": assignment.title}
            current = found.get(item["id"])
            never = timezone.make_aware(datetime.datetime.max.replace(year=9000))
            rank = (STATE_ORDER[state], entry["end_date"] or never)
            if current is None or rank < (STATE_ORDER[current["state"]], current["end_date"] or never):
                found[item["id"]] = entry
    return found


def assigned_summary(found):
    done = sum(1 for e in found.values() if e["state"] == "done")
    ends = [e["end_date"] for e in found.values() if e["state"] != "done" and e["end_date"]]
    return {"total": len(found), "done": done, "left": len(found) - done, "deadline": min(ends) if ends else None}


class AssignmentSequenceLocked(Exception):
    def __init__(self, assignment):
        self.assignment_id = assignment.pk
        super().__init__(_("Avval oldingi testni to‘liq yakunlang."))


def ensure_assignment_order(user, kind, item_id):
    entry = assigned_map(user, kind, item_id=item_id).get(item_id)
    if entry is not None and entry["state"] == "locked":
        raise AssignmentSequenceLocked(entry["assignment"])
    return entry


def ensure_session_order(user, session):
    if session.test_kind != "shablon":
        return
    if session.source == "mavzu" and session.topic_id:
        kind, item_id, relation = "topic", session.topic_id, "topics"
    elif session.source == "shablon" and not session.topic_id:
        kind, item_id, relation = "bilet", session.category_id, "bilets"
    else:
        return
    # Most practice answers have no sequence to check. Avoid loading progress for all tasks.
    ordered = addressed_tasks(user).filter(
        start_date__lte=timezone.localdate(), content_type__in=(kind, "mixed"),
        **{f"{relation}__pk": item_id},
    ).exclude(selection_order=[])
    if ordered.exists():
        ensure_assignment_order(user, kind, item_id)


def start_assigned(user, kind, item_id):
    """Resume or start the task attempt for an assigned, unfinished item; None when it is not assigned."""
    entry = ensure_assignment_order(user, kind, item_id)
    if entry is None or entry["state"] == "done":
        return None
    if entry["session"] is not None:
        return entry["session"]
    assignment = entry["assignment"]
    if kind == "topic":
        return topic_tests.start(user, assignment.topics.get(pk=item_id), "all", assignment=assignment)
    from .views import _create_test_session
    return _create_test_session(user, assignment.bilets.get(pk=item_id), "shablon", assignment=assignment)
