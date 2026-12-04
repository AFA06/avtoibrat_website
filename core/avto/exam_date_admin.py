"""Admin → Imtihon sanasi: set the exam day for everyone, a group or one student; the dashboard counts down to it.

Teachers with the «exams_manage» permission work within their scope: a teacher who sees only their own
groups may date only those groups and their students; «Barcha talabalar» needs the whole-school scope.
"""
from django import forms
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path
from django.utils import timezone
from django.views.decorators.http import require_POST

from .admin_access import groups_for, students_for
from .exam_date_models import ExamDate
from .news_forms import DT_FORMAT, LocalDateTimeInput
from .teacher_access import sees_all, teacher_can


class ExamDateForm(forms.ModelForm):
    class Meta:
        model = ExamDate
        fields = ["kind", "exam_at", "place", "audience", "group", "student", "is_active"]
        widgets = {
            "kind": forms.RadioSelect,
            "audience": forms.RadioSelect,
            "exam_at": LocalDateTimeInput(),
            "place": forms.TextInput(attrs={"placeholder": "Masalan: YHXB imtihon markazi, Toshkent", "maxlength": 160}),
        }

    def __init__(self, *args, staff, **kwargs):
        super().__init__(*args, **kwargs)
        self.staff = staff
        self.fields["exam_at"].input_formats = [DT_FORMAT]
        self.fields["group"].queryset = groups_for(staff).order_by("name")
        self.fields["group"].label_from_instance = lambda g: f"{g.name} · {g.category}"
        self.fields["group"].empty_label = "Guruhni tanlang"
        self.fields["student"].queryset = (
            students_for(staff).filter(archived_at__isnull=True).select_related("group").order_by("first_name", "last_name")
        )
        self.fields["student"].label_from_instance = lambda u: " · ".join(
            x for x in (u.get_full_name() or u.username, u.group.name if u.group_id else "") if x)
        self.fields["student"].empty_label = "Talabani tanlang"
        if not sees_all(staff):
            self.fields["audience"].choices = [c for c in ExamDate.AUDIENCES if c[0] != "all"]

    def clean_exam_at(self):
        when = self.cleaned_data["exam_at"]
        unchanged = self.instance.pk and self.instance.exam_at == when
        if not unchanged and when < ExamDate.day_start():
            raise forms.ValidationError("O‘tib ketgan kunni tanlab bo‘lmaydi.")
        return when

    def clean(self):
        data = super().clean()
        audience = data.get("audience")
        if audience == "group":
            if not data.get("group"):
                self.add_error("group", "Guruhni tanlang.")
            data["student"] = None
        elif audience == "student":
            if not data.get("student"):
                self.add_error("student", "Talabani tanlang.")
            data["group"] = None
        elif audience == "all":
            data["group"] = data["student"] = None
        return data


def _visible(staff):
    """Dates this staff member sees: everything for the whole-school scope, else their groups and students
    (plus school-wide dates, read-only)."""
    dates = ExamDate.objects.select_related("group", "student", "created_by")
    if sees_all(staff):
        return dates
    return dates.filter(
        Q(audience="all") | Q(group__in=groups_for(staff)) | Q(student__in=students_for(staff))
    )


def _editable(staff, item):
    if sees_all(staff):
        return True
    if item.audience == "group":
        return groups_for(staff).filter(pk=item.group_id).exists()
    if item.audience == "student":
        return students_for(staff).filter(pk=item.student_id).exists()
    return False


@teacher_can("exams_manage")
def exam_list(request):
    tab = request.GET.get("tab", "upcoming")
    start = ExamDate.day_start()
    items = list(_visible(request.user))
    upcoming = [d for d in items if d.exam_at >= start]
    past = [d for d in items if d.exam_at < start]
    shown = past[::-1] if tab == "past" else upcoming
    now = timezone.now()
    for d in shown:
        d.left = d.days_left(now)
        d.ago = -d.left
        d.reach = d.audience_students().count()
        d.can_edit = _editable(request.user, d)
    nearest = next((d for d in upcoming if d.is_active), None)
    return render(request, "admin/exam_dates/list.html", {
        "items": shown, "tab": tab,
        "counts": {"upcoming": len(upcoming), "past": len(past)},
        "nearest": nearest, "nearest_left": nearest.days_left(now) if nearest else None,
        "covered": len({pk for d in upcoming if d.is_active for pk in d.audience_students().values_list("pk", flat=True)}),
    })


@teacher_can("exams_manage")
def exam_form(request, pk=None):
    item = get_object_or_404(_visible(request.user), pk=pk) if pk else None
    if item and not _editable(request.user, item):
        messages.error(request, "Bu sana boshqa o‘qituvchi yoki administrator tomonidan belgilangan.")
        return redirect("exam_dates:list")
    form = ExamDateForm(request.POST or None, instance=item, staff=request.user)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        if not item:
            saved.created_by = request.user
        saved.save()
        left = saved.days_left()
        messages.success(request, f"Saqlandi. {saved.audience_label()} — imtihongacha {left} kun." if left else
                         f"Saqlandi. {saved.audience_label()} — imtihon bugun.")
        return redirect("exam_dates:list")
    return render(request, "admin/exam_dates/form.html", {"form": form, "item": item})


@teacher_can("exams_manage")
@require_POST
def exam_action(request, pk, action):
    item = get_object_or_404(_visible(request.user), pk=pk)
    if not _editable(request.user, item):
        messages.error(request, "Bu sanani o‘zgartirish huquqingiz yo‘q.")
    elif action == "toggle":
        item.is_active = not item.is_active
        item.save(update_fields=["is_active", "updated_at"])
        messages.success(request, "Hisoblagich yoqildi." if item.is_active else "Hisoblagich to‘xtatildi — talabalar ko‘rmaydi.")
    elif action == "delete":
        item.delete()
        messages.success(request, "Imtihon sanasi o‘chirildi.")
    return redirect("exam_dates:list")


app_name = "exam_dates"
urlpatterns = [
    path("", exam_list, name="list"),
    path("new/", exam_form, name="create"),
    path("<int:pk>/", exam_form, name="edit"),
    path("<int:pk>/<str:action>/", exam_action, name="action"),
]
