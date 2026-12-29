import json

from django.urls import reverse
from django.utils import timezone

from .assignments import progress, record_completion, selection_items, student_items, sync_completions
from .models import Answer, Assignment, AssignmentCompletion, Question, TestCategory, TestSession, Topic, TopicGroup, User, UserAnswer, TeacherAccess
from .test_assignments import AssignmentFixture


class OrderedAssignmentTests(AssignmentFixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.owner = User.objects.create_superuser(username="ordered-owner", password="x")
        section = TopicGroup.objects.create(nomi_uzb="Tartib", slug="ordered")
        cls.topics = []
        cls.bilets = []
        cls.topic_questions = {}
        for number in (5, 7, 6, 8):
            bilet = TestCategory.objects.create(nomi=f"Bilet {number}", tartib=number, question_count=1, show_in_shablon=True)
            topic = Topic.objects.create(group=section, nomi_uzb=f"Mavzu {number}", slug=f"ordered-{number}", tartib=number)
            question = Question.objects.create(test_turi=cls.kind, kategoriya=bilet, mavzu=topic, matn_uzb=f"Q{number}", matn_uz_kr="Q", matn_rus="Q")
            Answer.objects.create(question=question, matn_uzb="A", matn_uz_kr="A", matn_rus="A", togri=True)
            cls.bilets.append(bilet)
            cls.topics.append(topic)
            cls.topic_questions[topic.pk] = question

    def create_task(self, kind="topic", **over):
        self.client.force_login(self.owner)
        targets = self.topics if kind == "topic" else self.bilets
        order = [f"{kind}:{target.pk}" for target in targets]
        data = {"title": "5 → 7 → 6 → 8", "audience": "group", "group": self.group.pk,
                "content_type": kind, "topics" if kind == "topic" else "bilets": [t.pk for t in reversed(targets)],
                "selection_order": json.dumps(order), "start_date": self.today.isoformat(), "is_active": "on", **over}
        response = self.client.post(reverse("assignments:create"), data)
        self.assertEqual(response.status_code, 302, response.context and response.context["form"].errors)
        return Assignment.objects.latest("pk")

    def finish(self, session):
        self.client.force_login(self.group_mate)
        for qid in session.question_order:
            answer = Answer.objects.get(question_id=qid, togri=True)
            response = self.client.post(reverse("submit_answer"), {"session_id": session.pk, "question_id": qid, "answer_id": answer.pk})
            self.assertEqual(response.status_code, 200)
        self.client.post(reverse("finish_test", args=[session.pk]))

    def test_teacher_sequence_is_saved_shown_and_unlocked_one_at_a_time(self):
        for kind in ("topic", "bilet"):
            task = self.create_task(kind=kind)
            targets = self.topics if kind == "topic" else self.bilets
            expected = [f"{kind}:{t.pk}" for t in targets]
            self.assertEqual(task.selection_order, expected)
            self.assertEqual([i["key"] for i in selection_items(task)], expected)
            edit = self.client.get(reverse("assignments:edit", args=[task.pk]))
            self.assertEqual(edit.context["form"].initial["selection_order"], expected)
            self.client.force_login(self.group_mate)
            for index, target in enumerate(targets):
                items = student_items(task, self.group_mate)
                self.assertEqual([i["key"] for i in items], expected)
                self.assertEqual([i["locked"] for i in items], [False] * (index + 1) + [True] * (len(targets) - index - 1))
                page = self.client.get(reverse("task_detail", args=[task.pk]))
                self.assertEqual([i["key"] for i in page.context["items"]], expected)
                if index < len(targets) - 1:
                    count = TestSession.objects.count()
                    blocked = self.client.post(reverse("start_task_item", args=[task.pk, targets[index + 1].pk]), {"kind": kind})
                    self.assertRedirects(blocked, reverse("task_detail", args=[task.pk]))
                    self.assertEqual(TestSession.objects.count(), count)
                response = self.client.post(reverse("start_task_item", args=[task.pk, target.pk]), {"kind": kind})
                session = TestSession.objects.latest("pk")
                self.assertRedirects(response, reverse("test_page", args=[session.pk]), fetch_redirect_response=False)
                self.finish(session)
            self.assertTrue(progress(task, [self.group_mate])[0].done_today)
            self.assertEqual(AssignmentCompletion.objects.filter(assignment=task, user=self.group_mate).count(), 4)
            task.delete()

    def test_direct_links_and_old_session_submissions_cannot_skip_a_topic(self):
        task = self.create_task()
        self.client.force_login(self.group_mate)
        later = self.topics[1]
        for mode in ("quick", "all", "mistakes"):
            response = self.client.get(reverse("start_mavzu_test", args=[later.pk]), {"mode": mode})
            self.assertRedirects(response, reverse("task_detail", args=[task.pk]))
        question = self.topic_questions[later.pk]
        session = TestSession.objects.create(user=self.group_mate, category=question.kategoriya, topic=later,
                                             source="mavzu", test_kind="shablon", started_at=timezone.now(), question_order=[question.pk])
        self.assertRedirects(self.client.get(reverse("test_page", args=[session.pk])), reverse("task_detail", args=[task.pk]))
        answer = question.correct_answer_for("uz")
        response = self.client.post(reverse("submit_answer"), {"session_id": session.pk, "question_id": question.pk, "answer_id": answer.pk})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"], "assignment_order")
        self.assertFalse(UserAnswer.objects.filter(session=session).exists())

    def test_direct_bilet_and_journey_links_cannot_skip(self):
        task = self.create_task(kind="bilet")
        self.client.force_login(self.group_mate)
        for params in ({}, {"from": "journey"}):
            response = self.client.get(reverse("start_shablon_test", args=[self.bilets[1].pk]), params)
            self.assertRedirects(response, reverse("task_detail", args=[task.pk]))
        self.assertFalse(TestSession.objects.filter(user=self.group_mate).exists())

    def test_finishing_an_old_later_test_does_not_receive_retroactive_credit(self):
        task = self.create_task()
        question = self.topic_questions[self.topics[1].pk]
        old = TestSession.objects.create(user=self.group_mate, category=question.kategoriya, topic=self.topics[1], source="mavzu",
                                         test_kind="shablon", started_at=timezone.now(), finished_at=timezone.now(), question_order=[question.pk])
        UserAnswer.objects.create(session=old, question=question, selected_answer=question.correct_answer_for("uz"), is_correct=True)
        record_completion(old)
        self.assertFalse(AssignmentCompletion.objects.filter(assignment=task).exists())
        self.client.force_login(self.group_mate)
        self.client.post(reverse("start_task_item", args=[task.pk, self.topics[0].pk]), {"kind": "topic"})
        self.finish(TestSession.objects.latest("pk"))
        sync_completions(task, [self.group_mate.pk])
        self.assertEqual(list(AssignmentCompletion.objects.filter(assignment=task).values_list("item_key", flat=True)), [f"topic:{self.topics[0].pk}"])
        self.assertFalse(student_items(task, self.group_mate)[1]["locked"])

    def test_invalid_duplicate_foreign_and_incomplete_sequences_are_rejected(self):
        keys = [f"topic:{t.pk}" for t in self.topics]
        self.client.force_login(self.owner)
        for order in ([keys[0], keys[0], keys[2], keys[3]], keys[:-1], keys[:-1] + ["topic:999999"], {"bad": keys}, [[1]]):
            response = self.client.post(reverse("assignments:create"), {"title": "Bad", "audience": "group", "group": self.group.pk,
                "content_type": "topic", "topics": [t.pk for t in self.topics], "selection_order": json.dumps(order),
                "start_date": self.today.isoformat(), "is_active": "on"})
            self.assertEqual(response.status_code, 200)
            self.assertIn("selection_order", response.context["form"].errors)
        self.assertFalse(Assignment.objects.exists())

    def test_legacy_assignment_remains_unlocked_without_a_saved_sequence(self):
        task = Assignment.objects.create(title="Legacy selection", audience="group", group=self.group, content_type="topic")
        task.topics.set(self.topics)
        self.assertTrue(all(not i["locked"] for i in student_items(task, self.group_mate)))

    def test_edit_without_order_keeps_saved_sequence(self):
        task = self.create_task()
        original = task.selection_order
        response = self.client.post(reverse("assignments:edit", args=[task.pk]), {"title": "Edited", "audience": "group", "group": self.group.pk,
            "content_type": "topic", "topics": [t.pk for t in self.topics], "start_date": self.today.isoformat(), "is_active": "on"})
        self.assertEqual(response.status_code, 302)
        task.refresh_from_db()
        self.assertEqual(task.selection_order, original)

    def test_mixed_bilet_and_topic_sequence_uses_the_same_saved_order(self):
        order = [f"bilet:{self.bilets[0].pk}", f"topic:{self.topics[1].pk}", f"bilet:{self.bilets[2].pk}", f"topic:{self.topics[3].pk}"]
        task = self.create_task(kind="topic", bilets=[self.bilets[0].pk, self.bilets[2].pk], topics=[self.topics[1].pk, self.topics[3].pk], selection_order=json.dumps(order))
        self.assertEqual(task.content_type, "mixed")
        self.assertEqual([item["key"] for item in selection_items(task)], order)
        self.client.force_login(self.group_mate)
        for key in order:
            kind, pk = key.split(":")
            response = self.client.post(reverse("start_task_item", args=[task.pk, pk]), {"kind": kind})
            session = TestSession.objects.latest("pk")
            self.assertEqual(response.url, reverse("test_page", args=[session.pk]))
            self.finish(session)
        self.assertTrue(progress(task, [self.group_mate])[0].done_today)

    def test_teacher_picker_numbers_match_the_students_topic_catalogue(self):
        from .topic_tests import page_groups
        self.client.force_login(self.owner)
        response = self.client.get(reverse("assignments:create"))
        field = response.context["form"].fields["topics"]
        expected = {topic["id"]: topic["number"] for group in page_groups(self.group_mate) for topic in group["topics"]}
        self.assertEqual(field.numbers, expected)
        for topic in field.queryset:
            self.assertTrue(field.label_from_instance(topic).startswith(f"{expected[topic.pk]}. "))
        question = self.topic_questions[self.topics[1].pk]
        question.use_in_topics = False
        question.save(update_fields=["use_in_topics"])
        response = self.client.get(reverse("assignments:create"))
        expected = {topic["id"]: topic["number"] for group in page_groups(self.group_mate) for topic in group["topics"]}
        self.assertEqual(response.context["form"].fields["topics"].numbers, expected)

    def test_delete_from_list_is_post_only_and_keeps_students_test_results(self):
        task = self.create_task()
        self.client.force_login(self.group_mate)
        self.client.post(reverse("start_task_item", args=[task.pk, self.topics[0].pk]), {"kind": "topic"})
        session = TestSession.objects.latest("pk")
        self.finish(session)
        answers = UserAnswer.objects.filter(session=session).count()
        self.client.force_login(self.owner)
        url = reverse("assignments:delete", args=[task.pk])
        page = self.client.get(reverse("assignments:list"))
        self.assertContains(page, f'action="{url}"')
        self.assertContains(page, "data-assignment-delete")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertRedirects(self.client.post(url), reverse("assignments:list"))
        self.assertFalse(Assignment.objects.filter(pk=task.pk).exists())
        session.refresh_from_db()
        self.assertIsNone(session.assignment_id)
        self.assertEqual(UserAnswer.objects.filter(session=session).count(), answers)

    def test_read_only_teacher_sees_no_delete_action_and_cannot_delete(self):
        task = self.create_task()
        reader = User.objects.create_user(username="task-reader", is_staff=True, unlimited=True)
        TeacherAccess.objects.create(user=reader, permissions=["tasks_view"])
        self.group.teacher = reader
        self.group.save(update_fields=["teacher"])
        self.client.force_login(reader)
        url = reverse("assignments:delete", args=[task.pk])
        page = self.client.get(reverse("assignments:list"))
        self.assertContains(page, task.title)
        self.assertNotContains(page, f'action="{url}"')
        self.assertRedirects(self.client.post(url), reverse("admin:index"), fetch_redirect_response=False)
        self.assertTrue(Assignment.objects.filter(pk=task.pk).exists())
