# avto/middleware.py
from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.shortcuts import redirect
from django.contrib.auth import logout
from django.urls import reverse
from django.utils import translation
from django.utils.timezone import now


ADMIN_IDLE_SECONDS = 300
ADMIN_ACTIVITY_KEY = "admin_last_activity"


class AdminIdleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/admin/") and request.user.is_staff and request.user.is_active:
            last = request.session.get(ADMIN_ACTIVITY_KEY)
            current = int(now().timestamp())
            direct = (request.method == "GET" and request.headers.get("Sec-Fetch-Site") == "none"
                      and request.headers.get("Sec-Fetch-Mode") == "navigate")
            if direct or (last is not None and current - last >= ADMIN_IDLE_SECONDS):
                logout(request)
                return redirect("admin:login")
            if last is None:
                last = request.session[ADMIN_ACTIVITY_KEY] = current
                request.session.set_expiry(0)
            request.admin_idle_deadline = last + ADMIN_IDLE_SECONDS
        return self.get_response(request)


class SiteLocaleMiddleware(LocaleMiddleware):
    """Use the language in the URL, with Uzbek Latin for unprefixed entry points."""

    def process_request(self, request):
        language = translation.get_language_from_path(request.path_info)
        translation.activate(language or settings.LANGUAGE_CODE)
        request.LANGUAGE_CODE = translation.get_language()


class AccountExpirationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        # Ochiq sahifalar
        if request.path.startswith("/static/"):
            return self.get_response(request)

        if request.path in ["/", "/login/", "/forgot-login/"]:
            return self.get_response(request)

        user = request.user

        if user.is_authenticated:
            user.sync_active_status()

            # ❌ VAQTI TUGAGAN
            if not user.is_superuser and not user.is_active:
                logout(request)
                request.session.flush()

                # Admin bo‘lsa ham chiqar
                if request.path.startswith("/admin/"):
                    return redirect("/admin/login/")

                return redirect("/")

            if user.requires_password_change:
                password_path = reverse("change_temporary_password")
                if request.path not in (password_path, reverse("logout"), reverse("admin:logout")):
                    return redirect(password_path)

        return self.get_response(request)
