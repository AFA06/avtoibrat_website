"""The dashboard's daily activity uses actual answer dates."""
from datetime import datetime, time, timedelta

from django.test import TestCase
from django.utils import timezone

from .models import Answer, Question, TestCategory, TestSession, TestType, User, UserAnswer
from .views import _student_stats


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
        self.assertEqual(stats["week_totals"], {"tests": 1, "correct": 2, "wrong": 1})
