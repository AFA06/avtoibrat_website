"""Admin panel: teachers (staff accounts that can be assigned to groups). Superusers only."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import teacher_access, teacher_stats
from .admin_access import students_for
from .device_requests import DEFAULT_DEVICE_LIMIT, MAX_DEVICE_LIMIT
from .models import StudyGroup, TeacherAccess, User, normalize_phone
from .student_forms import MIN_PASSWORD_LENGTH, PHONE_DIGITS, generate_password
from . import lockout
from .student_views import _page, _temporary_credentials, status_filters


def superuser_required(view):
    """Only admins manage teachers — a teacher must not be able to delete the admin."""
    @staff_member_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            messages.error(request, "Bu bo‘lim faqat administrator uchun.")
            return redirect("admin:index")
        return view(request, *args, **kwargs)
    wrapped.__name__ = view.__name__
    return wrapped


def _teachers():
    return User.objects.filter(is_staff=True, is_superuser=False)


class TeacherForm(forms.ModelForm):
    phone = forms.CharField(label="Telefon raqami", max_length=12, required=False)
    password = forms.CharField(label="Vaqtinchalik parol", min_length=MIN_PASSWORD_LENGTH, max_length=64, required=False)
    permissions = forms.MultipleChoiceField(
        required=False, choices=[(code, teacher_access.LABELS[code]) for code in teacher_access.ALL],
        widget=forms.CheckboxSelectMultiple,
    )
    scope = forms.ChoiceField(choices=[(key, label) for key, label, _ in teacher_access.SCOPES], initial="own",
                              required=False, widget=forms.RadioSelect)
    device_limit = forms.TypedChoiceField(
        label="Har bir talaba nechta qurilmadan kira oladi", coerce=int, required=False, empty_value=None,
        choices=[(n, f"{n} ta qurilma") for n in range(1, MAX_DEVICE_LIMIT + 1)])
    device_limit_all = forms.BooleanField(required=False)
    groups = forms.ModelMultipleChoiceField(queryset=StudyGroup.objects.none(), required=False,
                                            widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = User
        fields = ("first_name", "last_name", "username", "phone")
        labels = {"first_name": "Ism", "last_name": "Familiya", "username": "Login (foydalanuvchi nomi)"}
        help_texts = {"username": "O‘qituvchi shu nom bilan kiradi (lotin harflari, raqamlar)."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = self.fields["last_name"].required = True
        self.instance.is_staff = True  # so model validation treats this as staff (phone optional)
        self.fields["groups"].queryset = StudyGroup.objects.select_related("teacher", "branch").order_by("name")
        access = TeacherAccess.objects.filter(user=self.instance).first() if self.instance.pk else None
        self.initial["permissions"] = list(access.permissions if access else teacher_access.DEFAULT)
        self.initial["scope"] = access.scope if access else "own"
        self.saved_device_limit = access.device_limit if access else None
        self.initial["device_limit"] = self.saved_device_limit or DEFAULT_DEVICE_LIMIT
        self.own_limits = User.objects.filter(
            group__teacher=self.instance, device_limit__isnull=False).count() if self.instance.pk else 0
        if self.instance.pk:
            self.initial["phone"] = self.instance.phone_display
            self.initial["groups"] = list(self.instance.taught_groups.values_list("pk", flat=True))

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.exclude(pk=self.instance.pk).filter(username__iexact=username).exists():
            raise forms.ValidationError("Bu login band. Boshqasini tanlang.")
        return username

    def clean_permissions(self):
        return teacher_access.normalize(self.cleaned_data["permissions"])

    def clean_scope(self):
        return self.cleaned_data["scope"] or "own"

    def clean_device_limit(self):
        return self.cleaned_data["device_limit"] or self.initial["device_limit"]

    def clean_phone(self):
        digits = normalize_phone(self.cleaned_data["phone"])
        if digits and len(digits) != PHONE_DIGITS:
            raise forms.ValidationError("Telefon raqami 99-999-99-99 ko‘rinishida bo‘lishi kerak.")
        return digits

    def save(self, commit=True):
        teacher = super().save(commit=False)
        teacher.is_staff = True
        teacher.unlimited = True
        self.temporary_password = self.cleaned_data["password"] or (generate_password() if teacher._state.adding else "")
        if self.temporary_password:
            teacher.set_password(self.temporary_password)
            teacher.must_change_password = True
        if commit:
            self.save_all(teacher, changed_by=None)
        return teacher

    @transaction.atomic
    def save_all(self, teacher, changed_by):
        """Account, permissions and groups together — all or nothing."""
        if teacher._state.adding:
            teacher.save()
        else:
            fields = self._meta.fields + ("is_staff", "unlimited")
            if self.temporary_password:
                fields += ("password", "must_change_password")
            teacher.save(update_fields=fields)
        teacher.sync_active_status()
        TeacherAccess.objects.update_or_create(user=teacher, defaults={
            "permissions": self.cleaned_data["permissions"], "scope": self.cleaned_data["scope"], "updated_by": changed_by,
            "device_limit": self.cleaned_data["device_limit"],
        })
        chosen = self.cleaned_data["groups"]
        StudyGroup.objects.filter(teacher=teacher).exclude(pk__in=[g.pk for g in chosen]).update(teacher=None)
        StudyGroup.objects.filter(pk__in=[g.pk for g in chosen]).update(teacher=teacher)
        if self.cleaned_data["device_limit"] != self.saved_device_limit or self.cleaned_data["device_limit_all"]:
            # A newly chosen number is for all the teacher's students: earlier exceptions end.
            User.objects.filter(group__teacher=teacher, is_staff=False).update(device_limit=None)
        return teacher


TEACHER_SORTS = {
    "name": "Ism bo‘yicha",
    "added": "Ko‘p qo‘shganlar",
    "usage": "Talabalari faolroq",
}


@superuser_required
def teacher_list(request):
    query = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "name")
    teachers = _teachers().select_related("teacher_access").annotate(group_count=Count("taught_groups"))
    if query:
        teachers = teachers.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(username__icontains=query)
        )
    teachers = list(teachers.order_by("first_name"))
    stats = teacher_stats.creator_stats(students_for(request.user))
    for t in teachers:
        access = getattr(t, "teacher_access", None)
        granted = set(access.permissions) if access else set()
        t.perm_count = len(granted)
        t.scope_all = bool(access and access.scope == "all")
        t.sections = [{"title": title, "icon": icon, "on": sum(1 for code, _, _ in perms if code in granted), "of": len(perms)}
                      for _, title, icon, perms in teacher_access.SECTIONS]
        t.stats = stats.get(t.pk, teacher_stats.EMPTY)
        t.student_devices = access.device_limit if access else DEFAULT_DEVICE_LIMIT
    if sort == "added":
        teachers.sort(key=lambda t: (-t.stats["added"], -t.stats["added_month"]))
    elif sort == "usage":
        teachers.sort(key=lambda t: (-t.stats["usage_pct"], -t.stats["using"]))
    else:
        sort = "name"
    return render(request, "admin/teachers/list.html", _page(
        request, "O‘qituvchilar", teachers=teachers, query=query, sort=sort, sorts=TEACHER_SORTS,
        total=_teachers().count(), perm_total=len(teacher_access.ALL), active_days=teacher_stats.ACTIVE_DAYS,
    ))


@superuser_required
def teacher_activity(request, pk):
    """What one teacher has done: students added (when, how active)."""
    teacher = get_object_or_404(_teachers().annotate(group_count=Count("taught_groups")), pk=pk)
    added = students_for(request.user).filter(created_by=teacher)
    now = timezone.now()
    stats = teacher_stats.creator_stats(added, now).get(teacher.pk, teacher_stats.EMPTY)
    statuses = {name: added.filter(q).count() for name, q in status_filters(now).items()}
    since = now - timedelta(days=teacher_stats.ACTIVE_DAYS)
    recent = list(added.select_related("group__teacher__teacher_access").order_by("-date_joined", "-pk")
                  .annotate(device_count=Count("devices", distinct=True),
                            uses=teacher_stats.using_platform(since))[:15])
    access = TeacherAccess.objects.filter(user=teacher).first()
    return render(request, "admin/teachers/activity.html", _page(
        request, teacher.get_full_name() or teacher.username,
        teacher=teacher, stats=stats, statuses=statuses, recent=recent,
        months=teacher_stats.monthly_additions(added),
        student_devices=access.device_limit if access else DEFAULT_DEVICE_LIMIT,
        active_days=teacher_stats.ACTIVE_DAYS,
    ))


@superuser_required
def teacher_form(request, pk=None):
    teacher = get_object_or_404(_teachers(), pk=pk) if pk else None
    form = TeacherForm(request.POST or None, instance=teacher)
    if request.method == "POST" and form.is_valid():
        saved = form.save_all(form.save(commit=False), changed_by=request.user)
        if form.temporary_password:
            lockout.clear(saved.username)
            return _temporary_credentials(request, saved.username, form.temporary_password, "teachers:list", require_change=True)
        messages.success(request, f"{saved.get_full_name()} saqlandi.")
        return redirect("teachers:list")
    chosen = set(form["permissions"].value() or [])
    sections = [{
        "key": key, "title": title, "icon": icon,
        "perms": [{"code": code, "label": label, "help": help_text, "on": code in chosen,
                   "needs": teacher_access.REQUIRES.get(code, "")} for code, label, help_text in perms],
    } for key, title, icon, perms in teacher_access.SECTIONS]
    picked_groups = {str(v) for v in (form["groups"].value() or [])}
    groups = [{"group": g, "on": str(g.pk) in picked_groups,
               "elsewhere": g.teacher if g.teacher_id and (not teacher or g.teacher_id != teacher.pk) else None}
              for g in form.fields["groups"].queryset]
    return render(request, "admin/teachers/form.html", _page(
        request, teacher.get_full_name() if teacher else "Yangi o‘qituvchi", form=form, teacher=teacher,
        sections=sections, presets={k: {"label": v[0], "codes": list(v[1])} for k, v in teacher_access.PRESETS.items()},
        scopes=teacher_access.SCOPES, scope=form["scope"].value() or "own", groups=groups,
    ))


@superuser_required
@require_POST
def teacher_toggle(request, pk):
    teacher = get_object_or_404(_teachers(), pk=pk)
    teacher.is_blocked = not teacher.is_blocked
    teacher.save(update_fields=["is_blocked"])
    teacher.sync_active_status()
    messages.success(request, f"{teacher.get_full_name()} {'bloklandi' if teacher.is_blocked else 'faollashtirildi'}.")
    return redirect("teachers:list")


@superuser_required
@require_POST
def teacher_delete(request, pk):
    teacher = get_object_or_404(_teachers(), pk=pk)
    name = teacher.get_full_name()
    teacher.delete()
    messages.success(request, f"{name} o‘chirildi. Uning guruhlari o‘qituvchisiz qoldi.")
    return redirect("teachers:list")
