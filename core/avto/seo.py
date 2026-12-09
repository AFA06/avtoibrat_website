"""Search engines and AI assistants: robots.txt, sitemap.xml, llms.txt and the data behind the <head> tags.

Only the public pages (home, instructors, FAQ, contact) are offered to crawlers; the student cabinet,
exams and the admin panel are private and stay out of the index. Every public page exists in three
languages (/uz/, /uz-kr/, /ru/); the sitemap and the hreflang tags tell Google they are one page.

Numbers on the home page (graduates, pass rate) are left out of the structured data while the school
profile is still marked as a demo (`SchoolProfile.is_demo`): search engines must not learn placeholders.
"""
import json

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.http import HttpResponse
from django.templatetags.static import static
from django.urls import reverse, translate_url
from django.utils import translation
from django.views.decorators.cache import cache_page

from .models import FAQ, SchoolProfile

SITE_URL = "https://avtoibrat.uz"
PUBLIC_PAGES = ("home", "team", "faq", "contact")
HREFLANG = {"uz": "uz", "uz-kr": "uz-Cyrl", "ru": "ru"}
OG_LOCALE = {"uz": "uz_UZ", "uz-kr": "uz_UZ", "ru": "ru_RU"}

# Private areas: never worth crawling, and the login form is no landing page.
DISALLOW = ["/admin/", "/media/questions/", "/*/dashboard/", "/*/profile/", "/*/test-session/", "/*/real_imtihon/",
            "/*/login/", "/*/change-temporary-password/", "/i18n/"]
# AI assistants and AI search: allowed by name, so the school can be found and cited in answers.
AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "PerplexityBot",
           "Google-Extended", "Applebot-Extended", "YandexBot", "Bingbot"]


def site_url():
    return getattr(settings, "SITE_URL", SITE_URL).rstrip("/")


def social_links(school):
    return [url for url in (school.telegram, school.instagram, school.youtube) if url]


@cache_page(60 * 60)
def robots_txt(request):
    lines = ["User-agent: *", "Allow: /", *(f"Disallow: {path}" for path in DISALLOW), ""]
    for bot in AI_BOTS:
        lines += [f"User-agent: {bot}", "Allow: /", *(f"Disallow: {path}" for path in DISALLOW), ""]
    lines.append(f"Sitemap: {site_url()}/sitemap.xml")
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


class PublicPagesSitemap(Sitemap):
    """The four public pages in all three languages, each listing its other-language versions."""
    i18n = True
    alternates = True
    x_default = True
    protocol = "https"

    def items(self):
        return list(PUBLIC_PAGES)

    def location(self, name):
        return reverse(name)

    def priority(self, name):
        return 1.0 if name == "home" else 0.7

    def changefreq(self, name):
        return "weekly" if name == "home" else "monthly"

    def get_domain(self, site=None):
        return site_url().split("://", 1)[1]

    def get_urls(self, *args, **kwargs):
        """Django writes the site's own language codes (uz-kr) as hreflang and points x-default at «/» (a
        redirect). Search engines want ISO codes (uz-Cyrl) and a real page, the same as the <head> tags."""
        urls = super().get_urls(*args, **kwargs)
        for url in urls:
            uz_page = next((a["location"] for a in url.get("alternates", []) if a["lang_code"] == "uz"), None)
            for alternate in url.get("alternates", []):
                if alternate["lang_code"] == "x-default" and uz_page:
                    alternate["location"] = uz_page
                else:
                    alternate["lang_code"] = HREFLANG.get(alternate["lang_code"], alternate["lang_code"])
        return urls


SITEMAPS = {"pages": PublicPagesSitemap}


@cache_page(60 * 60)
def llms_txt(request):
    """A plain-text summary for AI assistants (the llms.txt convention): who the school is and where to look."""
    school = SchoolProfile.current()
    base = site_url()
    lines = [
        f"# {school.brand_name or 'AvtoIbrat'} — avtomaktab (haydovchilik maktabi), Toshkent",
        "",
        f"> {school.brand_name or 'AvtoIbrat'} is a driving school in Tashkent, Uzbekistan, founded by instructor "
        f"{school.instructor_name}. It teaches theory and practical driving for a driver's licence (prava, "
        "haydovchilik guvohnomasi) and gives its students an online platform to prepare for the official "
        "theory exam: real-exam simulation (20 questions), tests by topic, road signs and digital tests.",
        "",
        "Languages: Uzbek (Latin), Uzbek (Cyrillic), Russian.",
        "",
        "## Contacts",
        f"- Phone: {school.phone}",
        f"- City: {school.address}, Uzbekistan",
        f"- Hours: {school.hours}",
        *(f"- {name}: {url}" for name, url in (("Telegram", school.telegram), ("Instagram", school.instagram),
                                                 ("YouTube", school.youtube)) if url),
        f"- Website: {base}/",
        "",
        "## Pages",
        f"- [Home / Bosh sahifa]({base}/uz/): courses, instructors, location, how to enrol",
        f"- [Instructors / Instruktorlar]({base}/uz/team/)",
        f"- [FAQ / Savollar]({base}/uz/faq/): enrolment, payment, practical lessons, the online platform",
        f"- [Contact / Aloqa]({base}/uz/contact/)",
        f"- Russian version: {base}/ru/ · Cyrillic Uzbek: {base}/uz-kr/",
        "",
        "## Online exam platform",
        "Enrolled students sign in with a login from the school (no public sign-up). The platform covers the "
        "official Uzbekistan driving theory question bank (bilets), topic tests, road signs and exam simulation.",
        "",
    ]
    faqs = list(FAQ.objects.filter(is_active=True).order_by("order")[:20])
    if faqs:
        lines += ["## FAQ", *(f"- Q: {f.question}\n  A: {' '.join(f.answer.split())}" for f in faqs), ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def _absolute(path):
    return site_url() + path


def head_context(request, school, page=None):
    """Canonical URL, language versions, Open Graph and JSON-LD for a public page."""
    lang = translation.get_language() or "uz"
    path = request.path
    canonical = _absolute(path)
    alternates = []
    for code, hreflang in HREFLANG.items():
        alternates.append({"hreflang": hreflang, "href": _absolute(translate_url(path, code))})
    alternates.append({"hreflang": "x-default", "href": _absolute(translate_url(path, "uz"))})
    image = _absolute(static("brand/og-image.png").split("?", 1)[0])

    business = {
        "@type": "DrivingSchool",
        "@id": f"{site_url()}/#school",
        "name": school.brand_name or "AvtoIbrat",
        "alternateName": ["Avtoibrat", "AvtoIbrat avtomaktab", "Avto Ibrat", "Автоибрат"],
        "url": f"{site_url()}/",
        "logo": _absolute(static("brand/icon.png").split("?", 1)[0]),
        "image": image,
        "telephone": school.phone,
        "priceRange": "$$",
        "areaServed": {"@type": "City", "name": "Tashkent"},
        "address": {"@type": "PostalAddress", "addressLocality": "Toshkent", "addressRegion": "Toshkent",
                    "addressCountry": "UZ", "streetAddress": school.address},
        "founder": {"@type": "Person", "name": school.instructor_name, "jobTitle": "Driving instructor",
                    "sameAs": social_links(school)},
        "sameAs": social_links(school),
        "knowsLanguage": ["uz", "ru"],
    }
    if school.latitude is not None and school.longitude is not None:
        business["geo"] = {"@type": "GeoCoordinates", "latitude": float(school.latitude),
                           "longitude": float(school.longitude)}
    if school.map_url:
        business["hasMap"] = school.map_url
    graph = [
        business,
        {"@type": "WebSite", "@id": f"{site_url()}/#website", "url": f"{site_url()}/",
         "name": school.brand_name or "AvtoIbrat", "inLanguage": ["uz", "uz-Cyrl", "ru"],
         "publisher": {"@id": f"{site_url()}/#school"}},
    ]
    if page == "faq":
        faqs = FAQ.objects.filter(is_active=True).order_by("order")
        if faqs:
            graph.append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": f.question,
                 "acceptedAnswer": {"@type": "Answer", "text": " ".join(f.answer.split())}} for f in faqs]})
    data = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    # Inside <script>, «</» or «<!--» in a text field must not end the block.
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return {
        "canonical": canonical,
        "alternates": alternates,
        "og_image": image,
        "og_locale": OG_LOCALE.get(lang, "uz_UZ"),
        "og_locale_alternates": [v for k, v in OG_LOCALE.items() if k != lang and v != OG_LOCALE.get(lang)],
        "jsonld": data,
    }
