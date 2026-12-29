from django.test import TestCase
from django.urls import reverse

from . import marathon, teacher_access, topic_tests
from .models import Answer, Question, SavedQuestion, TeacherAccess, TestCategory, TestSession, TestType, Topic, TopicGroup, User, UserAnswer


class QuestionAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.teacher = User.objects.create_user(username="t", password="x", is_staff=True, is_superuser=True)
        cls.student = User.objects.create_user(username="s", password="x", unlimited=True)
        cls.bilet = TestCategory.objects.create(nomi="Bilet 3", tartib=3)
        cls.other_bilet = TestCategory.objects.create(nomi="Bilet 4", tartib=4)
        group = TopicGroup.objects.create(slug="g", nomi_uzb="Guruh")
        cls.topic = Topic.objects.create(group=group, slug="a", nomi_uzb="Mavzu A")
        cls.second = Topic.objects.create(group=group, slug="b", nomi_uzb="Mavzu B", tartib=2)
        cls.kind = TestType.objects.create(nomi="Bilet", vaqt_daqiqa=25, savollar_soni=20)
        cls.question = Question.objects.create(
            test_turi=cls.kind, kategoriya=cls.bilet, mavzu=cls.topic,
            matn_uzb="Birinchi savol", matn_uz_kr="Биринчи савол", matn_rus="Первый вопрос",
        )
        cls.answers = [
            Answer.objects.create(question=cls.question, matn_uzb=f"A{i}", matn_uz_kr=f"К{i}", togri=i == 1) for i in (1, 2)
        ] + [Answer.objects.create(question=cls.question, matn_rus=f"Р{i}", togri=i == 2) for i in (1, 2)]

    def setUp(self):
        self.client.force_login(self.teacher)

    def posted(self, **over):
        data = {
            "kategoriya": self.bilet.pk, "mavzu": self.topic.pk,
            "matn_uzb": "Yangi savol", "matn_uz_kr": "Янги савол", "matn_rus": "Новый вопрос",
            "uz_id": ["", "", "", ""], "uz_uz": ["Bir", "Ikki", "", ""], "uz_kr": ["Бир", "Икки", "", ""], "uz_correct": "1",
            "ru_id": ["", "", "", ""], "ru_ru": ["Раз", "Два", "", ""], "ru_correct": "0",
        }
        data.update(over)
        return data

    def test_students_cannot_open_it(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("questions:list")).status_code, 302)

    def test_teacher_question_permissions_control_forms_and_mutations(self):
        teacher = User.objects.create_user(username="staff-editor", is_staff=True, unlimited=True)
        access = TeacherAccess.objects.create(user=teacher, permissions=["questions_view"])
        self.client.force_login(teacher)
        pk = self.question.pk
        listing = reverse("questions:list")
        create = reverse("questions:create")
        edit = reverse("questions:edit", args=[pk])
        archive = reverse("questions:archive", args=[pk])
        restore = reverse("questions:restore", args=[pk])

        response = self.client.get(listing)
        self.assertContains(response, "Birinchi savol")
        for url in (create, edit, reverse("questions:picture", args=[pk])):
            self.assertNotContains(response, f'"{url}"')
        for url in (create, edit, archive, restore, reverse("questions:picture", args=[pk]),
                    reverse("questions:audio_delete", args=[pk, "uz"])):
            self.assertEqual(self.client.post(url, self.posted()).status_code, 403, url)
        self.assertEqual(self.client.get(reverse("questions:audio", args=[pk, "uz"])).status_code, 403)

        access.permissions = teacher_access.normalize(["questions_add", "questions_edit"])
        access.save(update_fields=["permissions"])
        self.assertRedirects(self.client.post(create, self.posted()), f"{listing}?bilet={self.bilet.pk}")
        response = self.client.get(edit)
        self.assertNotContains(response, reverse("admin:avto_topic_add"))
        self.assertNotContains(response, archive)
        self.assertRedirects(self.client.post(edit, self.posted(matn_uzb="Tahrirlangan savol")), f"{listing}?bilet={self.bilet.pk}")
        self.question.refresh_from_db()
        self.assertEqual(self.question.matn_uzb, "Tahrirlangan savol")
        self.assertEqual(self.client.post(archive).status_code, 403)

        access.permissions = teacher_access.normalize(["questions_archive"])
        access.save(update_fields=["permissions"])
        self.assertContains(self.client.get(listing), archive)
        self.assertRedirects(self.client.post(archive), listing)
        self.question.refresh_from_db()
        self.assertTrue(self.question.is_archived)
        self.assertRedirects(self.client.post(restore), listing)

    def test_search_by_text_bilet_topic_and_number(self):
        second = Question.objects.create(
            test_turi=self.kind, kategoriya=self.bilet, mavzu=self.second, matn_uzb="Ikkinchi", matn_uz_kr="x", matn_rus="y",
        )
        second.extra_topics.add(self.topic)
        url = reverse("questions:list")
        ids = lambda **q: {x.pk for x in self.client.get(url, q).context["page"]}
        self.assertEqual(ids(q="Ikkinchi"), {second.pk})
        self.assertEqual(ids(q="3-2"), {second.pk})
        self.assertEqual(ids(q="3-1"), {self.question.pk})
        self.assertEqual(ids(topic=self.topic.pk), {self.question.pk, second.pk})  # extra topic counts
        self.assertEqual(ids(topic=self.second.pk), {second.pk})
        self.assertEqual(ids(bilet=self.other_bilet.pk), set())

    def test_search_finds_answers_and_marks_the_query(self):
        url = reverse("questions:list")
        response = self.client.get(url, {"q": "a2"})  # an answer text, any case
        self.assertEqual([q.pk for q in response.context["page"]], [self.question.pk])  # once, not per answer
        self.assertContains(response, "<mark>A2</mark>", html=False)
        self.assertNotContains(response, "<mark>A1</mark>", html=False)
        response = self.client.get(url, {"q": "первый"})  # Cyrillic, other case: found in the Russian text, shown
        self.assertContains(response, "<mark>Первый</mark> вопрос", html=False)
        response = self.client.get(url, {"q": "<b>"})
        self.assertEqual(list(response.context["page"]), [])
        self.assertNotContains(response, "<mark><b>", html=False)

    def test_highlight_escapes_and_trims_long_texts(self):
        from .templatetags.search_extras import highlight
        self.assertEqual(highlight("a <b> A", "a"), "<mark>a</mark> &lt;b&gt; <mark>A</mark>")
        self.assertEqual(highlight("x<y", ""), "x&lt;y")
        long = "s" * 300 + " kalit " + "e" * 300
        cut = highlight(long, "kalit")
        self.assertIn("<mark>kalit</mark>", cut)
        self.assertTrue(cut.startswith("…") and cut.endswith("…"))

    def test_adding_a_question_with_two_topics(self):
        response = self.client.post(reverse("questions:create"), self.posted(extra_topics=[self.second.pk]))
        self.assertRedirects(response, f"{reverse('questions:list')}?bilet={self.bilet.pk}")
        question = Question.objects.get(matn_uzb="Yangi savol")
        self.assertEqual(question.mavzu, self.topic)
        self.assertEqual(list(question.extra_topics.all()), [self.second])
        rows = list(question.javoblar.values_list("matn_uzb", "matn_uz_kr", "matn_rus", "togri"))
        self.assertEqual(rows, [
            ("Bir", "Бир", "", False), ("Ikki", "Икки", "", True), ("", "", "Раз", True), ("", "", "Два", False),
        ])
        self.assertEqual([a.pk for a in question.answers_for("ru")], [a.pk for a in question.javoblar.all()[2:]])

    def test_the_topic_test_includes_questions_of_an_extra_topic(self):
        self.question.extra_topics.add(self.second)
        self.assertIn(self.question, topic_tests.question_pool(self.second))
        self.assertEqual(topic_tests.question_pool(self.second).count(), 1)

    def test_a_question_needs_a_topic_and_one_correct_answer(self):
        response = self.client.post(reverse("questions:create"), self.posted(mavzu="", uz_correct=""))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(matn_uzb="Yangi savol").exists())
        self.assertContains(response, "to‘g‘ri javobni belgilang")

    def test_editing_keeps_the_answer_rows_and_their_order(self):
        uz_ids = [str(self.answers[0].pk), str(self.answers[1].pk), "", ""]
        ru_ids = [str(self.answers[2].pk), str(self.answers[3].pk), "", ""]
        data = self.posted(
            matn_uzb="O‘zgargan", uz_id=uz_ids, uz_uz=["A1", "A2 yangi", "", ""], uz_kr=["К1", "К2", "", ""],
            ru_id=ru_ids, ru_ru=["Р1", "Р2", "", ""], ru_correct="1",
        )
        self.client.post(reverse("questions:edit", args=[self.question.pk]), data)
        self.question.refresh_from_db()
        self.assertEqual(self.question.matn_uzb, "O‘zgargan")
        self.assertEqual([a.pk for a in self.question.javoblar.all()], [a.pk for a in self.answers])
        self.answers[1].refresh_from_db()
        self.assertEqual(self.answers[1].matn_uzb, "A2 yangi")

    def test_edit_page_opens_when_a_built_in_similar_set_exists(self):
        from .models import SimilarGroup
        group = SimilarGroup.objects.create(collection="signs", signature="regression-signs")
        group.questions.add(self.question)
        self.assertIsInstance(str(group), str)
        response = self.client.get(reverse("questions:edit", args=[self.question.pk]))
        self.assertEqual(response.status_code, 200)

    def test_the_form_lists_answers_in_stored_order(self):
        response = self.client.get(reverse("questions:edit", args=[self.question.pk]))
        self.assertEqual([r["uz"] for r in response.context["uz_rows"][:2]], ["A1", "A2"])
        self.assertEqual([r["ru"] for r in response.context["ru_rows"][:2]], ["Р1", "Р2"])

    def test_archive_excludes_question_from_new_tests_and_keeps_old_answers(self):
        session = TestSession.objects.create(
            user=self.student, category=self.bilet, test_kind="shablon", question_order=[self.question.pk],
        )
        answer = UserAnswer.objects.create(session=session, question=self.question, selected_answer=self.answers[0])
        SavedQuestion.objects.create(user=self.student, question=self.question)
        self.client.post(reverse("questions:archive", args=[self.question.pk]))
        self.question.refresh_from_db()
        self.assertTrue(self.question.is_archived)
        self.assertTrue(UserAnswer.objects.filter(pk=answer.pk).exists())
        self.assertFalse(topic_tests.question_pool(self.topic).exists())
        self.assertFalse(marathon.question_pool().filter(pk=self.question.pk).exists())
        self.assertEqual(self.client.post(f"/admin/avto/question/{self.question.pk}/delete/").status_code, 404)
        self.client.force_login(self.student)
        self.assertRedirects(self.client.get(reverse("start_saqlangan_test")), reverse("saqlangan"))
        self.client.force_login(self.teacher)
        self.client.post(reverse("questions:restore", args=[self.question.pk]))
        self.assertTrue(topic_tests.question_pool(self.topic).filter(pk=self.question.pk).exists())


class QuestionPictureTests(TestCase):
    def setUp(self):
        teacher = User.objects.create_user(username="t", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(teacher)
        kind = TestType.objects.create(nomi="Bilet", vaqt_daqiqa=25, savollar_soni=20)
        self.question = Question.objects.create(
            test_turi=kind, kategoriya=TestCategory.objects.create(nomi="Bilet 1"),
            matn_uzb="Savol", matn_uz_kr="Савол", matn_rus="Вопрос",
        )
        self.answer = Answer.objects.create(question=self.question, matn_uzb="A", togri=True)
        self.url = reverse("questions:picture", args=[self.question.pk])

    def png(self, size):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        buffer = BytesIO()
        Image.new("RGB", size, "#3366cc").save(buffer, "PNG")
        return SimpleUploadedFile("pic.png", buffer.getvalue(), content_type="image/png")

    def test_only_the_picture_changes_and_is_scaled_to_the_exam_size(self):
        import tempfile
        from PIL import Image
        with self.settings(MEDIA_ROOT=tempfile.mkdtemp()):
            response = self.client.post(self.url, {"rasm": self.png((1672, 941))})
            self.assertRedirects(response, reverse("questions:list"))
            self.question.refresh_from_db()
            self.assertEqual(Image.open(self.question.rasm).size, (945, 530))
        self.assertEqual(self.question.matn_uzb, "Savol")
        self.assertEqual(self.question.javoblar.count(), 1)

    def test_a_wrong_shaped_picture_is_refused_with_a_message(self):
        response = self.client.post(self.url, {"rasm": self.png((800, 800))}, follow=True)
        self.assertContains(response, "16:9")
        self.question.refresh_from_db()
        self.assertFalse(self.question.rasm)


class GuideInPanelTests(TestCase):
    def test_a_student_reads_the_guide_inside_the_panel(self):
        student = User.objects.create_user(username="s", password="x", unlimited=True)
        self.client.force_login(student)
        html = self.client.get(reverse("guide")).content.decode()
        self.assertIn('id="lg-back"', html)
        self.assertIn(reverse("real_imtihon"), html)  # the panel sidebar is there

    def test_visitors_get_the_public_page(self):
        html = self.client.get(reverse("guide")).content.decode()
        self.assertNotIn('id="lg-back"', html)
