"""Admin panel: «Xavfsizlik» — accounts locked after wrong passwords. Superusers only.

Opening the page marks the alerts as seen (the red badge in the sidebar goes away). A lock that is
still running can be lifted with «Blokdan chiqarish».
"""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import lockout
from .models import LoginBlockAlert
from .teacher_views import superuser_required

PAGE_LIMIT = 200


@superuser_required
def alerts_page(request):
    now = timezone.now()
    alerts = list(LoginBlockAlert.objects.select_related("user", "unlocked_by")[:PAGE_LIMIT])
    for alert in alerts:
        alert.active = alert.unlocked_at is None and alert.locked_until > now
    unseen = [a.pk for a in alerts if not a.seen]
    response = render(request, "admin/security/index.html", {
        "alerts": alerts,
        "unseen_ids": set(unseen),
        "active_count": sum(a.active for a in alerts),
        "rules": {"attempts": lockout.MAX_FAILURES, "steps": ["15 daqiqa", "1 soat", "24 soat"]},
    })
    if unseen:
        LoginBlockAlert.objects.filter(pk__in=unseen).update(seen=True)
    return response


@superuser_required
@require_POST
def unlock(request, pk):
    alert = get_object_or_404(LoginBlockAlert, pk=pk)
    lockout.unlock(alert.username, by=request.user)
    messages.success(request, f"«{alert.username}» blokdan chiqarildi: endi qayta kira oladi.")
    return redirect("security:index")
