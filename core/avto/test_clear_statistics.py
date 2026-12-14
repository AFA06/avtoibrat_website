"""Clearing statistics restarts the practice pages but never takes away what the student earned."""
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from . import journey, leaderboard, marathon, numeric_views, real_exam, topic_tests
from .models import TestCategory, TestSession, UserAnswer
from .test_monitoring import MonitoringFixture
from .views import _student_stats, _weak_topics


class ClearStatisticsTests(MonitoringFixture):
    def setUp(self):
        TestCategory.objects.filter(pk=self.category.pk).update(
            aktiv=True, show_in_shablon=True, question_count=len(self.questions))
        self.client.force_login(self.ali)

    def row(self):
        [row] = leaderboard.build([self.ali])
        return row.points, row.solved, row.correct, row.attempts, row.tests, row.exams_passed, row.active_days

    def bilet(self):
        page = self.client.get(reverse("shablon_test"))
        return next(c for c in page.context["kategoriyalar"] if c["id"] == self.category.pk)

    def test_points_and_dashboard_stay_while_the_bilets_start_again(self):
        self.solve(self.ali, [True, True, False])
        self.solve(self.ali, [True] * len(self.questions), kind="real")
        points, stats, weak = self.row(), _student_stats(self.ali), _weak_topics(self.ali)
        self.assertGreater(points[0], leaderboard.EXAM_BONUS)
        self.assertNotEqual(self.bilet()["status"], "new")

        self.assertEqual(self.client.post(reverse("clear_statistics")).json(), {"success": True})

        self.assertEqual(self.row(), points)
        self.assertEqual(_student_stats(self.ali), stats)
        self.assertEqual(_weak_topics(self.ali), weak)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(self.bilet()["status"], "new")
        self.assertEqual(real_exam.history(self.ali), [])
        self.assertEqual(topic_tests.latest_results(self.ali), {})

    def test_solving_again_after_a_clear_adds_only_new_questions_to_the_points(self):
        self.solve(self.ali, [True, False])
        self.client.post(reverse("clear_statistics"))
        self.solve(self.ali, [True, True])
        [row] = leaderboard.build([self.ali])
        self.assertEqual((row.points, row.tests, row.attempts), (2, 2, 4))
        self.assertNotEqual(self.bilet()["status"], "new")

    def test_road_keeps_its_stages_and_real_exams(self):
        TestSession.objects.filter(pk=self.solve(self.ali, [True] * len(self.questions)).pk).update(on_journey=True)
        self.solve(self.ali, [True] * len(self.questions), kind="real")
        before = journey.build(self.ali)
        self.assertEqual(before["stages_cleared"], 1)
        for name in ("clear_statistics", "clear_real_statistics", "clear_topic_statistics"):
            self.client.post(reverse(name))
        after = journey.build(self.ali)
        for key in ("stages_cleared", "mastery", "readiness"):
            self.assertEqual(after[key], before[key])

    def test_marathon_and_numeric_start_again(self):
        ids = [q.pk for q in self.questions[:2]]
        run = self.solve(self.ali, [False, True], finish=False)
        TestSession.objects.filter(pk=run.pk).update(source="marafon", marathon_size=50, marathon_section=1)
        part = self.solve(self.ali, [False, True])
        TestSession.objects.filter(pk=part.pk).update(source="raqamli", numeric_part=1)
        self.assertTrue(marathon.answer_states(self.ali))
        self.assertIsNotNone(marathon.active_session(self.ali))
        self.assertEqual(numeric_views.mistake_ids(self.ali, 1, ids), ids[:1])
        self.client.post(reverse("clear_statistics"))
        self.assertEqual(marathon.answer_states(self.ali), {})
        self.assertIsNone(marathon.active_session(self.ali))
        self.assertEqual(numeric_views.mistake_ids(self.ali, 1, ids), [])
        self.assertEqual(numeric_views.part_card(self.ali, 1, ids)["state"], "new")

    def test_a_running_real_exam_is_left_alone(self):
        running = self.solve(self.ali, [True], kind="real", finish=False)
        self.client.post(reverse("clear_real_statistics"))
        running.refresh_from_db()
        self.assertIsNone(running.cleared_at)
        TestSession.objects.filter(pk=running.pk).update(finished_at=timezone.now() + timedelta(seconds=1))
        self.assertEqual(len(real_exam.history(self.ali)), 1)

    def test_clearing_touches_only_the_signed_in_student(self):
        other = self.solve(self.vali, [True])
        self.solve(self.ali, [True])
        self.client.post(reverse("clear_statistics"))
        other.refresh_from_db()
        self.assertIsNone(other.cleared_at)
        self.assertEqual(UserAnswer.objects.count(), 2)

    def test_the_clear_button_has_one_handler_and_says_what_is_kept(self):
        for lang, text in (("uz", "Ballaringiz"), ("ru", "Ваши баллы")):
            page = self.client.get(f"/{lang}/" + reverse("shablon_test").split("/", 2)[2])
            html = page.content.decode()
            self.assertEqual(html.count('querySelector(".clear-btn")'), 1)
            self.assertIn(text, html)
