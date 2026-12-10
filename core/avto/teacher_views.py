"""Admin panel: teachers (staff accounts that can be assigned to groups). Superusers only."""
from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import teacher_access
from .models import StudyGroup, TeacherAccess, User, normalize_phone
from .student_forms import MIN_PASSWORD_LENGTH, PHONE_DIGITS, generate_password
from . import lockout
from .student_views import _page, _temporary_credentials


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
        })
        chosen = self.cleaned_data["groups"]
        StudyGroup.objects.filter(teacher=teacher).exclude(pk__in=[g.pk for g in chosen]).update(teacher=None)
        StudyGroup.objects.filter(pk__in=[g.pk for g in chosen]).update(teacher=teacher)
        return teacher


@superuser_required
def teacher_list(request):
    query = request.GET.get("q", "").strip()
    teachers = _teachers().select_related("teacher_access").annotate(group_count=Count("taught_groups"))
    if query:
        teachers = teachers.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(username__icontains=query)
        )
    teachers = list(teachers.order_by("first_name"))
    for t in teachers:
        access = getattr(t, "teacher_access", None)
        granted = set(access.permissions) if access else set()
        t.perm_count = len(granted)
        t.scope_all = bool(access and access.scope == "all")
        t.sections = [{"title": title, "icon": icon, "on": sum(1 for code, _, _ in perms if code in granted), "of": len(perms)}
                      for _, title, icon, perms in teacher_access.SECTIONS]
    return render(request, "admin/teachers/list.html", _page(
        request, "O‘qituvchilar", teachers=teachers, query=query,
        total=_teachers().count(), perm_total=len(teacher_access.ALL),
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
