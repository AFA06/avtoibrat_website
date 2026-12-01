"""The school panel keeps its working sections and retires the old admin UI."""
import re

from django.test import TestCase
from django.urls import reverse

from .models import Branch, ConsultRequest, ContactMessage, Topic, TopicGroup, User


class AdminPanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(username="owner", password="x")
        cls.teacher = User.objects.create_user(username="teacher", is_staff=True, unlimited=True)

    def setUp(self):
        self.client.force_login(self.owner)

    def sidebar_links(self, response):
        self.assertEqual(response.status_code, 200)
        sidebar = response.content.decode().split('id="jazzy-sidebar">', 1)[1].split("</aside>", 1)[0]
        self.assertNotIn("nav-header", sidebar)
        return re.findall(r'<a href="([^"]+)" class="nav-link', sidebar)

    def test_admin_has_only_the_school_sections_on_every_list_page(self):
        sections = (
            "admin:index", "students:list", "groups:list", "express:list", "assignments:list",
            "questions:list", "lectures:list", "signs:list", "monitoring:overview", "teachers:list", "admin_leaderboard",
        )
        # The owner also edits the public site (Sayt kontenti) and downloads backups (Zaxira nusxa).
        expected = [reverse(name) for name in sections] + [reverse("website:overview"), reverse("backup:index")]
        for url in expected[:-2]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(self.sidebar_links(response), expected)
                self.assertContains(response, 'class="nav-link active"', count=1)

    def test_teacher_navigation_keeps_only_their_available_sections(self):
        self.client.force_login(self.teacher)
        sections = ("admin:index", "students:list", "groups:list", "assignments:list", "monitoring:overview", "admin_leaderboard")
        expected = [reverse(name) for name in sections]
        for url in expected:
            with self.subTest(url=url):
                self.assertEqual(self.sidebar_links(self.client.get(url)), expected)
        for name in ("express:list", "questions:list", "signs:list", "lectures:list"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_retired_pages_cannot_be_opened_or_used_to_delete_data(self):
        for model in (
            "question", "testcategory", "testtype", "testsession", "useranswer", "savedquestion",
            "similargroup", "story", "consultrequest", "schoolprofile", "course",
            "faq", "contactmessage", "contactperson", "roadsigncategory", "roadsign",
            "pdfmaterial", "studygroup", "loginlock",
        ):
            with self.subTest(model=model):
                self.assertEqual(self.client.get(f"/admin/avto/{model}/").status_code, 404)
                self.assertEqual(self.client.post(f"/admin/avto/{model}/1/delete/").status_code, 404)
        self.assertEqual(self.client.get("/admin/auth/group/").status_code, 404)

    def test_site_content_pages_are_for_the_owner_only(self):
        # Team members and testimonials came back as part of the owner's website editor.
        for model in ("teammember", "testimonial"):
            self.assertEqual(self.client.get(f"/admin/avto/{model}/").status_code, 200)
        self.client.force_login(self.teacher)
        for model in ("teammember", "testimonial"):
            self.assertNotEqual(self.client.get(f"/admin/avto/{model}/").status_code, 200)
        self.assertNotEqual(self.client.get(reverse("website:overview")).status_code, 200)

    def test_dashboard_has_no_contact_inbox_or_global_contact_search(self):
        message = ContactMessage.objects.create(name="Old inbox", phone="901234567", subject="Hello", message="Test")
        consult = ConsultRequest.objects.create(first_name="Old consult", phone="901234567")
        for user in (self.owner, self.teacher):
            self.client.force_login(user)
            response = self.client.get(reverse("admin:index"))
            for text in ("Old inbox", "Old consult", "Yangi murojaatlar", "Sahifa boshqaruvi", "search_form"):
                self.assertNotContains(response, text)
        self.assertTrue(ContactMessage.objects.filter(pk=message.pk).exists())
        self.assertTrue(ConsultRequest.objects.filter(pk=consult.pk).exists())

    def test_group_and_question_forms_keep_their_branch_and_topic_helpers(self):
        branch_url = reverse("admin:avto_branch_add")
        topic_url = reverse("admin:avto_topic_add")
        self.assertContains(self.client.get(reverse("groups:create")), f'href="{branch_url}"')
        self.assertContains(self.client.get(reverse("questions:create")), f'href="{topic_url}"')
        self.assertEqual(self.client.get(branch_url).status_code, 200)
        self.assertEqual(self.client.get(topic_url).status_code, 200)
        self.assertEqual(self.client.post(branch_url, {"school_name": "Avto", "name": "New branch"}).status_code, 302)
        self.assertTrue(Branch.objects.filter(school_name="Avto", name="New branch").exists())
        group_url = reverse("admin:avto_topicgroup_add")
        self.assertEqual(self.client.post(group_url, {
            "nomi_uzb": "New section", "nomi_uz_kr": "", "nomi_rus": "", "tartib": 1,
            "slug": "new-section", "icon": "ti-book",
            "topics-TOTAL_FORMS": "0", "topics-INITIAL_FORMS": "0",
            "topics-MIN_NUM_FORMS": "0", "topics-MAX_NUM_FORMS": "1000",
        }).status_code, 302)
        section = TopicGroup.objects.get(slug="new-section")
        self.assertEqual(self.client.post(topic_url, {
            "nomi_uzb": "New topic", "nomi_uz_kr": "", "nomi_rus": "", "tartib": 1,
            "group": section.pk, "slug": "new-topic", "aktiv": "on",
        }).status_code, 302)
        self.assertContains(self.client.get(reverse("questions:create")), "New topic")
        self.assertTrue(Topic.objects.filter(slug="new-topic", group=section).exists())


class AdminRecentResultsTests(TestCase):
    def test_real_exam_shows_as_real_exam_not_as_a_bilet(self):
        from django.utils import timezone
        from .models import Question, TestCategory, TestSession, TestType
        owner = User.objects.create_superuser(username="owner2", password="x")
        student = User.objects.create_user(username="s9", first_name="Sardor", unlimited=True)
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        bilet = TestCategory.objects.create(nomi="Bilet 18")
        q = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb="q")
        TestSession.objects.create(user=student, category=bilet, test_kind="real", started_at=timezone.now(),
                                   finished_at=timezone.now(), question_order=[q.pk] * 20)
        self.client.force_login(owner)
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "Real imtihon · 20 ta savol")
        self.assertNotContains(response, '<td class="sd-muted">Bilet 18</td>')


class RefreshBiletPicturesTests(TestCase):
    def test_replaces_only_the_picture_and_keeps_the_text(self):
        import shutil, tempfile
        from django.core.files.base import ContentFile
        from django.core.management import call_command
        from django.test import override_settings
        from .management.commands.import_bilets import IMAGE_DIR
        from .models import Question, TestCategory, TestType
        media = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=media):
                kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
                q = Question.objects.create(test_turi=kind, kategoriya=TestCategory.objects.create(nomi="Bilet 1"),
                                            matn_uzb="Teacher edited text")
                from .db_storage import save_bundled
                save_bundled(q.rasm, "bilet-1-1.webp", b"old")
                call_command("refresh_bilet_pictures", stdout=open("/dev/null", "w"))
                q.refresh_from_db()
                self.assertEqual(q.rasm.read(), (IMAGE_DIR / "1-1.webp").read_bytes())
                self.assertEqual(q.matn_uzb, "Teacher edited text")
        finally:
            shutil.rmtree(media, ignore_errors=True)
