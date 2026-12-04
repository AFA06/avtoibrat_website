"""Admin → Yangiliklar: write, schedule, pin, hide and delete posts; see who has read each one."""
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .teacher_access import teacher_can
from .models import User
from .news_forms import NewsForm
from .news_models import News, NotificationRead
from .student_views import _page

STATUS_TABS = (
    ("", "Barchasi"), ("live", "E’lon qilingan"), ("scheduled", "Rejalashtirilgan"),
    ("draft", "Qoralama"), ("ended", "Muddati tugagan"),
)


def _drop_file(name):
    """News pictures are never shared, so a replaced or deleted one is removed from the database too."""
    if name and name.startswith("db/"):
        from .models import StoredFile
        StoredFile.objects.filter(name=name).delete()


def _students():
    return User.objects.filter(is_staff=False, is_superuser=False, archived_at__isnull=True)


def _audience(post, everyone):
    """Students the post is addressed to (all, or the chosen groups)."""
    groups = [g.pk for g in post.groups.all()]
    return everyone.filter(group_id__in=groups) if groups else everyone


def _with_reach(posts):
    """Attach read count and audience size to each post (read marks of students only)."""
    everyone = _students()
    total = everyone.count()
    reads = dict(
        NotificationRead.objects.filter(key__in=[p.notification_key for p in posts], user__in=everyone)
        .values_list("key").annotate(n=Count("id"))
    )
    for p in posts:
        p.read_count = reads.get(p.notification_key, 0)
        p.audience_count = _audience(p, everyone).count() if p.groups.all() else total
        p.read_percent = round(p.read_count * 100 / p.audience_count) if p.audience_count else 0
    return posts


@teacher_can("news_manage")
def news_list(request):
    posts = list(News.objects.prefetch_related("groups").select_related("created_by"))
    counts = {key: 0 for key, _ in STATUS_TABS if key}
    for p in posts:
        counts[p.status] += 1
    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()
    shown = [p for p in posts if not status or p.status == status]
    if query:
        needle = query.lower()
        shown = [p for p in shown if needle in p.title.lower() or needle in p.body.lower()]
    return render(request, "admin/news/list.html", _page(
        request, "Yangiliklar", posts=_with_reach(shown), counts=counts, total=len(posts),
        tabs=STATUS_TABS, status=status, query=query,
    ))


@teacher_can("news_manage")
def news_form(request, pk=None):
    post = get_object_or_404(News, pk=pk) if pk else None
    old_image = post.image.name if post and post.image else ""
    if request.method == "POST":
        form = NewsForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            saved = form.save(commit=False)
            action = request.POST.get("action", "publish")
            saved.is_published = action == "publish"
            if not saved.created_by_id:
                saved.created_by = request.user
            saved.save()
            form.save_m2m()
            if old_image and old_image != (saved.image.name if saved.image else "") and not News.objects.filter(image=old_image).exists():
                _drop_file(old_image)
            if not saved.is_published:
                messages.success(request, "Qoralama saqlandi. Talabalar uni hali ko‘rmaydi.")
            elif saved.published_at > timezone.now():
                messages.success(request, f"Rejalashtirildi: {timezone.localtime(saved.published_at):%d.%m.%Y %H:%M} da avtomatik chiqadi.")
            else:
                messages.success(request, "E’lon qilindi. Talabalar yangiliklar sahifasida va qo‘ng‘iroqchada ko‘radi."
                                 if saved.notify else "E’lon qilindi (qo‘ng‘iroqchaga yuborilmadi).")
            return redirect("news_admin:list")
    else:
        form = NewsForm(instance=post)
    readers = []
    if post:
        everyone = _students()
        reads = {r.user_id: r.read_at for r in NotificationRead.objects.filter(key=post.notification_key, user__in=everyone)}
        audience = list(_audience(post, everyone).select_related("group").order_by("first_name", "last_name"))
        readers = sorted(
            [{"student": s, "read_at": reads.get(s.pk)} for s in audience],
            key=lambda r: (r["read_at"] is None, -(r["read_at"].timestamp() if r["read_at"] else 0)),
        )
    return render(request, "admin/news/form.html", _page(
        request, "Yangilikni tahrirlash" if post else "Yangi yangilik",
        form=form, post=post, readers=readers,
        read_count=sum(1 for r in readers if r["read_at"]),
        categories=News.CATEGORIES, styles=News.STYLE,
    ))


@teacher_can("news_manage")
@require_POST
def news_action(request, pk, action):
    post = get_object_or_404(News, pk=pk)
    back = request.POST.get("next") or reverse("news_admin:list")
    if not back.startswith("/") or not url_has_allowed_host_and_scheme(back, allowed_hosts=set()):
        back = reverse("news_admin:list")
    if action == "publish":
        post.is_published = True
        if post.published_at > timezone.now() and request.POST.get("now"):
            post.published_at = timezone.now()
        post.save(update_fields=["is_published", "published_at", "updated_at"])
        messages.success(request, f"«{post.title}» e’lon qilindi.")
    elif action == "hide":
        post.is_published = False
        post.save(update_fields=["is_published", "updated_at"])
        messages.success(request, f"«{post.title}» yashirildi — talabalar endi ko‘rmaydi.")
    elif action in ("pin", "unpin"):
        post.pinned = action == "pin"
        post.save(update_fields=["pinned", "updated_at"])
        messages.success(request, "Yuqoriga mahkamlandi." if post.pinned else "Mahkamlash olib tashlandi.")
    elif action == "duplicate":
        groups = list(post.groups.all())
        post.pk = None
        post.title = (post.title + " (nusxa)")[:160]
        post.is_published = False
        post.pinned = False
        post.published_at = timezone.now()
        post.created_by = request.user
        post.save()
        post.groups.set(groups)
        messages.success(request, "Nusxa qoralama sifatida yaratildi.")
        return redirect("news_admin:edit", pk=post.pk)
    elif action == "delete":
        title = post.title
        NotificationRead.objects.filter(key__in=[post.notification_key, post.seen_key]).delete()
        image = post.image.name if post.image else ""
        post.delete()
        if image and not News.objects.filter(image=image).exists():
            _drop_file(image)
        messages.success(request, f"«{title}» o‘chirildi.")
        return redirect("news_admin:list")
    else:
        messages.error(request, "Noma’lum amal.")
    return redirect(back)
