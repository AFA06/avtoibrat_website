import json
import re

from django.conf import settings
from django.test import TestCase
from django.utils import translation

from .models import FAQ, SchoolProfile


class SeoTests(TestCase):
    def setUp(self):
        self.school = SchoolProfile.current()
        self.school.telegram = "https://t.me/avtoibratuz"
        self.school.save()
        FAQ.objects.create(question="Qachon boshlash mumkin?", answer="Har dushanba </script> boshlanadi.", order=1)

    def tearDown(self):
        translation.activate(settings.LANGUAGE_CODE)  # requests to /ru/ leave Russian active for the next test

    def jsonld(self, response):
        block = re.search(rb'<script type="application/ld\+json">(.*?)</script>', response.content, re.S)
        self.assertIsNotNone(block)
        return json.loads(block.group(1))

    def test_robots_allows_the_site_and_ai_bots_and_hides_private_areas(self):
        text = self.client.get("/robots.txt").content.decode()
        self.assertIn("Sitemap: https://avtoibrat.uz/sitemap.xml", text)
        for line in ("User-agent: GPTBot", "User-agent: OAI-SearchBot", "User-agent: PerplexityBot",
                     "Disallow: /admin/", "Disallow: /*/dashboard/"):
            self.assertIn(line, text)

    def test_sitemap_lists_public_pages_in_three_languages_only(self):
        xml = self.client.get("/sitemap.xml").content.decode()
        for url in ("https://avtoibrat.uz/uz/", "https://avtoibrat.uz/ru/faq/", "https://avtoibrat.uz/uz-kr/contact/"):
            self.assertIn(f"<loc>{url}</loc>", xml)
        self.assertIn('hreflang="uz-Cyrl" href="https://avtoibrat.uz/uz-kr/faq/"', xml)
        self.assertIn('hreflang="x-default" href="https://avtoibrat.uz/uz/faq/"', xml)
        self.assertNotIn('hreflang="uz-kr"', xml)
        self.assertNotIn("dashboard", xml)
        self.assertNotIn("login", xml)

    def test_llms_txt_describes_the_school_with_links(self):
        text = self.client.get("/llms.txt").content.decode()
        self.assertIn("driving school in Tashkent", text)
        self.assertIn("https://t.me/avtoibratuz", text)
        self.assertIn("Qachon boshlash mumkin?", text)

    def test_public_pages_have_canonical_hreflang_open_graph_and_school_data(self):
        for lang in ("uz", "uz-kr", "ru"):
            for page in ("", "team/", "faq/", "contact/"):
                response = self.client.get(f"/{lang}/{page}")
                self.assertEqual(response.status_code, 200, (lang, page))
                html = response.content.decode()
                self.assertIn(f'<link rel="canonical" href="https://avtoibrat.uz/{lang}/{page}">', html)
                for hreflang, code in (("uz", "uz"), ("uz-Cyrl", "uz-kr"), ("ru", "ru"), ("x-default", "uz")):
                    self.assertIn(f'hreflang="{hreflang}" href="https://avtoibrat.uz/{code}/{page}"', html)
                self.assertIn('property="og:image" content="https://avtoibrat.uz/static/brand/og-image.png"', html)
                school = self.jsonld(response)["@graph"][0]
                self.assertEqual(school["@type"], "DrivingSchool")
                self.assertIn("https://t.me/avtoibratuz", school["sameAs"])

    def test_titles_carry_search_words_in_each_language(self):
        self.assertContains(self.client.get("/uz/"), "avtomaktab Toshkent: prava kursi")
        self.assertContains(self.client.get("/ru/"), "автошкола в Ташкенте")

    def test_faq_page_has_faq_data_and_text_cannot_break_out_of_the_script(self):
        response = self.client.get("/uz/faq/")
        faq = [g for g in self.jsonld(response)["@graph"] if g["@type"] == "FAQPage"][0]
        ours = [q for q in faq["mainEntity"] if q["name"] == "Qachon boshlash mumkin?"][0]
        self.assertIn("</script>", ours["acceptedAnswer"]["text"])
        self.assertEqual(response.content.count(b"</script>") - response.content.count(b"<script"), 0)

    def test_demo_numbers_are_not_given_to_search_engines(self):
        school = self.jsonld(self.client.get("/uz/"))["@graph"][0]
        self.assertNotIn("aggregateRating", school)
        self.assertNotIn(str(self.school.graduates), json.dumps(school))

    def test_missing_page_is_not_indexed(self):
        self.assertContains(self.client.get("/uz/no-such-page/"), '<meta name="robots" content="noindex">', status_code=404)

    def test_home_title_and_description_fit_search_limits(self):
        for lang in ("uz", "uz-kr", "ru"):
            html = self.client.get(f"/{lang}/").content.decode()
            title = re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()
            description = re.search(r'<meta name="description" content="(.*?)">', html, re.S).group(1)
            self.assertLessEqual(len(title), 60, title)
            self.assertLessEqual(len(description), 160, description)
            self.assertGreater(len(description), 50)
