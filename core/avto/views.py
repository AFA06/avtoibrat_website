import secrets
import json
import mimetypes
import os
import re
import logging
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language, gettext_lazy as _, override
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.hashers import check_password
from django.http import JsonResponse, FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.contrib.auth import get_user_model
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST, require_http_methods, require_safe
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum, F, ExpressionWrapper, DurationField

from . import exam_countdown
from .leaderboard import PERIODS, build as build_leaderboard
from .animation_scenarios import scenario_for
from . import real_exam
from .models import (
    TeamMember, Testimonial, GraduateAchievement, FAQ, SchoolProfile, Course, Video,
    ContactMessage, PdfMaterial, RoadSignCategory, RoadSign,
    ContactPerson, TestSession, Question, TestCategory,
    Answer, UserAnswer, SavedQuestion, UserDevice, StatisticsReset, Topic, SimilarGroup, get_device_id, normalize_phone,
    DEVICE_COOKIE
)

from . import lockout
from .public_site import CATEGORIES, CONTACT_TOPICS, handle_consult_form, handle_contact_form
from .road_signs import ordered_categories, sorted_signs
from . import instagram, journey, legal, review, topic_tests
from .marathon import MINUTES_PER_QUESTION, SOURCE as MARATHON_SOURCE
from .middleware import ADMIN_ACTIVITY_KEY, ADMIN_IDLE_SECONDS
from .news_views import unseen_carousel_posts

User = get_user_model()

CONTENT_LANGUAGES = tuple(code for code, _ in User.GROUP_LANGUAGE_CHOICES)


def _content_language(user, requested=None):
    """The language of questions and answers: what the student picked in the test, else their group's."""
    return requested if requested in CONTENT_LANGUAGES else user.group_language


_LANGUAGE_PREFIX_RE = re.compile(
    r"^/(%s)(/|$)" % "|".join(re.escape(code) for code, _ in settings.LANGUAGES)
)


@require_http_methods(["POST"])
def set_site_language(request):
    """Switch the site's UI language and redirect under the new prefix.

    Django's stock set_language view relies on resolve()/reverse() to
    translate the redirect target to the new language prefix. In this
    project that round trip was returning the URL unchanged (confirmed by
    direct testing), so the language never actually switched. Since every
    page here uses a single, fixed language-code prefix (no per-view
    translated path segments), rewriting the prefix directly is simpler
    and reliable.
    """
    language = request.POST.get("language")
    next_url = request.POST.get("next") or "/"

    if not next_url.startswith("/") or not url_has_allowed_host_and_scheme(next_url, allowed_hosts=set()):
        next_url = "/"

    if not language or language not in dict(settings.LANGUAGES):
        return HttpResponseRedirect(next_url)

    path = _LANGUAGE_PREFIX_RE.sub("/", next_url, count=1)
    response = HttpResponseRedirect(f"/{language}{path}")
    response.set_cookie(settings.LANGUAGE_COOKIE_NAME, language)
    return response


RESTART_URL_NAMES = {
    ("shablon", "shablon"): "start_shablon_test",
    ("shablon", "mavzu"): "start_mavzu_test",
    ("shablon", "ohshash"): "start_ohshash_test",
    ("shablon", "saqlangan"): "start_saqlangan_test",
    ("shablon", "marafon"): "marathon",
    ("shablon", "raqamli"): "raqamli_testlar",
}

# Restart targets that are plain pages, not «start test for category N».
RESTART_WITHOUT_CATEGORY = ("start_saqlangan_test", "marathon", "raqamli_testlar")

LIST_URL_NAMES = {
    ("shablon", "shablon"): "shablon_test",
    ("shablon", "mavzu"): "mavzulashtirilgan",
    ("shablon", "ohshash"): "ohshash_savollar",
    ("shablon", "saqlangan"): "saqlangan",
    ("shablon", "marafon"): "marathon",
    ("shablon", "raqamli"): "raqamli_testlar",
    ("real", "shablon"): "real_imtihon",
}

LIST_LABELS = {
    "shablon_test": _("Shablon testlar"),
    "mavzulashtirilgan": _("Mavzulashtirilgan testlar"),
    "ohshash_savollar": _("Oʻxshash savollar"),
    "saqlangan": _("Saqlangan testlar"),
    "marathon": _("Marafon"),
    "raqamli_testlar": _("Raqamli testlar"),
    "real_imtihon": _("Real imtihon"),
}

def index(request):
    """Public home page: the school, courses and prices, the exam platform and a sign-up form."""
    form_errors, form_values = {}, {}
    if request.method == "POST":
        ok, form_errors, form_values = handle_consult_form(request.POST)
        if ok:
            messages.success(request, _("Rahmat! So‘rovingiz qabul qilindi — tez orada sizga qo‘ng‘iroq qilamiz."))
            return redirect(reverse("home") + "#apply")

    # Licence order (A, B, BC, C, D), whatever «order» numbers the courses have in the database.
    courses = sorted(Course.objects.filter(is_active=True),
                     key=lambda c: (CATEGORIES.index(c.category) if c.category in CATEGORIES else len(CATEGORIES), c.order, c.pk))
    teachers = list(TeamMember.objects.filter(role="teacher", is_active=True).order_by("order", "pk"))
    instructors = list(TeamMember.objects.filter(role="instructor", is_active=True).order_by("order", "pk"))
    return render(request, "index.html", {
        "school": SchoolProfile.current(),
        "courses": courses,
        "taught": {course.category for course in courses},
        "teachers": teachers,
        "instructors": instructors,
        "team": teachers + instructors,
        "course_letters": ", ".join(course.category for course in courses),
        "videos": Video.objects.filter(is_active=True)[:7],
        "testimonials": Testimonial.objects.order_by("-created_at", "-pk")[:8],
        "graduates": GraduateAchievement.objects.filter(is_published=True)[:12],
        "faqs": FAQ.objects.filter(is_active=True)[:6],
        "instagram_posts": instagram.posts(),
        "instagram_url": SchoolProfile.current().instagram if SchoolProfile.current() else instagram.PROFILE_URL,
        "instagram_followers": instagram.FOLLOWERS,
        "instagram_results": instagram.RESULT_PHOTOS,
        "instagram_results_reel": instagram.RESULTS_REEL,
        "instagram_reviews": instagram.reviews(),
        "mentor_photo": instagram.MENTOR_PHOTO,
        "class_photo": instagram.CLASS_PHOTO,
        "form_errors": form_errors,
        "form_values": form_values,
        "categories": CATEGORIES,
    }, status=400 if form_errors else 200)


LEGAL_PAGES = {
    "terms": ("terms", _("Foydalanish shartlari")),
    "guide": ("guide", _("Foydalanish yo‘riqnomasi")),
}
LEGAL_LANGUAGES = {"uz": "uz", "uz-kr": "kr", "ru": "ru"}


def _legal_page(request, page):
    """Terms of use and the user guide: public pages, written separately for each site language."""
    slug, title = LEGAL_PAGES[page]
    lang = LEGAL_LANGUAGES.get(request.LANGUAGE_CODE, "uz")
    # A signed-in student reads the document inside the panel, with the sidebar and a way back.
    in_panel = request.user.is_authenticated and not request.user.is_staff
    return render(request, "legal/panel.html" if in_panel else "legal/page.html", {
        "page": page,
        "title": title,
        "content_template": f"legal/content/{slug}.{lang}.html",
        "terms_version": legal.TERMS_VERSION,
    })


def terms(request):
    return _legal_page(request, "terms")


def guide(request):
    return _legal_page(request, "guide")


def error(request, exception=None):
    """«Dead end» page: the 404 handler, also reachable at /error/."""
    return render(request, "404.html", {"school": SchoolProfile.current()}, status=404)


def contact(request):
    """Contact page: how to reach the school, the people to call, and a «write to us» form."""
    form_errors, form_values = {}, {}
    if request.method == "POST":
        ok, form_errors, form_values = handle_contact_form(request.POST)
        if ok:
            messages.success(request, _("Rahmat! Xabaringiz yuborildi — tez orada javob beramiz."))
            return redirect(reverse("contact") + "#write")

    return render(request, "contact.html", {
        "school": SchoolProfile.current(),
        "contacts": ContactPerson.objects.filter(is_active=True),
        "topics": CONTACT_TOPICS,
        "form_errors": form_errors,
        "form_values": form_values,
    }, status=400 if form_errors else 200)


def faq(request):
    return render(request, "faq.html", {
        "school": SchoolProfile.current(),
        "faqs": FAQ.objects.filter(is_active=True),
    })


def team(request):
    return render(request, "team.html", {
        "school": SchoolProfile.current(),
        "team_members": TeamMember.objects.filter(is_active=True).order_by("order", "pk"),
    })


LOGIN_ROLES = ("student", "staff")


def _staff_login_next(request):
    source = request.POST if request.method == "POST" else request.GET
    target = source.get("next", "")
    if (
        target.startswith(reverse("admin:index"))
        and target.split("?", 1)[0] != reverse("admin:login")
        and url_has_allowed_host_and_scheme(target, allowed_hosts=set())
    ):
        return target
    return None


def _login_redirect(request, role, **params):
    params["role"] = role
    if role == "staff" and (target := _staff_login_next(request)):
        params["next"] = target
    return redirect(f"{reverse('login')}?{urlencode(params)}")


log = logging.getLogger("avto")


def csrf_failure(request, reason=""):
    """A form sent with an out-of-date security token (CSRF_FAILURE_VIEW).

    On the login page this is usually harmless: the page was left open in one tab while someone signed
    in or out in another tab (signing in renews the token). That form goes back to the login page with
    a plain «the page was out of date, enter again»; nothing from the refused request is used. Every
    other form keeps Django's refusal (403).
    """
    from django.views.csrf import csrf_failure as django_csrf_failure

    log.info("CSRF refused %s: %s", request.path, reason)
    if request.method == "POST" and request.path == reverse("login"):
        role = request.POST.get("role")
        params = {"error": "expired", "role": role if role in LOGIN_ROLES else "student"}
        return redirect(f"{reverse('login')}?{urlencode(params)}")
    return django_csrf_failure(request, reason=reason)


@never_cache
@require_safe
def admin_login(request):
    if request.user.is_active and request.user.is_staff:
        return redirect(_staff_login_next(request) or "admin:index")
    return _login_redirect(request, "staff")


@never_cache
@require_POST
def admin_logout(request):
    logout(request)
    return _login_redirect(request, "staff")


@never_cache
@require_POST
def admin_activity(request):
    if not request.user.is_staff or not request.user.is_active:
        return JsonResponse({}, status=401)
    request.session[ADMIN_ACTIVITY_KEY] = int(timezone.now().timestamp())
    return JsonResponse({"idle_seconds": ADMIN_IDLE_SECONDS})


def _username_for_phone(phone):
    """Return the username owning this phone number, or None if there is not exactly one."""
    target = normalize_phone(phone)
    if not target:
        return None
    usernames = [
        username
        for username, stored in User.objects.exclude(phone="").values_list("username", "phone")
        if normalize_phone(stored) == target
    ]
    return usernames[0] if len(usernames) == 1 else None


DEVICE_COOKIE_AGE = 2 * 365 * 24 * 3600


def _register_device(request, user, device_id):
    """Remember this browser for the student. False when it would exceed their device limit.

    A device over the limit is not saved, so trying again cannot sneak it in. Staff are not limited.
    """
    device = user.devices.filter(device_id=device_id).first()
    if device:
        device.user_agent = request.META.get("HTTP_USER_AGENT", "")[:500]
        device.save()
        return True
    if not (user.is_staff or user.is_superuser) and user.devices.count() >= user.allowed_devices:
        return False
    UserDevice.objects.create(
        user=user, device_id=device_id,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
        ip_address=lockout.client_ip(request) or "0.0.0.0",
    )
    return True


@never_cache
def login_view(request):
    if request.method == "POST":
        role = request.POST.get("role")
        if role not in LOGIN_ROLES:
            role = "student"

        # Signing in means agreeing to the terms of use: the box on the form must be ticked.
        if not legal.accepted(request.POST):
            return _login_redirect(request, role, error="terms")

        identifier = request.POST.get("username", "").strip()
        username = _username_for_phone(identifier) if role == "student" else identifier
        user = authenticate(
            request,
            username=username,
            password=request.POST.get("password"),
        ) if username else None

        if not user and getattr(request, "inactive_account", False):
            return _login_redirect(request, role, expired=1)
        if not user and username and lockout.locked_for(username):
            return _login_redirect(request, role, error="locked", minutes=lockout.minutes_left(username))
        if not user or (role == "staff" and not user.is_staff):
            return _login_redirect(request, role, error="invalid")

        user.sync_active_status()
        if not user.is_active:
            logout(request)
            request.session.flush()
            return _login_redirect(request, role, expired=1)

        device_id = get_device_id(request) or secrets.token_urlsafe(24)
        if not _register_device(request, user, device_id):
            return _login_redirect(request, role, device_limit=1)

        auth_login(request, user)
        if user.is_staff:
            request.session.pop(ADMIN_ACTIVITY_KEY, None)
            request.session.set_expiry(0)
        legal.record_acceptance(user)
        destination = (_staff_login_next(request) or "admin:index") if role == "staff" else "dashboard"
        if user.requires_password_change:
            request.session["post_password_change"] = destination
            destination = "change_temporary_password"
        response = redirect(destination)
        response.set_cookie(
            DEVICE_COOKIE, device_id, max_age=DEVICE_COOKIE_AGE, httponly=True,
            secure=settings.SESSION_COOKIE_SECURE, samesite="Lax",
        )
        return response

    return render(request, "dashboard/login.html")


@never_cache
@login_required
def change_temporary_password(request):
    user = request.user
    default_destination = "admin:index" if user.is_staff else "dashboard"
    if not user.requires_password_change:
        return redirect(default_destination)

    form = SetPasswordForm(user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        old_hash = user.password
        if check_password(form.cleaned_data["new_password1"], old_hash):
            form.add_error("new_password1", _("Vaqtinchalik paroldan boshqa parol tanlang."))
        else:
            form.save(commit=False)
            updated = User.objects.filter(pk=user.pk, is_staff=True, password=old_hash, must_change_password=True).update(
                password=user.password, must_change_password=False,
            )
            if not updated:
                logout(request)
                return redirect("login")
            update_session_auth_hash(request, user)
            return redirect(request.session.pop("post_password_change", default_destination))

    return render(request, "dashboard/change_temporary_password.html", {"form": form})


def forgot_login(request):
    role = request.GET.get("role")
    return render(request, "dashboard/forgotlogin.html", {
        "contacts": ContactPerson.objects.filter(is_active=True),
        "school_phone": settings.SCHOOL_CONTACT_PHONE,
        "back_role": role if role in LOGIN_ROLES else "",
    })


@require_POST
def user_logout(request):
    logout(request)
    return redirect("login")


@login_required
def profile(request):
    student = User.objects.select_related("group__branch", "group__teacher").get(pk=request.user.pk)
    return render(request, "dashboard/profile.html", {"student": student})

@never_cache
@login_required
def dashboard(request):
    user = request.user
    user.sync_active_status()

    if not user.is_active:
        logout(request)
        request.session.flush()
        return redirect("/login/?expired=1")

    if user.is_staff:
        return redirect("admin:index")

    return render(request, "dashboard/dashboard.html", {
        "user": user,
        "journey": journey.build(user),
        "news": unseen_carousel_posts(user),
        "countdown": exam_countdown.build(user),
        **_with_solving(_student_stats(user), _week_solving(user)),
        "weak_topics": _weak_topics(user),
    })


def _with_solving(stats, solving):
    """The week chart: one line of questions answered and one of wrong answers per day, on a single count scale
    that fits the busiest day; the time spent each day stands under its date and in the tooltip.
    Positions are strings with a dot: the template would print 12,5 in Uzbek."""
    days = stats["week_days"]
    peak = max([d["correct"] + d["wrong"] for d in days] + [0])
    top, step = _nice_scale(peak)
    answered_points, wrong_points = [], []
    for i, day in enumerate(days):
        seconds = solving["week_seconds"].get(day["date"], 0)
        day["answered"] = day["correct"] + day["wrong"]
        day["solved"] = day["answered"] > 0
        day["seconds"] = seconds
        day["short"] = _short_duration(seconds) if seconds else "—"
        day["duration"] = (_format_duration(seconds) if seconds >= 60 else _("1 daqiqadan kam")) if seconds else "—"
        day["x"] = f"{(i + 0.5) * 100 / len(days):.3f}"
        day["y"] = f"{day['answered'] * 100 / top:.3f}"
        day["wrong_y"] = f"{day['wrong'] * 100 / top:.3f}"
        day["accuracy"] = round(day["correct"] * 100 / day["answered"]) if day["answered"] else 0
        x = (i + 0.5) * 100
        answered_points.append((x, 200 - day["answered"] * 200 / top))
        wrong_points.append((x, 200 - day["wrong"] * 200 / top))
    line = _smooth_line(answered_points)
    stats["week_line"] = line
    stats["week_area"] = f"{line} L{answered_points[-1][0]:.1f} 200 L{answered_points[0][0]:.1f} 200 Z"
    stats["week_wrong_line"] = _smooth_line(wrong_points)
    stats["week_viewbox"] = f"0 0 {len(days) * 100} 200"
    stats["week_ticks"] = [{"label": str(v), "bottom": f"{v * 100 / top:.2f}"} for v in range(0, top + 1, step)]
    stats["week_has_data"] = stats["week_has_data"] or solving["week_solving_seconds"] > 0

    totals = stats["week_totals"]
    stats["week_accuracy"] = round(totals["correct"] * 100 / totals["questions"]) if totals["questions"] else 0
    return {**stats, **solving}


def _nice_scale(peak):
    """The chart's top and tick step: 4 even steps of 1, 2, 5, 10, 20, 25, 50 … that reach the busiest day."""
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if step * 4 >= peak:
            return step * 4, step
    step = -(-peak // 4)
    return step * 4, step


def _smooth_line(points):
    """A smooth line through the days: each curve's handles sit half-way between two days, so it never
    overshoots (it never dips below 0 or rises above the busier of two neighbouring days)."""
    line = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        mid = (x0 + x1) / 2
        line += f" C{mid:.1f} {y0:.1f} {mid:.1f} {y1:.1f} {x1:.1f} {y1:.1f}"
    return line


def _short_duration(seconds):
    """45 daq · 1 s 20 daq · <1 daq — short enough to stand over a bar."""
    minutes = int(seconds // 60)
    if minutes < 1:
        return _("<1 daq")
    hours, minutes = divmod(minutes, 60)
    if not hours:
        return _("%(m)s daq") % {"m": minutes}
    if not minutes:
        return _("%(h)s soat") % {"h": hours}
    return _("%(h)s s %(m)s daq") % {"h": hours, "m": minutes}


SOLVING_GAP_CAP = 180  # a longer pause between two answers counts as 3 minutes: the student had stepped away


def _week_solving(user):
    """Minutes the student really spent solving on each of the last 7 days: the time from the start of a test
    (or the previous answer) to each answer, a pause capped at SOLVING_GAP_CAP. A test that was only opened,
    or left open, adds nothing."""
    today = timezone.localdate()
    first = today - timezone.timedelta(days=6)
    seconds = {first + timezone.timedelta(days=i): 0 for i in range(7)}
    since = timezone.make_aware(timezone.datetime.combine(first, timezone.datetime.min.time()))
    rows = (UserAnswer.objects
            .filter(session__user=user, answered_at__gte=since, selected_answer__isnull=False)
            .order_by("session_id", "answered_at")
            .values_list("session_id", "answered_at", "session__started_at"))
    previous = {}
    for session_id, at, started in rows:
        before = previous.get(session_id) or started or at
        gap = max(0.0, (at - before).total_seconds())
        day = timezone.localtime(at).date()
        if day in seconds:
            seconds[day] += min(gap, SOLVING_GAP_CAP)
        previous[session_id] = at
    total = sum(seconds.values())
    return {
        "week_seconds": seconds,
        "week_solving": _format_duration(total) if total >= 60 or not total else _("1 daqiqadan kam"),
        "week_daily": _short_duration(total / 7),
        "week_solving_seconds": total,
    }


def _weak_topics(user):
    """The topics (of Mavzulashtirilgan testlar) where the student's latest answers are wrong most often,
    counting every test they solved: bilets, raqamli, marathon, topic tests … (cleared ones too)"""
    topics = [t for g in topic_tests.page_groups(user, include_cleared=True, since=user.dashboard_topics_reset_at) for t in g["topics"] if t["mistakes"]]
    for t in topics:
        t["error_rate"] = round(t["mistakes"] * 100 / t["attempted"])
    return sorted(topics, key=lambda t: (-t["mistakes"], -t["error_rate"], t["number"]))


def _format_duration(seconds):
    hours, rest = divmod(int(seconds), 3600)
    minutes = rest // 60
    if hours:
        return f"{hours} {_('soat')} {minutes} {_('daqiqa')}"
    return f"{minutes} {_('daqiqa')}"


def _student_stats(user):
    """Everything the student dashboard shows, computed from finished sessions."""
    real_exam.close_expired([user.pk])
    today = timezone.localdate()
    sessions = list(
        TestSession.objects
        .filter(user=user, finished_at__isnull=False)
        .select_related("category", "topic")
        .order_by("-finished_at")
    )
    session_ids = [s.id for s in sessions]
    answers = list(
        UserAnswer.objects
        .filter(session_id__in=session_ids)
        .values("session_id", "is_correct", "selected_answer_id", "answered_at")
    )

    week = {today - timezone.timedelta(days=i): {"correct": 0, "wrong": 0, "tests": 0} for i in range(6, -1, -1)}
    per_session = {s.id: {"correct": 0, "wrong": 0} for s in sessions}
    for a in answers:
        bucket = per_session[a["session_id"]]
        if a["is_correct"]:
            bucket["correct"] += 1
        elif a["selected_answer_id"]:
            bucket["wrong"] += 1

    # The week counts every question the student answered on each day, also in a test that is still open
    # (or was left unfinished): what they did that day, not only what they handed in.
    since = timezone.make_aware(timezone.datetime.combine(min(week), timezone.datetime.min.time()))
    week_answers = (
        UserAnswer.objects
        .filter(session__user=user, selected_answer__isnull=False)
        .filter(Q(answered_at__gte=since) | Q(answered_at__isnull=True, session__finished_at__gte=since))
        .values_list("is_correct", "answered_at", "session__finished_at")
    )
    for is_correct, answered_at, session_finished in week_answers:
        # Older answers have no timestamp; use their test's finish date for those only.
        day = timezone.localtime(answered_at or session_finished).date()
        if day in week:
            week[day]["correct" if is_correct else "wrong"] += 1

    total_correct = sum(v["correct"] for v in per_session.values())
    total_wrong = sum(v["wrong"] for v in per_session.values())
    total_questions = sum(len(s.question_order) for s in sessions)
    total_skipped = max(total_questions - total_correct - total_wrong, 0)
    answered = total_correct + total_wrong

    recent, scores, seconds_total, seconds_today = [], [], 0, 0
    days_with_tests = set()

    for s in sessions:
        counts = per_session[s.id]
        size = len(s.question_order) or (counts["correct"] + counts["wrong"]) or 1
        percent = round(counts["correct"] * 100 / size)
        scores.append(percent)
        finished = timezone.localtime(s.finished_at)
        duration = s.elapsed_seconds(s.finished_at)  # pauses don't count
        seconds_total += duration
        if finished.date() == today:
            seconds_today += duration
        days_with_tests.add(finished.date())
        if finished.date() in week:
            week[finished.date()]["tests"] += 1
        if len(recent) < 5:
            recent.append({
                "id": s.id,
                "name": s.title,
                "percent": percent,
                "correct": counts["correct"],
                "size": size,
                "when": finished,
                "level": "good" if percent >= 90 else "mid" if percent >= 70 else "low",
            })

    # Consecutive study days ending today (or yesterday, so the streak survives until tonight).
    streak, day = 0, today
    if day not in days_with_tests:
        day -= timezone.timedelta(days=1)
    while day in days_with_tests:
        streak += 1
        day -= timezone.timedelta(days=1)


    labels = [_("DUSH"), _("SESH"), _("CHOR"), _("PAY"), _("JUM"), _("SHAN"), _("YAK")]
    week_days = [
        {
            "label": labels[d.weekday()],
            "date": d,
            "is_today": d == today,
            "correct": v["correct"],
            "wrong": v["wrong"],
            "tests": v["tests"],
        }
        for d, v in week.items()
    ]
    week_totals = {key: sum(day[key] for day in week.values()) for key in ("tests", "correct", "wrong")}
    week_totals["questions"] = week_totals["correct"] + week_totals["wrong"]

    circumference = 2 * 3.14159 * 52
    accuracy = round(total_correct * 100 / answered) if answered else 0

    return {
        "tests_done": len(sessions),
        "avg_score": round(sum(scores) / len(scores)) if scores else 0,
        "best_score": max(scores) if scores else 0,
        "accuracy": accuracy,
        "total_correct": total_correct,
        "total_wrong": total_wrong,
        "total_skipped": total_skipped,
        "donut_dash": round(circumference * accuracy / 100, 1),
        "donut_gap": round(circumference, 1),
        "total_time": _format_duration(seconds_total),
        "today_time": _format_duration(seconds_today),
        "streak": streak,
        "saved_count": SavedQuestion.objects.filter(user=user, question__is_archived=False).count(),
        "recent": recent,
        "week_days": week_days,
        "week_totals": week_totals,
        "week_has_data": any(week_totals.values()),
    }


@login_required
def contact_list(request):
    return render(request, "dashboard/contact-list.html", {
        "school_phone": settings.SCHOOL_CONTACT_PHONE,
        "support_telegram_url": settings.SCHOOL_SUPPORT_TELEGRAM_URL,
    })


@login_required
def manular(request):
    download_id = request.GET.get("download")

    if download_id:
        pdf = get_object_or_404(PdfMaterial, id=download_id)
        if not pdf.file or not pdf.file.storage.exists(pdf.file.name):
            raise Http404("Fayl topilmadi")

        return FileResponse(
            pdf.file.open("rb"),
            as_attachment=True,
            filename=f"{pdf.title}.pdf"
        )

    return render(request, "dashboard/manular.html", {
        "pdfs": PdfMaterial.objects.order_by("title")
    })


@login_required
@xframe_options_sameorigin
def manular_view(request, pk):
    """Show a study PDF inside the page's viewer (a frame of our own site)."""
    pdf = get_object_or_404(PdfMaterial, pk=pk)
    if not pdf.file or not pdf.file.storage.exists(pdf.file.name):
        raise Http404("Fayl topilmadi")
    return FileResponse(pdf.file.open("rb"), content_type="application/pdf")


@login_required
def mavzulashtirilgan(request):
    from .task_views import assigned_map, assigned_summary
    groups = topic_tests.practice_evidence(request.user, topic_tests.page_groups(request.user))
    assigned = assigned_map(request.user, "topic")
    shown = set()
    for group in groups:
        for topic in group["topics"]:
            topic["assigned"] = assigned.get(topic["id"])
            shown.add(topic["id"])
    return render(request, "dashboard/mavzulashtirilgan.html", {
        "groups": groups,
        "assigned_summary": assigned_summary({k: v for k, v in assigned.items() if k in shown}),
        "summary": topic_tests.summary(groups),
        "quick_size": topic_tests.QUICK_SIZE,
        "minutes_per_question": MINUTES_PER_QUESTION,
    })



@login_required
def ohshash_savollar(request):
    """Sets of look-alike questions (`avto.similar`); each row shows the result of its last finished attempt."""
    # «situations» sets are still built (old results stay readable) but no longer offered.
    order = {"signs": 0, "images": 1, "answers": 2, "texts": 3, "mixed": 4}
    sets = sorted(SimilarGroup.objects.filter(aktiv=True, collection__in=order).select_related("topic"),
                  key=lambda g: (order[g.collection], g.number, g.id))
    latest = {}
    for session in (
        TestSession.objects
        .filter(user=request.user, similar_group__in=sets, finished_at__isnull=False, cleared_at__isnull=True)
        .order_by("-finished_at", "-id")
        .only("similar_group_id")
    ):
        latest.setdefault(session.similar_group_id, session.id)
    counts = {
        row["session_id"]: (row["correct"], row["wrong"])
        for row in UserAnswer.objects.filter(session_id__in=latest.values()).values("session_id").annotate(
            correct=Count("id", filter=Q(is_correct=True)),
            wrong=Count("id", filter=Q(is_correct=False, selected_answer__isnull=False)),
        )
    }
    groups = []
    for g in sets:
        total = len(g.question_order)
        text = {
            "mixed": (_("O‘qituvchi tanlagan aralash savollar jamlanmasi."), _("Aralash savollar"), "ti-list-numbers"),
            "signs": (_("Rasmi o‘xshash yo‘l belgilarini va ular haqidagi savollarni farqlang."),
                      _("Faqat yo‘l belgilari"), "ti-road-sign"),
            "images": (_("Rasmi bir xil, lekin savoli boshqacha savollar — rasmga emas, savolga qarang."),
                       _("Bir xil rasm · Boshqa savol"), "ti-photo"),
            "answers": (_("Savollar har xil, javob variantlari esa bir xil — qaysi savolga qaysi javob to‘g‘ri ekanini farqlang."),
                        _("Bir xil javoblar · Boshqa savol"), "ti-list-check"),
            "texts": (_("Savollar matni deyarli bir xil — bitta so‘z yoki raqam farq qiladi. Savolni oxirigacha o‘qing."),
                      _("Bir xil matn · Boshqa so‘z"), "ti-letter-case"),
            "situations": (_("Svetofor, tartibga soluvchi, chorraha va boshqa yo‘l vaziyatlaridagi farqlarni toping."),
                           _("Svetofor · Tartibga soluvchi · Yo‘l vaziyatlari"), "ti-route"),
        }[g.collection]
        group = {"description": text[0], "examples": text[1], "icon": text[2], "collection": g.collection,
                 "id": g.id, "nomi": g.name(), "total": total, "started": g.id in latest,
                 "kind": g.kind}
        if g.id in latest:
            correct, wrong = counts.get(latest[g.id], (0, 0))
            group.update(
                correct=correct,
                wrong=wrong,
                empty=max(total - correct - wrong, 0),
                percent=round(correct * 100 / total) if total else 0,
            )
        groups.append(group)

    from .numeric_views import numeric_context

    done = [g for g in groups if g["started"]]
    return render(request, "dashboard/ohshash-savollar.html", {
        "groups": groups,
        "numeric": numeric_context(request.user),
        "question_count": sum(g["total"] for g in groups),
        "done_count": len(done),
        "avg_percent": round(sum(g["percent"] for g in done) / len(done)) if done else None,
    })


SAVED_TEST_SIZE = 20


@login_required
def saqlangan(request):
    saved = (
        SavedQuestion.objects
        .filter(user=request.user, question__is_archived=False)
        .select_related("question", "question__kategoriya")
    )

    # One container per test (category), in the same order as the Shablon list.
    groups = {}
    for item in saved:
        groups.setdefault(item.question.kategoriya, []).append(item)
    saved_groups = [
        {"category": cat, "items": items}
        for cat, items in sorted(
            groups.items(), key=lambda pair: (pair[0].tartib, pair[0].id)
        )
    ]

    return render(request, "dashboard/saqlangan.html", {
        "saved_groups": saved_groups,
        "saved_count": len(saved),
        "test_size": min(len(saved), SAVED_TEST_SIZE),
    })


@login_required
@require_POST
def clear_saved_questions(request):
    """Remove only this student's bookmarks, preserving questions and test history."""
    SavedQuestion.objects.filter(user=request.user).delete()
    return redirect("saqlangan")


@login_required
def start_saqlangan_test(request):
    """Practice test built only from the student's saved questions (max 20, random order)."""
    question_ids = list(
        SavedQuestion.objects
        .filter(user=request.user, question__is_archived=False)
        .order_by("?")
        .values_list("question_id", flat=True)[:SAVED_TEST_SIZE]
    )
    if not question_ids:
        return redirect("saqlangan")

    first = Question.objects.select_related("kategoriya").get(id=question_ids[0])
    session = TestSession.objects.create(
        user=request.user,
        category=first.kategoriya,
        test_kind="shablon",
        source="saqlangan",
        started_at=timezone.now(),
    )
    session.questions.set(question_ids)
    session.question_order = question_ids
    session.save(update_fields=["question_order"])
    return redirect("test_page", session_id=session.id)



def _latest_practice_runs(user, categories, **filters):
    """Map each category ID to its latest finished session and answer counts."""
    latest = {}
    for session in (
        TestSession.objects
        # Bilet runs only: Marafon, Raqamli and topic runs also carry a category (their first question's bilet).
        .filter(user=user, category__in=categories, test_kind="shablon", source="shablon", topic__isnull=True,
                finished_at__isnull=False, **filters)
        .order_by("-finished_at", "-id")
        .only("category_id", "started_at", "finished_at", "paused_at", "paused_seconds", "question_order")
    ):
        latest.setdefault(session.category_id, session)
    session_ids = [session.id for session in latest.values()]
    counts = {
        row["session_id"]: (row["correct"], row["wrong"])
        for row in UserAnswer.objects.filter(session_id__in=session_ids).values("session_id").annotate(
            correct=Count("id", filter=Q(is_correct=True)),
            wrong=Count("id", filter=Q(is_correct=False, selected_answer__isnull=False)),
        )
    }
    return {
        category_id: (session, counts.get(session.id, (0, 0)))
        for category_id, session in latest.items()
    }


def _finished_duration_display(session):
    elapsed = session.elapsed_seconds(session.finished_at) if session.finished_at else 0
    minutes, seconds = divmod(elapsed, 60)
    return f"{minutes:02d}:{seconds:02d}"


@login_required
def shablon_test(request):
    categories = list(TestCategory.objects.filter(aktiv=True, show_in_shablon=True))

    latest = _latest_practice_runs(request.user, categories, on_journey=False, cleared_at__isnull=True)

    from .task_views import assigned_map, assigned_summary
    assigned = assigned_map(request.user, "bilet")

    kategoriyalar = []
    for cat in categories:
        has_started = cat.id in latest
        if has_started:
            session, (correct, wrong) = latest[cat.id]
            attempted_size = len(session.question_order) or cat.question_count
            empty = max(attempted_size - correct - wrong, 0)
            percent = round(correct * 100 / attempted_size) if attempted_size else 0
            duration_display = _finished_duration_display(session)
        else:
            correct = wrong = empty = percent = duration_display = None
        kategoriyalar.append({
            "id": cat.id,
            "nomi": cat.nomi,
            "has_started": has_started,
            "correct": correct,
            "wrong": wrong,
            "empty": empty,
            "percent": percent,
            "duration_display": duration_display,
            "assigned": assigned.get(cat.id),
            # For the filter: never solved / solved with mistakes or skipped questions / all right.
            "status": "new" if not has_started else ("perfect" if percent == 100 else "errors"),
        })

    statuses = [cat["status"] for cat in kategoriyalar]
    return render(request, "dashboard/shablon-test.html", {
        "kategoriyalar": kategoriyalar,
        "status_counts": {"all": len(statuses), "new": statuses.count("new"),
                          "errors": statuses.count("errors"), "perfect": statuses.count("perfect")},
        "assigned_summary": assigned_summary({k: v for k, v in assigned.items() if k in {c.id for c in categories}}),
    })


def _clear_progress(user, topic_only=False, **filters):
    """Start the practice pages from zero without losing anything the student earned.

    The tests are only marked as cleared, never deleted: points, the ranking, the dashboard, the road and the
    teacher's monitoring still count them. A real exam that is still running is left alone.
    """
    User.objects.select_for_update().get(pk=user.pk)
    if filters.get("source") != MARATHON_SOURCE:
        real_exam.close_expired([user.pk])
    sessions = TestSession.objects.filter(user=user, cleared_at__isnull=True, **filters).exclude(
        test_kind="real", finished_at__isnull=True)
    if not topic_only and not sessions.exists():
        return  # nothing new to clear; topic progress also comes from other tests, so that reset always counts
    now = timezone.now()
    StatisticsReset.objects.create(
        user=user, at=now, topic_only=topic_only, results_kept=True,
        tests=sessions.count(), answers=UserAnswer.objects.filter(session__in=sessions).count(),
    )
    sessions.update(cleared_at=now)


@login_required
@require_POST
@transaction.atomic
def clear_statistics(request):
    _clear_progress(request.user)
    return JsonResponse({"success": True})


@login_required
@require_POST
@transaction.atomic
def clear_real_statistics(request):
    """Empty the student's list of real exams only; practice tests stay."""
    _clear_progress(request.user, test_kind="real")
    return JsonResponse({"success": True})


@login_required
@require_POST
@transaction.atomic
def clear_marathon_statistics(request, size=None):
    _clear_progress(request.user, source=MARATHON_SOURCE)
    if size is not None:
        return redirect("marathon_sections", size=size)
    return redirect("marathon")


@login_required
@require_POST
def clear_dashboard_topics(request):
    request.user.dashboard_topics_reset_at = timezone.now()
    request.user.save(update_fields=["dashboard_topics_reset_at"])
    return redirect("dashboard")


@login_required
@require_POST
@transaction.atomic
def clear_topic_statistics(request):
    _clear_progress(request.user, topic_only=True, source=topic_tests.SOURCE)
    return redirect("mavzulashtirilgan")


def _create_test_session(user, category, test_kind, source="shablon", assignment=None, on_journey=False):
    """Snapshot the current bilet order, respecting its configured question limit."""
    from .question_placement import ordered
    question_ids = list(ordered(Question.objects.filter(kategoriya=category, is_archived=False, use_in_bilet=True)).values_list("id", flat=True)[:category.question_count])

    if not question_ids:
        return None

    session = TestSession.objects.create(
        user=user,
        category=category,
        test_kind=test_kind,
        source=source,
        assignment=assignment,
        on_journey=on_journey,
        started_at=timezone.now(),
    )

    session.questions.set(question_ids)
    session.question_order = question_ids
    session.save(update_fields=["question_order"])

    return session


@login_required
def start_shablon_test(request, category_id):
    category = get_object_or_404(
        TestCategory,
        id=category_id,
        aktiv=True,
        show_in_shablon=True
    )
    from .task_views import ensure_assignment_order, AssignmentSequenceLocked
    try:
        ensure_assignment_order(request.user, "bilet", category.pk)
    except AssignmentSequenceLocked as error:
        messages.info(request, str(error))
        return redirect("task_detail", pk=error.assignment_id)
    if request.GET.get("from") == "journey":
        # The road keeps its own runs, so it never resumes a task's attempt; a full run still counts toward
        # the task when it is finished (assignments.record_completion).
        session = _create_test_session(request.user, category, "shablon", on_journey=True)
        if session is None:
            return redirect("journey")
        # The result of a bilet started on the season road is shown on the road itself.
        request.session[journey.RUN_KEY] = session.id
        return redirect("test_page", session_id=session.id)
    from .task_views import start_assigned
    with transaction.atomic():
        # An assigned bilet counts toward its task wherever the student opens it.
        User.objects.select_for_update().get(pk=request.user.pk)
        try:
            session = start_assigned(request.user, "bilet", category.id)
        except AssignmentSequenceLocked as error:
            messages.info(request, str(error))
            return redirect("task_detail", pk=error.assignment_id)
    if session is None:
        session = _create_test_session(request.user, category, "shablon", "shablon")
    if session is None:
        return redirect("shablon_test")
    return redirect("test_page", session_id=session.id)


@login_required
def start_mavzu_test(request, topic_id):
    topic = get_object_or_404(Topic, id=topic_id, aktiv=True)
    mode = request.GET.get("mode", "quick")
    from .task_views import ensure_assignment_order, AssignmentSequenceLocked
    try:
        ensure_assignment_order(request.user, "topic", topic.pk)
    except AssignmentSequenceLocked as error:
        messages.info(request, str(error))
        return redirect("task_detail", pk=error.assignment_id)
    if mode == "all":
        # The whole topic is what a task asks for, so that attempt counts toward it.
        from .task_views import start_assigned
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            try:
                session = start_assigned(request.user, "topic", topic.id)
            except AssignmentSequenceLocked as error:
                messages.info(request, str(error))
                return redirect("task_detail", pk=error.assignment_id)
            except ValueError:
                session = None
        if session is not None:
            return redirect("test_page", session_id=session.id)
    try:
        session = topic_tests.start(request.user, topic, mode)
    except ValueError:
        return redirect("mavzulashtirilgan")
    return redirect("test_page", session_id=session.id)


@login_required
def start_ohshash_test(request, group_id):
    """Solve one set of look-alike questions, in the set's order (look-alikes side by side)."""
    group = get_object_or_404(SimilarGroup, id=group_id, aktiv=True)
    live = set(Question.objects.filter(id__in=group.question_order, is_archived=False, kategoriya__aktiv=True)
               .values_list("id", flat=True))
    question_ids = [qid for qid in group.question_order if qid in live]
    if not question_ids:
        return redirect("ohshash_savollar")
    first = Question.objects.only("kategoriya_id").get(id=question_ids[0])
    session = TestSession.objects.create(
        user=request.user, category_id=first.kategoriya_id, similar_group=group, test_kind="shablon",
        source="ohshash", started_at=timezone.now(),
        duration_minutes=len(question_ids) * MINUTES_PER_QUESTION,
    )
    session.questions.set(question_ids)
    session.question_order = question_ids
    session.save(update_fields=["question_order"])
    return redirect("test_page", session_id=session.id)


@login_required
def real_imtihon(request):
    return render(request, "dashboard/real-imtihon.html", {
        "options": real_exam.options(),
        "history": real_exam.history(request.user),
    })


@login_required
def start_real_exam(request, size):
    try:
        session = real_exam.start(request.user, size)
    except ValueError:
        return redirect("real_imtihon")
    return redirect("test_page", session_id=session.id)


def _ordered_session_questions(session):
    questions_by_id = {
        q.id: q
        for q in Question.objects
        .filter(id__in=session.question_order)
        .prefetch_related("javoblar")
    }
    return [
        questions_by_id[qid]
        for qid in session.question_order
        if qid in questions_by_id
    ]



def _remaining_seconds(session):
    return session.remaining_seconds


@login_required
def test_page(request, session_id):
    session = get_object_or_404(TestSession, id=session_id, user=request.user)

    if session.finished_at:
        return redirect("test_result", session_id=session.id)
    from .task_views import ensure_session_order, AssignmentSequenceLocked
    try:
        ensure_session_order(request.user, session)
    except AssignmentSequenceLocked as error:
        messages.info(request, str(error))
        return redirect("task_detail", pk=error.assignment_id)

    remaining = _remaining_seconds(session)

    if remaining <= 0:
        session.finished_at = timezone.now()
        session.save(update_fields=["finished_at"])
        from .assignments import record_completion
        record_completion(session)
        return redirect("test_result", session_id=session.id)

    ordered_questions = _ordered_session_questions(session)

    saved_ids = set(
        SavedQuestion.objects
        .filter(user=request.user, question__in=ordered_questions)
        .values_list("question_id", flat=True)
    )

    # Every language is sent so the student can switch inside the test without a reload.
    questions_data = [
        {
            "id": q.id,
            "image": q.rasm.url if q.rasm else None,
            "saved": q.id in saved_ids,
            "languages": {
                lang: {
                    "text": q.get_text(lang),
                    "answers": [{"id": a.id, "text": a.get_text(lang)} for a in q.answers_for(lang)],
                    # Only the fact that a voice explanation exists; the file is served after an answer.
                    "has_explanation": bool(q.explanation_for(lang)),
                    "explanation_version": q.explanation_version_for(lang),
                }
                for lang in CONTENT_LANGUAGES
            },
        }
        for q in ordered_questions
    ]
    questions_by_id = {q.id: q for q in ordered_questions}

    user_answers = UserAnswer.objects.filter(session=session)
    answered_data = {
        ua.question_id: {
            "selected": ua.selected_answer_id,
            "correct": _correct_answer_ids(questions_by_id[ua.question_id]),
            "is_correct": ua.is_correct,
            "animation_scenario": (
                scenario_for(questions_by_id[ua.question_id])
                if session.test_kind == "shablon" and session.source == "shablon"
                else None
            ),
        }
        for ua in user_answers
    }

    size = len(session.question_order)
    passing_correct = size - real_exam.max_mistakes(size) + 1 if session.test_kind == "real" and size else 0
    return render(request, "exam/exam.html", {
        "session": session,
        "practice": session.test_kind == "shablon",
        # Phones show which bilet is being solved; the other tests mix questions of many bilets.
        "bilet_name": session.category.nomi if (
            session.test_kind == "shablon" and session.source == "shablon" and not session.topic_id) else "",
        "passing_correct": passing_correct,
        "remaining_seconds": remaining,
        "questions_data": questions_data,
        "answered_data": answered_data,
        "content_languages": CONTENT_LANGUAGES,
        "default_language": _content_language(request.user, session.content_language),
    })


def _correct_answer_ids(question):
    """The right answer's id in each language (a language may leave some options out)."""
    return {
        lang: getattr(question.correct_answer_for(lang), "id", None)
        for lang in CONTENT_LANGUAGES
    }


@require_POST
@login_required
def pause_test(request, session_id):
    """Marathon pause: action=pause stops the clock and hides the test, action=resume starts it again."""
    session = get_object_or_404(TestSession, id=session_id, user=request.user)
    if session.finished_at:
        return JsonResponse({"error": "finished"}, status=409)
    if not session.can_pause:
        return JsonResponse({"error": "not_allowed"}, status=403)
    if request.POST.get("action") == "resume":
        session.resume()
    else:
        session.pause()
    return JsonResponse({"paused": session.is_paused, "remaining_seconds": session.remaining_seconds})


@require_POST
@login_required
def submit_answer(request):
    session = get_object_or_404(
        TestSession,
        id=request.POST.get("session_id"),
        user=request.user
    )

    if session.finished_at:
        return JsonResponse({"error": "finished"}, status=409)

    from .task_views import ensure_session_order, AssignmentSequenceLocked
    try:
        ensure_session_order(request.user, session)
    except AssignmentSequenceLocked as error:
        return JsonResponse({"error": "assignment_order", "redirect": reverse("task_detail", args=[error.assignment_id])}, status=409)

    if session.is_paused:
        return JsonResponse({"error": "paused"}, status=409)

    grace_seconds = 5
    if session.elapsed_seconds() > session.time_limit_seconds + grace_seconds:
        return JsonResponse({"error": "time_over"}, status=409)

    try:
        question_id = int(request.POST.get("question_id"))
    except (TypeError, ValueError):
        return JsonResponse({"error": "invalid_question"}, status=400)

    if question_id not in session.question_order:
        return JsonResponse({"error": "invalid_question"}, status=400)

    question = get_object_or_404(Question, id=question_id)
    answer = get_object_or_404(
        Answer,
        id=request.POST.get("answer_id"),
        question=question
    )

    if UserAnswer.objects.filter(session=session, question=question).exists():
        return JsonResponse({"error": "already_answered"}, status=409)

    language = request.POST.get("lang")
    try:
        # A double tap or a retried request can race past the check above; the unique
        # (session, question) constraint keeps one answer and the other gets the same reply.
        with transaction.atomic():
            user_answer = UserAnswer.objects.create(
                session=session,
                question=question,
                selected_answer=answer,
                is_correct=answer.togri,
                answered_at=timezone.now(),
            )
            if language in CONTENT_LANGUAGES and language != session.content_language:
                TestSession.objects.filter(pk=session.pk, finished_at__isnull=True).update(content_language=language)
    except IntegrityError:
        return JsonResponse({"error": "already_answered"}, status=409)

    exam_failed = False
    if session.test_kind == "real" and not user_answer.is_correct:
        mistakes = UserAnswer.objects.filter(session=session, is_correct=False).count()
        if mistakes >= real_exam.max_mistakes(len(session.question_order)):
            TestSession.objects.filter(pk=session.pk, finished_at__isnull=True).update(finished_at=timezone.now())
            exam_failed = True

    response = {
        "is_correct": user_answer.is_correct,
        "correct_answer_ids": _correct_answer_ids(question),
        "exam_failed": exam_failed,
    }
    if session.test_kind == "shablon" and session.source == "shablon":
        response["animation_scenario"] = scenario_for(question)
    return JsonResponse(response)


@login_required
@require_POST
@transaction.atomic
def finish_test(request, session_id):
    session = get_object_or_404(TestSession.objects.select_for_update(), id=session_id, user=request.user)

    if not session.finished_at:
        session.finished_at = timezone.now()
        language = request.POST.get("lang")
        if language in CONTENT_LANGUAGES:
            session.content_language = language
        session.content_language = _content_language(request.user, session.content_language)
        session.save(update_fields=["finished_at", "content_language"])

    from .assignments import record_completion
    record_completion(session)

    return redirect("test_result", session_id=session.id)


def _result_context(session):
    total = len(session.question_order) or session.category.question_count

    answers = UserAnswer.objects.filter(session=session)
    correct = answers.filter(is_correct=True).count()
    wrong = answers.filter(
        is_correct=False,
        selected_answer__isnull=False
    ).count()
    answered = correct + wrong
    empty = max(total - answered, 0)
    score_percent = round((correct / total) * 100) if total else 0
    duration_display = _finished_duration_display(session)

    status_map = {
        ua.question_id: ("correct" if ua.is_correct else "wrong")
        for ua in answers
    }
    cells = [
        {"number": i + 1, "status": status_map.get(qid, "empty")}
        for i, qid in enumerate(session.question_order)
    ]

    restart_url_name = RESTART_URL_NAMES.get(
        (session.test_kind, session.source), "start_shablon_test"
    )
    list_url_name = LIST_URL_NAMES.get(
        (session.test_kind, session.source), "shablon_test"
    )
    list_label = LIST_LABELS.get(list_url_name, LIST_LABELS["shablon_test"])
    list_url = reverse(list_url_name)
    if session.test_kind == "real":
        restart_url = reverse("start_real_exam", args=[len(session.question_order) or real_exam.SIZES[0]])
    elif session.source == topic_tests.SOURCE:
        restart_url = (
            reverse("start_mavzu_test", args=[session.topic_id]) + f"?mode={topic_tests.restart_mode(session)}"
            if session.topic_id else reverse("mavzulashtirilgan")
        )
    elif session.source == "ohshash":
        restart_url = (reverse("start_ohshash_test", args=[session.similar_group_id])
                       if session.similar_group_id else reverse("ohshash_savollar"))
    elif session.source == "raqamli" and session.numeric_part:
        restart_url = reverse("start_raqamli_test", args=[session.numeric_part])
    elif session.source == "marafon" and session.marathon_size:
        # Back to this size's sections, where the student picks the same or the next section.
        restart_url = reverse("marathon_sections", args=[session.marathon_size])
        list_url = restart_url
    elif restart_url_name in RESTART_WITHOUT_CATEGORY:
        restart_url = reverse(restart_url_name)
    else:
        restart_url = reverse(restart_url_name, args=[session.category_id])

    if session.assignment_id:
        list_url = reverse("task_detail", args=[session.assignment_id])
        list_label = _("Vazifaga qaytish")
        restart_url = list_url
    elif session.on_journey:
        list_url = reverse("journey")
        list_label = _("Imtihonga yo‘l")
        restart_url += "?from=journey"

    real_result = None
    review_open = session.test_kind != "real" and session.source in ("shablon", "marafon", "raqamli")
    if session.test_kind == "real" and session.finished_at:
        size = len(session.question_order)
        user = session.user
        real_result = {
            "passed": real_exam.passed(size, wrong, answered),
            "name": user.first_name or user.get_full_name() or user.username,
            "first_name": user.first_name or user.username,
            "last_name": user.last_name,
            "birth_date": user.birth_date,
            "photo_url": user.photo.url if user.photo else "",
            "initials": ((user.last_name[:1] + user.first_name[:1]) or user.username[:1]).upper(),
            "category": user.group.category if user.group_id else "B",
            "number": f"AI {session.pk:07d}",
            "passed_on": session.finished_at,
            "allowed": real_exam.max_mistakes(size) - 1,
        }
    mistakes = []
    if session.finished_at and (real_result or review_open):
        mistakes = review.mistakes(session, _content_language(session.user, session.content_language))

    journey_stage = None
    if session.on_journey and session.finished_at and total >= session.category.question_count:
        stars = journey.stars_for(correct, total)
        journey_stage = {"stars": stars, "marks": "★" * stars}

    return {
        "real_result": real_result,
        "mistakes": mistakes,
        "review_open": review_open,
        "journey_stage": journey_stage,
        "has_session": True,
        "session": session,
        "category": session.category,
        "total": total,
        "correct": correct,
        "wrong": wrong,
        "empty": empty,
        "score_percent": score_percent,
        "duration_display": duration_display,
        "cells": cells,
        "restart_url": restart_url,
        "list_url": list_url,
        "list_label": list_label,
    }


def _may_hear_explanation(user, question):
    """Only a student who has answered this question (in practice or in a finished exam)."""
    return UserAnswer.objects.filter(
        Q(session__test_kind="shablon") | Q(session__finished_at__isnull=False),
        session__user=user, question=question, selected_answer__isnull=False,
    ).exists()


def serve_audio(request, audio):
    """The whole file, or the byte range a browser asks for (Safari will not play audio without ranges)."""
    data = audio.read()
    total = len(data)
    content_type = mimetypes.guess_type(audio.name)[0] or "audio/mpeg"
    match = re.match(r"bytes=(\d*)-(\d*)$", request.headers.get("Range", ""))
    if match and (match[1] or match[2]):
        start = int(match[1]) if match[1] else max(0, total - int(match[2]))
        end = min(int(match[2]), total - 1) if match[1] and match[2] else total - 1
        if start > end or start >= total:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{total}"})
        response = HttpResponse(data[start:end + 1], status=206, content_type=content_type)
        response["Content-Range"] = f"bytes {start}-{end}/{total}"
    else:
        response = HttpResponse(data, content_type=content_type)
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, max-age=3600"
    return response


@login_required
def question_explanation(request, question_id):
    question = get_object_or_404(Question, pk=question_id)
    audio = question.explanation_for(_content_language(request.user, request.GET.get("lang")))
    if not audio or not _may_hear_explanation(request.user, question):
        raise Http404
    with audio.open("rb") as handle:
        return serve_audio(request, handle)


@login_required
def test_result(request, session_id):
    session = get_object_or_404(TestSession, id=session_id, user=request.user)
    if session.on_journey and session.finished_at and request.session.get(journey.RUN_KEY) == session.id:
        del request.session[journey.RUN_KEY]
        return redirect(f"{reverse('journey')}?result={session.id}")
    return _render_result(request, session)


def _render_result(request, session):
    with override(session.content_language or get_language()):
        response = render(request, "dashboard/result.html", _result_context(session))
        response["Content-Language"] = get_language()
        return response


@login_required
def result(request):
    session = (
        TestSession.objects
        .filter(user=request.user, finished_at__isnull=False)
        .order_by("-finished_at")
        .first()
    )

    if not session:
        return render(request, "dashboard/result.html", {"has_session": False})

    return _render_result(request, session)



ROAD_SIGN_MAIN_COUNT = 7


@login_required
def road_signs(request):
    # Categories with no signs yet stay hidden until they have content.
    categories = list(
        ordered_categories()
        .annotate(sign_count=Count("signs"))
        .filter(sign_count__gt=0)
    )
    return render(request, "dashboard/road-signs.html", {
        "main_categories": categories[:ROAD_SIGN_MAIN_COUNT],
        "extra_categories": categories[ROAD_SIGN_MAIN_COUNT:],
    })


@login_required
def road_signs_two(request, category_slug):
    category = get_object_or_404(RoadSignCategory, slug=category_slug)
    signs = sorted_signs(category)
    return render(request, "dashboard/road-signs-two.html", {
        "category": category,
        "signs": signs,
        "signs_data": [
            {
                "title": sign.display_full_title,
                "image": sign.image.url,
                "description": sign.display_description,
            }
            for sign in signs
        ],
    })


@login_required
@require_POST
def toggle_save_question(request):
    question_id = request.POST.get("question_id")

    question = get_object_or_404(Question, id=question_id)

    obj, created = SavedQuestion.objects.get_or_create(
        user=request.user,
        question=question
    )

    if not created:
        obj.delete()
        return JsonResponse({"saved": False})

    return JsonResponse({"saved": True})



@login_required
@require_POST
def delete_saved_question(request):
    sid = request.POST.get("id")
    SavedQuestion.objects.filter(id=sid, user=request.user).delete()
    return JsonResponse({"success": True})


