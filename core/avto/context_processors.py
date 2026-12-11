from django.utils.functional import SimpleLazyObject

from .teacher_access import permissions_for


def staff_permissions(request):
    """`can.students_add` etc. in templates — computed only when a template asks (staff pages)."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_staff):
        return {}
    context = {"can": SimpleLazyObject(lambda: permissions_for(user))}
    if user.is_superuser:
        from .lockout import unseen_alerts

        # Red badge on «Xavfsizlik»: accounts locked after wrong passwords that the admin has not looked at.
        context["security_unseen"] = SimpleLazyObject(unseen_alerts)
        from .device_requests import pending_count

        # Badge on «Qurilma so‘rovlari»: teachers' requests waiting for the admin's answer.
        context["device_requests_pending"] = SimpleLazyObject(pending_count)
    return context
