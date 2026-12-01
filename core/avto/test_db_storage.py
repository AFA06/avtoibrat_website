"""Uploads live in the database: a wiped server disk (Render deploy) no longer loses them."""
import os
import shutil
import tempfile

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from .models import Question, StoredFile, TestCategory, TestType, User


class DatabaseUploadTests(TestCase):
    def setUp(self):
        self.media, self.private = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, True)
        self.addCleanup(shutil.rmtree, self.private, True)
        override = override_settings(MEDIA_ROOT=self.media, PRIVATE_MEDIA_ROOT=self.private)
        override.enable()
        self.addCleanup(override.disable)
        kind = TestType.objects.create(nomi="B", vaqt_daqiqa=25, savollar_soni=20)
        self.question = Question.objects.create(test_turi=kind, kategoriya=TestCategory.objects.create(nomi="1"), matn_uzb="q")
        self.student = User.objects.create_user(username="s1", password="x", unlimited=True)
        self.staff = User.objects.create_user(username="t1", password="x", is_staff=True, unlimited=True)

    def wipe_disk(self):
        for root in (self.media, self.private):
            shutil.rmtree(root)
            os.makedirs(root)

    def test_question_picture_survives_a_wiped_disk_and_is_public(self):
        self.question.rasm.save("pic.png", ContentFile(b"png-bytes"))
        name = self.question.rasm.name
        self.assertTrue(name.startswith("db/"))
        self.wipe_disk()
        self.assertEqual(Question.objects.get(pk=self.question.pk).rasm.read(), b"png-bytes")
        response = self.client.get(self.question.rasm.url)
        self.assertEqual(response.content, b"png-bytes")
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("immutable", response["Cache-Control"])

    def test_video_is_sent_in_ranges(self):
        self.question.video.save("v.mp4", ContentFile(b"0123456789"))
        response = self.client.get(self.question.video.url, HTTP_RANGE="bytes=2-5")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"2345")
        self.assertEqual(response["Content-Range"], "bytes 2-5/10")
        self.assertEqual(self.client.get(self.question.video.url, HTTP_RANGE="bytes=-3").content, b"789")
        self.assertEqual(self.client.get(self.question.video.url, HTTP_RANGE="bytes=20-").status_code, 416)

    def test_student_photo_only_for_signed_in_users(self):
        self.student.photo.save("me.jpg", ContentFile(b"jpg"))
        url = self.student.photo.url
        self.assertTrue(self.student.photo.name.startswith("dbu/"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).content, b"jpg")
        self.assertEqual(self.client.get(url)["Cache-Control"], "private, no-store")

    def test_voice_explanation_file_is_staff_only(self):
        self.question.audio_uzb.save("a.mp3", ContentFile(b"mp3"))
        url = f"/files/{self.question.audio_uzb.name}"
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).content, b"mp3")

    def test_old_disk_files_still_work(self):
        os.makedirs(os.path.join(self.media, "students"))
        with open(os.path.join(self.media, "students", "old.jpg"), "wb") as f:
            f.write(b"old")
        User.objects.filter(pk=self.student.pk).update(photo="students/old.jpg")
        photo = User.objects.get(pk=self.student.pk).photo
        self.assertEqual(photo.url, "/media/students/old.jpg")
        self.assertEqual(photo.read(), b"old")

    def test_bundled_pictures_stay_on_disk(self):
        from .db_storage import save_bundled
        save_bundled(self.question.rasm, "bilet-1-1.webp", b"bundled")
        self.assertEqual(self.question.rasm.name, "questions/images/bilet-1-1.webp")
        self.assertTrue(os.path.exists(os.path.join(self.media, "questions", "images", "bilet-1-1.webp")))
        self.assertFalse(StoredFile.objects.exists())

    def test_bad_names_are_not_found(self):
        for url in ("/files/db/../../etc/passwd", "/files/db/" + "0" * 32 + ".png", "/files/x/abc.png"):
            self.assertEqual(self.client.get(url).status_code, 404)
