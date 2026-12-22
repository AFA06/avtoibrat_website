"""Topic tests (Mavzulashtirilgan testlar): bilet questions grouped by the topic of the rules they test.

A student picks a topic and solves 20 random questions of it, all of them, or only the ones they got
wrong last time. A question counts as learned while the student's latest answer to it is correct.
"""
import random

from django.db.models import Q
from django.utils import timezone

from .marathon import MINUTES_PER_QUESTION
from .models import Question, TestSession, TopicGroup, UserAnswer
from .question_placement import ordered_topic
from .question_placement import topic_question_pool as question_pool

SOURCE = "mavzu"
QUICK_SIZE = 20
MODES = ("quick", "all", "mistakes")


def latest_results(user, include_cleared=False, since=None):
    """{question_id: True/False} — whether the student's latest answer to each question was correct.

    Counted since the student last cleared their statistics, or over everything with include_cleared.
    """
    answers = UserAnswer.objects.filter(session__user=user, selected_answer__isnull=False)
    if since:
        answers = answers.filter(
            Q(answered_at__gt=since)
            | Q(answered_at__isnull=True, session__started_at__gt=since)
        )
    if include_cleared:
        return dict(answers.order_by("id").values_list("question_id", "is_correct"))
    answers = answers.filter(session__cleared_at__isnull=True)
    reset_at = user.statistics_resets.filter(topic_only=True).values_list("at", flat=True).first()
    if reset_at:
        answers = answers.filter(
            Q(answered_at__gt=reset_at)
            | Q(answered_at__isnull=True, session__started_at__gt=reset_at)
        )
    return dict(answers.order_by("id").values_list("question_id", "is_correct"))


def page_groups(user, include_cleared=False, since=None):
    """The topic groups with their topics and the student's progress in each; empty groups are left out."""
    results = latest_results(user, include_cleared, since=since)
    by_topic = {}
    live = Question.objects.filter(kategoriya__aktiv=True, is_archived=False, use_in_topics=True)
    pairs = list(live.filter(mavzu__isnull=False).values_list("id", "mavzu_id"))
    pairs += list(live.filter(extra_topics__isnull=False).values_list("id", "extra_topics"))
    for question_id, topic_id in pairs:
        ids = by_topic.setdefault(topic_id, [])
        if question_id not in ids:
            ids.append(question_id)

    groups = []
    number = 0
    for group in TopicGroup.objects.prefetch_related("topics"):
        topics = []
        for topic in group.topics.all():
            ids = by_topic.get(topic.id)
            if not topic.aktiv or not ids:
                continue
            number += 1
            learned = sum(results.get(qid) is True for qid in ids)
            mistakes = sum(results.get(qid) is False for qid in ids)
            topics.append({
                "id": topic.id,
                "number": number,
                "name": topic.name(),
                "total": len(ids),
                "learned": learned,
                "mistakes": mistakes,
                "attempted": learned + mistakes,
                "percent": round(learned * 100 / len(ids)),
            })
        if topics:
            total = sum(t["total"] for t in topics)
            learned = sum(t["learned"] for t in topics)
            groups.append({
                "slug": group.slug,
                "icon": group.icon,
                "name": group.name(),
                "topics": topics,
                "total": total,
                "learned": learned,
                "attempted": sum(t["attempted"] for t in topics),
                "percent": round(learned * 100 / total) if total else 0,
            })
    return groups


def practice_evidence(user, groups):
    """Keep lifetime topic-mode evidence separate from cross-mode mastery and practice resets.

    Opening a test is not evidence: only submitted answers in that topic's own session count.
    Repeating a question counts once; its latest topic-mode answer supplies correctness.
    """
    topics = {t["id"]: t for g in groups for t in g["topics"]}
    live = Question.objects.filter(kategoriya__aktiv=True, is_archived=False, use_in_topics=True)
    allowed = {}
    pairs = list(live.values_list("id", "mavzu_id"))
    pairs += list(live.filter(extra_topics__isnull=False).values_list("id", "extra_topics"))
    for qid, tid in pairs:
        if tid in topics:
            allowed.setdefault(tid, set()).add(qid)
    states = {}
    last = {}
    answers = UserAnswer.objects.filter(
        session__user=user, session__source=SOURCE, session__topic_id__in=topics,
        selected_answer__isnull=False,
    ).order_by("id").values_list(
        "session__topic_id", "question_id", "is_correct", "answered_at", "session__started_at",
    )
    for tid, qid, correct, answered_at, started_at in answers:
        if qid not in allowed.get(tid, ()):
            continue
        states.setdefault(tid, {})[qid] = correct
        when = answered_at or started_at
        if tid not in last or when > last[tid]:
            last[tid] = when
    for tid, topic in topics.items():
        results = states.get(tid, {})
        topic["direct_answered"] = len(results)
        topic["direct_correct"] = sum(results.values())
        topic["direct_last_at"] = last.get(tid)
    return groups


def summary(groups):
    total = sum(g["total"] for g in groups)
    learned = sum(t["learned"] for g in groups for t in g["topics"])
    return {
        "topics": sum(len(g["topics"]) for g in groups),
        "total": total,
        "learned": learned,
        "attempted": sum(g["attempted"] for g in groups),
        "percent": round(learned * 100 / total) if total else 0,
    }


def pick_question_ids(user, topic, mode):
    ids = list(ordered_topic(question_pool(topic), topic).values_list("id", flat=True))
    if mode == "mistakes":
        results = latest_results(user)
        ids = [qid for qid in ids if results.get(qid) is False]
    if mode == "quick":
        random.shuffle(ids)
    return ids[:QUICK_SIZE] if mode == "quick" else ids


def start(user, topic, mode, assignment=None):
    """Open a practice session on the topic. Raises ValueError when the mode has no questions."""
    if mode not in MODES:
        mode = "quick"
    question_ids = pick_question_ids(user, topic, mode)
    if not question_ids:
        raise ValueError("no questions")
    first = Question.objects.select_related("kategoriya").get(id=question_ids[0])
    session = TestSession.objects.create(
        user=user, category=first.kategoriya, topic=topic, test_kind="shablon", source=SOURCE,
        started_at=timezone.now(), duration_minutes=len(question_ids) * MINUTES_PER_QUESTION,
        assignment=assignment,
    )
    session.questions.set(question_ids)
    session.question_order = question_ids
    session.save(update_fields=["question_order"])
    return session


def restart_mode(session):
    return "all" if len(session.question_order) > QUICK_SIZE else "quick"
