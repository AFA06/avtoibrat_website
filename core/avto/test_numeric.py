"""Raqamli testlar: which questions count as numeric, the equal split, and how students solve a part."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from . import numeric
from .models import Answer, Question, TestCategory, TestSession, TestType, UserAnswer
from .numeric import Candidate, NumericQuestion, classify, select, split

User = get_user_model()


def cand(qid, text, *answers, correct=0):
    return Candidate(qid, text, [(a, i == correct) for i, a in enumerate(answers)] + [("", False)])


class ClassifyTests(TestCase):
    def test_quantities_with_units_count(self):
        for c in (
            cand(1, "Shahar ichida eng katta tezlik?", "60 km/soat", "70 km/soat", "90 km/soat"),
            cand(2, "Protektor qoldig‘i?", "0,8 mm", "1,6 mm", "2,0 mm"),
            cand(3, "Tormoz qiyaligi?", "25 % dan kam bo‘lmagan", "16 % dan kam bo‘lmagan"),
            cand(4, "Necha yoshdan ruxsat etiladi?", "12", "14", "16"),
            cand(5, "Bort balandligi:", "0,7 metrdan kam bo‘lmasligi kerak", "1,0 metrdan kam bo‘lmasligi kerak"),
        ):
            self.assertIsNotNone(classify(c), c.text)

    def test_picture_labels_codes_and_wordy_options_do_not(self):
        for c in (
            cand(1, "Qaysi belgi taqiqlaydi?", "1", "2", "3", "4"),
            cand(2, "Qaysi belgilar vaqtinchalik?", "1 va 4", "2 va 3", "3 va 4"),
            cand(3, "Bu qaysi toifa?", "M1", "M2", "N1"),
            cand(4, "Qachon quvib o‘tish taqiqlanadi?", "Temir yo‘l kesishmalarida va ulargacha 100 metrdan kam masofa qolganda",
                 "Temir yo‘l kesishmalarida va ulargacha 100 metrdan ko‘p masofa qolganda"),  # same number, words differ
            cand(5, "Nima qilish kerak?", "Shlagbaumgacha 10 metrdan yaqin bo‘lmagan masofada to‘xtash",
                 "Yaqinlashib kelayotgan poyezd yo‘qligiga ishonch hosil qilib o‘tish", "Shlagbaumga qarab o‘tish"),
        ):
            self.assertIsNone(classify(c), c.text)

    def test_exact_repeats_are_asked_once(self):
        a = cand(1, "Eng katta tezlik?", "60 km/s", "90 km/s")
        b = cand(7, "Eng katta tezlik?", "90 km/s", "60 km/s", correct=1)
        self.assertEqual([q.id for q in select([b, a])], [1])

    def test_parts_have_equal_size_themes_and_difficulty(self):
        questions = [NumericQuestion(i, ("speed", "distance", "tread")[i % 3], 1 + (i * 7 % 40) / 10) for i in range(61)]
        parts = split(questions)
        self.assertLessEqual(abs(len(parts[1]) - len(parts[2])), 1)
        for theme in ("speed", "distance", "tread"):
            counts = [sum(q.theme == theme for q in parts[n]) for n in (1, 2)]
            self.assertLessEqual(abs(counts[0] - counts[1]), 1, theme)
        averages = [sum(q.difficulty for q in parts[n]) / len(parts[n]) for n in (1, 2)]
        self.assertLess(abs(averages[0] - averages[1]), 0.05)
        self.assertEqual(sorted(q.id for p in parts.values() for q in p), list(range(61)))
        self.assertEqual(split(list(reversed(questions))), parts)  # the same split on every visit


class NumericPageTests(TestCase):
    def setUp(self):
        translation.activate("uz")
        self.addCleanup(translation.deactivate)
        self.user = User.objects.create_user(username="talaba", password="x", unlimited=True, phone="9990001")
        test_type = TestType.objects.create(nomi="Umumiy", vaqt_daqiqa=25, savollar_soni=20)
        bilet = TestCategory.objects.create(nomi="Bilet 1", aktiv=True, show_in_shablon=True, question_count=4)
        for i, (low, high) in enumerate(((60, 90), (20, 30), (5, 10), (1, 2))):
            q = Question.objects.create(test_turi=test_type, kategoriya=bilet, matn_uzb=f"Qancha bo‘lishi kerak {i}?",
                                        matn_uz_kr="Савол", matn_rus="Вопрос")
            Answer.objects.create(question=q, matn_uzb=f"{low} km/soat", togri=True)
            Answer.objects.create(question=q, matn_uzb=f"{high} km/soat")
        Question.objects.create(test_turi=test_type, kategoriya=bilet, matn_uzb="Qaysi belgi?", matn_uz_kr="-", matn_rus="-")
        self.client.force_login(self.user)

    def test_student_solves_a_part_and_sees_the_result(self):
        page = self.client.get(reverse("ohshash_savollar"))
        self.assertContains(page, "1<small>-qism")
        self.assertContains(page, "2<small>-qism")
        self.assertNotContains(self.client.get(reverse("dashboard")), reverse("raqamli_testlar"))
        self.assertRedirects(self.client.get(reverse("raqamli_testlar")), reverse("ohshash_savollar"))

        start = self.client.get(reverse("start_raqamli_test", args=[2]))
        session = TestSession.objects.get()
        self.assertEqual(start["Location"], reverse("test_page", args=[session.id]))
        self.assertEqual((session.source, session.numeric_part), ("raqamli", 2))
        self.assertEqual(session.question_order, numeric.part_ids(2))
        self.assertEqual(len(session.question_order), 2)
        self.assertEqual(session.title, "Raqamli testlar · 2-qism")

        session.finished_at = timezone.now()
        session.save()
        for qid in session.question_order:
            q = Question.objects.get(id=qid)
            UserAnswer.objects.create(session=session, question=q, selected_answer=q.javoblar.get(togri=True), is_correct=True)
        result = self.client.get(reverse("test_result", args=[session.id]))
        self.assertContains(result, f'href="{reverse("start_raqamli_test", args=[2])}"')
        self.assertContains(self.client.get(reverse("ohshash_savollar")), "100%")

    def _answer(self, session, qid, right):
        q = Question.objects.get(id=qid)
        UserAnswer.objects.create(session=session, question=q, selected_answer=q.javoblar.get(togri=right), is_correct=right)

    def test_mistakes_of_a_part_are_solved_again_until_right(self):
        page = self.client.get(reverse("ohshash_savollar"))
        self.assertContains(page, "Boshlash")
        self.assertNotContains(page, "Xatolar ustida ishlash")

        self.client.get(reverse("start_raqamli_test", args=[1]))
        run = TestSession.objects.get()
        first, second = run.question_order
        self._answer(run, first, True)
        self._answer(run, second, False)
        run.finished_at = timezone.now()
        run.save()

        page = self.client.get(reverse("ohshash_savollar"))
        self.assertContains(page, "50%")
        self.assertContains(page, "Xatolar ustida ishlash · 1")
        self.assertContains(page, "Qayta yechish")

        self.client.post(reverse("start_raqamli_mistakes", args=[1]))
        retry = TestSession.objects.latest("id")
        self.assertTrue(retry.marathon_retry)
        self.assertEqual(retry.question_order, [second])
        self.assertEqual(retry.title, "Raqamli testlar · 1-qism xatolari")
        self.assertContains(self.client.get(reverse("ohshash_savollar")), "Xatolarni davom ettirish")

        self._answer(retry, second, True)
        retry.finished_at = timezone.now()
        retry.save()
        page = self.client.get(reverse("ohshash_savollar"))
        self.assertNotContains(page, "Xatolar ustida ishlash")
        self.assertContains(page, "50%")  # the percent stays the latest full run's

    def test_an_unfinished_run_is_continued(self):
        self.client.get(reverse("start_raqamli_test", args=[2]))
        run = TestSession.objects.get()
        self.assertContains(self.client.get(reverse("ohshash_savollar")), reverse("test_page", args=[run.id]))
        self.assertEqual(self.client.get(reverse("start_raqamli_mistakes", args=[2])).status_code, 405)

    def test_unknown_part_is_not_found(self):
        self.assertEqual(self.client.get(reverse("start_raqamli_test", args=[3])).status_code, 404)
