from datetime import timedelta
from unittest import mock

from django.contrib.auth import authenticate
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import legal, lockout
from .models import LoginBlockAlert, LoginLock, User

PHONE = "901234567"


class LockoutTestCase(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="ali", password="right-pass", phone=PHONE, unlimited=True)
        self.now = timezone.now()

    def at(self, **delta):
        """Run the code as if the clock had moved forward."""
        return mock.patch("avto.lockout.timezone.now", return_value=self.now + timedelta(**delta))

    def wrong(self, times=1, username="ali"):
        for _ in range(times):
            self.assertIsNone(authenticate(username=username, password="wrong"))

    def ok(self, username="ali"):
        return authenticate(username=username, password="right-pass")


class LockRulesTests(LockoutTestCase):
    def test_two_wrong_passwords_do_not_lock(self):
        with self.at():
            self.wrong(2)
            self.assertEqual(lockout.locked_for("ali"), 0)
            self.assertIsNotNone(self.ok())

    def test_third_wrong_password_locks_for_fifteen_minutes_even_with_the_right_password(self):
        with self.at():
            self.wrong(3)
            self.assertIsNone(self.ok())
            self.assertEqual(lockout.minutes_left("ali"), 15)
        with self.at(minutes=14, seconds=59):
            self.assertIsNone(self.ok())
        with self.at(minutes=15, seconds=1):
            self.assertIsNotNone(self.ok())

    def test_each_next_lock_is_longer_up_to_one_day(self):
        expected = [15, 60, 1440, 1440]
        clock = 0
        for minutes in expected:
            with self.at(minutes=clock):
                self.wrong(3)
                self.assertEqual(lockout.minutes_left("ali"), minutes)
            clock += minutes + 1

    def test_tries_during_a_lock_do_not_stretch_it(self):
        with self.at():
            self.wrong(3)
        with self.at(minutes=3):
            self.wrong(10)
            self.assertEqual(lockout.minutes_left("ali"), 12)

    def test_correct_password_clears_the_count(self):
        with self.at():
            self.wrong(2)
            self.assertIsNotNone(self.ok())
            self.wrong(2)
            self.assertEqual(lockout.locked_for("ali"), 0)

    def test_old_failures_stop_counting_after_an_hour(self):
        with self.at():
            self.wrong(2)
        with self.at(minutes=61):
            self.wrong(1)
            self.assertEqual(lockout.locked_for("ali"), 0)

    def test_a_quiet_day_resets_the_lock_length(self):
        with self.at():
            self.wrong(3)
        with self.at(minutes=16):
            self.wrong(3)
            self.assertEqual(lockout.minutes_left("ali"), 60)
        with self.at(days=2):
            self.wrong(3)
            self.assertEqual(lockout.minutes_left("ali"), 15)

    def test_other_accounts_are_not_affected(self):
        User.objects.create_user(username="vali", password="right-pass")
        with self.at():
            self.wrong(3)
            self.assertIsNotNone(self.ok("vali"))

    def test_unknown_usernames_leave_no_rows(self):
        with self.at():
            self.wrong(10, username="nobody")
        self.assertFalse(LoginLock.objects.exists())


class LoginPageTests(LockoutTestCase):
    def post(self, password, role="student", username=PHONE):
        return self.client.post(reverse("login"), {
            "role": role, "username": username, "password": password,
            legal.TERMS_FIELD: "1",
        })

    def test_student_form_shows_the_lock_and_minutes(self):
        for _ in range(2):
            self.assertIn("error=invalid", self.post("wrong").url)
        locked = self.post("wrong")
        self.assertIn("error=locked", locked.url)
        self.assertIn("minutes=15", locked.url)
        self.assertIn("error=locked", self.post("right-pass").url)
        page = self.client.get(locked.url)
        self.assertContains(page, "15 daqiqadan keyin")

    def test_a_day_long_lock_is_shown_in_hours(self):
        page = self.client.get(reverse("login") + "?error=locked&minutes=1440&role=student")
        self.assertContains(page, "24 soatdan keyin")
        self.assertNotContains(page, "1440")

    def test_staff_login_is_locked_too(self):
        User.objects.create_user(username="boss", password="right-pass", is_staff=True, is_superuser=True)
        for _ in range(3):
            self.post("wrong", role="staff", username="boss")
        response = self.post("right-pass", role="staff", username="boss")
        self.assertIn("error=locked", response.url)
        self.assertFalse(self.client.session.get("_auth_user_id"))

    def test_admin_password_reset_clears_lock_through_student_management(self):
        boss = User.objects.create_user(username="boss", password="x", is_staff=True, is_superuser=True)
        self.wrong(3)
        self.client.force_login(boss)
        response = self.client.post(reverse("students:reset_password", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LoginLock.objects.exists())
        self.assertIsNotNone(authenticate(username="ali", password=response.context["temporary_password"]))


class ExpiredAccountTests(LockoutTestCase):
    """An expired student's account is stored with is_active=False after the first check."""

    def post(self, password):
        return self.client.post(reverse("login"), {
            "role": "student", "username": PHONE, "password": password, legal.TERMS_FIELD: "1",
        })

    def expire(self):
        User.objects.filter(pk=self.student.pk).update(unlimited=False, is_active=False)

    def test_expired_student_with_right_password_is_told_the_access_ended(self):
        self.expire()
        self.assertIn("expired=1", self.post("right-pass").url)

    def test_expired_student_is_never_locked_for_the_right_password(self):
        self.expire()
        for _ in range(6):
            self.post("right-pass")
        self.assertEqual(lockout.locked_for("ali"), 0)

    def test_expired_student_with_wrong_password_still_counts(self):
        self.expire()
        for _ in range(2):
            self.assertIn("error=invalid", self.post("wrong").url)
        self.assertIn("error=locked", self.post("wrong").url)


class AdminAlertTests(LockoutTestCase):
    """Each lock is reported to the admin, with the address the guesses came from."""

    def post(self, password, ip="203.0.113.7", **headers):
        return self.client.post(reverse("login"), {
            "role": "student", "username": PHONE, "password": password, legal.TERMS_FIELD: "1",
        }, REMOTE_ADDR="10.0.0.1", HTTP_X_REAL_IP=ip, **headers)

    def boss(self):
        return User.objects.create_user(username="boss", password="x", is_staff=True, is_superuser=True)

    def test_a_lock_writes_one_alert_with_the_address(self):
        for _ in range(2):
            self.post("wrong")
        self.assertFalse(LoginBlockAlert.objects.exists())
        self.post("wrong")
        alert = LoginBlockAlert.objects.get()
        self.assertEqual((alert.username, alert.user, alert.ip_address, alert.attempts), ("ali", self.student, "203.0.113.7", 3))
        self.assertFalse(alert.seen)
        for _ in range(5):  # tries during the lock add nothing
            self.post("wrong")
        self.assertEqual(LoginBlockAlert.objects.count(), 1)

    def test_without_nginx_the_socket_address_is_used(self):
        request = mock.Mock(META={"REMOTE_ADDR": "198.51.100.4"})
        self.assertEqual(lockout.client_ip(request), "198.51.100.4")

    def test_unknown_usernames_raise_no_alert(self):
        self.wrong(10, username="nobody")
        self.assertFalse(LoginBlockAlert.objects.exists())

    def test_admin_sees_a_badge_then_the_page_marks_alerts_seen(self):
        self.wrong(3)
        self.client.force_login(self.boss())
        home = self.client.get(reverse("security:index").replace("security/", ""))
        self.assertContains(home, "Yangi bloklashlar")
        page = self.client.get(reverse("security:index"))
        self.assertContains(page, "ali")
        self.assertContains(page, "Blokdan chiqarish")
        self.assertFalse(LoginBlockAlert.objects.filter(seen=False).exists())
        self.assertNotContains(self.client.get(reverse("security:index")), "Yangi bloklashlar")

    def test_admin_unlock_lets_the_student_in_right_away(self):
        self.wrong(3)
        self.assertIsNone(self.ok())
        boss = self.boss()
        self.client.force_login(boss)
        alert = LoginBlockAlert.objects.get()
        self.client.post(reverse("security:unlock", args=[alert.pk]))
        self.assertEqual(lockout.locked_for("ali"), 0)
        alert.refresh_from_db()
        self.assertEqual(alert.unlocked_by, boss)
        self.assertIsNotNone(self.ok())

    def test_unlock_needs_post(self):
        self.wrong(3)
        self.client.force_login(self.boss())
        alert = LoginBlockAlert.objects.get()
        self.assertEqual(self.client.get(reverse("security:unlock", args=[alert.pk])).status_code, 405)
        self.assertGreater(lockout.locked_for("ali"), 0)

    def test_teachers_and_students_cannot_open_or_unlock(self):
        self.wrong(3)
        alert = LoginBlockAlert.objects.get()
        teacher = User.objects.create_user(username="teacher", password="x", is_staff=True)
        for who in (teacher, self.student):
            self.client.force_login(who)
            self.assertEqual(self.client.get(reverse("security:index")).status_code, 302)
            self.client.post(reverse("security:unlock", args=[alert.pk]))
            self.assertGreater(lockout.locked_for("ali"), 0)


class StaleFormTests(LockoutTestCase):
    """A form opened before signing in or out in another tab carries an old token."""

    def setUp(self):
        super().setUp()
        from django.test import Client
        self.client = Client(enforce_csrf_checks=True)

    def test_stale_login_form_goes_back_to_login_with_a_message(self):
        self.client.get(reverse("login"))
        response = self.client.post(reverse("login"), {
            "role": "student", "username": PHONE, "password": "right-pass", legal.TERMS_FIELD: "1",
            "csrfmiddlewaretoken": "x" * 64,
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn("error=expired", response.url)
        self.assertIn("role=student", response.url)
        self.assertFalse(self.client.session.get("_auth_user_id"))  # nothing from the refused form is used
        self.assertContains(self.client.get(response.url), "Sahifa eskirib qolgan edi")

    def test_other_forms_are_still_refused(self):
        self.assertEqual(self.client.post(reverse("contact"), {}).status_code, 403)
