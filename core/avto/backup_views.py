"""Admin panel: «Zaxira» — the owner downloads a full backup of the school. Superusers only."""
import logging
import os
import tempfile

from django.contrib import messages
from django.http import FileResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import backup
from .teacher_views import superuser_required

log = logging.getLogger("avto")


@superuser_required
def backup_page(request):
    return render(request, "admin/backup/index.html", {"summary": backup.summary()})


@superuser_required
@require_POST
def backup_download(request):
    # The file holds every student's personal data and password hashes: ask for the password again,
    # so a computer left signed in is not enough to carry the whole school away.
    if not request.user.check_password(request.POST.get("password", "")):
        messages.error(request, "Parol noto‘g‘ri. Zaxira yuklab olinmadi.")
        return redirect("backup:index")

    handle = tempfile.TemporaryFile(suffix=".zip")
    try:
        meta = backup.write_backup(handle)
    except Exception:
        handle.close()
        log.exception("Backup failed")
        messages.error(request, "Zaxira yaratib bo‘lmadi. Birozdan so‘ng qayta urinib ko‘ring.")
        return redirect("backup:index")
    size = handle.tell()
    handle.seek(0)
    log.info("Backup downloaded by %s: %s rows, %.1f MB",
             request.user.username, sum(meta["rows"].values()), size / 1024 / 1024)
    response = FileResponse(handle, as_attachment=True, filename=backup.filename(), content_type="application/zip")
    response["Content-Length"] = str(size)
    response["Cache-Control"] = "no-store"
    return response
