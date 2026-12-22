from django.test import Client
from django.urls import reverse

from .models import Question, SavedQuestion, TestSession, UserAnswer
from .test_monitoring import MonitoringFixture


class ClearSavedQuestionsTests(MonitoringFixture):
    def setUp(self):
        self.client.force_login(self.ali)
        for question in self.questions[:2]:
            SavedQuestion.objects.create(user=self.ali, question=question)
        SavedQuestion.objects.create(user=self.vali, question=self.questions[0])

    def test_clear_only_removes_own_bookmarks_and_preserves_test_history(self):
        session = self.solve(self.ali, [True, False])
        TestSession.objects.filter(pk=session.pk).update(source="saqlangan")
        Question.objects.filter(pk=self.questions[1].pk).update(is_archived=True)
        response = self.client.post(reverse("clear_saved_questions"), {"user_id": self.vali.pk})
        self.assertRedirects(response, reverse("saqlangan"))
        self.assertFalse(SavedQuestion.objects.filter(user=self.ali).exists())
        self.assertEqual(SavedQuestion.objects.filter(user=self.vali).count(), 1)
        self.assertTrue(TestSession.objects.filter(pk=session.pk).exists())
        self.assertEqual(UserAnswer.objects.filter(session=session).count(), 2)
        self.assertEqual(Question.objects.count(), 3)
        self.assertEqual(self.client.post(reverse("clear_saved_questions")).status_code, 302)

    def test_confirmation_is_shown_only_with_saved_questions(self):
        response = self.client.get(reverse("saqlangan"))
        self.assertContains(response, 'id="saved-clear-open"')
        self.assertContains(response, 'id="saved-clear-dialog"')
        self.assertContains(response, reverse("clear_saved_questions"))
        self.assertContains(response, "dashboard/csrf.js")
        self.client.post(reverse("clear_saved_questions"))
        response = self.client.get(reverse("saqlangan"))
        self.assertNotContains(response, 'id="saved-clear-open"')
        self.assertContains(response, "Hozircha saqlangan savollar yo‘q.")

    def test_login_post_and_csrf_are_required(self):
        url = reverse("clear_saved_questions")
        self.assertEqual(self.client.get(url).status_code, 405)
        anonymous = Client()
        self.assertEqual(anonymous.post(url).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.ali)
        self.assertEqual(client.post(url).status_code, 403)
        self.assertEqual(SavedQuestion.objects.filter(user=self.ali).count(), 2)
        client.cookies["csrftoken"] = "b" * 32
        self.assertEqual(client.post(url, {"csrfmiddlewaretoken": "b" * 32}).status_code, 302)
        self.assertFalse(SavedQuestion.objects.filter(user=self.ali).exists())
