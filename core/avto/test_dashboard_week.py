"""The dashboard's daily activity uses actual answer dates."""
from datetime import datetime, time, timedelta

from django.test import TestCase
from django.utils import timezone

from .models import Answer, Question, TestCategory, TestSession, TestType, User, UserAnswer
from django.urls import reverse
from django.utils import translation

from .views import _nice_scale, _student_stats


class DashboardWeekTests(TestCase):
    def test_answers_follow_answer_day_while_test_follows_finish_day(self):
        user = User.objects.create_user(username="student", unlimited=True)
        category = TestCategory.objects.create(nomi="Bilet 1", question_count=3)
        kind = TestType.objects.create(nomi="Umumiy", vaqt_daqiqa=25, savollar_soni=3)
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        started = timezone.make_aware(datetime.combine(yesterday, time(23, 50)))
        finished = timezone.make_aware(datetime.combine(today, time(0, 5)))
        session = TestSession.objects.create(
            user=user, category=category, test_kind="shablon", started_at=started,
            finished_at=finished, question_order=[],
        )
        for index, (day, correct) in enumerate(((yesterday, True), (today, False), (None, True))):
            question = Question.objects.create(test_turi=kind, kategoriya=category, matn_uzb=f"Savol {index}")
            answer = Answer.objects.create(question=question, matn_uzb="Javob", togri=correct)
            UserAnswer.objects.create(
                session=session, question=question, selected_answer=answer, is_correct=correct,
                answered_at=timezone.make_aware(datetime.combine(day, time(23, 55))) if day else None,
            )
            session.question_order.append(question.pk)
        session.save(update_fields=["question_order"])

        stats = _student_stats(user)
        days = {row["date"]: row for row in stats["week_days"]}
        self.assertEqual((days[yesterday]["correct"], days[yesterday]["wrong"], days[yesterday]["tests"]), (1, 0, 0))
        self.assertEqual((days[today]["correct"], days[today]["wrong"], days[today]["tests"]), (1, 1, 1))
        self.assertEqual(stats["week_totals"], {"tests": 1, "correct": 2, "wrong": 1, "questions": 3})


class DashboardWeekChartTests(TestCase):
    """One chart: questions answered and wrong answers per day (every answer, also in an unfinished test)."""

    def setUp(self):
        self.user = User.objects.create_user(username="chart-student", unlimited=True)
        self.category = TestCategory.objects.create(nomi="Bilet 2", question_count=20)
        self.kind = TestType.objects.create(nomi="Umumiy", vaqt_daqiqa=25, savollar_soni=20)

    def answer(self, session, correct, at, chosen=True):
        question = Question.objects.create(test_turi=self.kind, kategoriya=self.category, matn_uzb="Savol")
        option = Answer.objects.create(question=question, matn_uzb="Javob", togri=correct)
        UserAnswer.objects.create(session=session, question=question, selected_answer=option if chosen else None,
                                  is_correct=correct and chosen, answered_at=at)

    def test_twenty_questions_with_wrong_ones_in_an_open_test(self):
        now = timezone.now()
        session = TestSession.objects.create(user=self.user, category=self.category, test_kind="shablon",
                                             started_at=now - timedelta(minutes=12), question_order=[])
        for i in range(20):
            self.answer(session, correct=i % 4 != 0, at=now - timedelta(minutes=11 - i * 0.5))
        self.answer(session, correct=True, at=now, chosen=False)  # opened, not answered: not counted
        stats = _student_stats(self.user)
        today = {row["date"]: row for row in stats["week_days"]}[timezone.localdate()]
        self.assertEqual((today["correct"], today["wrong"]), (15, 5))
        self.assertEqual(stats["week_totals"]["questions"], 20)

        self.client.force_login(self.user)
        with translation.override("uz"):
            response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Yechilgan savollar")
        self.assertContains(response, "ds-line__path--bad")
        self.assertNotContains(response, "ds-ring")
        self.assertNotContains(response, "Kunlik javoblar")
        day = {d["date"]: d for d in response.context["week_days"]}[timezone.localdate()]
        self.assertEqual((day["answered"], day["wrong"], day["accuracy"]), (20, 5, 75))
        self.assertEqual(response.context["week_accuracy"], 75)
        self.assertGreater(day["seconds"], 0)
        self.assertEqual([t["label"] for t in response.context["week_ticks"]], ["0", "5", "10", "15", "20"])
        self.assertEqual(day["y"], "100.000")

    def test_scale_fits_the_busiest_day(self):
        self.assertEqual(_nice_scale(0), (4, 1))
        self.assertEqual(_nice_scale(3), (4, 1))
        self.assertEqual(_nice_scale(6), (8, 2))
        self.assertEqual(_nice_scale(20), (20, 5))
        self.assertEqual(_nice_scale(21), (40, 10))
        self.assertEqual(_nice_scale(130), (200, 50))
        self.assertEqual(_nice_scale(5000), (5000, 1250))
