"""Teacher-facing student management, living inside the admin panel at /admin/students/."""
from datetime import timedelta

from django.contrib import admin, messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .teacher_access import can, sees_all, teacher_can
from . import lockout, teacher_stats
from .device_requests import DEFAULT_DEVICE_LIMIT, MAX_DEVICE_LIMIT, DeviceLimitRequest
from .device_request_views import device_request_form
from .admin_access import groups_for, students_for
from .models import User, normalize_phone
from .student_forms import StudentForm, generate_password

PAGE_SIZE = 20
EXTEND_CHOICES = {"14": "2 hafta", "30": "1 oy", "60": "2 oy", "0": "muddatsiz"}


def status_filters(now):
    """A student is blocked (teacher's switch), expired (access date passed) or active."""
    live = Q(unlimited=True) | Q(account_expires_at__gt=now)
    current = Q(archived_at__isnull=True)
    return {
        "active": current & Q(is_blocked=False) & live,
        "expired": current & Q(is_blocked=False) & ~live,
        "blocked": current & Q(is_blocked=True),
        "archived": Q(archived_at__isnull=False),
    }


SORTS = {
    "new": ("Eng yangilari", ("-date_joined", "-pk")),
    "old": ("Eng eskilari", ("date_joined", "pk")),
    "name": ("Ism bo‘yicha (A–Z)", ("first_name", "last_name")),
    "group": ("Guruh bo‘yicha", ("group__name", "first_name")),
}
DEFAULT_SORT = "new"


def _page(request, title, **context):
    return {**admin.site.each_context(request), "title": title, **context}


def _temporary_credentials(request, identifier, password, back_url, *, require_change=False):
    title = "Vaqtinchalik parol" if require_change else "Kirish paroli"
    response = render(request, "admin/temporary_credentials.html", _page(
        request, title, identifier=identifier, temporary_password=password, back_url=back_url,
        require_change=require_change,
    ))
    add_never_cache_headers(response)
    return response


def _return_to_students(request):
    target = request.POST.get("next", "")
    if target.startswith("/admin/students/") and url_has_allowed_host_and_scheme(target, allowed_hosts=set()):
        return redirect(target)
    return redirect("students:list")


def _editable_student(request, pk):
    return get_object_or_404(students_for(request.user), pk=pk, archived_at__isnull=True)


@teacher_can("students_view")
def student_list(request):
    """One filter set for everything: search, group, creator and month narrow both the cards and the table;
    the status tabs then narrow the table only."""
    query = request.GET.get("q", "").strip()
    group_id = request.GET.get("group", "")
    status = request.GET.get("status", "")
    if status == "archived" and not can(request.user, "students_archive"):
        status = ""
    sees_creators = request.user.is_superuser
    added_by = request.GET.get("added_by", "") if sees_creators else ""
    month = teacher_stats.parse_month(request.GET.get("month", ""))
    sort = request.GET.get("sort", "")
    sort = sort if sort in SORTS else DEFAULT_SORT

    scope = students_for(request.user)
    students = teacher_stats.filter_by_creator(scope, added_by)
    months = teacher_stats.month_options(students)  # before the month filter: every month stays pickable
    if query:
        digits = normalize_phone(query)
        match = Q(first_name__icontains=query) | Q(last_name__icontains=query)
        if digits:
            match |= Q(phone__contains=digits)
        students = students.filter(match)
    if group_id.isdigit():
        students = students.filter(group_id=group_id)
    if month:
        students = students.filter(teacher_stats.joined_in_month(month))

    now = timezone.now()
    filters = status_filters(now)
    counts = {name: students.filter(q).count() for name, q in filters.items()}
    total = counts["active"] + counts["expired"] + counts["blocked"]
    rows = (students.filter(filters.get(status, Q(archived_at__isnull=True)))
            .select_related("group__branch", "group__teacher", "created_by")
            .annotate(device_count=Count("devices", distinct=True)))
    page = Paginator(rows.order_by(*SORTS[sort][1]), PAGE_SIZE).get_page(request.GET.get("page"))
    filtered = bool(query or group_id or added_by or month)
    return render(request, "admin/students/list.html", _page(
        request, "Talabalar",
        page=page,
        query=query,
        group_id=group_id,
        status=status,
        sort=sort,
        sorts=SORTS,
        groups=groups_for(request.user).select_related("branch"),
        total=total,
        counts=counts,
        filtered=filtered,
        sees_creators=sees_creators,
        creators=teacher_stats.creators(scope) if sees_creators else [],
        unknown_creator=teacher_stats.UNKNOWN_CREATOR,
        unknown_count=scope.filter(created_by=None).count() if sees_creators else 0,
        added_by=added_by,
        months=months,
        month=f"{month:%Y-%m}" if month else "",
        extend_choices=EXTEND_CHOICES,
        today=now,
    ))


@teacher_can("students_add")
def student_create(request):
    form = StudentForm(request.POST or None, groups=groups_for(request.user), require_group=not sees_all(request.user),
                       can_set_device_limit=request.user.is_superuser, initial={"group": request.GET.get("group")})
    if request.method == "POST" and form.is_valid():
        student = form.save()
        User.objects.filter(pk=student.pk).update(created_by=request.user)
        return _temporary_credentials(request, student.phone_display, form.temporary_password, "students:list")
    return render(request, "admin/students/form.html", _page(
        request, "Yangi talaba", form=form, student=None, default_devices=DEFAULT_DEVICE_LIMIT))


@teacher_can("students_edit")
def student_edit(request, pk):
    student = _editable_student(request, pk)
    form = StudentForm(request.POST or None, groups=groups_for(request.user), require_group=not sees_all(request.user),
                       can_set_device_limit=request.user.is_superuser, instance=student)
    if request.method == "POST" and form.is_valid():
        student = form.save()
        if form.temporary_password:
            lockout.clear(student.username)
            return _temporary_credentials(request, student.phone_display, form.temporary_password, "students:list")
        messages.success(request, f"{student.get_full_name()} ma’lumotlari saqlandi.")
        return redirect("students:list")
    return render(request, "admin/students/form.html", _page(
        request, student.get_full_name(), form=form, student=student,
        devices=student.devices.order_by("-last_used"),
        device_requests=student.device_requests.select_related("requested_by", "decided_by")[:10],
        pending_request=student.device_requests.filter(status=DeviceLimitRequest.PENDING).first(),
        request_form=device_request_form(student),
        max_devices=MAX_DEVICE_LIMIT,
    ))


@teacher_can("students_access")
@require_POST
def student_toggle(request, pk):
    student = _editable_student(request, pk)
    student.is_blocked = not student.is_blocked
    student.save(update_fields=["is_blocked"])
    student.sync_active_status()
    state = "bloklandi" if student.is_blocked else "faollashtirildi"
    messages.success(request, f"{student.get_full_name()} {state}.")
    return _return_to_students(request)


@teacher_can("students_access")
@require_POST
def student_extend(request, pk):
    """Open-ended by default; the teacher pushes the end date out until the student is done."""
    student = _editable_student(request, pk)
    days = request.POST.get("days", "")
    if days not in EXTEND_CHOICES:
        return redirect("students:list")
    now = timezone.now()
    if days == "0":
        student.unlimited, student.account_expires_at = True, None
    else:
        current = student.account_expires_at if not student.unlimited else None
        student.unlimited = False
        student.account_expires_at = max(now, current or now) + timedelta(days=int(days))
        student.account_started_at = student.account_started_at or now
    student.save(update_fields=["unlimited", "account_expires_at", "account_started_at"])
    student.sync_active_status()
    messages.success(request, f"{student.get_full_name()} uchun kirish {EXTEND_CHOICES[days]} qilib belgilandi.")
    return _return_to_students(request)


@teacher_can("students_edit")
@require_POST
def student_reset_password(request, pk):
    student = _editable_student(request, pk)
    password = generate_password()
    student.set_password(password)
    student.must_change_password = False
    student.save(update_fields=["password", "must_change_password"])
    lockout.clear(student.username)
    return _temporary_credentials(request, student.phone_display, password, "students:list")


@teacher_can("students_edit")
@require_POST
def student_remove_device(request, pk, device_id):
    """Forget one of the student's devices, freeing a place so they can sign in on a new one."""
    student = _editable_student(request, pk)
    student.devices.filter(pk=device_id).delete()
    messages.success(request, f"{student.get_full_name()}: qurilma o‘chirildi.")
    return redirect("students:edit", pk=student.pk)


@teacher_can("students_archive")
@require_POST
def student_archive(request, pk):
    student = get_object_or_404(students_for(request.user).select_related("group__branch"), pk=pk)
    students_for(request.user).filter(pk=student.pk, archived_at__isnull=True).update(
        archived_at=timezone.now(), is_active=False,
    )
    messages.success(request, f"{student.get_full_name()} arxivlandi.")
    return redirect("students:list")


@teacher_can("students_archive")
@require_POST
def student_restore(request, pk):
    student = get_object_or_404(students_for(request.user), pk=pk, archived_at__isnull=False)
    student.archived_at = None
    student.save(update_fields=["archived_at"])
    student.sync_active_status()
    messages.success(request, f"{student.get_full_name()} arxivdan qaytarildi.")
    return redirect("students:list")


@teacher_can("students_add", "students_edit")
@require_GET
def suggest_password(request):
    response = JsonResponse({"password": generate_password()})
    add_never_cache_headers(response)
    return response
