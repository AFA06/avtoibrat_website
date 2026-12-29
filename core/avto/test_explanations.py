import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Answer, Question, TestCategory, TestSession, TestType, User, UserAnswer

PRIVATE = tempfile.mkdtemp()


@override_settings(PRIVATE_MEDIA_ROOT=PRIVATE)
class VoiceExplanationTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(PRIVATE, ignore_errors=True)

    def setUp(self):
        self.student = User.objects.create_user(username="s", password="x", unlimited=True)
        self.russian = User.objects.create_user(username="r", password="x", unlimited=True, group_language="ru")
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        self.category = TestCategory.objects.create(nomi="Bilet 1")
        self.question = Question.objects.create(
            test_turi=kind, kategoriya=self.category, matn_uzb="q", matn_uz_kr="q", matn_rus="q",
            audio_uzb=SimpleUploadedFile("uz.mp3", b"0123456789"),
        )
        self.right = Answer.objects.create(question=self.question, matn_uzb="a", togri=True)
        self.wrong = Answer.objects.create(question=self.question, matn_uzb="b")
        self.url = reverse("question_explanation", args=[self.question.pk])

    def answer(self, user, correct, kind="shablon", finished=False):
        session = TestSession.objects.create(
            user=user, category=self.category, test_kind=kind, started_at=timezone.now(),
            finished_at=timezone.now() if finished else None, question_order=[self.question.pk],
        )
        UserAnswer.objects.create(
            session=session, question=self.question, selected_answer=self.right if correct else self.wrong, is_correct=correct,
        )

    def test_locked_until_the_student_answers_correctly(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.answer(self.student, correct=True)
        response = self.client.get(self.url)
        self.assertEqual((response.status_code, response.content), (200, b"0123456789"))

    def test_someone_elses_answer_does_not_unlock_it(self):
        self.client.force_login(self.russian)
        for correct in (True, False):
            self.answer(self.student, correct=correct)
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_a_running_real_exam_stays_silent_until_it_is_finished(self):
        self.client.force_login(self.student)
        for correct in (True, False):
            with self.subTest(correct=correct):
                TestSession.objects.all().delete()
                self.answer(self.student, correct=correct, kind="real")
                self.assertEqual(self.client.get(self.url).status_code, 404)
                TestSession.objects.filter(test_kind="real").update(finished_at=timezone.now())
                self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_the_students_language_decides_which_recording_plays(self):
        self.answer(self.russian, correct=False)
        self.client.force_login(self.russian)
        self.assertEqual(self.client.get(self.url).status_code, 404)  # only an Uzbek recording exists
        self.question.audio_rus = SimpleUploadedFile("ru.mp3", b"ruso")
        self.question.save()
        self.assertEqual(self.client.get(self.url).content, b"ruso")

    def test_byte_ranges_work_for_safari(self):
        self.answer(self.student, correct=False)
        self.client.force_login(self.student)
        response = self.client.get(self.url, HTTP_RANGE="bytes=2-5")
        self.assertEqual((response.status_code, response.content), (206, b"2345"))
        self.assertEqual(response["Content-Range"], "bytes 2-5/10")

    def test_the_file_has_no_public_url_and_the_exam_page_only_says_it_exists(self):
        self.client.force_login(self.student)
        name = self.question.audio_uzb.name
        self.assertTrue(name.startswith("dbp/"))  # in the database, private: no public URL
        self.assertEqual(self.client.get(f"/files/{name}").status_code, 404)
        session = TestSession.objects.create(
            user=self.student, category=self.category, test_kind="shablon", started_at=timezone.now(),
            question_order=[self.question.pk],
        )
        session.questions.add(self.question)
        html = self.client.get(reverse("test_page", args=[session.pk])).content.decode()
        self.assertIn('"has_explanation": true', html.replace('":true', '": true'))
        self.assertNotIn("questions/audio", html)

    def test_teacher_can_listen_upload_and_remove_it(self):
        teacher = User.objects.create_user(username="t", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(teacher)
        self.assertEqual(self.client.get(reverse("questions:audio", args=[self.question.pk, "uz"])).content, b"0123456789")
        download = self.client.get(reverse("questions:audio", args=[self.question.pk, "uz"]), {"download": "1"})
        self.assertEqual(download.content, b"0123456789")
        self.assertEqual(download["Content-Disposition"], 'attachment; filename="tushuntirish.mp3"')
        self.assertEqual(self.client.get(reverse("questions:audio", args=[self.question.pk, "ru"])).status_code, 404)

        from .models import Topic, TopicGroup
        topic = Topic.objects.create(group=TopicGroup.objects.create(slug="g", nomi_uzb="G"), slug="t", nomi_uzb="T")
        edit = reverse("questions:edit", args=[self.question.pk])
        data = {
            "kategoriya": self.category.pk, "mavzu": topic.pk, "matn_uzb": "q", "matn_uz_kr": "q", "matn_rus": "q",
            "uz_id": [self.right.pk, self.wrong.pk], "uz_uz": ["a", "b"], "uz_kr": ["a", "b"], "uz_correct": "0",
            "ru_id": ["", ""], "ru_ru": ["x", "y"], "ru_correct": "0",
        }
        bad = self.client.post(edit, {**data, "audio_uzb": SimpleUploadedFile("voice.exe", b"x")})
        self.assertContains(bad, "MP3, M4A, OGG, WEBM yoki WAV")
        ok = self.client.post(edit, {**data, "audio_uzb": SimpleUploadedFile("uz.webm", b"voice" * (500 * 1024))})
        self.assertEqual(ok.status_code, 302)
        self.question.refresh_from_db()
        self.assertTrue(self.question.audio_uzb)
        self.assertContains(self.client.get(edit), "data-voice-delete")
        stored = self.question.audio_uzb.name
        delete = reverse("questions:audio_delete", args=[self.question.pk, "uz"])
        self.assertEqual(self.client.get(delete).status_code, 405)
        self.assertEqual(self.client.post(delete).json(), {"ok": True})
        self.question.refresh_from_db()
        self.assertFalse(self.question.audio_uzb)
        self.assertFalse(self.question.audio_uzb.storage.exists(stored))
        # Saving the form afterwards keeps it deleted, and a new recording can be saved.
        self.assertEqual(self.client.post(edit, data).status_code, 302)
        self.question.refresh_from_db()
        self.assertFalse(self.question.audio_uzb)
        self.client.post(edit, {**data, "audio_uzb": SimpleUploadedFile("again.webm", b"voice2")})
        self.question.refresh_from_db()
        self.assertTrue(self.question.audio_uzb)

    def test_admin_uploads_and_student_playback_stay_in_their_own_bilets(self):
        from .models import Topic, TopicGroup
        teacher = User.objects.create_superuser(username="voice-editor", password="x")
        topic = Topic.objects.create(group=TopicGroup.objects.create(slug="voice-group", nomi_uzb="G"), slug="voice-topic", nomi_uzb="T")
        second_bilet = TestCategory.objects.create(nomi="Bilet 2")
        original_name = self.question.audio_uzb.name
        created = []
        base = {
            "mavzu": topic.pk, "matn_uz_kr": "q", "matn_rus": "q",
            "uz_id": ["", ""], "uz_uz": ["a", "b"], "uz_kr": ["a", "b"], "uz_correct": "0",
            "ru_id": ["", ""], "ru_ru": ["x", "y"], "ru_correct": "0",
        }
        self.client.force_login(teacher)
        for bilet, content in ((self.category, b"first-bilet-voice"), (second_bilet, b"second-bilet-voice")):
            editor = self.client.get(reverse("questions:create"), {"kategoriya": bilet.pk})
            self.assertEqual(str(editor.context["form"]["kategoriya"].value()), str(bilet.pk))
            response = self.client.post(reverse("questions:create"), {
                **base, "kategoriya": bilet.pk, "matn_uzb": f"voice-{bilet.pk}",
                "audio_uzb": SimpleUploadedFile("tushuntirish.webm", content, content_type="audio/webm"),
            })
            self.assertRedirects(response, f"{reverse('questions:list')}?bilet={bilet.pk}")
            question = Question.objects.get(matn_uzb=f"voice-{bilet.pk}")
            self.assertEqual(question.kategoriya_id, bilet.pk)
            self.assertEqual(self.client.get(reverse("questions:audio", args=[question.pk, "uz"])).content, content)
            created.append((question, content))
        self.assertNotEqual(created[0][0].audio_uzb.name, created[1][0].audio_uzb.name)
        self.question.refresh_from_db()
        self.assertEqual(self.question.audio_uzb.name, original_name)
        self.assertEqual(self.client.get(reverse("questions:audio", args=[self.question.pk, "uz"])).content, b"0123456789")
        # Replacing Bilet 2's recording must not change either Bilet 1 recording.
        second = created[1][0]
        uz = second.answers_for("uz")
        ru = second.answers_for("ru")
        response = self.client.post(reverse("questions:edit", args=[second.pk]), {
            **base, "kategoriya": second_bilet.pk, "matn_uzb": second.matn_uzb,
            "uz_id": [a.pk for a in uz], "ru_id": [a.pk for a in ru],
            "audio_uzb": SimpleUploadedFile("tushuntirish.webm", b"replacement-for-second-bilet"),
        })
        self.assertRedirects(response, f"{reverse('questions:list')}?bilet={second_bilet.pk}")
        self.client.force_login(self.student)
        for question, content in ((created[0][0], created[0][1]), (second, b"replacement-for-second-bilet")):
            session = TestSession.objects.create(user=self.student, category=question.kategoriya, test_kind="shablon", started_at=timezone.now(), question_order=[question.pk])
            right = question.correct_answer_for("uz")
            UserAnswer.objects.create(session=session, question=question, selected_answer=right, is_correct=True)
            self.assertEqual(self.client.get(reverse("question_explanation", args=[question.pk])).content, content)

    def test_two_languages_save_replace_delete_and_play_independently(self):
        from .models import Topic, TopicGroup
        teacher = User.objects.create_superuser(username="bilingual-editor", password="x")
        topic = Topic.objects.create(group=TopicGroup.objects.create(slug="bilingual-group", nomi_uzb="G"), slug="bilingual-topic", nomi_uzb="T")
        edit = reverse("questions:edit", args=[self.question.pk])
        data = {
            "kategoriya": self.category.pk, "mavzu": topic.pk, "matn_uzb": "q", "matn_uz_kr": "q", "matn_rus": "q",
            "uz_id": [self.right.pk, self.wrong.pk], "uz_uz": ["a", "b"], "uz_kr": ["a", "b"], "uz_correct": "0",
            "ru_id": ["", ""], "ru_ru": ["x", "y"], "ru_correct": "0",
        }
        self.client.force_login(teacher)
        response = self.client.post(edit, {**data,
            "audio_uzb": SimpleUploadedFile("voice.webm", b"uzbek-voice"),
            "audio_rus": SimpleUploadedFile("voice.webm", b"russian-voice"),
        })
        self.assertEqual(response.status_code, 302)
        self.question.refresh_from_db()
        self.assertNotEqual(self.question.audio_uzb.name, self.question.audio_rus.name)
        uz_name = self.question.audio_uzb.name
        uz_version = self.question.explanation_version_for("uz")
        ru_version = self.question.explanation_version_for("ru")
        self.assertEqual(uz_version, self.question.explanation_version_for("uz-kr"))
        self.assertNotEqual(uz_version, ru_version)
        page = self.client.get(edit)
        self.assertTrue(page.context["stored_voices"]["uz"])
        self.assertTrue(page.context["stored_voices"]["ru"])
        self.assertContains(page, f'?v={ru_version}')
        self.assertEqual(self.client.get(reverse("questions:audio", args=[self.question.pk, "uz"])).content, b"uzbek-voice")
        self.assertEqual(self.client.get(reverse("questions:audio", args=[self.question.pk, "ru"])).content, b"russian-voice")
        ru_answers = self.question.answers_for("ru")
        self.client.post(edit, {**data, "ru_id": [a.pk for a in ru_answers], "audio_rus": SimpleUploadedFile("voice.webm", b"new-russian-voice")})
        self.question.refresh_from_db()
        self.assertEqual(self.question.audio_uzb.name, uz_name)
        self.assertEqual(self.question.explanation_version_for("uz"), uz_version)
        self.assertNotEqual(self.question.explanation_version_for("ru"), ru_version)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url, {"lang": "ru"}).status_code, 404)
        self.answer(self.student, correct=True)
        for lang, content in (("uz", b"uzbek-voice"), ("uz-kr", b"uzbek-voice"), ("ru", b"new-russian-voice")):
            self.assertEqual(self.client.get(self.url, {"lang": lang}).content, content)
        session = TestSession.objects.latest("pk")
        page = self.client.get(reverse("test_page", args=[session.pk]))
        languages = page.context["questions_data"][0]["languages"]
        self.assertEqual(languages["uz"]["explanation_version"], uz_version)
        self.assertNotEqual(languages["ru"]["explanation_version"], ru_version)
        self.client.force_login(teacher)
        delete = reverse("questions:audio_delete", args=[self.question.pk, "ru"])
        self.assertEqual(self.client.post(delete).status_code, 200)
        self.question.refresh_from_db()
        self.assertFalse(self.question.audio_rus)
        self.assertEqual(self.question.audio_uzb.name, uz_name)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url, {"lang": "ru"}).status_code, 404)
        self.assertEqual(self.client.get(self.url, {"lang": "uz"}).content, b"uzbek-voice")

    def test_invalid_admin_audio_language_never_changes_the_uzbek_recording(self):
        teacher = User.objects.create_superuser(username="language-guard", password="x")
        self.client.force_login(teacher)
        for lang in ("invalid", "uz-kr"):
            self.assertEqual(self.client.get(reverse("questions:audio", args=[self.question.pk, lang])).status_code, 404)
            self.assertEqual(self.client.post(reverse("questions:audio_delete", args=[self.question.pk, lang])).status_code, 404)
        self.question.refresh_from_db()
        self.assertTrue(self.question.audio_uzb)

    def test_students_cannot_delete_explanations(self):
        student = User.objects.create_user(username="s2", password="x", unlimited=True)
        self.client.force_login(student)
        self.client.post(reverse("questions:audio_delete", args=[self.question.pk, "uz"]))
        self.question.refresh_from_db()
        self.assertTrue(self.question.audio_uzb)


class RealResultPageTests(TestCase):
    def test_result_shows_the_gauge_road_and_verdict_without_a_popup(self):
        student = User.objects.create_user(username="s", password="x", first_name="Ali", unlimited=True)
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        category = TestCategory.objects.create(nomi="Bilet 1")
        questions = [
            Question.objects.create(test_turi=kind, kategoriya=category, matn_uzb="q", matn_uz_kr="q", matn_rus="q")
            for _ in range(20)
        ]
        session = TestSession.objects.create(
            user=student, category=category, test_kind="real", started_at=timezone.now(), finished_at=timezone.now(),
            question_order=[q.pk for q in questions],
        )
        for q in questions:
            right = Answer.objects.create(question=q, matn_uzb="a", togri=True)
            UserAnswer.objects.create(session=session, question=q, selected_answer=right, is_correct=True)
        self.client.force_login(student)
        response = self.client.get(reverse("test_result", args=[session.pk]))
        self.assertTrue(response.context["real_result"]["passed"])
        self.assertContains(response, 'class="dl-card"')
        self.assertContains(response, '<dd>ALI</dd>')
        self.assertContains(response, 'real-celebrate.js')
        self.assertContains(response, 'class="result-gauge__scale"')
        self.assertContains(response, 'data-counting-label=')
        self.assertContains(response, 'transform="rotate(180 110 112)"')
        self.assertContains(response, 'class="result-road__car"')
        self.assertNotContains(response, 'id="reveal-data"')
        self.assertNotContains(response, 'id="rv-replay"')

        UserAnswer.objects.filter(session=session, question=questions[-1]).delete()
        wrong = Answer.objects.create(question=questions[0], matn_uzb="wrong", togri=False)
        UserAnswer.objects.filter(session=session, question=questions[0]).update(selected_answer=wrong, is_correct=False)
        response = self.client.get(reverse("test_result", args=[session.pk]))
        self.assertFalse(response.context["real_result"]["passed"])
        self.assertContains(response, "real-verdict--fail")
        self.assertContains(response, 'class="result-gauge__scale"')
        self.assertContains(response, 'class="result-road__car"')
        self.assertContains(response, '<details class="rw">')
        self.assertNotContains(response, 'class="real-certificate"')

        session.test_kind = "shablon"
        session.save()
        response = self.client.get(reverse("test_result", args=[session.pk]))
        self.assertContains(response, 'class="result-gauge__fill"')
        self.assertNotContains(response, 'data-counting-label=')
        self.assertNotContains(response, 'class="result-road__car"')


class StudyMaterialsTests(TestCase):
    def test_materials_are_imported_once_and_shown_and_viewable(self):
        import tempfile
        from django.core.management import call_command
        from io import StringIO
        from .models import PdfMaterial
        with self.settings(MEDIA_ROOT=tempfile.mkdtemp()):
            call_command("import_materials", stdout=StringIO())
            call_command("import_materials", stdout=StringIO())
            self.assertEqual(PdfMaterial.objects.count(), 2)
            self.client.force_login(User.objects.create_user(username="s", password="x", unlimited=True))
            page = self.client.get(reverse("manular"))
            self.assertContains(page, "Yo‘l belgilari")
            pdf = PdfMaterial.objects.first()
            response = self.client.get(reverse("manular_view", args=[pdf.pk]))
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
