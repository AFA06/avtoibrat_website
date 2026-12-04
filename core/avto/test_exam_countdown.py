"""Exam countdown selection, timing, plan, and teacher boundaries."""
from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from . import exam_countdown
from .exam_date_admin import ExamDateForm
from .exam_date_models import ExamDate
from .models import Branch, StudyGroup, TestCategory, User


class ExamCountdownTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        branch = Branch.objects.create(school_name="Avto", name="Markaz")
        cls.teacher = User.objects.create_user(username="teacher", is_staff=True)
        cls.other_teacher = User.objects.create_user(username="other", is_staff=True)
        cls.group = StudyGroup.objects.create(name="52", category="B", branch=branch, teacher=cls.teacher)
        cls.other_group = StudyGroup.objects.create(name="53", category="B", branch=branch, teacher=cls.other_teacher)
        cls.student = User.objects.create_user(username="student", group=cls.group)

    def at(self, days, hour=10):
        day = timezone.localdate() + timedelta(days=days)
        return timezone.make_aware(datetime.combine(day, time(hour)))

    def date(self, audience, days, **kwargs):
        return ExamDate.objects.create(audience=audience, exam_at=self.at(days), **kwargs)

    def test_specific_audience_wins_before_nearest_and_nearest_wins_within_audience(self):
        school = self.date("all", 1)
        group_later = self.date("group", 7, group=self.group)
        group_nearer = self.date("group", 4, group=self.group)
        self.assertEqual(ExamDate.for_student(self.student), group_nearer)
        own_later = self.date("student", 9, student=self.student)
        own_nearer = self.date("student", 6, student=self.student)
        self.assertEqual(ExamDate.for_student(self.student), own_nearer)
        own_nearer.is_active = False
        own_nearer.save()
        self.assertEqual(ExamDate.for_student(self.student), own_later)
        own_later.delete()
        group_nearer.delete()
        group_later.delete()
        self.assertEqual(ExamDate.for_student(self.student), school)

    def test_visible_through_exam_day_then_hidden_next_day(self):
        exam = self.date("student", 0, student=self.student)
        noon = self.at(0, 12)
        end = self.at(0, 23) + timedelta(minutes=59)
        self.assertEqual(ExamDate.for_student(self.student, noon), exam)
        self.assertTrue(exam_countdown.build(self.student, noon)["started"])
        self.assertEqual(ExamDate.for_student(self.student, end), exam)
        self.assertIsNone(exam_countdown.build(self.student, self.at(1, 0)))

    def test_staff_never_gets_card(self):
        self.date("all", 2)
        self.assertIsNone(exam_countdown.build(self.teacher))

    def test_daily_plan_rounds_up_remaining_over_calendar_days(self):
        self.date("student", 3, student=self.student)
        for number in range(5):
            TestCategory.objects.create(nomi=f"Bilet {number}", show_in_shablon=True)
        with patch.object(exam_countdown, "bilet_mastery", return_value=(5, 1)):
            self.assertEqual(exam_countdown.build(self.student)["per_day"], 2)

    def test_teacher_cannot_select_another_group_or_school_wide_audience(self):
        base = {"kind": "theory", "exam_at": self.at(2).strftime("%Y-%m-%dT%H:%M"),
                "place": "", "is_active": True}
        foreign = ExamDateForm({**base, "audience": "group", "group": self.other_group.pk}, staff=self.teacher)
        self.assertFalse(foreign.is_valid())
        self.assertIn("group", foreign.errors)
        school = ExamDateForm({**base, "audience": "all"}, staff=self.teacher)
        self.assertFalse(school.is_valid())
        self.assertIn("audience", school.errors)
        own = ExamDateForm({**base, "audience": "group", "group": self.group.pk}, staff=self.teacher)
        self.assertTrue(own.is_valid(), own.errors)

    def test_past_day_rejected_but_today_allowed(self):
        base = {"kind": "theory", "audience": "group", "group": self.group.pk, "place": "", "is_active": True}
        past = ExamDateForm({**base, "exam_at": self.at(-1).strftime("%Y-%m-%dT%H:%M")}, staff=self.teacher)
        self.assertFalse(past.is_valid())
        self.assertIn("exam_at", past.errors)
        today = ExamDateForm({**base, "exam_at": self.at(0).strftime("%Y-%m-%dT%H:%M")}, staff=self.teacher)
        self.assertTrue(today.is_valid(), today.errors)
