from django.test import Client, TestCase
from django.urls import reverse

from .models import User


class StatisticsResetCsrfTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="csrf-student", unlimited=True)
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)

    def test_stale_tokens_are_rejected_and_current_tokens_work_for_all_resets(self):
        old, current = "a" * 32, "b" * 32
        for name, args in [("clear_dashboard_topics", []), ("clear_topic_statistics", []),
                           ("clear_statistics", []), ("clear_real_statistics", []),
                           ("clear_marathon_statistics", [])]:
            with self.subTest(name=name):
                self.client.cookies["csrftoken"] = current
                url = reverse(name, args=args)
                self.assertEqual(self.client.post(url, {"csrfmiddlewaretoken": old}).status_code, 403)
                self.assertIn(self.client.post(url, {"csrfmiddlewaretoken": current}).status_code, (200, 302))

    def test_panel_loads_the_shared_token_refresh_before_page_scripts(self):
        html = self.client.get(reverse("dashboard")).content.decode()
        self.assertLess(html.index("dashboard/csrf.js"), html.index("dashboard/dashboard-reset.js"))

    def test_bilet_page_loads_token_helper_before_reset_handler(self):
        html = self.client.get(reverse("shablon_test")).content.decode()
        self.assertLess(html.index("dashboard/csrf.js"), html.index("window.avtoCsrfToken("))
