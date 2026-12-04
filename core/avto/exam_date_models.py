"""Exam dates set in the admin panel. The student dashboard counts down to the student's own exam.

A date is addressed to every student, to one group, or to one student. When several apply, the most
specific one wins (the student's own date over the group's, the group's over the school-wide one) and,
at the same level, the nearest. A date stays on the dashboard until the end of the exam day.
"""
from datetime import datetime, time

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class ExamDate(models.Model):
    KINDS = (
        ("theory", _("Nazariy imtihon")),
        ("practice", _("Amaliy imtihon")),
    )
    AUDIENCES = (
        ("all", "Barcha talabalar"),
        ("group", "Bitta guruh"),
        ("student", "Bitta talaba"),
    )
    PRIORITY = {"student": 0, "group": 1, "all": 2}

    kind = models.CharField("Imtihon turi", max_length=10, choices=KINDS, default="theory")
    exam_at = models.DateTimeField("Imtihon kuni va vaqti")
    place = models.CharField("Manzil", max_length=160, blank=True,
                             help_text="Ixtiyoriy, masalan: YHXB imtihon markazi, Toshkent.")
    audience = models.CharField("Kimlar uchun", max_length=10, choices=AUDIENCES, default="group")
    group = models.ForeignKey("avto.StudyGroup", null=True, blank=True, on_delete=models.CASCADE,
                              related_name="exam_dates", verbose_name="Guruh")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                                related_name="exam_dates", verbose_name="Talaba")
    is_active = models.BooleanField("Faol", default=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["exam_at", "pk"]
        verbose_name = "Imtihon sanasi"
        verbose_name_plural = "Imtihon sanalari"

    def __str__(self):
        return f"{self.get_kind_display()} · {timezone.localtime(self.exam_at):%d.%m.%Y %H:%M}"

    # -- timing --------------------------------------------------------------------------------
    @staticmethod
    def day_start(now=None):
        """Start of today in the school's time zone: a date stays visible for the whole exam day."""
        local = timezone.localtime(now or timezone.now())
        return timezone.make_aware(datetime.combine(local.date(), time.min))

    def days_left(self, now=None):
        """Calendar days from today to the exam day (0 = the exam is today)."""
        today = timezone.localtime(now or timezone.now()).date()
        return (timezone.localtime(self.exam_at).date() - today).days

    def is_upcoming(self, now=None):
        return self.exam_at >= self.day_start(now)

    @property
    def status(self):
        if not self.is_active:
            return "off"
        return "upcoming" if self.is_upcoming() else "past"

    # -- who sees it ---------------------------------------------------------------------------
    @classmethod
    def applying_to(cls, user):
        q = Q(audience="all") | Q(audience="student", student_id=user.pk)
        if user.group_id:
            q |= Q(audience="group", group_id=user.group_id)
        return cls.objects.filter(q, is_active=True)

    @classmethod
    def for_student(cls, user, now=None):
        """The exam this student is counting down to, or None."""
        if not getattr(user, "is_authenticated", False) or user.is_staff or user.is_superuser:
            return None
        dates = list(cls.applying_to(user).filter(exam_at__gte=cls.day_start(now)))
        if not dates:
            return None
        return min(dates, key=lambda d: (cls.PRIORITY[d.audience], d.exam_at, d.pk))

    def audience_students(self):
        from .models import User
        students = User.objects.filter(is_staff=False, is_superuser=False, archived_at__isnull=True)
        if self.audience == "student":
            return students.filter(pk=self.student_id)
        if self.audience == "group":
            return students.filter(group_id=self.group_id)
        return students

    def audience_label(self):
        if self.audience == "student" and self.student_id:
            return self.student.get_full_name() or self.student.username
        if self.audience == "group" and self.group_id:
            return f"{self.group.name} · {self.group.category}"
        return "Barcha talabalar"

