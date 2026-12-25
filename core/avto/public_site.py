"""Forms on the public site: «sign me up» on the home page and «write to us» on the contact page.

Spam guards, all database-based so they hold across Gunicorn workers:
- a hidden «website» field people never see; a bot that fills it is told «sent» and nothing is saved;
- the same phone number or Telegram username is saved at most once a day per form;
- at most MAX_PER_HOUR messages are saved per hour per form, so a flood cannot fill the database.
"""
import re
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import ConsultRequest, ContactMessage

HONEYPOT = "website"
MAX_PER_HOUR = 40
CONSULT_PHONE_PREFIX = "+998 "
CATEGORIES = ("A", "B", "BC", "C", "D")
CONTACT_TOPICS = (
    ("course", _("Kursga yozilish")),
    ("platform", _("Onlayn platforma")),
    ("other", _("Boshqa savol")),
)
# Saved in Uzbek whatever the visitor's language, so the admin list reads the same for everyone.
CONTACT_SUBJECTS = {"course": "Kursga yozilish", "platform": "Onlayn platforma", "other": "Boshqa savol"}


def normalize_phone(raw):
    """«+998 (90) 123-45-67» → «+998901234567»; a 9-digit local number gets the +998 prefix."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) != 12 or not digits.startswith("998"):
        return None
    return "+" + digits


def _form_values(post, extra_fields):
    values = {
        "name": (post.get("name") or "").strip()[:100],
        "phone": (post.get("phone") or "").strip()[:30],
        "message": (post.get("message") or "").strip()[:1000],
    }
    for field, allowed in extra_fields.items():
        value = (post.get(field) or "").strip()
        values[field] = value if value in allowed else ""
    return values


def _submission_check(model, same_contact):
    """Return whether to save and any error to show. Duplicates still show confirmation."""
    now = timezone.now()
    if model.objects.filter(same_contact, created_at__gte=now - timedelta(days=1)).exists():
        return False, {}
    if model.objects.filter(created_at__gte=now - timedelta(hours=1)).count() >= MAX_PER_HOUR:
        return False, {"form": _("Hozir so‘rovlar juda ko‘p. Iltimos, bizga qo‘ng‘iroq qiling.")}
    return True, {}


def _normalize_consult_phone(raw):
    """Accept Uzbek local numbers and explicitly prefixed international numbers."""
    compact = re.sub(r"[\s().-]", "", raw)
    if not re.fullmatch(r"\+?[0-9]+", compact):
        return ""
    if compact.startswith("+"):
        if compact.startswith("+998") and not re.fullmatch(r"\+998[0-9]{9}", compact):
            return ""
        if re.fullmatch(r"\+[1-9][0-9]{7,14}", compact):
            return compact
        return ""
    return normalize_phone(compact) or ""


def handle_consult_form(post):
    """Return the errors, field values, and the contact method for the confirmation."""
    values = _form_values(post, {"category": CATEGORIES})
    username = (post.get("telegram_username") or "").strip()
    values["telegram_username"] = username[:33]
    raw_phone = (post.get("phone") or "").strip()
    phone_entered = raw_phone not in ("", CONSULT_PHONE_PREFIX.strip())
    phone = _normalize_consult_phone(raw_phone) if phone_entered and len(raw_phone) <= 30 else ""
    method = "phone" if phone else "telegram"
    if post.get(HONEYPOT):
        return {}, values, method

    errors = {}
    if len(values["name"]) < 2:
        errors["name"] = _("Ismingizni yozing")
    if phone_entered and not phone:
        errors["phone"] = _("Telefon raqamini to‘liq yozing, masalan +998 90 123 45 67 yoki +7 900 123 45 67.")
    if username and not re.fullmatch(r"@?[A-Za-z0-9_]{3,32}", username):
        errors["telegram_username"] = _("Telegram foydalanuvchi nomini to‘g‘ri yozing, masalan @foydalanuvchi.")
    if not phone_entered and not username:
        errors["phone"] = _("Telefon raqamingiz yoki Telegram foydalanuvchi nomingizni kiriting.")
    if errors:
        return errors, values, method

    username = username.removeprefix("@").lower()
    same_contact = Q()
    if phone:
        same_contact |= Q(phone=phone)
    if username:
        same_contact |= Q(telegram_username=username)
    save, errors = _submission_check(ConsultRequest, same_contact)
    if save:
        ConsultRequest.objects.create(
            first_name=values["name"], phone=phone, telegram_username=username,
            category=values["category"], message=values["message"],
            telegram_pending=True,
        )
    return errors, values, method


def handle_contact_form(post):
    """Contact page message. Returns (ok, errors, values); ok=True means show «sent»."""
    values = _form_values(post, {"topic": CONTACT_SUBJECTS})
    if post.get(HONEYPOT):
        return True, {}, values
    errors = {}
    if len(values["name"]) < 2:
        errors["name"] = _("Ismingizni yozing")
    phone = normalize_phone(values["phone"])
    if not phone:
        errors["phone"] = _("Telefon raqamni to‘liq yozing, masalan +998 90 123 45 67")
    if errors:
        return False, errors, values
    save, errors = _submission_check(ContactMessage, Q(phone=phone))
    if save:
        ContactMessage.objects.create(
            name=values["name"], phone=phone, subject=CONTACT_SUBJECTS[values["topic"] or "other"],
            message=values["message"],
        )
    return not errors, errors, values
