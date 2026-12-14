"""Admin panel: «Profil» — staff change their own password here; the admin also changes the name shown in the panel."""
from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .models import User


class NameForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name")
        labels = {"first_name": "Ism", "last_name": "Familiya"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["first_name"].error_messages["required"] = "Ismni kiriting."


class OwnPasswordForm(PasswordChangeForm):
    error_messages = {
        "password_incorrect": "Joriy parol noto‘g‘ri.",
        "password_mismatch": "Yangi parollar bir xil emas.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label, help_text in (
            ("old_password", "Joriy parol", ""),
            ("new_password1", "Yangi parol", "Kamida 8 ta belgi, ham harf, ham raqam bo‘lsin."),
            ("new_password2", "Yangi parolni takrorlang", ""),
        ):
            field = self.fields[name]
            field.label, field.help_text = label, help_text
            field.error_messages["required"] = "Bu maydonni to‘ldiring."
            field.widget.attrs.pop("autofocus", None)

    def clean(self):
        cleaned = super().clean()
        new = cleaned.get("new_password1")
        if new and new == cleaned.get("old_password"):
            self.add_error("new_password1", "Yangi parol joriy paroldan farq qilishi kerak.")
        return cleaned


@sensitive_post_parameters()
@never_cache
@staff_member_required
def profile(request):
    action = request.POST.get("action") if request.method == "POST" else None
    may_rename = request.user.is_superuser  # a teacher's name is kept by the admin («O‘qituvchilar»)

    # A separate copy, so a rejected name does not show up in the sidebar.
    name_form = None
    if may_rename:
        name_form = NameForm(request.POST if action == "name" else None, instance=User.objects.get(pk=request.user.pk))
        if action == "name" and name_form.is_valid():
            User.objects.filter(pk=request.user.pk).update(**name_form.cleaned_data)
            messages.success(request, "Ismingiz saqlandi.")
            return redirect("admin_profile")

    password_form = OwnPasswordForm(request.user, request.POST if action == "password" else None)
    if action == "password" and password_form.is_valid():
        user = password_form.save()
        update_session_auth_hash(request, user)  # this device stays signed in; every other one is signed out
        messages.success(request, "Yangi parol saqlandi. Boshqa qurilmalarda qaytadan kirish kerak bo‘ladi.")
        return redirect("admin_profile")

    return render(request, "admin/profile.html", {"name_form": name_form, "password_form": password_form})


@staff_member_required
def password_change(request):
    """Django's own password page: the panel has one place for it."""
    return redirect("admin_profile")
