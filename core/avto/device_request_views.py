"""Admin panel: «Qurilma so‘rovlari». Teachers ask for more devices for a student; the admin decides.

A teacher (students_edit, the student within their scope) sends a request from the student's page and
sees their own requests here. The admin sees every request, with the open ones first, and approves
(optionally with another number) or rejects. Approval changes the student's limit immediately.
"""
from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import device_requests as service
from .admin_access import students_for
from .device_requests import MAX_DEVICE_LIMIT, DeviceLimitRequest
from .teacher_access import teacher_can
from .teacher_stats import request_counts

PAGE_SIZE = 30
MIN_REASON = 10


class DeviceRequestForm(forms.Form):
    requested_limit = forms.IntegerField(label="Jami qurilmalar soni", max_value=MAX_DEVICE_LIMIT)
    reason = forms.CharField(label="Sabab", min_length=MIN_REASON, max_length=500, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields["requested_limit"].min_value = student.device_limit + 1
        self.fields["requested_limit"].widget.attrs.update({"min": student.device_limit + 1, "max": MAX_DEVICE_LIMIT})
        self.fields["requested_limit"].initial = min(student.device_limit + 1, MAX_DEVICE_LIMIT)
        self.fields["reason"].widget.attrs.update({
            "minlength": MIN_REASON, "maxlength": 500,
            "placeholder": "Masalan: talaba uyda kompyuterda, darsda planshetda va telefonda ishlaydi.",
        })

    def clean_requested_limit(self):
        value = self.cleaned_data["requested_limit"]
        if value <= self.student.device_limit:
            raise forms.ValidationError(f"Hozirgi limitdan ({self.student.device_limit}) ko‘p bo‘lishi kerak.")
        return value

    def clean_reason(self):
        return " ".join(self.cleaned_data["reason"].split())


def device_request_form(student, data=None):
    return DeviceRequestForm(data, student=student, prefix="dr")


def _back_to_student(student):
    return redirect("students:edit", pk=student.pk)


@teacher_can("students_edit")
@require_POST
def request_create(request, pk):
    student = get_object_or_404(students_for(request.user), pk=pk, archived_at__isnull=True)
    if request.user.is_superuser:
        messages.info(request, "Administrator qurilmalar sonini to‘g‘ridan-to‘g‘ri o‘zgartiradi — so‘rov kerak emas.")
        return _back_to_student(student)
    if student.device_requests.filter(status=DeviceLimitRequest.PENDING).exists():
        messages.error(request, "Bu talaba uchun so‘rov allaqachon yuborilgan va administrator javobini kutmoqda.")
        return _back_to_student(student)
    form = device_request_form(student, request.POST)
    if not form.is_valid():
        errors = "; ".join(e for field in form.errors.values() for e in field)
        messages.error(request, f"So‘rov yuborilmadi: {errors}")
        return _back_to_student(student)
    DeviceLimitRequest.objects.create(
        student=student, requested_by=request.user, current_limit=student.device_limit,
        requested_limit=form.cleaned_data["requested_limit"], reason=form.cleaned_data["reason"],
    )
    messages.success(request, f"So‘rov yuborildi: {student.get_full_name()} uchun "
                              f"{form.cleaned_data['requested_limit']} ta qurilma. Administrator tasdiqlagach, avtomatik o‘zgaradi.")
    return _back_to_student(student)


@teacher_can("students_edit")
@require_POST
def request_cancel(request, pk):
    item = get_object_or_404(DeviceLimitRequest, pk=pk)
    if not (request.user.is_superuser or item.requested_by_id == request.user.pk):
        messages.error(request, "Faqat so‘rovni yuborgan o‘qituvchi uni bekor qila oladi.")
        return redirect("device_requests:list")
    try:
        service.cancel(item.pk, by=request.user)
        messages.success(request, "So‘rov bekor qilindi.")
    except service.RequestClosed:
        messages.error(request, "Bu so‘rov allaqachon ko‘rib chiqilgan.")
    if request.POST.get("next") == "student":
        return redirect("students:edit", pk=item.student_id)
    return redirect("device_requests:list")


@teacher_can("students_edit")
def request_list(request):
    admin = request.user.is_superuser
    items = (DeviceLimitRequest.objects.select_related("student__group", "requested_by", "decided_by")
             .annotate(device_count=Count("student__devices", distinct=True)))
    if not admin:
        items = items.filter(requested_by=request.user)
    tab = request.GET.get("tab", "pending" if admin else "all")
    counts = request_counts(items)
    if tab == "pending":
        shown = items.filter(status=DeviceLimitRequest.PENDING).order_by("created_at")  # oldest waits longest
    elif tab == "history":
        shown = items.exclude(status=DeviceLimitRequest.PENDING).order_by("-decided_at", "-created_at")
    else:
        tab, shown = "all", items.order_by("-created_at")
    page = Paginator(shown, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "admin/device_requests/list.html", {
        "title": "Qurilma so‘rovlari", "page": page, "tab": tab, "counts": counts, "admin": admin,
        "max_devices": MAX_DEVICE_LIMIT,
    })


@teacher_can("students_edit")
@require_POST
def request_decide(request, pk):
    if not request.user.is_superuser:
        messages.error(request, "So‘rovni faqat administrator tasdiqlaydi.")
        return redirect("device_requests:list")
    item = get_object_or_404(DeviceLimitRequest.objects.select_related("student"), pk=pk)
    note = " ".join(request.POST.get("note", "").split())[:300]
    try:
        if request.POST.get("decision") == "approve":
            limit = request.POST.get("limit", "")
            limit = int(limit) if limit.isdigit() else item.requested_limit
            if not 1 <= limit <= MAX_DEVICE_LIMIT:
                messages.error(request, f"Qurilmalar soni 1 dan {MAX_DEVICE_LIMIT} gacha bo‘lishi kerak.")
                return redirect("device_requests:list")
            service.approve(item.pk, by=request.user, limit=limit, note=note)
            messages.success(request, f"Tasdiqlandi: {item.student.get_full_name()} endi {limit} ta qurilmadan kira oladi.")
        elif request.POST.get("decision") == "reject":
            service.reject(item.pk, by=request.user, note=note)
            messages.success(request, f"{item.student.get_full_name()} uchun so‘rov rad etildi.")
    except service.RequestClosed:
        messages.error(request, "Bu so‘rov allaqachon ko‘rib chiqilgan yoki bekor qilingan.")
    return redirect("device_requests:list")
