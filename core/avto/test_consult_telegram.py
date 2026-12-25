import json
from io import StringIO
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from django.core.management import call_command
from django.test import TestCase, override_settings

from .consult_telegram import deliver_next, send_application
from .models import ConsultRequest
from .public_site import handle_consult_form


@override_settings(CONSULT_TELEGRAM_BOT_TOKEN="test-secret", CONSULT_TELEGRAM_CHAT_ID="12345")
class ConsultTelegramTests(TestCase):
    def application(self):
        return ConsultRequest.objects.create(first_name="Ali <name>", phone="+998901234567",
                                             category="B", message="Kechki guruh", telegram_pending=True)

    def test_form_queues_once_without_sending_during_the_request(self):
        with patch("avto.consult_telegram.urlopen") as transport:
            for _ in range(2):
                self.assertEqual(handle_consult_form({"name": "Ali", "phone": "901234567"})[0], {})
            handle_consult_form({"name": "Spam", "phone": "901234568", "website": "spam"})
            transport.assert_not_called()
        self.assertEqual(ConsultRequest.objects.filter(telegram_pending=True).count(), 1)

    def test_success_marks_sent_and_does_not_send_again(self):
        application = self.application()
        with patch("avto.consult_telegram.send_application") as send:
            self.assertTrue(deliver_next())
            self.assertFalse(deliver_next())
            send.assert_called_once()
        application.refresh_from_db()
        self.assertFalse(application.telegram_pending)
        self.assertIsNotNone(application.telegram_sent_at)

    def test_failed_delivery_stays_queued_and_does_not_log_the_token(self):
        application = self.application()
        stderr = StringIO()
        with patch("avto.consult_telegram.send_application", side_effect=URLError("test-secret")):
            call_command("deliver_consult_requests", stderr=stderr)
        application.refresh_from_db()
        self.assertTrue(application.telegram_pending)
        self.assertIsNone(application.telegram_sent_at)
        self.assertNotIn("test-secret", stderr.getvalue())

    def test_old_applications_are_not_sent_and_missing_configuration_is_safe(self):
        ConsultRequest.objects.create(first_name="Old", phone="+998901234566")
        self.assertFalse(deliver_next())
        self.application()
        with override_settings(CONSULT_TELEGRAM_BOT_TOKEN=""), patch("avto.consult_telegram.urlopen") as send:
            self.assertFalse(deliver_next())
            send.assert_not_called()

    def test_payload_is_plain_text_and_only_uses_the_configured_recipient(self):
        application = self.application()
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ok":true}'
        with patch("avto.consult_telegram.urlopen", return_value=response) as transport:
            send_application(application)
        request = transport.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(payload["chat_id"], "12345")
        self.assertIn("Ali <name>", payload["text"])
        self.assertIn(application.phone, payload["text"])
        self.assertNotIn("parse_mode", payload)

    def test_telegram_only_payload_has_the_applicant_handle(self):
        application = self.application()
        application.phone = ""
        application.telegram_username = "avto_student"
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ok":true}'
        with patch("avto.consult_telegram.urlopen", return_value=response) as transport:
            send_application(application)
        payload = json.loads(transport.call_args.args[0].data)
        self.assertIn("Telegram: @avto_student", payload["text"])
        self.assertNotIn("Telefon:", payload["text"])
