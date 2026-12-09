"""«Add to Home Screen» opens AvtoIbrat as a full-screen app over the whole site."""
import json

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from .models import User


class WebAppTests(TestCase):
    def test_manifest_covers_the_whole_site_full_screen(self):
        response = self.client.get("/manifest.webmanifest")
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        data = json.loads(response.content)
        self.assertEqual((data["scope"], data["display"]), ("/", "standalone"))
        self.assertTrue(data["start_url"].startswith("/dashboard/"))
        self.assertTrue(any(icon["sizes"] == "512x512" for icon in data["icons"]))

    def test_every_kind_of_page_links_the_app(self):
        with translation.override("uz"):
            pages = ["/uz/", reverse("login")]
        user = User.objects.create_user(username="app-student", password="x", unlimited=True)
        self.client.force_login(user)
        with translation.override("uz"):
            pages.append(reverse("dashboard"))
        for url in pages:
            html = self.client.get(url).content.decode()
            self.assertIn('rel="manifest" href="/manifest.webmanifest"', html, url)
            self.assertIn('name="apple-mobile-web-app-capable" content="yes"', html, url)
