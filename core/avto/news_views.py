"""Student side of school news: the news page, one post, and the bell's JSON endpoints."""
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import notifications
from .news_models import News, NotificationRead

CAROUSEL_LIMIT = 9


def carousel_posts(user):
    """Posts for the dashboard strip: current ones, pinned first, then newest."""
    now = timezone.now()
    return list(News.current(News.visible_to(user, now), now).order_by("-pinned", "-published_at")[:CAROUSEL_LIMIT])


def unseen_carousel_posts(user):
    """The strip's posts the student has not seen yet, marked as seen now: each post shows on the
    dashboard once and then lives on the news page only. Opening a post or reading it in the bell
    also counts as seen."""
    posts = carousel_posts(user)
    keys = [p.seen_key for p in posts] + [p.notification_key for p in posts]
    done = set(NotificationRead.objects.filter(user=user, key__in=keys).values_list("key", flat=True))
    fresh = [p for p in posts if p.seen_key not in done and p.notification_key not in done]
    NotificationRead.objects.bulk_create([NotificationRead(user=user, key=p.seen_key) for p in fresh], ignore_conflicts=True)
    return fresh


def _read_keys(user, posts):
    return set(NotificationRead.objects.filter(user=user, key__in=[p.notification_key for p in posts]).values_list("key", flat=True))


@login_required
def news_list(request):
    now = timezone.now()
    posts = list(News.visible_to(request.user, now).order_by("-pinned", "-published_at"))
    category = request.GET.get("tur", "")
    counts = {}
    for p in posts:
        counts[p.category] = counts.get(p.category, 0) + 1
    shown = [p for p in posts if p.category == category] if category in counts else posts
    read = _read_keys(request.user, shown)
    for p in shown:
        p.unread = p.notify and p.notification_key not in read
    categories = [{"key": key, "label": _(label), "count": counts[key], "icon": News.STYLE[key][0]}
                  for key, label in News.CATEGORIES if key in counts]
    return render(request, "dashboard/news.html", {
        "posts": shown, "categories": categories, "category": category if category in counts else "",
        "total": len(posts),
    })


@login_required
def news_detail(request, pk):
    post = get_object_or_404(News.visible_to(request.user), pk=pk)
    notifications.mark_read(request.user, [post.notification_key])
    more = list(News.current(News.visible_to(request.user)).exclude(pk=post.pk).order_by("-pinned", "-published_at")[:3])
    return render(request, "dashboard/news_detail.html", {"post": post, "more": more})


@login_required
def notification_feed(request):
    items = notifications.feed(request.user)
    return JsonResponse({
        "unread": sum(1 for i in items if i["unread"]),
        "items": [{**i, "at": timezone.localtime(i["at"]).isoformat()} for i in items],
    })


@login_required
@require_POST
def notification_read(request):
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        payload = {}
    if payload.get("all"):
        keys = [i["key"] for i in notifications.feed(request.user)]
    else:
        keys = payload.get("keys") or []
    notifications.mark_read(request.user, keys if isinstance(keys, list) else [])
    return JsonResponse({"unread": sum(1 for i in notifications.feed(request.user) if i["unread"])})
