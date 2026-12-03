"""The bell in the student panel: school news plus newly assigned tasks, newest first, with read marks.

An item is unread until the student opens it (or presses «Hammasini o‘qildi»). Only fresh items count:
news published in the last NEWS_DAYS days and tasks created in the last TASK_DAYS days, never before the
student's account existed minus NEWS_DAYS — so a new student does not start with a pile of old alerts.
Ended news (past `ends_at`) leave the bell; they stay on the news page.
"""
import re
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from .news_models import News, NotificationRead

NEWS_DAYS = 30
TASK_DAYS = 14
FEED_LIMIT = 15
KEY = re.compile(r"(news|task):\d{1,10}")


def _task_items(user, now):
    from .task_views import addressed_tasks
    since = now - timedelta(days=TASK_DAYS)
    tasks = (addressed_tasks(user)
             .filter(created_at__gte=since, start_date__lte=timezone.localdate())
             .order_by("-created_at")[:FEED_LIMIT])
    items = []
    for task in tasks:
        when = task.due_at
        text = _("Muddat: %(date)s") % {"date": timezone.localtime(when).strftime("%d.%m.%Y %H:%M")} if when else _("Yangi uy vazifasi")
        items.append({
            "key": f"task:{task.pk}", "kind": "task", "title": task.title, "text": text,
            "icon": "ti-clipboard-check", "tone": "teal", "at": task.created_at,
            "url": reverse("task_detail", args=[task.pk]) if task.is_selection else reverse("tasks"),
            "label": _("Vazifa"),
        })
    return items


def _news_items(user, now):
    since = now - timedelta(days=NEWS_DAYS)
    if getattr(user, "date_joined", None):
        since = max(since, user.date_joined - timedelta(days=NEWS_DAYS))
    posts = News.current(News.visible_to(user, now), now).filter(notify=True, published_at__gte=since)
    posts = posts.order_by("-published_at")[:FEED_LIMIT]
    return [{
        "key": p.notification_key, "kind": "news", "title": p.l_title, "text": p.excerpt,
        "icon": p.icon, "tone": p.tone, "at": p.published_at,
        "url": reverse("news_detail", args=[p.pk]), "label": _(p.get_category_display()),
        "image": p.image.url if p.image else "",
    } for p in posts]


def feed(user, now=None):
    """Bell items for `user`, newest first, each with `unread`."""
    now = now or timezone.now()
    items = _news_items(user, now) + _task_items(user, now)
    items.sort(key=lambda item: item["at"], reverse=True)
    items = items[:FEED_LIMIT]
    read = set(NotificationRead.objects.filter(user=user, key__in=[i["key"] for i in items]).values_list("key", flat=True))
    for item in items:
        item["unread"] = item["key"] not in read
    return items


def mark_read(user, keys):
    keys = [k for k in keys if isinstance(k, str) and KEY.fullmatch(k)][:100]
    existing = set(NotificationRead.objects.filter(user=user, key__in=keys).values_list("key", flat=True))
    NotificationRead.objects.bulk_create(
        [NotificationRead(user=user, key=k) for k in dict.fromkeys(keys) if k not in existing],
        ignore_conflicts=True,
    )
