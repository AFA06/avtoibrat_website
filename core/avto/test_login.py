import os
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.management import call_command

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import User
from .student_forms import StudentForm


class StudentLoginTests(TestCase):
    def create_student(self, **extra):
        form = StudentForm({
            "first_name": "Ali", "last_name": "Valiyev", "phone": "90-123-45-67",
            "password": "Ali2006", "group_language": "uz", **extra,
        })
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def login(self, language, phone="90-123-45-67", password="Ali2006"):
        return self.client.post(
            f"/{language}/login/", {"role": "student", "username": phone, "password": password, "accept_terms": "1"}, follow=True,
        )

    def test_student_with_legacy_flag_logs_in_directly_in_every_language(self):
        student = self.create_student()
        # Three languages, three fresh browsers.
        User.objects.filter(pk=student.pk).update(must_change_password=True, device_limit=3)
        for language in ("uz", "ru", "uz-kr"):
            self.client.logout()
            response = self.login(language)
            self.assertEqual(response.redirect_chain[-1][0], f"/{language}/dashboard/")
            self.assertEqual(response.status_code, 200, language)

    def test_wrong_password_is_rejected(self):
        self.create_student()
        response = self.login("ru", password="nope")
        self.assertIn("error=invalid", response.redirect_chain[-1][0])


class AdminLogoutTests(TestCase):
    def test_admin_activity_extends_idle_deadline_and_expired_session_cannot_revive(self):
        owner = User.objects.create_superuser(username="idle-owner", password="x")
        self.client.force_login(owner)
        self.assertContains(self.client.get(reverse("admin:index")), "session-lock.js")

        def idle_for(seconds):
            session = self.client.session
            session["admin_last_activity"] = int(timezone.now().timestamp()) - seconds
            session.save()

        idle_for(295)
        activity = reverse("admin_activity")
        self.assertEqual(self.client.post(activity).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        idle_for(300)
        self.assertRedirects(self.client.post(activity), reverse("admin:login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_reopening_admin_from_a_browser_entry_requires_sign_in(self):
        owner = User.objects.create_superuser(username="reopen-owner", password="x")
        self.client.force_login(owner)
        response = self.client.get(reverse("questions:list"), HTTP_SEC_FETCH_MODE="navigate", HTTP_SEC_FETCH_SITE="none")
        self.assertRedirects(response, reverse("admin:login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_logout_opens_staff_login_and_ends_the_shared_session(self):
        owner = User.objects.create_superuser(username="owner", password="x")
        for lang in ("uz", "uz-kr", "ru"):
            with self.subTest(lang=lang):
                self.client.force_login(owner)
                self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = lang
                url = reverse("admin:logout")
                self.assertEqual(self.client.get(url).status_code, 405)
                self.assertContains(self.client.get(reverse("admin:index")), f'action="{url}"')
                dashboard_url = f"/{lang}/dashboard/?source=app"
                response = self.client.post(url, follow=True)
                self.assertEqual(response.redirect_chain, [("/uz/login/?role=staff", 302)])
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("_auth_user_id", self.client.session)
                self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
                dashboard = self.client.get(dashboard_url)
                self.assertEqual(dashboard.status_code, 302)
                self.assertIn(f"/{lang}/login/", dashboard["Location"])
                self.assertIn("no-store", dashboard["Cache-Control"])


class ExpiryValidationTests(TestCase):
    def form(self, expires, instance=None):
        return StudentForm({
            "first_name": "Ali", "last_name": "Valiyev", "phone": "90-123-45-67", "password": "Ali2006",
            "group_language": "uz", "account_expires_at": expires.isoformat(),
        }, instance=instance)

    def test_new_student_cannot_get_an_already_past_expiry(self):
        past = timezone.localdate() - timedelta(days=1)
        self.assertIn("account_expires_at", self.form(past).errors)

    def test_today_and_future_are_fine(self):
        self.assertTrue(self.form(timezone.localdate()).is_valid())

    def test_editing_an_expired_student_keeps_working(self):
        student = StudentForm({
            "first_name": "Ali", "last_name": "Valiyev", "phone": "90-123-45-67", "password": "Ali2006", "group_language": "uz",
        }).save()
        student.unlimited = False
        student.account_expires_at = timezone.now() - timedelta(days=3)
        student.save()
        same_date = timezone.localtime(student.account_expires_at).date()
        self.assertTrue(self.form(same_date, instance=student).is_valid())


class SeedDemoTests(TestCase):
    def test_demo_student_can_log_in_with_the_number_the_form_accepts(self):
        with mock.patch.dict(os.environ, {"DEMO_PASSWORD": "demo-pass-1"}):
            call_command("seed_demo", stdout=StringIO())
        response = self.client.post(reverse("login"), {
            "role": "student", "username": "99-999-99-99", "password": "demo-pass-1", "accept_terms": "1",
        })
        self.assertRedirects(response, reverse("dashboard"), fetch_redirect_response=False)


class SeedAdminTests(TestCase):
    def test_deploy_does_not_reset_an_existing_admins_password(self):
        user = User.objects.create_superuser(username="boss", password="existing-password")
        with mock.patch.dict(os.environ, {"ADMIN_USERNAME": "boss", "ADMIN_PASSWORD": "seed-password"}):
            call_command("seed_admin", stdout=StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password("existing-password"))
