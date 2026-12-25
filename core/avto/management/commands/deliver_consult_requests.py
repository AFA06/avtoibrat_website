"""Run from a timer; retries failures without losing the saved application."""
import time

from django.core.management.base import BaseCommand

from avto.consult_telegram import configured, deliver_next


class Command(BaseCommand):
    help = "Deliver queued course applications to the configured teacher's Telegram chat."

    def handle(self, *args, **options):
        if not configured():
            self.stdout.write("Course Telegram delivery is not configured.")
            return
        for _ in range(10):
            try:
                if not deliver_next():
                    break
            except Exception:
                # Never log exception URLs: Telegram URLs contain the secret token.
                self.stderr.write("Telegram delivery failed; application remains queued for retry.")
                return
            self.stdout.write("Course application delivered.")
            time.sleep(1.1)  # Telegram single-chat rate limit
