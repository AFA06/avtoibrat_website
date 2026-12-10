"""The admin decides per teacher what they can see and do; the server enforces it, the panel hides the rest."""
from django.test import TestCase
from django.urls import reverse

from . import teacher_access
from .models import Branch, StudyGroup, TeacherAccess, Topic, TopicGroup, User


class TeacherAccessFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(username="owner", password="x")
        cls.branch = Branch.objects.create(school_name="Avto", name="Chilonzor")
        cls.teacher = User.objects.create_user(username="t1", password="x", is_staff=True, unlimited=True, first_name="Ali")
        cls.other_teacher = User.objects.create_user(username="t2", password="x", is_staff=True, unlimited=True)
        cls.mine = StudyGroup.objects.create(name="52", category="B", branch=cls.branch, teacher=cls.teacher)
        cls.theirs = StudyGroup.objects.create(name="53", category="B", branch=cls.branch, teacher=cls.other_teacher)
        cls.my_student = User.objects.create_user(username="s1", password="x", phone="901112233", group=cls.mine, unlimited=True)
        cls.their_student = User.objects.create_user(username="s2", password="x", phone="901112244", group=cls.theirs, unlimited=True)
        cls.loose = User.objects.create_user(username="s3", password="x", phone="901112255", unlimited=True)

    def grant(self, *codes, scope="own"):
        TeacherAccess.objects.update_or_create(user=self.teacher, defaults={"permissions": teacher_access.normalize(codes), "scope": scope})
        self.client.force_login(self.teacher)


class PermissionRulesTests(TeacherAccessFixture):
    def test_owner_can_everything_and_teacher_without_row_gets_standard_set(self):
        self.assertTrue(all(teacher_access.can(self.owner, c) for c in teacher_access.ALL))
        self.assertTrue(teacher_access.can(self.teacher, "students_add"))
        self.assertFalse(teacher_access.can(self.teacher, "news_manage"))

    def test_normalize_drops_unknown_codes_and_adds_required_view(self):
        self.assertEqual(teacher_access.normalize(["students_add", "hack"]), ["students_view", "students_add"])

    def test_blocked_or_student_accounts_get_nothing(self):
        self.assertFalse(teacher_access.can(self.my_student, "students_view"))
        self.teacher.is_active = False
        self.assertFalse(teacher_access.can(self.teacher, "students_view"))


class EnforcementTests(TeacherAccessFixture):
    def test_topic_permissions_apply_to_topics_and_groups(self):
        group = TopicGroup.objects.create(slug="roads", nomi_uzb="Yo‘l")
        topic = Topic.objects.create(group=group, slug="turns", nomi_uzb="Burilish")
        payload = {"slug": "turns", "nomi_uzb": "Burilishlar", "group": group.pk, "tartib": 1, "aktiv": "on"}
        change = reverse("admin:avto_topic_change", args=[topic.pk])
        delete = reverse("admin:avto_topic_delete", args=[topic.pk])
        create = reverse("admin:avto_topic_add")
        group_change = reverse("admin:avto_topicgroup_change", args=[group.pk])
        topic_list = reverse("admin:avto_topic_changelist")
        group_list = reverse("admin:avto_topicgroup_changelist")

        self.grant("questions_edit")
        for url in (topic_list, group_list, change, group_change):
            self.assertEqual(self.client.get(url).status_code, 403)

        self.grant("topics_view")
        for url in (topic_list, group_list, change, group_change):
            self.assertEqual(self.client.get(url).status_code, 200)
        for url in (create, change, group_change, delete):
            self.assertEqual(self.client.post(url, payload).status_code, 403)

        self.grant("topics_add", "topics_edit")
        self.assertEqual(self.client.post(create, {**payload, "slug": "parking"}).status_code, 302)
        self.assertTrue(Topic.objects.filter(slug="parking", group=group).exists())
        self.assertEqual(self.client.post(change, payload).status_code, 302)
        topic.refresh_from_db()
        self.assertEqual(topic.nomi_uzb, "Burilishlar")
        self.assertEqual(self.client.post(delete, {"post": "yes"}).status_code, 403)

        self.grant("topics_delete")
        self.assertEqual(self.client.post(delete, {"post": "yes"}).status_code, 302)
        self.assertFalse(Topic.objects.filter(pk=topic.pk).exists())

    def test_view_only_teacher_cannot_add_edit_or_block(self):
        self.grant("students_view")
        self.assertEqual(self.client.get(reverse("students:list")).status_code, 200)
        self.assertRedirects(self.client.get(reverse("students:create")), reverse("admin:index"), fetch_redirect_response=False)
        self.client.post(reverse("students:toggle", args=[self.my_student.pk]))
        self.my_student.refresh_from_db()
        self.assertFalse(self.my_student.is_blocked)
        self.client.post(reverse("students:archive", args=[self.my_student.pk]))
        self.my_student.refresh_from_db()
        self.assertIsNone(self.my_student.archived_at)

    def test_section_off_hides_sidebar_and_refuses_url(self):
        self.grant("students_view")
        page = self.client.get(reverse("admin:index")).content.decode()
        self.assertIn(reverse("students:list"), page)
        for hidden in ("groups:list", "assignments:list", "monitoring:overview", "express:list", "news_admin:list"):
            self.assertNotIn(f'href="{reverse(hidden)}"', page, hidden)
        self.assertEqual(self.client.get(reverse("monitoring:overview")).status_code, 302)
        self.assertEqual(self.client.get(reverse("news_admin:list")).status_code, 302)

    def test_granted_actions_work(self):
        self.grant("students_access", "students_archive", "news_manage")
        self.client.post(reverse("students:toggle", args=[self.my_student.pk]))
        self.my_student.refresh_from_db()
        self.assertTrue(self.my_student.is_blocked)
        self.assertEqual(self.client.get(reverse("news_admin:list")).status_code, 200)

    def test_own_scope_never_reaches_other_teachers_students(self):
        self.grant("students_view", "students_access")
        self.assertNotContains(self.client.get(reverse("students:list")), "901112244")
        self.assertEqual(self.client.post(reverse("students:toggle", args=[self.their_student.pk])).status_code, 404)

    def test_all_scope_sees_every_student(self):
        self.grant("students_view", scope="all")
        self.assertContains(self.client.get(reverse("students:list")), "+998 90-111-22-44")

    def test_teacher_group_is_their_own_and_members_stay_in_reach(self):
        self.grant("groups_manage", "groups_members")
        self.client.post(reverse("groups:create"), {"name": "77", "category": "B", "branch": self.branch.pk, "teacher": self.other_teacher.pk})
        self.assertEqual(StudyGroup.objects.get(name="77").teacher, self.teacher)
        self.client.post(reverse("groups:add_students", args=[self.mine.pk]), {"students": [self.loose.pk, self.their_student.pk]})
        self.loose.refresh_from_db(); self.their_student.refresh_from_db()
        self.assertEqual(self.loose.group, self.mine)
        self.assertEqual(self.their_student.group, self.theirs)

    def test_teacher_cannot_open_teacher_management(self):
        self.grant(*teacher_access.ALL, scope="all")
        self.assertEqual(self.client.get(reverse("teachers:list")).status_code, 302)


class TeacherFormTests(TeacherAccessFixture):
    def payload(self, **extra):
        data = {"first_name": "Vali", "last_name": "Karimov", "username": "vali", "phone": "", "password": "secret77",
                "scope": "own", "permissions": ["students_add", "groups_view"], "groups": [self.theirs.pk]}
        data.update(extra)
        return data

    def test_admin_creates_teacher_with_login_permissions_and_groups(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("teachers:create"), self.payload())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "vali")
        teacher = User.objects.get(username="vali")
        self.assertTrue(teacher.is_staff and teacher.must_change_password and teacher.check_password("secret77"))
        self.assertEqual(teacher.teacher_access.permissions, ["students_view", "students_add", "groups_view"])
        self.assertEqual(teacher.teacher_access.updated_by, self.owner)
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.teacher, teacher)

    def test_editing_unticks_groups_and_changes_scope(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("teachers:edit", args=[self.teacher.pk]), self.payload(
            username="t1", password="", groups=[], scope="all", permissions=["monitoring_view"]))
        self.mine.refresh_from_db()
        self.assertIsNone(self.mine.teacher)
        access = TeacherAccess.objects.get(user=self.teacher)
        self.assertEqual((access.scope, access.permissions), ("all", ["monitoring_view"]))

    def test_owner_can_grant_and_revoke_question_and_topic_access(self):
        self.client.force_login(self.owner)
        url = reverse("teachers:edit", args=[self.teacher.pk])
        self.assertContains(self.client.get(url), 'value="questions_edit"')
        self.assertContains(self.client.get(url), 'value="topics_edit"')
        for chosen, effective in (
            (["questions_add", "questions_edit", "topics_edit"],
             ["questions_view", "questions_add", "questions_edit", "topics_view", "topics_edit"]),
            ([], []),
        ):
            self.assertRedirects(self.client.post(url, self.payload(
                username="t1", password="", permissions=chosen)), reverse("teachers:list"))
            self.assertEqual(TeacherAccess.objects.get(user=self.teacher).permissions, effective)

    def test_duplicate_login_is_refused(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("teachers:create"), self.payload(username="T1"))
        self.assertContains(response, "Bu login band")

    def test_list_shows_login_and_permission_summary(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("teachers:list")), "ruxsat")
