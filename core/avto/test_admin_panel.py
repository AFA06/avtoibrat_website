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
            "questions:list", "admin:avto_topic_changelist", "admin:avto_topicgroup_changelist",
            "lectures:list", "signs:list", "monitoring:overview", "teachers:list", "admin_leaderboard",
        )
        # The owner also posts news (Yangiliklar), edits the public site (Sayt kontenti), sees locked logins (Xavfsizlik) and downloads backups (Zaxira nusxa).
        expected = [reverse(name) for name in sections] + [reverse("news_admin:list"), reverse("exam_dates:list"), reverse("website:overview"), reverse("security:index"), reverse("backup:index")]
        for url in expected[:-2]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(self.sidebar_links(response), expected)
                self.assertContains(response, 'class="nav-link active"', count=1)

    def test_teacher_navigation_keeps_only_their_available_sections(self):
        self.client.force_login(self.teacher)
        sections = ("admin:index", "students:list", "groups:list", "assignments:list",
                    "monitoring:overview", "admin_leaderboard")
        expected = [reverse(name) for name in sections]
        for url in expected:
            with self.subTest(url=url):
                self.assertEqual(self.sidebar_links(self.client.get(url)), expected)
        # Express is a permission the admin can switch on; it is off for a standard teacher.
        self.assertRedirects(self.client.get(reverse("express:list")), reverse("admin:index"), fetch_redirect_response=False)
        for name in ("questions:list", "signs:list", "lectures:list"):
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


class DashboardProofTests(TestCase):
    """Every stat card on the dashboard opens the list of students / tests behind its number."""

    @classmethod
    def setUpTestData(cls):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Question, TestCategory, TestSession, TestType, UserAnswer
        now = timezone.now()
        cls.owner = User.objects.create_superuser(username="boss", password="x")
        cls.active = User.objects.create_user(username="a1", first_name="Aziz", last_name="Faol", phone="901112233",
                                              account_started_at=now - timedelta(days=30), account_expires_at=now + timedelta(days=60))
        cls.expiring = User.objects.create_user(username="e1", first_name="Elyor", last_name="Tugaydi", phone="901112244",
                                                account_started_at=now - timedelta(days=30), account_expires_at=now + timedelta(days=3, hours=2))
        cls.expired = User.objects.create_user(username="x1", first_name="Xurshid", last_name="Tugagan", phone="901112255",
                                               account_started_at=now - timedelta(days=60), account_expires_at=now - timedelta(days=5))
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        bilet = TestCategory.objects.create(nomi="Bilet 7")
        questions = [Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb=f"q{i}") for i in range(20)]
        order = [q.pk for q in questions]
        cls.passed = TestSession.objects.create(user=cls.active, category=bilet, test_kind="real", source="bilet",
                                                started_at=now, finished_at=now, question_order=order)
        cls.failed = TestSession.objects.create(user=cls.expiring, category=bilet, test_kind="real", source="bilet",
                                                started_at=now - timedelta(days=2), finished_at=now - timedelta(days=2), question_order=order)
        for i, q in enumerate(questions):
            UserAnswer.objects.create(session=cls.passed, question=q, is_correct=i != 0)       # 19/20 → passed
            UserAnswer.objects.create(session=cls.failed, question=q, is_correct=i >= 5)       # 15/20 → failed

    def setUp(self):
        self.client.force_login(self.owner)
        self.html = self.client.get(reverse("admin:index")).content.decode()

    def body(self, key):
        return self.html.split(f'data-body="{key}"', 1)[1].split('class="dp-body"', 1)[0]

    def test_every_card_is_a_button_that_opens_its_list(self):
        for key in ("all", "active", "expiring", "expired", "tests", "today", "real", "accuracy"):
            self.assertIn(f'data-proof="{key}"', self.html)
            self.assertIn(f'data-body="{key}"', self.html)

    def test_account_lists_name_exactly_the_counted_students(self):
        self.assertIn("Aziz Faol", self.body("active"))
        self.assertIn("Elyor Tugaydi", self.body("active"))
        self.assertNotIn("Xurshid", self.body("active"))
        self.assertIn("Elyor Tugaydi", self.body("expiring"))
        self.assertNotIn("Aziz", self.body("expiring"))
        self.assertIn("3 kun", self.body("expiring"))
        self.assertIn("Xurshid Tugagan", self.body("expired"))
        self.assertIn("5 kun oldin", self.body("expired"))
        self.assertNotIn("Aziz", self.body("expired"))
        for name in ("Aziz Faol", "Elyor Tugaydi", "Xurshid Tugagan"):
            self.assertIn(name, self.body("all"))

    def test_test_lists_show_who_solved_what_with_score_and_proof_link(self):
        today = self.body("today")
        self.assertIn("Aziz Faol", today)
        self.assertNotIn("Elyor", today)
        self.assertIn(reverse("monitoring:session", args=[self.passed.pk]), today)
        real = self.body("real")
        self.assertIn("Topshirdi", real)
        self.assertIn("Yiqildi", real)
        self.assertIn("1 topshirdi", self.html)
        self.assertIn("1 yiqildi", self.html)
        self.assertIn(reverse("monitoring:session", args=[self.failed.pk]), self.body("tests"))

    def test_accuracy_breakdown_adds_up_to_the_headline_share(self):
        acc = self.body("accuracy")
        self.assertIn("95%", acc)   # Aziz 19/20
        self.assertIn("75%", acc)   # Elyor 15/20
        self.assertIn("<b>40</b>", acc)
        self.assertIn("<b>34</b>", acc)
        self.assertIn("<b>85%</b>", acc)

    def test_recent_test_limit_preserves_scores_and_unlimited_results(self):
        from .admin_dashboard import _test_rows
        from .models import TestSession
        sessions = TestSession.objects.filter(user__in=[self.active, self.expiring])
        rows = _test_rows(sessions, limit=1)
        self.assertEqual([(s.pk, s.correct, s.wrong, s.result) for s in rows],
                         [(self.passed.pk, 19, 1, "passed")])
        self.assertEqual([s.pk for s in _test_rows(sessions, limit=None)],
                         [self.passed.pk, self.failed.pk])


class ActiveAccountPeriodTests(TestCase):
    """«Faol akkauntlar» splits students per period: answered questions / only signed in / nothing."""

    def test_periods_cover_the_right_days(self):
        from datetime import date
        from .admin_dashboard import activity_periods
        p = activity_periods(date(2026, 12, 3))  # a Thursday
        self.assertEqual(p["today"][1:], (date(2026, 12, 3), date(2026, 12, 3)))
        self.assertEqual(p["yesterday"][1:], (date(2026, 12, 2), date(2026, 12, 2)))
        self.assertEqual(p["d3"][1:], (date(2026, 12, 1), date(2026, 12, 3)))
        self.assertEqual(p["d7"][1:], (date(2026, 11, 27), date(2026, 12, 3)))
        self.assertEqual(p["week"][1:], (date(2026, 11, 30), date(2026, 12, 3)))
        self.assertEqual(p["lastweek"][1:], (date(2026, 11, 23), date(2026, 11, 29)))

    def test_login_alone_is_not_solving_and_answers_are_counted_on_their_own_day(self):
        import json
        from datetime import timedelta
        from django.utils import timezone
        from .admin_dashboard import _period_activity
        from .models import Answer, LoginEvent, Question, TestCategory, TestSession, TestType, UserAnswer
        now = timezone.now()
        solver = User.objects.create_user(username="sv", unlimited=True)
        visitor = User.objects.create_user(username="vs", unlimited=True)
        idle = User.objects.create_user(username="id", unlimited=True)
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        bilet = TestCategory.objects.create(nomi="Bilet 1")
        q1 = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb="q1")
        q2 = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb="q2")
        a1 = Answer.objects.create(question=q1, matn_uzb="a", togri=True)
        a2 = Answer.objects.create(question=q2, matn_uzb="b", togri=False)
        session = TestSession.objects.create(user=solver, category=bilet, test_kind="shablon", started_at=now, finished_at=now)
        UserAnswer.objects.create(session=session, question=q1, selected_answer=a1, is_correct=True, answered_at=now)
        UserAnswer.objects.create(session=session, question=q2, selected_answer=a2, is_correct=False, answered_at=now)
        LoginEvent.objects.create(user=visitor, at=now - timedelta(days=1))

        students = [solver, visitor, idle]
        _period_activity(students, timezone.localdate())
        s, v, i = (json.loads(u.activity_json) for u in students)
        self.assertEqual(s["today"], [2, 1, 1, 0])
        self.assertEqual(v["today"], [0, 0, 0, 0])
        self.assertEqual(v["yesterday"], [0, 0, 0, 1])
        self.assertEqual(v["d3"][3], 1)
        self.assertEqual(i["d7"], [0, 0, 0, 0])
        self.assertEqual(solver.last_answer, now)
        self.assertIsNone(idle.last_seen)


    def test_daily_totals_keep_local_midnight_legacy_answers_and_student_scope(self):
        import json
        from datetime import date, datetime, timezone as dt_timezone
        from django.utils import timezone
        from .admin_dashboard import _activity_chart, _period_activity
        from .models import Answer, LoginEvent, Question, TestCategory, TestSession, TestType, UserAnswer

        student = User.objects.create_user(username="daily", unlimited=True)
        other = User.objects.create_user(username="outside", unlimited=True)
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        bilet = TestCategory.objects.create(nomi="Bilet 1")
        before = datetime(2026, 7, 5, 18, 50, tzinfo=dt_timezone.utc)
        after = datetime(2026, 7, 5, 19, 10, tzinfo=dt_timezone.utc)
        session = TestSession.objects.create(user=student, category=bilet, started_at=before,
                                             finished_at=after, cleared_at=after)
        for index, moment in enumerate((None, after, after)):
            question = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb=str(index))
            answer = Answer.objects.create(question=question, matn_uzb="a", togri=True)
            UserAnswer.objects.create(session=session, question=question, selected_answer=answer,
                                      is_correct=index != 2, answered_at=moment)
        question = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb="unanswered")
        UserAnswer.objects.create(session=session, question=question, is_correct=False, answered_at=after)
        TestSession.objects.create(user=student, category=bilet, started_at=before, finished_at=before)
        TestSession.objects.create(user=other, category=bilet, started_at=before, finished_at=after)
        LoginEvent.objects.create(user=student, at=after)
        LoginEvent.objects.create(user=student, at=after)
        LoginEvent.objects.create(user=other, at=after)

        with timezone.override("Asia/Tashkent"):
            _period_activity([student], date(2026, 7, 6))
            activity = json.loads(student.activity_json)
            chart = _activity_chart(date(2026, 7, 6), TestSession.objects.filter(user=student))
        self.assertEqual(activity["today"], [2, 1, 1, 2])
        self.assertEqual(activity["yesterday"], [1, 1, 1, 0])
        self.assertEqual(activity["d3"], [3, 2, 2, 2])
        self.assertEqual(student.last_answer, after)
        self.assertEqual(student.last_seen, after)
        self.assertEqual([row["count"] for row in chart], [0, 0, 0, 0, 0, 1, 1])


class JoinedStudentsTests(TestCase):
    """«Bugun qo‘shildi»: who joined, when, who added them, and whether they have signed in."""

    def test_today_card_lists_new_students_with_who_added_them(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import LoginEvent
        owner = User.objects.create_superuser(username="boss", first_name="Bosh", last_name="Admin", password="x")
        self.client.force_login(owner)
        self.client.post(reverse("students:create"), {
            "first_name": "Yangi", "last_name": "Talaba", "phone": "90-555-44-33", "group_language": "uz",
            "device_limit": 3,
        })
        new = User.objects.get(first_name="Yangi")
        self.assertEqual(new.created_by, owner)
        old = User.objects.create_user(username="old", first_name="Eski", unlimited=True)
        User.objects.filter(pk=old.pk).update(date_joined=timezone.now() - timedelta(days=40))
        seen = User.objects.create_user(username="seen", first_name="Kirgan", unlimited=True)
        LoginEvent.objects.create(user=seen)

        html = self.client.get(reverse("admin:index")).content.decode()
        body = html.split('data-body="joined"', 1)[1].split('class="dp-body"', 1)[0]
        self.assertIn("Yangi Talaba", body)
        self.assertIn("Bosh Admin", body)
        self.assertIn(">Siz<", body)
        self.assertIn("Hali kirmagan", body)
        self.assertIn("Kirgan", body)
        self.assertNotIn("Eski", body)
        self.assertIn('data-proof="joined"', html)
        self.assertRegex(html, r"Bugun qo‘shildi</span><b>2</b>")
