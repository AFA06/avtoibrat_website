"""Deliver queued course applications without putting Telegram requests in the form response."""
import json
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import ConsultRequest


def configured():
    return bool(settings.CONSULT_TELEGRAM_BOT_TOKEN and settings.CONSULT_TELEGRAM_CHAT_ID)


def send_application(application):
    contact = ""
    if application.phone:
        contact += f"Telefon: {application.phone}\n"
    if application.telegram_username:
        contact += f"Telegram: @{application.telegram_username}\n"
    text = (
        f"Yangi kurs arizasi #{application.pk}\n"
        f"Ism: {application.first_name} {application.last_name}\n"
        f"{contact}"
        f"Toifa: {application.category or 'Hali tanlanmagan'}\n"
        f"Izoh: {application.message or '—'}\n"
        f"Yuborilgan: {timezone.localtime(application.created_at):%d.%m.%Y %H:%M}"
    )
    payload = json.dumps({"chat_id": settings.CONSULT_TELEGRAM_CHAT_ID, "text": text,
                          "link_preview_options": {"is_disabled": True}}, ensure_ascii=False).encode()
    request = Request(
        f"https://api.telegram.org/bot{settings.CONSULT_TELEGRAM_BOT_TOKEN}/sendMessage",
        data=payload, headers={"Content-Type": "application/json"}, method="POST",
    )
    # No parse_mode: visitor-provided text is always sent as plain text.
    with urlopen(request, timeout=8) as response:
        result = json.load(response)
    if not result.get("ok"):
        raise RuntimeError("Telegram did not accept the application")


def deliver_next():
    """Lock one queued row across workers. Failure leaves it queued for a later retry."""
    if not configured():
        return False
    with transaction.atomic():
        application = ConsultRequest.objects.select_for_update(skip_locked=True).filter(
            telegram_pending=True, telegram_sent_at__isnull=True,
        ).order_by("created_at", "pk").first()
        if application is None:
            return False
        send_application(application)
        application.telegram_pending = False
        application.telegram_sent_at = timezone.now()
        application.save(update_fields=["telegram_pending", "telegram_sent_at"])
    return True
