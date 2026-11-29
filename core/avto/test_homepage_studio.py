"""Regression tests for the redesigned public homepage (site/studio templates)."""
import datetime

from django.test import TestCase

from .models import Course, GraduateAchievement, SchoolProfile, Testimonial


class StudioHomepageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        SchoolProfile.objects.all().delete()
        cls.school = SchoolProfile.objects.create(
            brand_name='Test School', instructor_name='Owner', headline='H', intro='Intro text', phone='+998901234567',
            address='Chilonzor 1', hours='9–18', years_experience=7, graduates=1200, pass_rate=90, is_demo=False)

    def page(self, lang='uz'):
        return self.client.get(f'/{lang}/').content.decode()

    def test_homepage_uses_only_the_new_stylesheet_and_no_scroll_pinned_film(self):
        html = self.page()
        self.assertIn('site/studio/studio.css', html)
        self.assertNotIn('site/atlas/atlas.css', html)
        self.assertNotIn('drive/experience.js', html)
        self.assertNotIn('ScrollTrigger', html)

    def test_inner_pages_keep_their_styles_and_get_the_new_header(self):
        html = self.client.get('/uz/contact/').content.decode()
        self.assertIn('site/atlas/atlas.css', html)
        self.assertIn('class="sx-head"', html)

    def test_every_active_course_has_a_plate_panel_price_and_signup_link(self):
        html = self.page()
        for course in Course.objects.filter(is_active=True):
            self.assertIn(f'id="plate-{course.category}"', html)
            self.assertIn(f'id="course-{course.category}"', html)
            self.assertIn(f'data-category="{course.category}"', html)
        hidden = Course.objects.filter(is_active=True).first()
        hidden.is_active = False
        hidden.save()
        self.assertNotIn(f'id="plate-{hidden.category}"', self.page())

    def test_school_figures_appear_once_and_demo_figures_are_labelled(self):
        html = self.page()
        self.assertEqual(html.count('>90%<'), 1)
        self.assertNotIn('namuna sifatida', html)
        SchoolProfile.objects.update(is_demo=True)
        self.assertIn('namuna sifatida', self.page())

    def test_wall_of_fame_shows_only_consented_graduates_with_their_quote(self):
        GraduateAchievement.objects.create(full_name='Shown Grad', category='B', achievement='Passed', quote='Men uddaladim',
                                           graduated_on=datetime.date(2026, 10, 1), is_published=True)
        GraduateAchievement.objects.create(full_name='Private Grad', category='B', achievement='Passed',
                                           graduated_on=datetime.date(2026, 10, 1), is_published=False)
        html = self.page()
        self.assertIn('Shown Grad', html)
        self.assertIn('Men uddaladim', html)
        self.assertNotIn('Private Grad', html)
        self.assertIn('haydovchilik guvohnomasi emas', html)

    def test_reviews_show_real_entries_or_an_honest_empty_state(self):
        html = self.page()
        self.assertIn('Hozircha bu yerda fikrlar yo‘q', html)
        self.assertNotIn('data-voices', html)
        Testimonial.objects.create(full_name='Real Student', location='Toshkent', title='', text='Yaxshi maktab', rating=4, category='B')
        html = self.page()
        self.assertIn('Real Student', html)
        self.assertIn('B toifa', html)
        self.assertIn('Baho: 5 dan 4', html)

    def test_signup_form_keeps_fields_honeypot_and_errors(self):
        response = self.client.post('/uz/', {'name': '', 'phone': '12', 'category': 'C', 'website': ''})
        self.assertEqual(response.status_code, 400)
        html = response.content.decode()
        for field in ('name="name"', 'name="phone"', 'name="category"', 'name="message"', 'name="website"', 'csrfmiddlewaretoken'):
            self.assertIn(field, html)
        self.assertIn('aria-invalid="true"', html)
        self.assertIn('value="C" checked', html)

    def test_translations_render_in_russian_and_cyrillic(self):
        self.assertIn('Дорога начинается с вас.', self.page('ru'))
        self.assertIn('Йўл сиздан бошланади.', self.page('uz-kr'))
