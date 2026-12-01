"""Full-site backup: one .zip with every database row and every uploaded file.

Layout of the archive:
    backup.json            what the file is (version, date, row counts) — read first on restore
    database.json          all rows (Django dumpdata format, portable between SQLite and PostgreSQL)
    media/...              public uploads (MEDIA_ROOT)
    private_media/...      protected uploads (PRIVATE_MEDIA_ROOT)

The archive is built in a temporary file, never in memory, so the small production server can
make it while students keep taking exams. Restoring is a management command (`restore_backup`),
not a button: it replaces the whole database, which must never happen by a stray click.
"""
import json
import os
import shutil
import tempfile
import zipfile

from django.apps import apps
from django.conf import settings
from django.core import management
from django.db import connection, transaction
from django.utils import timezone

FORMAT_VERSION = 1

# Rebuilt automatically by Django (contenttypes, permissions) or worthless after a restore
# (sessions would sign people in on the wrong server; the admin history is not school data).
EXCLUDED = ["contenttypes", "auth.Permission", "sessions", "admin.LogEntry"]

# Compressing photos and PDFs only costs time; text compresses well.
_STORED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".webm", ".mp3", ".m4a", ".ogg", ".pdf", ".zip"}


def _upload_roots():
    return {"media": settings.MEDIA_ROOT, "private_media": settings.PRIVATE_MEDIA_ROOT}


def _row_counts():
    skipped = {"contenttypes", "sessions", "admin"}
    return {
        model._meta.label: model._default_manager.count()
        for model in apps.get_models()
        if model._meta.app_label not in skipped and model._meta.label != "auth.Permission"
    }


def summary():
    """What a backup made right now would hold — shown on the admin page."""
    from .models import TestSession, User

    files = size = 0
    for root in _upload_roots().values():
        for folder, _dirs, names in os.walk(root):
            for name in names:
                files += 1
                size += os.path.getsize(os.path.join(folder, name))
    return {
        "students": User.objects.filter(is_staff=False, is_superuser=False).count(),
        "staff": User.objects.filter(is_staff=True).count(),
        "tests": TestSession.objects.count(),
        "rows": sum(_row_counts().values()),
        "files": files,
        "files_mb": round(size / 1024 / 1024, 1),
    }


def filename():
    return f"avtoibrat-backup-{timezone.localtime():%Y-%m-%d-%H%M}.zip"


def write_backup(target):
    """Write the archive to `target`, an open binary file (or a path)."""
    with tempfile.TemporaryDirectory() as tmp:
        dump = os.path.join(tmp, "database.json")
        management.call_command(
            "dumpdata", exclude=EXCLUDED, natural_foreign=True, output=dump, verbosity=0,
        )
        meta = {
            "format": FORMAT_VERSION,
            "created": timezone.now().isoformat(),
            "database": connection.vendor,
            "rows": _row_counts(),
        }
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            archive.writestr("backup.json", json.dumps(meta, indent=2, ensure_ascii=False))
            archive.write(dump, "database.json")
            for prefix, root in _upload_roots().items():
                for folder, _dirs, names in os.walk(root):
                    for name in sorted(names):
                        path = os.path.join(folder, name)
                        arcname = f"{prefix}/{os.path.relpath(path, root)}".replace(os.sep, "/")
                        stored = os.path.splitext(name)[1].lower() in _STORED_SUFFIXES
                        archive.write(path, arcname, zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
    return meta


class BackupError(Exception):
    pass


def read_meta(path):
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if not {"backup.json", "database.json"} <= names:
                raise BackupError("Bu AvtoIbrat zaxira fayli emas (backup.json yoki database.json yo‘q).")
            meta = json.loads(archive.read("backup.json"))
    except zipfile.BadZipFile as exc:
        raise BackupError("Fayl buzilgan yoki .zip emas.") from exc
    if meta.get("format") != FORMAT_VERSION:
        raise BackupError(f"Noma’lum zaxira formati: {meta.get('format')}.")
    return meta


def _safe_target(root, relative):
    """Refuse archive entries that try to escape the upload folder (../ or absolute paths)."""
    root = os.path.realpath(root)
    target = os.path.realpath(os.path.join(root, relative))
    if os.path.commonpath([root, target]) != root:
        raise BackupError(f"Xavfli fayl yo‘li: {relative}")
    return target


def restore_backup(path):
    """Replace the whole database and the uploads with the archive's contents.

    The database part runs in one transaction: if loading fails, the old data stays untouched.
    Files are copied only after the database restore succeeded.
    """
    meta = read_meta(path)
    roots = _upload_roots()
    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory() as tmp:
        dump = os.path.join(tmp, "database.json")
        with archive.open("database.json") as src, open(dump, "wb") as dst:
            shutil.copyfileobj(src, dst)

        with transaction.atomic():
            management.call_command("flush", interactive=False, verbosity=0)
            management.call_command("loaddata", dump, verbosity=0)

        for info in archive.infolist():
            prefix, _, relative = info.filename.partition("/")
            if prefix not in roots or not relative or info.is_dir():
                continue
            target = _safe_target(roots[prefix], relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    return meta
