"""Data boundaries for school administrators and teachers."""
from functools import wraps

from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import Assignment, StudyGroup, User
from .teacher_access import can, sees_all


def school_admin_required(view):
    @staff_member_required
    @wraps(view)
    def checked(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return checked


def content_permission_required(code):
    def decorator(view):
        @staff_member_required
        @wraps(view)
        def checked(request, *args, **kwargs):
            if not can(request.user, code):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return checked

    return decorator


def groups_for(staff):
    groups = StudyGroup.objects.all()
    return groups if sees_all(staff) else groups.filter(teacher=staff)


def students_for(staff):
    students = User.objects.filter(is_staff=False, is_superuser=False)
    return students if sees_all(staff) else students.filter(group__teacher=staff)


def assignable_students(staff):
    """Students a teacher may put into a group: their own, plus anyone not in a group yet."""
    students = User.objects.filter(is_staff=False, is_superuser=False, archived_at__isnull=True)
    return students if sees_all(staff) else students.filter(Q(group__teacher=staff) | Q(group__isnull=True))


def assignments_for(staff):
    assignments = Assignment.objects.all()
    return assignments if sees_all(staff) else assignments.filter(
        Q(audience="group", group__teacher=staff)
        | Q(audience="express", recipient_scope="selected", created_by=staff)
    )
