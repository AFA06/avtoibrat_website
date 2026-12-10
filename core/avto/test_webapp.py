"""«Add to Home Screen» opens AvtoIbrat as a full-screen app over the whole site."""
import json

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from .models import User


class WebAppTests(TestCase):
    def test_entry_points_default_to_uzbek_latin_with_a_russian_browser(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ru"
        headers = {"HTTP_ACCEPT_LANGUAGE": "ru"}
        root = self.client.get("/", **headers)
        self.assertRedirects(root, "/uz/", fetch_redirect_response=False)

        student = User.objects.create_user(username="locale-student", unlimited=True, group_language="ru")
        self.client.force_login(student)
        app = self.client.get("/dashboard/?source=app", follow=True, **headers)
        self.assertEqual(app["Content-Language"], "uz")
        self.assertEqual(app.request["PATH_INFO"], "/uz/dashboard/")
        self.assertEqual(self.client.get("/ru/dashboard/", **headers)["Content-Language"], "ru")
        self.assertEqual(self.client.get("/uz-kr/dashboard/", **headers)["Content-Language"], "uz-kr")

        owner = User.objects.create_superuser(username="locale-owner", password="x")
        self.client.force_login(owner)
        self.assertEqual(self.client.get(reverse("admin:index"), **headers)["Content-Language"], "uz")

    def test_manifest_covers_the_whole_site_full_screen(self):
        response = self.client.get("/manifest.webmanifest")
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        data = json.loads(response.content)
        self.assertEqual((data["scope"], data["display"]), ("/", "standalone"))
        self.assertTrue(data["start_url"].startswith("/dashboard/"))
        self.assertTrue(any(icon["sizes"] == "512x512" for icon in data["icons"]))

    def test_resuming_a_staff_session_opens_admin_from_the_app_or_restored_dashboard(self):
        owner = User.objects.create_superuser(username="app-owner", password="x")
        teacher = User.objects.create_user(username="app-teacher", is_staff=True, unlimited=True)
        start_url = self.client.get("/manifest.webmanifest").json()["start_url"]
        for staff in (owner, teacher):
            self.client.force_login(staff)
            for url in (start_url, "/ru/dashboard/"):
                with self.subTest(staff=staff.username, url=url):
                    response = self.client.get(url, follow=True)
                    self.assertEqual(response.redirect_chain[-1], (reverse("admin:index"), 302))
                    self.assertEqual(response.status_code, 200)

    def test_every_kind_of_page_links_the_app(self):
        with translation.override("uz"):
            pages = ["/uz/", reverse("login")]
        user = User.objects.create_user(username="app-student", password="x", unlimited=True)
        self.client.force_login(user)
        with translation.override("uz"):
            pages.append(reverse("dashboard"))
        for url in pages:
            response = self.client.get(url)
            html = response.content.decode()
            self.assertIn('rel="manifest" href="/manifest.webmanifest"', html, url)
            self.assertIn('name="apple-mobile-web-app-capable" content="yes"', html, url)
        self.assertIn("no-store", response["Cache-Control"])
