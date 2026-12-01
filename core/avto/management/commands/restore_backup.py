"""Replace the whole database and uploads with a backup .zip: python manage.py restore_backup file.zip

Everything currently in the database is deleted first. To check a backup safely, point DATABASE_URL
at a new, empty database (for example a Neon branch) and restore there before touching the live one.
"""
from django.core.management.base import BaseCommand, CommandError

from avto import backup


class Command(BaseCommand):
    help = "Restore a backup made by the admin «Zaxira» button or make_backup. Replaces ALL current data."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")

    def handle(self, *args, path, yes, **options):
        try:
            meta = backup.read_meta(path)
        except (OSError, backup.BackupError) as exc:
            raise CommandError(str(exc)) from exc
        students = meta["rows"].get("avto.User", 0)
        self.stdout.write(f"Backup from {meta['created']} ({meta['database']}): "
                          f"{students} users, {sum(meta['rows'].values())} rows.")
        if not yes:
            answer = input("ALL current data will be replaced. Type 'restore' to continue: ")
            if answer.strip() != "restore":
                raise CommandError("Cancelled.")
        try:
            backup.restore_backup(path)
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS("Restored. Everyone has to sign in again."))
