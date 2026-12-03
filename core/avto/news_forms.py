from django import forms
from django.utils import timezone

from .models import StudyGroup
from .news_models import News

MAX_IMAGE_MB = 8
DT_FORMAT = "%Y-%m-%dT%H:%M"


class LocalDateTimeInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format=DT_FORMAT, **kwargs)

    def format_value(self, value):
        if value and hasattr(value, "tzinfo") and timezone.is_aware(value):
            value = timezone.localtime(value)
        return super().format_value(value)


class NewsForm(forms.ModelForm):
    remove_image = forms.BooleanField(required=False, label="Rasmni olib tashlash")

    class Meta:
        model = News
        fields = [
            "category", "title", "body", "title_kr", "body_kr", "title_ru", "body_ru",
            "image", "link_url", "link_label", "published_at", "ends_at", "pinned", "notify", "groups",
        ]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Masalan: Yangi filial ochildi!", "maxlength": 160}),
            "title_kr": forms.TextInput(attrs={"placeholder": "Ixtiyoriy — bo‘sh bo‘lsa lotincha ko‘rinadi"}),
            "title_ru": forms.TextInput(attrs={"placeholder": "Необязательно"}),
            "body": forms.Textarea(attrs={"rows": 7, "placeholder": "Batafsil matn. Havolalar avtomatik bosiladigan bo‘ladi."}),
            "body_kr": forms.Textarea(attrs={"rows": 5}),
            "body_ru": forms.Textarea(attrs={"rows": 5}),
            "image": forms.FileInput(attrs={"accept": "image/*"}),
            "link_url": forms.TextInput(attrs={"placeholder": "/uz/shablon/ yoki https://t.me/avtoibrat"}),
            "link_label": forms.TextInput(attrs={"placeholder": "Batafsil"}),
            "published_at": LocalDateTimeInput(),
            "ends_at": LocalDateTimeInput(),
            "groups": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["published_at"].input_formats = [DT_FORMAT]
        self.fields["ends_at"].input_formats = [DT_FORMAT]
        self.fields["groups"].queryset = StudyGroup.objects.order_by("name")
        self.fields["groups"].label_from_instance = lambda g: f"{g.name} · {g.category}" if getattr(g, "category", "") else g.name

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and hasattr(image, "size") and image.size > MAX_IMAGE_MB * 1024 * 1024:
            raise forms.ValidationError(f"Rasm {MAX_IMAGE_MB} MB dan katta bo‘lmasin.")
        return image

    def clean_link_url(self):
        url = self.cleaned_data.get("link_url", "").strip()
        if url and not (url.startswith("/") and not url.startswith("//") or url.startswith(("https://", "http://"))):
            raise forms.ValidationError("Havola «/» yoki «https://» bilan boshlansin.")
        return url

    def clean(self):
        data = super().clean()
        start, end = data.get("published_at"), data.get("ends_at")
        if start and end and end <= start:
            self.add_error("ends_at", "Amal qilish muddati e’lon vaqtidan keyin bo‘lsin.")
        if data.get("link_label") and not data.get("link_url"):
            self.add_error("link_url", "Tugma matni bor — havolani ham kiriting.")
        return data

    def save(self, commit=True):
        post = super().save(commit=False)
        if self.cleaned_data.get("remove_image") and not self.files.get("image"):
            post.image = None
        if commit:
            post.save()
            self.save_m2m()
        return post
