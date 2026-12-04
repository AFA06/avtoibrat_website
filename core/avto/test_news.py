"""School news: who sees a post, the bell's unread logic, and the admin's tools."""
import json
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Assignment, Branch, StudyGroup, User
from .news_models import News, NotificationRead
from .news_views import carousel_posts
from . import notifications


def post(**kw):
    defaults = {"title": "Yangilik", "body": "Matn", "is_published": True,
                "published_at": timezone.now() - timedelta(minutes=5)}
    defaults.update(kw)
    groups = defaults.pop("groups", None)
    p = News.objects.create(**defaults)
    if groups:
        p.groups.set(groups)
    return p


class NewsVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        branch = Branch.objects.create(school_name="Avto", name="Chilonzor")
        cls.g1 = StudyGroup.objects.create(name="52", category="B", branch=branch)
        cls.g2 = StudyGroup.objects.create(name="53", category="B", branch=branch)
        cls.student = User.objects.create_user(username="s1", first_name="Ali", unlimited=True, group=cls.g1, password="x")
        cls.outsider = User.objects.create_user(username="s2", unlimited=True, group=cls.g2, password="x")

    def test_drafts_and_scheduled_posts_are_hidden_until_their_time(self):
        live = post(title="Live")
        post(title="Draft", is_published=False)
        post(title="Later", published_at=timezone.now() + timedelta(hours=2))
        self.assertEqual(list(News.visible_to(self.student)), [live])

    def test_group_posts_reach_only_that_group(self):
        mine = post(title="For 52", groups=[self.g1])
        everyone = post(title="All")
        self.assertCountEqual(News.visible_to(self.student), [mine, everyone])
        self.assertEqual(list(News.visible_to(self.outsider)), [everyone])

    def test_ended_post_leaves_carousel_and_bell_but_stays_on_news_page(self):
        ended = post(title="Old discount", category="discount", ends_at=timezone.now() - timedelta(minutes=1))
        self.assertNotIn(ended, carousel_posts(self.student))
        self.assertEqual(notifications.feed(self.student), [])
        self.client.force_login(self.student)
        page = self.client.get(reverse("news"))
        self.assertContains(page, "Old discount")
        self.assertContains(page, "Tugagan")

    def test_carousel_puts_pinned_first(self):
        older_pinned = post(title="Pinned", pinned=True, published_at=timezone.now() - timedelta(days=3))
        newer = post(title="Newer")
        self.assertEqual(carousel_posts(self.student)[:2], [older_pinned, newer])

    def test_dashboard_shows_the_carousel_and_hidden_post_is_404(self):
        post(title="Yangi filial ochildi")
        draft = post(title="Secret", is_published=False)
        self.client.force_login(self.student)
        dash = self.client.get(reverse("dashboard"))
        self.assertContains(dash, "Yangi filial ochildi")
        self.assertContains(dash, "data-carousel")
        self.assertEqual(self.client.get(reverse("news_detail", args=[draft.pk])).status_code, 404)

    def test_dashboard_shows_a_post_once_then_only_the_news_page_has_it(self):
        post(title="Yangi filial ochildi")
        self.client.force_login(self.student)
        self.assertContains(self.client.get(reverse("dashboard")), "Yangi filial ochildi")
        again = self.client.get(reverse("dashboard"))
        self.assertNotContains(again, "Yangi filial ochildi")
        self.assertNotContains(again, "data-carousel")
        self.assertContains(self.client.get(reverse("news")), "Yangi filial ochildi")
        # Seeing it on the dashboard does not clear the bell.
        self.assertEqual(sum(i["unread"] for i in notifications.feed(self.student)), 1)

    def test_a_post_opened_from_the_bell_does_not_appear_on_the_dashboard(self):
        p = post(title="Bell first")
        self.client.force_login(self.student)
        self.client.get(reverse("news_detail", args=[p.pk]))
        self.assertNotContains(self.client.get(reverse("dashboard")), "Bell first")

    def test_news_page_filters_by_category(self):
        post(title="Chegirma 20%", category="discount")
        post(title="Yangi savollar qo‘shildi", category="questions")
        self.client.force_login(self.student)
        page = self.client.get(reverse("news") + "?tur=discount")
        self.assertContains(page, "Chegirma 20%")
        self.assertNotContains(page, "Yangi savollar qo‘shildi</h3>")

    def test_russian_reader_gets_russian_text_or_the_uzbek_fallback(self):
        from django.utils import translation
        p = post(title="Yangi filial", title_ru="Новый филиал", body="Matn")
        with translation.override("ru"):
            self.assertEqual(p.l_title, "Новый филиал")
            self.assertEqual(p.l_body, "Matn")


class BellTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user(username="s1", unlimited=True, password="x")

    def setUp(self):
        self.client.force_login(self.student)

    def feed(self):
        return self.client.get(reverse("notifications")).json()

    def test_unread_until_opened(self):
        p = post(title="Qoidalar yangilandi", category="rules")
        data = self.feed()
        self.assertEqual(data["unread"], 1)
        self.assertEqual(data["items"][0]["title"], "Qoidalar yangilandi")
        self.client.get(reverse("news_detail", args=[p.pk]))
        self.assertEqual(self.feed()["unread"], 0)
        self.assertFalse(self.feed()["items"][0]["unread"])

    def test_mark_one_and_mark_all(self):
        a, b = post(title="A"), post(title="B")
        r = self.client.post(reverse("notifications_read"), json.dumps({"keys": [a.notification_key]}), content_type="application/json")
        self.assertEqual(r.json()["unread"], 1)
        r = self.client.post(reverse("notifications_read"), json.dumps({"all": True}), content_type="application/json")
        self.assertEqual(r.json()["unread"], 0)
        self.assertEqual(NotificationRead.objects.filter(user=self.student).count(), 2)

    def test_mark_read_ignores_foreign_keys(self):
        self.client.post(reverse("notifications_read"), json.dumps({"keys": ["evil:1", 5, "news:x" * 20]}), content_type="application/json")
        self.assertEqual(NotificationRead.objects.count(), 0)

    def test_silent_and_old_posts_do_not_ring(self):
        post(title="Quiet", notify=False)
        post(title="Ancient", published_at=timezone.now() - timedelta(days=90))
        self.assertEqual(self.feed()["items"], [])
        self.assertEqual(self.feed()["unread"], 0)

    def test_new_task_appears_in_the_bell(self):
        task = Assignment.objects.create(title="Bilet 5 ni yeching", audience="individual")
        task.recipients.add(self.student)
        items = self.feed()["items"]
        self.assertEqual(items[0]["key"], f"task:{task.pk}")
        self.assertEqual(self.feed()["unread"], 1)

    def test_bell_is_in_the_panel(self):
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "data-bell")
        self.assertContains(page, reverse("news"))

    def test_bell_needs_login(self):
        self.client.logout()
        self.assertNotEqual(self.client.get(reverse("notifications")).status_code, 200)


class NewsAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_superuser(username="owner", password="x")
        cls.teacher = User.objects.create_user(username="t", is_staff=True, password="x")
        cls.student = User.objects.create_user(username="s1", first_name="Ali", last_name="Valiyev", unlimited=True, password="x")

    def setUp(self):
        self.client.force_login(self.owner)

    def data(self, **kw):
        d = {"category": "discount", "title": "Chegirma 30%", "body": "Faqat shu hafta!",
             "published_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "notify": "on", "action": "publish"}
        d.update(kw)
        return d

    def test_only_the_owner_manages_news(self):
        self.client.force_login(self.teacher)
        self.assertNotEqual(self.client.get(reverse("news_admin:list")).status_code, 200)
        self.client.post(reverse("news_admin:create"), self.data())
        self.assertFalse(News.objects.exists())

    def test_publish_now_reaches_students(self):
        r = self.client.post(reverse("news_admin:create"), self.data())
        self.assertRedirects(r, reverse("news_admin:list"))
        p = News.objects.get()
        self.assertEqual(p.status, "live")
        self.assertEqual(p.created_by, self.owner)
        self.assertEqual(list(News.visible_to(self.student)), [p])

    def test_draft_and_schedule(self):
        self.client.post(reverse("news_admin:create"), self.data(action="draft"))
        self.assertEqual(News.objects.get().status, "draft")
        later = (timezone.localtime() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("news_admin:create"), self.data(title="Ertaga", published_at=later))
        self.assertEqual(News.objects.get(title="Ertaga").status, "scheduled")
        self.assertEqual(list(News.visible_to(self.student)), [])

    def test_validation(self):
        bad = self.client.post(reverse("news_admin:create"), self.data(link_url="javascript:alert(1)"))
        self.assertContains(bad, "bilan boshlansin")
        early = (timezone.localtime() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        bad = self.client.post(reverse("news_admin:create"), self.data(ends_at=early))
        self.assertContains(bad, "e’lon vaqtidan keyin")
        self.assertFalse(News.objects.exists())

    def test_image_upload_and_remove(self):
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        buf = BytesIO()
        Image.new("RGB", (32, 18), "red").save(buf, "PNG")
        image = SimpleUploadedFile("cover.png", buf.getvalue(), content_type="image/png")
        self.client.post(reverse("news_admin:create"), {**self.data(), "image": image})
        p = News.objects.get()
        self.assertTrue(p.image.name.startswith("db/"))
        self.client.post(reverse("news_admin:edit", args=[p.pk]), self.data(remove_image="on"))
        p.refresh_from_db()
        self.assertFalse(p.image)
        from .models import StoredFile
        self.assertFalse(StoredFile.objects.exists())

    def test_actions_hide_pin_duplicate_delete(self):
        p = post(title="Asl")
        url = lambda action, obj=p: reverse("news_admin:action", args=[obj.pk, action])
        self.client.post(url("hide"))
        p.refresh_from_db(); self.assertFalse(p.is_published)
        self.client.post(url("publish"))
        self.client.post(url("pin"))
        p.refresh_from_db(); self.assertTrue(p.is_published and p.pinned)
        self.client.post(url("duplicate"))
        copy = News.objects.exclude(pk=p.pk).get()
        self.assertEqual(copy.status, "draft")
        NotificationRead.objects.create(user=self.student, key=p.notification_key)
        self.client.post(url("delete"))
        self.assertFalse(News.objects.filter(pk=p.pk).exists())
        self.assertFalse(NotificationRead.objects.filter(key=p.notification_key).exists())

    def test_edit_page_shows_who_read_it(self):
        p = post(title="Hammaga")
        NotificationRead.objects.create(user=self.student, key=p.notification_key)
        page = self.client.get(reverse("news_admin:edit", args=[p.pk]))
        self.assertContains(page, "Ali Valiyev")
        self.assertContains(page, "O‘qidi")
        listing = self.client.get(reverse("news_admin:list"))
        self.assertContains(listing, "<b>1</b><span class=\"sd-muted\"> / 1</span>", html=False)
