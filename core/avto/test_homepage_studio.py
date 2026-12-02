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

    def test_homepage_keeps_the_original_driving_film_with_scoped_styles(self):
        html = self.page()
        self.assertIn('site/studio/studio.css', html)
        self.assertIn('site/atlas/drive-hero.css', html)
        self.assertIn('site/drive/experience.js', html)
        self.assertIn('site/drive/gentra.glb', html)
        self.assertIn('class="s-drive"', html)
        self.assertIn('class="sx-head top"', html)  # the film measures the header by its .top class
        self.assertNotIn('site/atlas/atlas.css', html)  # the old site-wide styles stay off the new sections
        self.assertNotIn('site/atlas/atlas.js', html)
        self.assertLess(html.index('class="s-drive"'), html.index('id="experience"'))
        self.assertLess(html.index('id="experience"'), html.index('id="courses"'))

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

    def test_school_headline_from_the_editor_is_on_the_homepage(self):
        SchoolProfile.objects.update(headline='Editor headline')
        self.assertIn('Editor headline', self.page())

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
        # No reviews entered yet: the students' own messages from Instagram, not invented ones.
        self.assertIn('s-quotes', html)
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
        self.assertIn('Как проходит обучение в AvtoIbrat', self.page('ru'))
        self.assertIn('Улар уддалашди', self.page('uz-kr'))

    def test_wall_of_fame_shows_eight_then_offers_all_results(self):
        for i in range(10):
            GraduateAchievement.objects.create(full_name=f'Grad {i}', category='B', achievement='Passed',
                                               graduated_on=datetime.date(2026, 10, 1), is_published=True, order=i)
        html = self.page()
        self.assertEqual(html.count(' data-more data-reveal'), 2)
        self.assertIn('data-more-toggle', html)
        self.assertIn('data-lb="next"', html)

    def test_few_graduates_have_no_show_all_button(self):
        GraduateAchievement.objects.create(full_name='Only Grad', category='B', achievement='Passed',
                                           graduated_on=datetime.date(2026, 10, 1), is_published=True)
        html = self.page()
        self.assertIn('data-count="1"', html)
        self.assertNotIn('data-more-toggle', html)

    def test_quiz_result_and_signup_next_steps_are_present(self):
        html = self.page()
        self.assertIn('class="s-quiz__done" hidden', html)
        self.assertIn('Ariza yuborgandan keyin', html)
        if 'id="faq"' in html:
            self.assertIn('data-accordion', html)

    def test_hero_guard_pins_inherited_values_for_the_film(self):
        from pathlib import Path
        from django.conf import settings
        css = Path(settings.BASE_DIR, 'static/site/studio/studio.css').read_text()
        frozen, rest = css.split('/* ↑ Frozen base', 1)
        self.assertIn('.studio h2{font-size:clamp(32px,3.6vw,52px);letter-spacing:-.03em}', frozen)
        self.assertIn('.s-drive{color:#18222b}', rest)
        self.assertIn('@media (max-width:600px){body.studio{font-size:16px}}', rest)

    def test_courses_follow_licence_order_not_the_order_field(self):
        from .models import Course
        Course.objects.all().delete()
        for cat, order in (('C', 1), ('B', 2), ('BC', 3), ('A', 4)):
            Course.objects.create(category=cat, title=f'Kurs {cat}', price=1000, duration='1 oy', features='x', order=order)
        html = self.page()
        positions = [html.index(f'id="plate-{cat}"') for cat in ('A', 'B', 'BC', 'C')]
        self.assertEqual(positions, sorted(positions))
