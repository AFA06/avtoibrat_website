"""The admin oversees teachers: who added which student and when, device requests, and per-teacher statistics."""
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import device_requests, teacher_stats
from .device_requests import DeviceLimitRequest
from .models import Branch, LoginEvent, StudyGroup, User

REASON = "Uyda kompyuter, darsda planshet va telefon"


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
    def form_data(self, **extra):
        return {"first_name": "Aziz", "last_name": "Aliyev", "phone": "90-555-11-22", "group": self.group.pk,
                "group_language": "uz", **extra}

    def test_teacher_creates_a_student_with_two_devices_and_cannot_pick_more(self):
        self.client.force_login(self.teacher)
        self.assertNotContains(self.client.get(reverse("students:create")), 'name="device_limit"')
        self.client.post(reverse("students:create"), self.form_data(device_limit=9))
        student = User.objects.get(phone="905551122")
        self.assertEqual(student.device_limit, 2)
        self.assertEqual(student.created_by, self.teacher)

    def test_teacher_edit_cannot_change_the_limit(self):
        student = self.make_student("905551122", by=self.teacher)
        self.client.force_login(self.teacher)
        self.client.post(reverse("students:edit", args=[student.pk]),
                         self.form_data(device_limit=9, first_name="Yangi"))
        student.refresh_from_db()
        self.assertEqual((student.first_name, student.device_limit), ("Yangi", 2))

    def test_admin_sets_the_limit_directly(self):
        student = self.make_student("905551122", by=self.teacher)
        self.client.force_login(self.owner)
        self.client.post(reverse("students:edit", args=[student.pk]), self.form_data(device_limit=5))
        student.refresh_from_db()
        self.assertEqual(student.device_limit, 5)


class DeviceRequestFlowTests(OversightFixture):
    def setUp(self):
        self.student = self.make_student("901112233", by=self.teacher)

    def ask(self, user=None, limit=4, reason=REASON, student=None):
        self.client.force_login(user or self.teacher)
        return self.client.post(reverse("device_requests:create", args=[(student or self.student).pk]),
                                {"dr-requested_limit": limit, "dr-reason": reason})

    def test_teacher_asks_admin_approves_and_the_limit_changes_at_once(self):
        self.ask()
        request = DeviceLimitRequest.objects.get()
        self.assertEqual((request.status, request.current_limit, request.requested_limit, request.requested_by),
                         ("pending", 2, 4, self.teacher))
        self.student.refresh_from_db()
        self.assertEqual(self.student.device_limit, 2)  # nothing changes before the admin answers

        self.client.force_login(self.owner)
        page = self.client.get(reverse("device_requests:list"))
        self.assertContains(page, REASON)
        self.assertContains(page, 'badge-warning')
        self.client.post(reverse("device_requests:decide", args=[request.pk]), {"decision": "approve", "limit": "4"})
        self.student.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual(self.student.device_limit, 4)
        self.assertEqual((request.status, request.granted_limit, request.decided_by), ("approved", 4, self.owner))

    def test_admin_may_grant_a_different_number(self):
        self.ask(limit=6)
        self.client.force_login(self.owner)
        request = DeviceLimitRequest.objects.get()
        self.client.post(reverse("device_requests:decide", args=[request.pk]),
                         {"decision": "approve", "limit": "3", "note": "Hozircha 3 ta yetadi"})
        self.student.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual((self.student.device_limit, request.granted_limit, request.admin_note), (3, 3, "Hozircha 3 ta yetadi"))

    def test_rejection_keeps_the_limit_and_a_decided_request_cannot_be_decided_again(self):
        self.ask()
        request = DeviceLimitRequest.objects.get()
        self.client.force_login(self.owner)
        self.client.post(reverse("device_requests:decide", args=[request.pk]), {"decision": "reject", "note": "Sabab yetarli emas"})
        self.client.post(reverse("device_requests:decide", args=[request.pk]), {"decision": "approve"})
        self.student.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual((request.status, self.student.device_limit), ("rejected", 2))

    def test_one_open_request_per_student_and_the_number_must_grow_with_a_reason(self):
        self.ask(limit=2)  # not more than now
        self.ask(reason="kerak")  # too short
        self.assertFalse(DeviceLimitRequest.objects.exists())
        self.ask()
        self.ask(limit=5)
        self.assertEqual(DeviceLimitRequest.objects.count(), 1)

    def test_teachers_cannot_decide_or_reach_students_outside_their_groups(self):
        outsider = self.make_student("901112299", by=self.other, group=self.other_group)
        self.assertEqual(self.ask(student=outsider).status_code, 404)
        self.ask()
        request = DeviceLimitRequest.objects.get()
        self.client.post(reverse("device_requests:decide", args=[request.pk]), {"decision": "approve"})
        request.refresh_from_db()
        self.assertEqual(request.status, "pending")

    def test_only_the_teacher_who_asked_can_cancel(self):
        self.ask()
        request = DeviceLimitRequest.objects.get()
        self.client.force_login(self.other)
        self.client.post(reverse("device_requests:cancel", args=[request.pk]))
        request.refresh_from_db()
        self.assertEqual(request.status, "pending")
        self.client.force_login(self.teacher)
        self.client.post(reverse("device_requests:cancel", args=[request.pk]))
        request.refresh_from_db()
        self.assertEqual(request.status, "cancelled")

    def test_teacher_sees_only_their_own_requests_and_the_student_page_shows_the_open_one(self):
        self.ask()
        other_student = self.make_student("901112277", by=self.other, group=self.other_group)
        self.ask(user=self.other, student=other_student, reason="Boshqa o‘qituvchining sababi")
        self.client.force_login(self.teacher)
        page = self.client.get(reverse("device_requests:list"))
        self.assertContains(page, REASON)
        self.assertNotContains(page, "Boshqa o‘qituvchining sababi")
        self.assertContains(self.client.get(reverse("students:edit", args=[self.student.pk])), "So‘rov kutilmoqda")

    def test_service_refuses_a_closed_request(self):
        request = DeviceLimitRequest.objects.create(
            student=self.student, requested_by=self.teacher, current_limit=2, requested_limit=3, reason=REASON)
        device_requests.approve(request.pk, by=self.owner)
        with self.assertRaises(device_requests.RequestClosed):
            device_requests.reject(request.pk, by=self.owner)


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
