"""Uploads kept in the database, so they survive Render's wiped disk and are part of every backup.

New uploads are saved as `db/<id>.<ext>` (public: question pictures/videos, road signs) or
`dbp/<id>.<ext>` (private: voice explanations, served only through their gated views) or
`dbu/<id>.<ext>` (student photos: signed-in users only, the leaderboard shows classmates' photos). Older names — files bundled with the
app (bilet pictures, official road signs) or uploaded before this change — still live on disk and are
read from there, so nothing that works today changes. Bundled imports write to disk on purpose
(`storage.disk`): they are restored on every deploy and must not fill the database.
"""
import mimetypes
import re
from pathlib import Path
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible

MAX_BYTES = 50 * 1024 * 1024
NAME = re.compile(r"(db|dbp|dbu)/[a-f0-9]{32}\.[a-z0-9]{1,5}")


def content_type(name):
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


INLINE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf"}


def harden(response, name):
    """Uploads are shown inline only when they are pictures, PDFs, audio or video. Anything else (an .html
    or .svg slipped in as a «video», say) is sent as a download, so it can never run as a page of this site."""
    kind = content_type(name)
    if kind not in INLINE_TYPES and not kind.startswith(("audio/", "video/")):
        response["Content-Type"] = "application/octet-stream"
        response["Content-Disposition"] = "attachment"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def serve_media(request, path):
    """/media/<path> from disk (no CDN yet), with the same rule."""
    from django.views.static import serve as static_serve
    from django.conf import settings
    return harden(static_serve(request, path, document_root=settings.MEDIA_ROOT), path)


@deconstructible
class DatabaseStorage(Storage):
    def __init__(self, private=False, legacy_public=False):
        self.private = private
        self.legacy_public = legacy_public  # student photos: older files sit in the public media folder
        self.prefix = ("dbu/" if legacy_public else "dbp/") if private else "db/"

    @property
    def disk(self):
        if self.private and not self.legacy_public:
            from .storage import PrivateStorage
            return PrivateStorage()
        return FileSystemStorage()

    def _is_db(self, name):
        return bool(name) and name.startswith(self.prefix)

    def _save(self, name, content):
        from .models import StoredFile
        content.seek(0)
        data = content.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Fayl juda katta (50 MB dan oshmasin).")
        new_name = f"{self.prefix}{uuid4().hex}{Path(name).suffix.lower()[:6]}"
        StoredFile.objects.create(name=new_name, data=data, size=len(data))
        return new_name

    def _open(self, name, mode="rb"):
        if not self._is_db(name):
            return self.disk.open(name, mode)
        from .models import StoredFile
        try:
            data = StoredFile.objects.values_list("data", flat=True).get(name=name)
        except StoredFile.DoesNotExist:
            raise FileNotFoundError(name)
        return ContentFile(bytes(data), name=name)

    def exists(self, name):
        if not self._is_db(name):
            return self.disk.exists(name)
        from .models import StoredFile
        return StoredFile.objects.filter(name=name).exists()

    def size(self, name):
        if not self._is_db(name):
            return self.disk.size(name)
        from .models import StoredFile
        return StoredFile.objects.values_list("size", flat=True).get(name=name)

    def url(self, name):
        if not self._is_db(name):
            return self.disk.url(name)
        return reverse("stored_file", args=[name])

    def path(self, name):
        if self._is_db(name):
            raise NotImplementedError("Database files have no disk path; use open().")
        return self.disk.path(name)

    def delete(self, name):
        if not self._is_db(name):
            return self.disk.delete(name)
        if self.private:
            # A removed voice explanation or student photo is personal data: really delete it.
            from .models import StoredFile
            StoredFile.objects.filter(name=name).delete()
        # Public database files stay: a copied question may share them.


def public_storage():
    return DatabaseStorage()


def private_storage():
    return DatabaseStorage(private=True)


def student_photo_storage():
    return DatabaseStorage(private=True, legacy_public=True)


def serve(request, name):
    """/files/<name>: db/ for everyone, dbu/ (student photos) for signed-in users, dbp/ for staff."""
    import re as _re

    from django.db.models import BinaryField
    from django.db.models.functions import Substr
    from django.http import Http404, HttpResponse

    from .models import StoredFile

    if not NAME.fullmatch(name):
        raise Http404
    private = not name.startswith("db/")
    user = request.user
    if name.startswith("dbp/") and not (user.is_authenticated and user.is_staff):
        raise Http404
    if name.startswith("dbu/") and not user.is_authenticated:
        raise Http404
    try:
        size = StoredFile.objects.values_list("size", flat=True).get(name=name)
    except StoredFile.DoesNotExist:
        raise Http404
    start, end, status, headers = 0, size - 1, 200, {}
    if request.headers.get("Range"):
        match = _re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers["Range"])
        if match and any(match.groups()):
            if match[1]:
                start, end = int(match[1]), min(int(match[2]) if match[2] else size - 1, size - 1)
            else:
                start = max(0, size - int(match[2]))
        if not match or not any(match.groups()) or start > end or start >= size:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
        status, headers["Content-Range"] = 206, f"bytes {start}-{end}/{size}"
    # Only the requested bytes leave the database, so a long video does not fill the server's memory.
    data = StoredFile.objects.filter(name=name).annotate(
        part=Substr("data", start + 1, end - start + 1, output_field=BinaryField())
    ).values_list("part", flat=True).get() if size else b""
    response = HttpResponse(bytes(data), content_type=content_type(name), status=status, headers=headers)
    response["Accept-Ranges"] = "bytes"
    response["Content-Length"] = str(len(data))
    response["Cache-Control"] = "private, no-store" if private else "public, max-age=31536000, immutable"
    return harden(response, name)


def save_bundled(fieldfile, filename, content, save=True):
    """Write a file bundled with the app (bilet picture, official sign) to disk, not the database."""
    storage = fieldfile.storage
    disk = getattr(storage, "disk", storage)
    name = disk.save(fieldfile.field.generate_filename(fieldfile.instance, filename), ContentFile(content))
    setattr(fieldfile.instance, fieldfile.field.attname, name)
    if save:
        fieldfile.instance.save()
    return name
