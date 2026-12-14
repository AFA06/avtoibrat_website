"""«Profil»: the admin's own name and password, changed from the panel."""
from django.test import Client, TestCase
from django.urls import reverse

from .models import User

URL = "/admin/profile/"


class AdminProfileTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username="admin", password="Eski1234x")
        self.client.force_login(self.admin)

    def change(self, old="Eski1234x", new="Yangi5678y", again=None):
        return self.client.post(URL, {"action": "password", "old_password": old, "new_password1": new,
                                      "new_password2": new if again is None else again})

    def test_the_admin_without_a_name_is_called_bosh_admin(self):
        self.assertEqual(reverse("admin_profile"), URL)
        page = self.client.get(reverse("admin:index"))
        self.assertContains(page, "Bosh admin")
        self.assertContains(page, URL)

    def test_the_admin_renames_the_profile_and_the_login_stays(self):
        self.assertRedirects(self.client.post(URL, {"action": "name", "first_name": " Ibrat ", "last_name": "Karimov",
                                                    "username": "hacked", "is_superuser": ""}), URL)
        self.admin.refresh_from_db()
        self.assertEqual((self.admin.get_full_name(), self.admin.username, self.admin.is_superuser),
                         ("Ibrat Karimov", "admin", True))
        self.assertContains(self.client.get(reverse("admin:index")), "Ibrat Karimov")

    def test_an_empty_name_is_refused(self):
        self.assertContains(self.client.post(URL, {"action": "name", "first_name": " "}), "Ismni kiriting.")

    def test_new_password_works_keeps_this_device_and_signs_out_the_others(self):
        other = Client()
        other.force_login(self.admin)
        self.assertRedirects(self.change(), URL)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("Yangi5678y"))
        self.assertEqual(self.client.get(URL).status_code, 200)
        self.assertEqual(other.get(URL).status_code, 302)

    def test_wrong_weak_same_or_different_passwords_are_refused(self):
        for data, text in (({"old": "xato"}, "Joriy parol noto‘g‘ri."), ({"again": "Boshqa999z"}, "Yangi parollar bir xil emas."),
                           ({"new": "Eski1234x"}, "farq qilishi kerak"), ({"new": "faqatharf"}, "ham raqam bo‘lishi kerak")):
            self.assertContains(self.change(**data), text)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("Eski1234x"))

    def test_the_old_password_page_leads_here(self):
        self.assertRedirects(self.client.get("/admin/password_change/"), URL)

    def test_a_teacher_changes_only_the_password_and_a_student_gets_nothing(self):
        teacher = User.objects.create_user(username="t", password="Eski1234x", is_staff=True, first_name="Ali", unlimited=True)
        self.client.force_login(teacher)
        self.client.post(URL, {"action": "name", "first_name": "Boshqa"})
        self.assertRedirects(self.change(), URL)
        teacher.refresh_from_db()
        self.assertEqual((teacher.first_name, teacher.check_password("Yangi5678y")), ("Ali", True))
        self.client.force_login(User.objects.create_user(username="s", password="x", unlimited=True, phone="901234567"))
        self.assertEqual(self.client.get(URL).status_code, 302)
