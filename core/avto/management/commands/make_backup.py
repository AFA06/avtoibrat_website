"""Write a full backup (database + uploads) to a .zip file: python manage.py make_backup [path]."""
import os

from django.core.management.base import BaseCommand

from avto import backup


class Command(BaseCommand):
    help = "Save every database row and uploaded file into one .zip (same file as the admin «Zaxira» button)."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", help="Where to write the .zip (default: a dated file here).")

    def handle(self, *args, path=None, **options):
        path = path or backup.filename()
        meta = backup.write_backup(path)
        size = os.path.getsize(path) / 1024 / 1024
        self.stdout.write(self.style.SUCCESS(
            f"Saved {path} ({size:.1f} MB, {sum(meta['rows'].values())} rows)."
        ))
