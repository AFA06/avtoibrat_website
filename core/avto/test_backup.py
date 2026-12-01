"""«Zaxira nusxa»: the owner downloads the whole school in one file, and that file brings it all back."""
import io
import json
import os
import shutil
import tempfile
import zipfile

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import backup
from .models import Answer, Branch, Question, StudyGroup, TestCategory, TestSession, TestType, User, UserAnswer


def _temp_media(test):
    media, private = tempfile.mkdtemp(), tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, media, True)
    test.addCleanup(shutil.rmtree, private, True)
    override = override_settings(MEDIA_ROOT=media, PRIVATE_MEDIA_ROOT=private)
    override.enable()
    test.addCleanup(override.disable)
    return media, private


def _school():
    """A small real-looking school: a teacher, a group, a student who finished an exam."""
    teacher = User.objects.create_user(username="teacher", password="t-pass-123", is_staff=True, unlimited=True)
    branch = Branch.objects.create(school_name="AvtoIbrat", name="Chilonzor")
    group = StudyGroup.objects.create(name="B-12", category="B", branch=branch, teacher=teacher)
    student = User.objects.create_user(username="998901234567", password="s-pass-123", first_name="Dilnoza",
                                       group=group, unlimited=True)
    kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
    bilet = TestCategory.objects.create(nomi="Bilet 1")
    question = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb="Qaysi belgi?")
    right = Answer.objects.create(question=question, matn_uzb="To‘g‘ri", togri=True)
    session = TestSession.objects.create(user=student, category=bilet, test_kind="real", started_at=timezone.now(),
                                         finished_at=timezone.now(), question_order=[question.pk])
    UserAnswer.objects.create(session=session, question=question, selected_answer=right, is_correct=True)
    return student


class BackupPageTests(TestCase):
    def setUp(self):
        self.media, self.private = _temp_media(self)
        self.owner = User.objects.create_superuser(username="owner", password="owner-pass")
        self.student = _school()
        os.makedirs(os.path.join(self.media, "questions"))
        with open(os.path.join(self.media, "questions", "q1.jpg"), "wb") as f:
            f.write(b"jpeg-bytes")
        with open(os.path.join(self.private, "photo.png"), "wb") as f:
            f.write(b"private-bytes")

    def download(self, password="owner-pass"):
        return self.client.post(reverse("backup:download"), {"password": password})

    def test_only_the_owner_sees_and_downloads_backups(self):
        teacher = User.objects.get(username="teacher")
        for user in (teacher, self.student):
            self.client.force_login(user)
            self.assertNotEqual(self.client.get(reverse("backup:index")).status_code, 200)
            self.assertNotEqual(self.download("t-pass-123").get("Content-Type"), "application/zip")
        self.client.force_login(teacher)
        self.assertNotContains(self.client.get(reverse("admin:index")), reverse("backup:index"))

    def test_page_shows_what_the_backup_holds(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("backup:index"))
        self.assertContains(response, "Zaxira nusxa")
        self.assertEqual(response.context["summary"]["students"], 1)
        self.assertEqual(response.context["summary"]["files"], 2)

    def test_wrong_password_gives_no_file(self):
        self.client.force_login(self.owner)
        response = self.download("wrong")
        self.assertRedirects(response, reverse("backup:index"))
        self.assertNotEqual(response.get("Content-Type"), "application/zip")

    def test_get_does_not_download(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("backup:download")).status_code, 405)

    def test_file_holds_students_results_and_uploads(self):
        self.client.force_login(self.owner)
        response = self.download()
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "no-store")
        archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
        names = set(archive.namelist())
        self.assertLessEqual({"backup.json", "database.json", "media/questions/q1.jpg", "private_media/photo.png"}, names)
        rows = json.loads(archive.read("database.json"))
        models = {row["model"] for row in rows}
        self.assertLessEqual({"avto.user", "avto.studygroup", "avto.testsession", "avto.useranswer"}, models)
        self.assertNotIn("sessions.session", models)
        student = next(r for r in rows if r["model"] == "avto.user" and r["fields"]["username"] == "998901234567")
        self.assertEqual(student["fields"]["first_name"], "Dilnoza")
        self.assertTrue(student["fields"]["password"].startswith(("pbkdf2", "argon2", "md5", "bcrypt", "scrypt")))


class RestoreTests(TransactionTestCase):
    """Make a backup, lose everything, restore — the student signs in and sees their exam again."""

    def test_round_trip_brings_back_students_results_and_files(self):
        media, private = _temp_media(self)
        _school()
        os.makedirs(os.path.join(media, "questions"))
        with open(os.path.join(media, "questions", "q1.jpg"), "wb") as f:
            f.write(b"jpeg-bytes")
        path = os.path.join(tempfile.mkdtemp(), "b.zip")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        call_command("make_backup", path, stdout=io.StringIO())

        # Disaster: a student is deleted (with their results), a file is lost, junk is added.
        User.objects.filter(username="998901234567").delete()
        os.remove(os.path.join(media, "questions", "q1.jpg"))
        User.objects.create(username="intruder", password=make_password("x"))

        call_command("restore_backup", path, yes=True, stdout=io.StringIO())

        student = User.objects.get(username="998901234567")
        self.assertTrue(student.check_password("s-pass-123"))
        self.assertEqual(student.group.teacher.username, "teacher")
        session = TestSession.objects.get(user=student)
        self.assertEqual(UserAnswer.objects.get(session=session).selected_answer.matn_uzb, "To‘g‘ri")
        self.assertFalse(User.objects.filter(username="intruder").exists())
        with open(os.path.join(media, "questions", "q1.jpg"), "rb") as f:
            self.assertEqual(f.read(), b"jpeg-bytes")
        self.assertTrue(self.client.login(username="998901234567", password="s-pass-123"))
        # New rows still get fresh ids after the restore (sequences were reset).
        TestSession.objects.create(user=student, category=session.category, test_kind="real", started_at=timezone.now())

    def test_refuses_files_that_are_not_backups_or_escape_the_upload_folder(self):
        media, _private = _temp_media(self)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        bad = os.path.join(folder, "bad.zip")
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("hello.txt", "x")
        with self.assertRaises(backup.BackupError):
            backup.read_meta(bad)
        with self.assertRaises(backup.BackupError):
            backup._safe_target(media, "../../etc/passwd")
