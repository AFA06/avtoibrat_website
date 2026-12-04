"""School news for students (Yangiliklar) and the read marks behind the panel's bell.

A post is visible to a student when it is published, its publish time has come and it is addressed
to everyone or to the student's group. `ends_at` (e.g. the last day of a discount) takes it off the
dashboard carousel and the bell, but it stays readable on the news page, marked as ended.
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.db.models import Q
from django.utils import timezone, translation

from .db_storage import public_storage


class News(models.Model):
    CATEGORIES = (
        ("news", _("Yangilik")),
        ("discount", _("Chegirma")),
        ("rules", _("Qoidalar")),
        ("questions", _("Yangi savollar")),
        ("update", _("Platforma yangilanishi")),
        ("event", _("Tadbir")),
    )
    # icon (Tabler) and colour per category, shared by the student pages, the bell and the admin list
    STYLE = {
        "news": ("ti-news", "blue"),
        "discount": ("ti-discount-2", "rose"),
        "rules": ("ti-scale", "amber"),
        "questions": ("ti-help", "green"),
        "update": ("ti-rocket", "violet"),
        "event": ("ti-calendar-event", "teal"),
    }

    category = models.CharField("Turi", max_length=12, choices=CATEGORIES, default="news")
    title = models.CharField("Sarlavha", max_length=160)
    title_kr = models.CharField("Sarlavha (кирил)", max_length=160, blank=True)
    title_ru = models.CharField("Sarlavha (рус)", max_length=160, blank=True)
    body = models.TextField("Matn", blank=True)
    body_kr = models.TextField("Matn (кирил)", blank=True)
    body_ru = models.TextField("Matn (рус)", blank=True)
    image = models.ImageField("Rasm", upload_to="news/", storage=public_storage, blank=True)
    link_url = models.CharField(
        "Havola", max_length=300, blank=True,
        help_text="Ixtiyoriy: tugma bosilganda ochiladigan sahifa, masalan /shablon/ yoki https://t.me/...",
    )
    link_label = models.CharField("Tugma matni", max_length=40, blank=True, help_text="Masalan: «Testlarni ochish».")

    is_published = models.BooleanField("E’lon qilingan", default=False)
    published_at = models.DateTimeField(
        "E’lon vaqti", default=timezone.now,
        help_text="Kelajakdagi vaqt tanlansa, post o‘sha paytda avtomatik chiqadi.",
    )
    ends_at = models.DateTimeField(
        "Amal qilish muddati", null=True, blank=True,
        help_text="Ixtiyoriy, masalan chegirma tugaydigan vaqt. Shundan keyin bosh sahifa va qo‘ng‘iroqchadan olinadi.",
    )
    pinned = models.BooleanField("Yuqoriga mahkamlash", default=False)
    notify = models.BooleanField("Qo‘ng‘iroqchaga yuborish", default=True,
                                 help_text="Talabalar paneldagi qo‘ng‘iroqchada yangi bildirishnoma ko‘radi.")
    groups = models.ManyToManyField(
        "avto.StudyGroup", blank=True, related_name="news",
        verbose_name="Guruhlar", help_text="Bo‘sh qoldirilsa — barcha talabalar ko‘radi.",
    )

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-pinned", "-published_at", "-pk"]
        verbose_name = "Yangilik"
        verbose_name_plural = "Yangiliklar"

    def __str__(self):
        return self.title

    # -- who sees it -----------------------------------------------------------------------------
    @classmethod
    def visible_to(cls, user, now=None):
        now = now or timezone.now()
        posts = cls.objects.filter(is_published=True, published_at__lte=now)
        if user.is_staff or user.is_superuser:
            return posts
        mine = Q(groups__isnull=True)
        if user.group_id:
            mine |= Q(groups=user.group_id)
        return posts.filter(mine).distinct()

    @classmethod
    def current(cls, posts, now=None):
        """Posts that have not ended yet."""
        now = now or timezone.now()
        return posts.filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))

    # -- state ----------------------------------------------------------------------------------
    @property
    def status(self):
        """draft · scheduled · live · ended — what the admin list shows."""
        now = timezone.now()
        if not self.is_published:
            return "draft"
        if self.published_at > now:
            return "scheduled"
        if self.ends_at and self.ends_at <= now:
            return "ended"
        return "live"

    @property
    def has_ended(self):
        return bool(self.ends_at and self.ends_at <= timezone.now())

    @property
    def icon(self):
        return self.STYLE.get(self.category, self.STYLE["news"])[0]

    @property
    def tone(self):
        return self.STYLE.get(self.category, self.STYLE["news"])[1]

    @property
    def notification_key(self):
        return f"news:{self.pk}"

    @property
    def seen_key(self):
        """Marks that the dashboard strip has shown the post to the student once."""
        return f"seen:news:{self.pk}"

    # -- text in the reader's language ----------------------------------------------------------
    def _localized(self, field):
        suffix = {"uz-kr": "_kr", "ru": "_ru"}.get(translation.get_language() or "uz", "")
        return (getattr(self, field + suffix) if suffix else "") or getattr(self, field)

    @property
    def l_title(self):
        return self._localized("title")

    @property
    def l_body(self):
        return self._localized("body")

    @property
    def excerpt(self):
        text = " ".join(self.l_body.split())
        return text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0] + "…"


class NotificationRead(models.Model):
    """A student has read one bell item (`news:<id>`, `task:<id>`) or the dashboard strip has shown
    them a post (`seen:news:<id>`)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_reads")
    key = models.CharField(max_length=40)
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_notification_read")]
        indexes = [models.Index(fields=["key"])]
