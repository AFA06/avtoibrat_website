"""One complete local journey through the three roles and both exam modes."""
from django.test import TestCase
from django.urls import reverse

from .models import Answer, Branch, Question, StudyGroup, TestCategory, TestSession, TestType, User


class MainFlowTests(TestCase):
    def test_owner_teacher_student_practice_real_exam_and_results(self):
        owner = User.objects.create_superuser(username="owner", password="owner-test-password")
        branch = Branch.objects.create(school_name="Avto", name="Main")
        group = StudyGroup.objects.create(name="52", category="B", branch=branch)
        kind = TestType.objects.create(nomi="Umumiy", vaqt_daqiqa=25, savollar_soni=20)
        bilet = TestCategory.objects.create(nomi="Bilet 1", question_count=20, show_in_shablon=True, show_in_real=True)
        for number in range(20):
            question = Question.objects.create(test_turi=kind, kategoriya=bilet, matn_uzb=f"Savol {number}")
            Answer.objects.create(question=question, matn_uzb="Ha", togri=True)
            Answer.objects.create(question=question, matn_uzb="Yo‘q", togri=False)

        self.client.force_login(owner)
        created = self.client.post(reverse("teachers:create"), {
            "first_name": "Ali", "last_name": "Valiyev", "username": "teacher", "phone": "",
            "password": "teacher-test-password", "scope": "own",
            "permissions": ["students_add", "groups_view"], "groups": [group.pk],
        })
        self.assertEqual(created.status_code, 200)
        teacher = User.objects.get(username="teacher")
        group.refresh_from_db()
        self.assertEqual(group.teacher, teacher)

        self.client.force_login(teacher)
        changed = self.client.post(reverse("change_temporary_password"), {
            "new_password1": "new-teacher-test-password7", "new_password2": "new-teacher-test-password7",
        })
        self.assertRedirects(changed, reverse("admin:index"), fetch_redirect_response=False)
        created = self.client.post(reverse("students:create"), {
            "first_name": "Vali", "last_name": "Karimov", "phone": "99-999-99-99",
            "group_language": "uz", "birth_date": "2006-05-01", "password": "student-test-password",
            "group": group.pk,
        })
        self.assertEqual(created.status_code, 200)
        student = User.objects.get(phone="999999999")
        self.assertEqual(student.group, group)

        self.client.logout()
        login = self.client.post(reverse("login"), {
            "role": "student", "username": "99-999-99-99", "password": "student-test-password",
            "accept_terms": "1",
        })
        self.assertRedirects(login, reverse("change_temporary_password"), fetch_redirect_response=False)
        changed = self.client.post(reverse("change_temporary_password"), {
            "new_password1": "new-student-test-password7", "new_password2": "new-student-test-password7",
        })
        self.assertRedirects(changed, reverse("dashboard"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

        self.assertContains(self.client.get(reverse("shablon_test")), "Bilet 1")
        started = self.client.post(reverse("start_shablon_test", args=[bilet.pk]))
        practice = TestSession.objects.get(user=student, test_kind="shablon")
        self.assertRedirects(started, reverse("test_page", args=[practice.pk]), fetch_redirect_response=False)
        self.assertEqual(self.client.get(started.url).status_code, 200)
        first = Question.objects.get(pk=practice.question_order[0])
        answered = self.client.post(reverse("submit_answer"), {
            "session_id": practice.pk, "question_id": first.pk,
            "answer_id": first.javoblar.get(togri=True).pk,
        })
        self.assertTrue(answered.json()["is_correct"])
        finished = self.client.post(reverse("finish_test", args=[practice.pk]))
        self.assertRedirects(finished, reverse("test_result", args=[practice.pk]), fetch_redirect_response=False)
        self.assertEqual(self.client.get(finished.url).status_code, 200)

        self.assertEqual(self.client.get(reverse("real_imtihon")).status_code, 200)
        started = self.client.get(reverse("start_real_exam", args=[20]))
        real = TestSession.objects.get(user=student, test_kind="real")
        self.assertRedirects(started, reverse("test_page", args=[real.pk]), fetch_redirect_response=False)
        self.assertEqual(self.client.get(started.url).status_code, 200)
        for question_id in real.question_order:
            answer = Answer.objects.get(question_id=question_id, togri=True)
            response = self.client.post(reverse("submit_answer"), {
                "session_id": real.pk, "question_id": question_id, "answer_id": answer.pk,
            })
            self.assertEqual(response.status_code, 200)
        finished = self.client.post(reverse("finish_test", args=[real.pk]))
        self.assertRedirects(finished, reverse("test_result", args=[real.pk]), fetch_redirect_response=False)
        self.assertEqual(self.client.get(finished.url).status_code, 200)
        self.assertTrue(self.client.get(reverse("real_imtihon")).context["history"][0]["passed"])
