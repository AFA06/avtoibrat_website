"""Homepage content taken from the school's Instagram: shown until the owner adds the real records in the admin."""
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import instagram
from .models import GraduateAchievement, SchoolProfile, TeamMember, Testimonial


class InstagramContentTests(TestCase):
    def test_every_picture_is_bundled(self):
        for path in [p["image"] for p in instagram.posts()] + instagram.RESULT_PHOTOS + [
                instagram.MENTOR_PHOTO, instagram.CLASS_PHOTO]:
            self.assertTrue(finders.find(path), path)

    def test_homepage_shows_instagram_blocks_while_the_admin_lists_are_empty(self):
        page = self.client.get(reverse("home"))
        self.assertContains(page, 'id="instagram"')
        self.assertContains(page, "s-mentor")                      # the mentor instead of an empty team
        self.assertContains(page, instagram.RESULT_PHOTOS[0].rsplit("/", 1)[1])
        self.assertContains(page, instagram.REVIEWS[0][0])
        self.assertContains(page, SchoolProfile.current().instructor_name)

    def test_real_records_from_the_admin_take_their_place(self):
        TeamMember.objects.create(full_name="Ali Valiyev", position="Instruktor", role="instructor")
        GraduateAchievement.objects.create(full_name="Aziza N.", category="B", achievement="Bittada o‘tdi",
                                           graduated_on=timezone.now().date(), is_published=True)
        Testimonial.objects.create(full_name="Sardor", location="Toshkent", title="", text="Zo‘r ustoz")
        page = self.client.get(reverse("home"))
        self.assertNotContains(page, "s-mentor")
        self.assertNotContains(page, "s-passday")
        self.assertNotContains(page, instagram.REVIEWS[0][0])
        self.assertContains(page, "Ali Valiyev")
