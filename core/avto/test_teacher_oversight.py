"""The admin oversees teachers: who added which student and when, device limits, and per-teacher statistics."""
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import legal, teacher_stats
from .models import Branch, LoginEvent, StudyGroup, User


class OversightFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(username="owner", password="x", first_name="Bosh", last_name="Admin")
        branch = Branch.objects.create(school_name="Avto", name="Chilonzor")
        cls.teacher = User.objects.create_user(
            username="t1", password="x", is_staff=True, unlimited=True, first_name="Ali", last_name="Karimov")
        cls.other = User.objects.create_user(
            username="t2", password="x", is_staff=True, unlimited=True, first_name="Vali", last_name="Sobirov")
        cls.group = StudyGroup.objects.create(name="52", category="B", branch=branch, teacher=cls.teacher)
        cls.other_group = StudyGroup.objects.create(name="53", category="B", branch=branch, teacher=cls.other)

    def make_student(self, phone, by=None, group=None, joined=None, **extra):
        student = User.objects.create_user(
            username=phone, password="x", phone=phone, unlimited=True, group=group or self.group,
            first_name=f"S{phone[-2:]}", last_name="Talaba", created_by=by, **extra)
        if joined:
            User.objects.filter(pk=student.pk).update(date_joined=joined)
        return student


class DeviceLimitRuleTests(OversightFixture):
    """The admin picks one number per teacher; it counts for each student in that teacher's groups."""

    def form_data(self, **extra):
        return {"first_name": "Aziz", "last_name": "Aliyev", "phone": "90-555-11-22", "group": self.group.pk,
                "group_language": "uz", **extra}

    def save_teacher(self, **extra):
        self.client.force_login(self.owner)
        data = {"first_name": "Ali", "last_name": "Karimov", "username": "t1", "scope": "own",
                "permissions": ["students_view", "students_add", "students_edit"], "groups": [self.group.pk], **extra}
        return self.client.post(reverse("teachers:edit", args=[self.teacher.pk]), data)

    def allowed(self, student):
        return User.objects.get(pk=student.pk).allowed_devices

    def test_the_number_counts_for_all_the_teachers_students_and_nobody_else(self):
        mine, theirs = self.make_student("901110001"), self.make_student("901110002", group=self.other_group)
        self.assertEqual((self.allowed(mine), self.allowed(theirs)), (2, 2))
        self.assertRedirects(self.save_teacher(device_limit=4), reverse("teachers:list"))
        self.assertEqual((self.allowed(mine), self.allowed(theirs)), (4, 2))
        self.save_teacher(device_limit=1)
        self.assertEqual(self.allowed(mine), 1)

    def test_new_and_moved_students_follow_their_teacher(self):
        self.save_teacher(device_limit=3)
        self.client.force_login(self.teacher)
        self.client.post(reverse("students:create"), self.form_data(device_limit=9))
        student = User.objects.get(phone="905551122")
        self.assertEqual((student.allowed_devices, student.created_by), (3, self.teacher))
        User.objects.filter(pk=student.pk).update(group=self.other_group)
        self.assertEqual(self.allowed(student), 2)

    def test_sign_in_uses_the_teachers_number(self):
        student = self.make_student("901110001")
        student.set_password("pass-123")
        student.save()

        def sign_in():
            return self.client_class().post(reverse("login"), {
                "role": "student", "username": "901110001", "password": "pass-123", legal.TERMS_FIELD: "1"}).url

        self.save_teacher(device_limit=1)
        self.assertEqual(sign_in(), reverse("dashboard"))
        self.assertIn("device_limit=1", sign_in())
        self.save_teacher(device_limit=2)
        self.assertEqual(sign_in(), reverse("dashboard"))
        self.assertIn("device_limit=1", sign_in())

    def test_the_admins_exception_wins_until_a_new_number_is_chosen_for_everyone(self):
        student = self.make_student("905551122")
        self.save_teacher(device_limit=3)
        self.client.post(reverse("students:edit", args=[student.pk]), self.form_data(device_limit=5))
        self.assertEqual(self.allowed(student), 5)
        self.save_teacher(device_limit=3)  # saved for another reason
        self.save_teacher()
        self.assertEqual(self.allowed(student), 5)
        self.save_teacher(device_limit=3, device_limit_all="1")
        self.assertEqual(self.allowed(student), 3)
        User.objects.filter(pk=student.pk).update(device_limit=5)
        self.save_teacher(device_limit=4)
        self.assertEqual(self.allowed(student), 4)
        User.objects.filter(pk=student.pk).update(device_limit=5)
        self.client.post(reverse("students:edit", args=[student.pk]), self.form_data(device_limit=""))
        self.assertEqual(self.allowed(student), 4)

    def test_impossible_numbers_are_refused(self):
        for bad in ("0", "31", "x"):
            self.assertEqual(self.save_teacher(device_limit=bad).status_code, 200)

    def test_teacher_cannot_change_the_number(self):
        student = self.make_student("905551122", device_limit=3)
        self.client.force_login(self.teacher)
        url = reverse("students:edit", args=[student.pk])
        self.assertNotContains(self.client.get(url), 'name="device_limit"')
        self.assertNotContains(self.client.get(reverse("students:create")), 'name="device_limit"')
        self.client.post(url, self.form_data(device_limit=9, first_name="Yangi"))
        student.refresh_from_db()
        self.assertEqual((student.first_name, student.device_limit), ("Yangi", 3))

    def test_the_requests_page_is_gone(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get("/admin/device-requests/").status_code, 404)
        self.assertNotContains(self.client.get(reverse("admin:index")), "Qurilma so‘rovlari")


class StudentListFilterTests(OversightFixture):
    def setUp(self):
        now = timezone.now()
        self.old = self.make_student("901110001", by=self.teacher, joined=now - timedelta(days=400))
        self.feb = self.make_student("901110002", by=self.other, group=self.other_group,
                                     joined=timezone.make_aware(timezone.datetime(2026, 2, 14, 12)))
        self.new = self.make_student("901110003", by=self.teacher, joined=now)
        self.legacy = self.make_student("901110004", joined=now - timedelta(days=30))
        self.client.force_login(self.owner)

    def names(self, **params):
        page = self.client.get(reverse("students:list"), params).context["page"]
        return [s.pk for s in page]

    def test_newest_accounts_come_first_by_default(self):
        self.assertEqual(self.names(), [self.new.pk, self.legacy.pk, self.feb.pk, self.old.pk])

    def test_filter_by_who_added_including_unknown(self):
        self.assertEqual(self.names(added_by=self.teacher.pk), [self.new.pk, self.old.pk])
        self.assertEqual(self.names(added_by="none"), [self.legacy.pk])

    def test_filter_by_month_combines_with_other_filters_and_drives_the_cards(self):
        self.assertEqual(self.names(month="2026-02"), [self.feb.pk])
        self.assertEqual(self.names(month="2026-02", added_by=self.teacher.pk), [])
        response = self.client.get(reverse("students:list"), {"added_by": self.teacher.pk})
        self.assertEqual(response.context["total"], 2)
        self.assertIn("2026-02", [m["key"] for m in self.client.get(reverse("students:list")).context["months"]])
        self.assertEqual(self.names(month="garbage"), self.names())

    def test_admin_sees_who_added_each_student_teachers_do_not_get_that_filter(self):
        self.assertContains(self.client.get(reverse("students:list")), "Ali Karimov")
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("students:list"), {"added_by": "none"})
        self.assertNotContains(response, 'name="added_by"')
        self.assertEqual(set(s.pk for s in response.context["page"]), {self.old.pk, self.new.pk, self.legacy.pk})

    def test_pagination_keeps_the_filters(self):
        for i in range(25):
            self.make_student(f"9022200{i:02d}", by=self.teacher)
        response = self.client.get(reverse("students:list"), {"added_by": self.teacher.pk, "month": ""})
        self.assertContains(response, f"added_by={self.teacher.pk}&amp;month=&amp;page=2")


class TeacherStatisticsTests(OversightFixture):
    def test_stats_count_added_active_and_using_students_per_teacher(self):
        using = self.make_student("901110001", by=self.teacher)
        self.make_student("901110002", by=self.teacher, device_limit=4)
        self.make_student("901110003", by=self.teacher, is_blocked=True)
        self.make_student("901110004", by=self.other, group=self.other_group)
        LoginEvent.objects.create(user=using)
        stats = teacher_stats.creator_stats(User.objects.filter(is_staff=False, is_superuser=False))
        mine = stats[self.teacher.pk]
        self.assertEqual((mine["added"], mine["added_month"], mine["current"], mine["active"], mine["using"]),
                         (3, 3, 3, 2, 1))
        self.assertEqual(mine["usage_pct"], 33)  # of every current student, so it never passes 100%
        self.assertEqual(stats[self.other.pk]["added"], 1)

    def test_admin_sees_teacher_stats_and_activity_page_teachers_cannot(self):
        self.make_student("901110001", by=self.teacher)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("teachers:list"), {"sort": "usage"}), f"?added_by={self.teacher.pk}")
        page = self.client.get(reverse("teachers:activity", args=[self.teacher.pk]))
        self.assertContains(page, "S01 Talaba")
        self.assertEqual(len(page.context["months"]), 12)
        self.client.force_login(self.teacher)
        self.assertRedirects(self.client.get(reverse("teachers:activity", args=[self.teacher.pk])),
                             reverse("admin:index"), fetch_redirect_response=False)
