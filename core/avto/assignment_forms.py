"""Audience and exact-content validation for the school task editor."""
import datetime

from django import forms
from django.utils import timezone
from django.db.models import Q

from .admin_access import groups_for, students_for
from .models import Assignment, TestCategory, Topic, User

DATE_WIDGETS = {
    "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    "note": forms.Textarea(attrs={"rows": 3}),
}


class LegacyAssignmentForm(forms.ModelForm):
    """Keep existing daily plans editable without silently changing their meaning."""
    class Meta:
        model = Assignment
        fields = ("title", "audience", "group", "tests_per_day", "start_date", "end_date", "note", "is_active")
        widgets = DATE_WIDGETS

    def __init__(self, *args, staff, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["group"].queryset = groups_for(staff)
        choices = [("express", "Express kursi"), ("group", "Guruh")]
        if not staff.is_superuser:
            choices = [("group", "Guruh")]
        self.fields["audience"].widget = forms.RadioSelect(choices=choices)
        self.fields["audience"].choices = choices


class StudentChoices(forms.ModelMultipleChoiceField):
    def label_from_instance(self, student):
        name = student.get_full_name() or student.username
        detail = f" · {student.phone_display}" if student.phone else f" · {student.username}"
        return name + detail + (f" · Guruh {student.group.name}" if student.group_id else "")


class TopicChoices(forms.ModelMultipleChoiceField):
    def label_from_instance(self, topic):
        number = getattr(self, "numbers", {}).get(topic.pk)
        prefix = f"{number}. " if number is not None else ""
        return f"{prefix}{topic.group.nomi_uzb} — {topic.nomi_uzb}"


class AssignmentForm(forms.ModelForm):
    selection_order = forms.JSONField(required=False, widget=forms.HiddenInput)
    express_students = StudentChoices(queryset=User.objects.none(), required=False, label="Express talabalarini tanlang", widget=forms.CheckboxSelectMultiple)
    individual_students = StudentChoices(queryset=User.objects.none(), required=False, label="Talabalarni tanlang", widget=forms.CheckboxSelectMultiple)
    topics = TopicChoices(queryset=Topic.objects.none(), required=False, label="Mavzularni tanlang", widget=forms.CheckboxSelectMultiple)
    deadline_amount = forms.IntegerField(
        label="Muddat", required=False, min_value=1, max_value=720,
        widget=forms.NumberInput(attrs={"placeholder": "Masalan: 3", "inputmode": "numeric"}),
    )
    deadline_unit = forms.ChoiceField(label="Birlik", choices=(("days", "kun"), ("hours", "soat")), initial="days", required=False)
    clear_deadline = forms.BooleanField(label="Muddatni olib tashlash", required=False)

    class Meta:
        model = Assignment
        fields = ("title", "audience", "group", "recipient_scope", "content_type", "bilets", "topics", "selection_order", "start_date", "note", "is_active")
        widgets = {
            **DATE_WIDGETS,
            "audience": forms.RadioSelect,
            "recipient_scope": forms.RadioSelect,
            "content_type": forms.RadioSelect,
            "bilets": forms.CheckboxSelectMultiple,
            "title": forms.TextInput(attrs={"placeholder": "Masalan: Dushanba kungi vazifa"}),
        }

    def __init__(self, *args, staff, **kwargs):
        super().__init__(*args, **kwargs)
        self.staff = staff
        self.fields["recipient_scope"].required = False
        self.fields["title"].required = False
        self.fields["title"].label = "Vazifa nomi (ixtiyoriy)"
        self.fields["content_type"].choices = [("bilet", "Biletlar"), ("topic", "Mavzulashtirilgan testlar")]
        self.fields["content_type"].initial = "bilet"
        if not self.instance.pk:
            self.initial.update(content_type="bilet", audience="express" if staff.is_superuser else "group", recipient_scope="all")
        elif self.instance.content_type not in ("bilet", "topic"):  # mixed or an old daily plan: open the first list
            self.initial["content_type"] = "bilet"
        self.fields["group"].queryset = groups_for(staff).select_related("branch")
        self.fields["group"].label_from_instance = lambda group: f"{group.name} · {group.category} · {group.branch.name}"
        self.fields["group"].empty_label = "Guruhni tanlang"
        if not staff.is_superuser:
            self.fields["audience"].choices = [("express", "Express kursi talabalari"), ("group", "Bitta guruh")]
            self.fields["recipient_scope"].choices = [("all", "Mening barcha Express talabalarim"), ("selected", "Faqat tanlangan talabalar")]
        visible = students_for(staff).filter(archived_at__isnull=True).select_related("group").order_by("first_name", "last_name", "pk")
        self.fields["express_students"].queryset = visible.filter(is_express=True)
        self.fields["individual_students"].queryset = visible.filter(group__isnull=True, is_express=False)
        self.fields["bilets"].queryset = TestCategory.objects.filter(
            aktiv=True, show_in_shablon=True, question__is_archived=False, question__use_in_bilet=True,
        ).distinct().order_by("tartib", "pk")
        self.fields["bilets"].label = "Biletlarni tanlang"
        self.fields["topics"].queryset = Topic.objects.filter(aktiv=True).filter(
            Q(questions__is_archived=False, questions__kategoriya__aktiv=True, questions__use_in_topics=True)
            | Q(extra_questions__is_archived=False, extra_questions__kategoriya__aktiv=True, extra_questions__use_in_topics=True)
        ).select_related("group").distinct().order_by("group__tartib", "group_id", "tartib", "pk")
        self.fields["topics"].numbers = {topic.pk: number for number, topic in enumerate(self.fields["topics"].queryset, 1)}
        for field in ("express_students", "individual_students", "bilets", "topics"):
            self.fields[field].error_messages["invalid_choice"] = "Tanlangan yozuv mavjud emas yoki sizga ruxsat berilmagan. Ro‘yxatdan qayta tanlang."
        if self.instance.pk:
            recipient_ids = list(self.instance.recipients.values_list("pk", flat=True))
            self.initial["express_students"] = self.initial["individual_students"] = recipient_ids
            if self.instance.is_selection:
                from .assignments import selection_items
                self.initial["selection_order"] = [item["key"] for item in selection_items(self.instance)]

    def clean(self):
        data = super().clean()
        audience = data.get("audience")
        scope = data.get("recipient_scope") or "all"
        data["recipient_scope"] = scope
        recipients = User.objects.none()
        if audience == "group":
            if not data.get("group"):
                self.add_error("group", "Vazifa beriladigan guruhni tanlang.")
            data["recipient_scope"] = "all"
        elif audience == "express":
            data["group"] = None
            if scope == "selected":
                recipients = data.get("express_students", User.objects.none())
                if not recipients:
                    self.add_error("express_students", "Kamida bitta Express talabasini tanlang.")
            else:
                recipients = self.fields["express_students"].queryset
                if not recipients.exists():
                    self.add_error("audience", "Express kursida siz vazifa bera oladigan talabalar yo‘q.")
            # Teachers' all-Express choice is a bounded selection of their own students.
            if not self.staff.is_superuser:
                data["recipient_scope"] = "selected"
        elif audience == "individual":
            data["group"] = None
            data["recipient_scope"] = "selected"
            recipients = data.get("individual_students", User.objects.none())
            if not recipients:
                self.add_error("individual_students", "Kamida bitta guruhsiz, Express kursida bo‘lmagan talabani tanlang.")
        data["_recipients"] = recipients
        if data.get("deadline_amount") and data.get("deadline_unit") not in ("days", "hours"):
            data["deadline_unit"] = "days"
        # The content type in the form only switches between the two lists: whatever is ticked in either is given.
        kind = data.get("content_type")
        if kind in ("bilet", "topic"):
            bilets, topics = len(data.get("bilets") or ()), len(data.get("topics") or ())
            if not bilets and not topics:
                if kind == "bilet":
                    self.add_error("bilets", "Kamida bitta biletni tanlang.")
                else:
                    self.add_error("topics", "Kamida bitta mavzuni tanlang.")
            else:
                data["content_type"] = "mixed" if bilets and topics else "bilet" if bilets else "topic"
            if not data.get("title"):
                name = {"bilet": "Biletlar", "topic": "Mavzular", "mixed": "Biletlar va mavzular"}[data["content_type"]]
                data["title"] = f"{name} · {bilets + topics} ta test"
        selected = [f"{kind}:{item.pk}" for field, kind in (("bilets", "bilet"), ("topics", "topic")) for item in data.get(field, ())]
        order = data.get("selection_order") or []
        if "selection_order" not in self.data:
            # Older API clients keep legacy tasks usable; the browser always sends this field.
            existing = self.instance.selection_order if self.instance.pk else []
            order = [key for key in existing if key in selected]
            if existing:
                order += [key for key in selected if key not in order]
        elif not order:
            order = selected
        if not isinstance(order, list) or any(not isinstance(key, str) for key in order):
            self.add_error("selection_order", "Testlar tartibini qaytadan belgilang.")
        elif order and (len(order) != len(set(order)) or set(order) != set(selected)):
            self.add_error("selection_order", "Tartibdagi testlar tanlangan testlar bilan bir xil bo‘lishi kerak.")
        else:
            data["selection_order"] = order
        return data

    def deadline_from(self, start_date, now=None):
        """The deadline the editor asked for: N hours or days from when the task opens (now, or the start of a
        later start date). None = no change."""
        amount = self.cleaned_data.get("deadline_amount")
        if not amount:
            return None
        now = now or timezone.now()
        opens = max(now, timezone.make_aware(datetime.datetime.combine(start_date, datetime.time.min)))
        unit = self.cleaned_data.get("deadline_unit") or "days"
        return opens + (datetime.timedelta(hours=amount) if unit == "hours" else datetime.timedelta(days=amount))

    def save(self, commit=True):
        instance = super().save(commit=False)
        deadline = self.deadline_from(instance.start_date)
        if deadline:
            instance.deadline = deadline
            instance.end_date = None  # the exact deadline replaces an older due day
        elif self.cleaned_data.get("clear_deadline"):
            instance.deadline = None
            instance.end_date = None
        if commit:
            instance.save()
            self._save_m2m()
        return instance

    def _save_m2m(self):
        super()._save_m2m()
        recipients = self.cleaned_data["_recipients"]
        if self.instance.audience == "group" or (self.instance.audience == "express" and self.instance.recipient_scope == "all"):
            recipients = User.objects.none()
        self.instance.recipients.set(recipients)
