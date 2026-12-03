"""Production hardening: redirects stay on this site, panel pages need a sign-in, uploads never run as pages."""
from django.test import TestCase

from .models import PdfMaterial, StoredFile, User


class OffSiteRedirectTests(TestCase):
    def test_language_switch_never_leaves_the_site(self):
        for target in ("//evil.example/", "/\\evil.example/", "https://evil.example/"):
            response = self.client.post("/i18n/setlang/", {"language": "xx", "next": target})
            self.assertEqual(response["Location"], "/", target)

    def test_language_switch_keeps_a_local_page(self):
        response = self.client.post("/i18n/setlang/", {"language": "ru", "next": "/uz/faq/"})
        self.assertEqual(response["Location"], "/ru/faq/")


class SignInRequiredTests(TestCase):
    def test_study_materials_and_support_need_a_sign_in(self):
        pdf = PdfMaterial.objects.create(title="Qo‘llanma", file="pdfs/x.pdf")
        for url in ("/uz/manular/", f"/uz/manular/?download={pdf.pk}", "/uz/contact_list/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("login", response["Location"])

    def test_signed_in_student_still_sees_them(self):
        user = User.objects.create_user(username="sec_student", password="x", unlimited=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get("/uz/manular/").status_code, 200)
        self.assertEqual(self.client.get("/uz/contact_list/").status_code, 200)


class UploadedFileTypeTests(TestCase):
    def _get(self, ext):
        name = f"db/{'a' * 32}.{ext}"
        StoredFile.objects.create(name=name, data=b"<script>alert(1)</script>", size=25)
        return self.client.get(f"/files/{name}")

    def test_pages_and_svg_are_downloads_not_pages(self):
        for ext in ("html", "svg", "xml", "js"):
            response = self._get(ext)
            self.assertEqual(response["Content-Type"], "application/octet-stream", ext)
            self.assertEqual(response["Content-Disposition"], "attachment", ext)

    def test_pictures_and_media_still_show_inline(self):
        for ext, kind in (("png", "image/png"), ("pdf", "application/pdf"), ("mp4", "video/mp4"), ("mp3", "audio/mpeg")):
            response = self._get(ext)
            self.assertEqual(response["Content-Type"], kind, ext)
            self.assertFalse(response.has_header("Content-Disposition"), ext)
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
