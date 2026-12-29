"""Exact assigned tests and durable completion, plus existing daily-plan progress."""
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import TestSession


@dataclass
class StudentProgress:
    student: object
    today: int          # tests finished today
    target: int         # tests required per day
    days_done: int      # days (up to today) on which the target was reached
    days_total: int     # days (up to today) the task has been running

    @property
    def done_today(self):
        return self.today >= self.target

    @property
    def percent(self):
        return min(100, round(self.today * 100 / self.target))

    @property
    def days_percent(self):
        return round(self.days_done * 100 / self.days_total) if self.days_total else 0


def finished_per_day(user_ids, since, until):
    """{(user_id, date): finished tests} between two local dates, inclusive."""
    rows = (
        TestSession.objects
        .filter(user_id__in=user_ids, finished_at__isnull=False,
                finished_at__date__gte=since, finished_at__date__lte=until)
        .annotate(day=TruncDate("finished_at"))
        .values("user_id", "day")
        .annotate(total=Count("id"))
    )
    return {(row["user_id"], row["day"]): row["total"] for row in rows}


def running_days(assignment, today):
    """Dates from the task's start up to today (or its end date), so a long task never counts future days."""
    last = min(today, assignment.end_date) if assignment.end_date else today
    count = (last - assignment.start_date).days + 1
    return [assignment.start_date + timedelta(days=i) for i in range(max(count, 0))]


def progress(assignment, students=None, today=None):
    """One StudentProgress per student, least finished today first."""
    if assignment.is_selection:
        return selected_progress(assignment, students)
    today = today or timezone.localdate()
    students = list(students if students is not None else assignment.students().order_by("first_name", "last_name"))
    days = running_days(assignment, today)
    counts = finished_per_day([s.pk for s in students], days[0], days[-1]) if days else {}
    target = assignment.tests_per_day
    rows = [
        StudentProgress(
            student=s,
            today=counts.get((s.pk, today), 0),
            target=target,
            days_done=sum(1 for d in days if counts.get((s.pk, d), 0) >= target),
            days_total=len(days),
        )
        for s in students
    ]
    return sorted(rows, key=lambda r: (r.done_today, r.today))


def summary(rows):
    done = sum(1 for r in rows if r.done_today)
    out = {"students": len(rows), "done": done, "pending": len(rows) - done}
    if rows and isinstance(rows[0], SelectedProgress):
        statuses = [r.status for r in rows]
        out.update({key: statuses.count(key) for key in ("on_time", "late", "missed", "progress")})
    return out


@dataclass
class SelectedProgress:
    student: object
    completed: int
    target: int
    completions: list
    due_at: object = None   # the task's deadline, or None
    now: object = None

    @property
    def done_today(self):
        return self.target > 0 and self.completed >= self.target

    @property
    def percent(self):
        return round(self.completed * 100 / self.target) if self.target else 0

    @property
    def finished_at(self):
        """When the last assigned test was completed, once all of them are."""
        return max(c.completed_at for c in self.completions) if self.done_today and self.completions else None

    @property
    def late_count(self):
        return sum(1 for c in self.completions if self.due_at and c.completed_at > self.due_at)

    @property
    def status(self):
        """on_time / late: everything done (before / after the deadline); missed: deadline passed with work left;
        progress: work left, still in time."""
        if self.done_today:
            return "late" if self.due_at and self.finished_at > self.due_at else "on_time"
        if self.due_at and (self.now or timezone.now()) >= self.due_at:
            return "missed"
        return "progress"


def selection_items(assignment):
    """The exact assigned content, including unavailable items so nothing silently disappears."""
    if not assignment.is_selection:
        return []
    pickers = {"bilet": _bilet_items, "topic": _topic_items}
    items = [{**item, "kind": kind} for kind in assignment.content_kinds for item in pickers[kind](assignment)]
    by_key = {item["key"]: item for item in items}
    order = dict.fromkeys(key for key in assignment.selection_order if isinstance(key, str) and key in by_key)
    return [by_key[key] for key in order] + [item for item in items if item["key"] not in order]


def _bilet_items(assignment):
    from .models import Question
    targets = list(assignment.bilets.all())
    counts = dict(Question.objects.filter(kategoriya_id__in=[t.pk for t in targets], is_archived=False, use_in_bilet=True)
                  .values_list("kategoriya_id").annotate(n=Count("id")))
    return [{"id": t.pk, "key": f"bilet:{t.pk}", "label": t.nomi, "count": min(t.question_count, counts.get(t.pk, 0)),
             "available": t.aktiv and t.show_in_shablon and bool(counts.get(t.pk)) and t.question_count > 0} for t in targets]


def _topic_items(assignment):
    from .models import Question
    targets = list(assignment.topics.select_related("group"))
    ids = [t.pk for t in targets]
    live = Question.objects.filter(is_archived=False, kategoriya__aktiv=True, use_in_topics=True)
    pairs = list(live.filter(mavzu_id__in=ids).values_list("mavzu_id", "id"))
    pairs += list(live.filter(extra_topics__in=ids).values_list("extra_topics", "id"))
    pools = {}
    for topic_id, question_id in pairs:
        pools.setdefault(topic_id, set()).add(question_id)
    return [{"id": t.pk, "key": f"topic:{t.pk}", "label": t.name(), "count": len(pools.get(t.pk, ())),
             "available": t.aktiv and bool(pools.get(t.pk))} for t in targets]


def selected_progress(assignment, students=None):
    from .models import AssignmentCompletion
    students = list(students if students is not None else assignment.students().select_related("group").order_by("first_name", "last_name"))
    items = selection_items(assignment)
    keys = {item["key"] for item in items}
    sync_completions(assignment, [s.pk for s in students], items)
    by_student = {}
    for completion in AssignmentCompletion.objects.filter(
        assignment=assignment, user__in=students, item_key__in=keys,
    ).select_related("session").order_by("completed_at"):
        by_student.setdefault(completion.user_id, []).append(completion)
    now = timezone.now()
    due = assignment.due_at
    rows = [SelectedProgress(s, len(by_student.get(s.pk, [])), len(keys), by_student.get(s.pk, []), due, now) for s in students]
    order = {"missed": 0, "progress": 1, "late": 2, "on_time": 3}
    return sorted(rows, key=lambda row: (order[row.status], row.completed))


def session_item_key(session):
    if session.source == "mavzu" and session.topic_id:
        return f"topic:{session.topic_id}"
    if session.source == "shablon" and not session.topic_id:
        return f"bilet:{session.category_id}"
    return None


def _full_run(session, item_count):
    """(correct, total) when the finished session answered every one of its questions and covered the whole
    assigned test, else None. A short topic run (20 random questions, or only mistakes) is practice, not the task."""
    from .models import UserAnswer
    total = len(session.question_order)
    if not total or not session.finished_at or total < item_count:
        return None
    answers = UserAnswer.objects.filter(session=session, question_id__in=session.question_order, selected_answer__isnull=False)
    if answers.count() != total:
        return None
    return answers.filter(is_correct=True).count(), total


def _complete(assignment, session, key, item_count):
    from .models import AssignmentCompletion
    if AssignmentCompletion.objects.filter(assignment=assignment, user_id=session.user_id, item_key=key).exists():
        return True
    result = _full_run(session, item_count)
    if result is None:
        return False
    if assignment.selection_order:
        keys = [item["key"] for item in selection_items(assignment)]
        preceding = keys[:keys.index(key)] if key in keys else []
        ready = AssignmentCompletion.objects.filter(
            assignment=assignment, user_id=session.user_id, item_key__in=preceding,
            completed_at__lte=session.started_at,
        ).count()
        if ready != len(preceding):
            return False
    correct, total = result
    AssignmentCompletion.objects.get_or_create(
        assignment=assignment, user_id=session.user_id, item_key=key,
        defaults={"label": session.title, "session": session, "correct": correct, "total": total,
                  "completed_at": session.finished_at},
    )
    return True


def record_completion(session):
    """A finished full run of an assigned bilet or topic completes it in every task of the student that asks
    for it — whether it was opened from the task, from Shablon testlar or from Mavzulashtirilgan testlar —
    as long as it was solved after the task was given. Counted once per task and item."""
    if not session.finished_at:
        return
    key = session_item_key(session)
    if key is None:
        return
    from .models import Assignment
    from .task_views import addressed_tasks
    task_ids = set(addressed_tasks(session.user).filter(content_type__in=(key.split(":")[0], "mixed")).values_list("pk", flat=True))
    if session.assignment_id:
        task_ids.add(session.assignment_id)
    for assignment in Assignment.objects.filter(pk__in=task_ids):
        if session.assignment_id != assignment.pk and session.started_at < assignment.starts_at:
            continue
        item = next((i for i in selection_items(assignment) if i["key"] == key), None)
        if item is not None:
            _complete(assignment, session, key, item["count"])


def sync_completions(assignment, user_ids, items=None):
    """Pick up full runs finished since the task was given that are not recorded yet (solved before this
    linking existed, or finished by the timer instead of the finish button)."""
    from .models import AssignmentCompletion
    from django.db.models import Q
    items = selection_items(assignment) if items is None else items
    if not assignment.is_selection or not items or not user_ids:
        return
    counts = {item["key"]: item["count"] for item in items}
    done = set(AssignmentCompletion.objects.filter(assignment=assignment, user_id__in=user_ids)
               .values_list("user_id", "item_key"))
    ids = {kind: [item["id"] for item in items if item["kind"] == kind] for kind in ("bilet", "topic")}
    scope = (Q(source="shablon", topic__isnull=True, category_id__in=ids["bilet"])
             | Q(source="mavzu", topic_id__in=ids["topic"]))
    since = assignment.starts_at
    candidates = (TestSession.objects
                  .filter(scope, user_id__in=user_ids, finished_at__isnull=False)
                  .filter(Q(started_at__gte=since) | Q(assignment=assignment))
                  .order_by("finished_at", "id"))
    for session in candidates:
        key = session_item_key(session)
        if key in counts and (session.user_id, key) not in done:
            if _complete(assignment, session, key, counts[key]):
                done.add((session.user_id, key))


def student_items(assignment, user):
    """Content rows with durable completion and resumable attempts for the student's task page."""
    from .models import AssignmentCompletion
    items = selection_items(assignment)
    sync_completions(assignment, [user.pk], items)
    due = assignment.due_at
    completed = {c.item_key: c for c in AssignmentCompletion.objects.filter(assignment=assignment, user=user)}
    for completion in completed.values():
        completion.late = bool(due and completion.completed_at > due)
    ongoing = {}
    for session in assignment.sessions.filter(user=user, finished_at__isnull=True, cleared_at__isnull=True).select_related("category").order_by("-started_at", "-pk"):
        key = session_item_key(session)
        if key not in ongoing and session.remaining_seconds > 0:
            ongoing[key] = session
    preceding_done = True
    for position, item in enumerate(items, 1):
        item["completion"] = completed.get(item["key"])
        item["ongoing"] = ongoing.get(item["key"])
        item["position"] = position
        item["locked"] = bool(assignment.selection_order and not preceding_done and not item["completion"])
        preceding_done = preceding_done and bool(item["completion"])
    return items
