from django.utils.functional import SimpleLazyObject

from .teacher_access import permissions_for


def staff_permissions(request):
    """`can.students_add` etc. in templates — computed only when a template asks (staff pages)."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_staff):
        return {}
    return {"can": SimpleLazyObject(lambda: permissions_for(user))}
