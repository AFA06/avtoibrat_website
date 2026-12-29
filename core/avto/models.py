import datetime
import hashlib
import re
from urllib.parse import urlencode
from django.utils.translation import gettext_lazy as _
from django.utils.translation import get_language

from django.utils import timezone
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.conf import settings

from .db_storage import private_storage, public_storage, student_photo_storage
from .website_storage import WebsiteStorage
from PIL import Image


def validate_image_size(image):
    img = Image.open(image)
    w, h = img.size
    if w != 360 or h != 300:
        raise ValidationError("Rasm o‘lchami aniq 360x300 bo‘lishi kerak!")


def validate_question_image(image):
    img = Image.open(image)
    w, h = img.size
    if w != 945 or h != 530:
        raise ValidationError("Rasm o‘lchami aniq 945x530 bo‘lishi kerak!")


AUDIO_TYPES = (".mp3", ".m4a", ".mp4", ".aac", ".ogg", ".oga", ".opus", ".webm", ".wav")


def validate_audio_duration(audio):
    """Validate the audio format without imposing a recording duration or size cap."""
    if not audio.name.lower().endswith(AUDIO_TYPES):
        raise ValidationError("Audio MP3, M4A, OGG, WEBM yoki WAV formatida bo‘lishi kerak")


def validate_video_file(video):
    if not video.name.lower().endswith((".mp4", ".webm", ".mov")):
        raise ValidationError("Video MP4, WEBM yoki MOV formatida bo‘lishi kerak")
    if video.size > 50 * 1024 * 1024:  # 50MB
        raise ValidationError("Video hajmi 50MB dan oshmasligi kerak")


class StoredFile(models.Model):
    """An uploaded file kept in the database (see db_storage.py)."""
    name = models.CharField(max_length=60, unique=True)
    data = models.BinaryField()
    size = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class WebsiteUpload(models.Model):
    name = models.CharField(max_length=80, unique=True)
    data = models.BinaryField()


class TeamMember(models.Model):
    phone = models.CharField("Telefon", max_length=30, blank=True)
    location = models.CharField("Manzil / filial", max_length=150, blank=True)
    is_active = models.BooleanField("Saytda ko‘rsatish", default=True)
    order = models.PositiveIntegerField("Tartib", default=0)
    role = models.CharField(
        max_length=12, choices=(("teacher", "O‘qituvchi"), ("instructor", "Instruktor")),
        default="instructor",
    )
    full_name = models.CharField(max_length=150)
    position = models.CharField(max_length=255)
    image = models.ImageField(
        upload_to="team/", storage=WebsiteStorage(), blank=True
    )
    telegram = models.URLField(blank=True, null=True)
    instagram = models.URLField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name


class Story(models.Model):
    video = models.FileField(upload_to="stories/")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Story #{self.id}"


class ConsultRequest(models.Model):
    """A visitor's «sign me up» request from the public home page."""
    first_name = models.CharField("Ism", max_length=100)
    last_name = models.CharField("Familiya", max_length=100, blank=True)
    phone = models.CharField("Telefon", max_length=20, blank=True)
    telegram_username = models.CharField("Telegram", max_length=32, blank=True, db_default="")
    category = models.CharField("Toifa", max_length=2, blank=True)
    message = models.TextField("Izoh", blank=True)
    is_handled = models.BooleanField("Bog‘lanildi", default=False)
    telegram_pending = models.BooleanField(default=False)
    telegram_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField("Yuborilgan", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Kursga yozilish so‘rovi"
        verbose_name_plural = "Kursga yozilish so‘rovlari"

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip()


def _localized(obj, field):
    """The field in the visitor's language (uz-kr → *_kr, ru → *_ru), falling back to the Uzbek text."""
    suffix = {"uz-kr": "_kr", "ru": "_ru"}.get(get_language() or "uz", "")
    value = getattr(obj, field + suffix, "") if suffix else ""
    return value or getattr(obj, field)


class SchoolProfile(models.Model):
    """Public school details and editable section pictures."""
    brand_name = models.CharField("Maktab nomi", max_length=80, default="Avtoibrat")
    hero_background = models.ImageField("Bosh sahifa foni", upload_to="website/", storage=WebsiteStorage(), blank=True)
    about_image = models.ImageField("Maktab haqida — rasm", upload_to="website/", storage=WebsiteStorage(), blank=True)
    teacher_image = models.ImageField("Nazariya bo‘limi — rasm", upload_to="website/", storage=WebsiteStorage(), blank=True)
    instructor_image = models.ImageField("Amaliyot bo‘limi — rasm", upload_to="website/", storage=WebsiteStorage(), blank=True)
    mentor_image = models.ImageField("Asoschi rasmi", upload_to="website/", storage=WebsiteStorage(), blank=True)
    instructor_name = models.CharField("Instruktor ismi", max_length=120)
    headline = models.CharField("Bosh sarlavha", max_length=160)
    headline_kr = models.CharField("Bosh sarlavha (кирил)", max_length=160, blank=True)
    headline_ru = models.CharField("Bosh sarlavha (рус)", max_length=160, blank=True)
    intro = models.TextField("Qisqa tanishtiruv")
    intro_kr = models.TextField("Qisqa tanishtiruv (кирил)", blank=True)
    intro_ru = models.TextField("Qisqa tanishtiruv (рус)", blank=True)
    photo = models.CharField(
        "Instruktor rasmi (static yo‘li)", max_length=200, default="site/demo/instructor.jpg",
        help_text="Rasm loyiha ichida turadi (static/…), chunki Renderda admin orqali yuklangan fayllar o‘chib ketadi.",
    )
    years_experience = models.PositiveIntegerField("Tajriba (yil)", default=0)
    graduates = models.PositiveIntegerField("Bitiruvchilar soni", default=0)
    pass_rate = models.PositiveIntegerField("Birinchi urinishda topshirish (%)", default=0,
                                            validators=[MaxValueValidator(100)])
    phone = models.CharField("Telefon", max_length=30)
    telegram = models.URLField("Telegram", blank=True)
    instagram = models.URLField("Instagram", blank=True)
    address = models.CharField("Manzil", max_length=255)
    address_kr = models.CharField("Manzil (кирил)", max_length=255, blank=True)
    address_ru = models.CharField("Manzil (рус)", max_length=255, blank=True)
    hours = models.CharField("Ish vaqti", max_length=120)
    hours_kr = models.CharField("Ish vaqti (кирил)", max_length=120, blank=True)
    hours_ru = models.CharField("Ish vaqti (рус)", max_length=120, blank=True)
    map_url = models.URLField("Xarita havolasi", blank=True)
    latitude = models.DecimalField("Kenglik (latitude)", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("Uzunlik (longitude)", max_digits=9, decimal_places=6, null=True, blank=True)
    landmark = models.CharField("Mo‘ljal", max_length=160, blank=True)
    landmark_kr = models.CharField("Mo‘ljal (кирил)", max_length=160, blank=True)
    landmark_ru = models.CharField("Mo‘ljal (рус)", max_length=160, blank=True)
    youtube = models.URLField("YouTube kanal", blank=True)
    is_demo = models.BooleanField(
        "Namuna ma’lumot", default=True,
        help_text="Haqiqiy ma’lumot kiritilgach belgini olib tashlang — saytdagi «namuna» belgisi yo‘qoladi.",
    )

    class Meta:
        verbose_name = "Maktab ma’lumotlari"
        verbose_name_plural = "Maktab ma’lumotlari"

    def __str__(self):
        return self.instructor_name

    @classmethod
    def current(cls):
        return cls.objects.order_by("pk").first()

    @property
    def phone_href(self):
        return "tel:" + re.sub(r"[^\d+]", "", self.phone)

    def l_headline(self):
        return _localized(self, "headline")

    def l_intro(self):
        return _localized(self, "intro")

    def l_address(self):
        return _localized(self, "address")

    def l_hours(self):
        return _localized(self, "hours")

    def l_landmark(self):
        return _localized(self, "landmark")

    @property
    def map_query(self):
        """What the embedded map points at: exact coordinates when known, otherwise the address."""
        if self.latitude is not None and self.longitude is not None:
            return f"{self.latitude},{self.longitude}"
        return self.address

    @property
    def map_embed_url(self):
        return "https://www.google.com/maps?" + urlencode({"q": self.map_query, "z": 16, "output": "embed"})

    @property
    def directions_url(self):
        return self.map_url or "https://www.google.com/maps/dir/?" + urlencode({"api": 1, "destination": self.map_query})


class Course(models.Model):
    """A course with its price, shown on the public home page."""
    category = models.CharField("Toifa", max_length=2, choices=(
        ("A", "A"), ("B", "B"), ("BC", "BC"), ("C", "C"), ("D", "D"),
    ))
    title = models.CharField("Nomi", max_length=120)
    title_kr = models.CharField("Nomi (кирил)", max_length=120, blank=True)
    title_ru = models.CharField("Nomi (рус)", max_length=120, blank=True)
    price = models.PositiveIntegerField("Narxi (so‘m)")
    duration = models.CharField("Davomiyligi", max_length=60)
    duration_kr = models.CharField("Davomiyligi (кирил)", max_length=60, blank=True)
    duration_ru = models.CharField("Davomiyligi (рус)", max_length=60, blank=True)
    features = models.TextField("Nimalar kiradi", help_text="Har bir qatorda bitta band.")
    features_kr = models.TextField("Nimalar kiradi (кирил)", blank=True)
    features_ru = models.TextField("Nimalar kiradi (рус)", blank=True)
    is_popular = models.BooleanField("Ko‘p tanlanadi", default=False)
    is_active = models.BooleanField("Saytda ko‘rinadi", default=True)
    order = models.PositiveIntegerField("Tartib", default=0)

    class Meta:
        ordering = ["order", "pk"]
        verbose_name = "Kurs"
        verbose_name_plural = "Kurslar va narxlar"

    def __str__(self):
        return f"{self.category} — {self.title}"

    def l_title(self):
        return _localized(self, "title")

    def l_duration(self):
        return _localized(self, "duration")

    def feature_list(self):
        return [line.strip() for line in _localized(self, "features").splitlines() if line.strip()]


class Testimonial(models.Model):
    full_name = models.CharField(max_length=150)
    location = models.CharField(max_length=150)
    title = models.CharField(max_length=255)
    text = models.TextField()
    image = models.ImageField(upload_to="testimonials/", storage=WebsiteStorage(), blank=True)
    rating = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(5)])
    category = models.CharField("Toifa", max_length=10, blank=True, help_text="Ixtiyoriy: o‘quvchi qaysi toifada o‘qigan.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name


class GraduateAchievement(models.Model):
    """Public, school-approved graduate stories; never expose student account data."""
    full_name = models.CharField("Ism va familiya", max_length=150)
    image = models.ImageField("Bitiruvchi rasmi", upload_to="graduates/", storage=WebsiteStorage(), blank=True)
    category = models.CharField("Toifa", max_length=10)
    achievement = models.CharField("Yutuq", max_length=180)
    graduated_on = models.DateField("Bitirgan sana")
    quote = models.CharField("Bitiruvchi so‘zi", max_length=220, blank=True,
                             help_text="Ixtiyoriy. Faqat bitiruvchi ruxsati bilan, o‘z so‘zlari.")
    is_published = models.BooleanField("Saytda ko‘rsatish (bitiruvchi roziligi bilan)", default=False)
    order = models.PositiveIntegerField("Tartib", default=0)

    class Meta:
        ordering = ["order", "-graduated_on", "-pk"]
        verbose_name = "Bitiruvchi yutug‘i"
        verbose_name_plural = "Bitiruvchilar yutuqlari"

    def __str__(self):
        return self.full_name


YOUTUBE_ID = re.compile(r"(?:youtu\.be/|youtube(?:-nocookie)?\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/|v/))([A-Za-z0-9_-]{11})")


def youtube_id(url):
    match = YOUTUBE_ID.search(url or "")
    return match.group(1) if match else None


def validate_youtube(url):
    if not youtube_id(url):
        raise ValidationError("YouTube video havolasini kiriting. Masalan: https://youtu.be/xxxxxxxxxxx")


class Video(models.Model):
    """A YouTube video shown in the public «Videolar» section."""
    title = models.CharField("Sarlavha", max_length=140)
    title_kr = models.CharField("Sarlavha (кирил)", max_length=140, blank=True)
    title_ru = models.CharField("Sarlavha (рус)", max_length=140, blank=True)
    url = models.URLField("YouTube havolasi", validators=[validate_youtube])
    is_active = models.BooleanField("Saytda ko‘rsatish", default=True)
    order = models.PositiveIntegerField("Tartib", default=0)

    class Meta:
        ordering = ["order", "-pk"]
        verbose_name = "Video"
        verbose_name_plural = "Videolar"

    def __str__(self):
        return self.title

    def l_title(self):
        return _localized(self, "title")

    @property
    def youtube_id(self):
        return youtube_id(self.url)


class FAQ(models.Model):
    question = models.CharField(max_length=255)
    answer = models.TextField()
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)  # ✅ BOR

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.question


class ContactMessage(models.Model):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    subject = models.CharField(max_length=255)
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} - {self.phone}"

class ContactPerson(models.Model):
    full_name = models.CharField(
        max_length=255,
        verbose_name="To‘liq ism"
    )
    position = models.CharField(
        max_length=255,
        verbose_name="Lavozimi"
    )
    city = models.CharField(
        max_length=100,
        verbose_name="Shahar"
    )
    phone = models.CharField(
        max_length=20,
        verbose_name="Telefon raqam"
    )
    telegram = models.URLField(
        blank=True,
        verbose_name="Telegram havola"
    )
    image = models.ImageField(
        upload_to="contacts/", storage=WebsiteStorage(),
        blank=True,
        null=True
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Faolmi"
    )
    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        verbose_name = "Bog‘lanish uchun shaxs"
        verbose_name_plural = "Bog‘lanish uchun"
        ordering = ["-created_at"]

    def __str__(self):
        return self.full_name


class RoadSignCategory(models.Model):
    title = models.CharField(max_length=255)
    title_kr = models.CharField("Nomi (Крил)", max_length=255, blank=True)
    slug = models.SlugField(unique=True)
    image = models.ImageField(upload_to="road_sign_categories/", storage=public_storage, blank=True, null=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name_plural = "road sign categories"

    def __str__(self):
        return self.title

    @property
    def display_title(self):
        """Title in the student's language: Cyrillic for uz-kr when filled, Latin otherwise."""
        return self.title_kr if get_language() == "uz-kr" and self.title_kr else self.title

    @property
    def cover(self):
        """Category picture, falling back to its first sign."""
        if self.image:
            return self.image
        first = self.signs.exclude(image="").first()
        return first.image if first else None


class RoadSign(models.Model):
    category = models.ForeignKey(
        RoadSignCategory,
        related_name="signs",
        on_delete=models.CASCADE
    )
    number = models.CharField(max_length=20, blank=True, help_text="e.g. 1.1 or 1.4.2")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    title_kr = models.CharField("Nomi (Крил)", max_length=255, blank=True)
    description_kr = models.TextField("Tavsif (Крил)", blank=True)
    image = models.ImageField(upload_to="road_signs/", storage=public_storage)
    slug = models.SlugField(unique=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.full_title

    @property
    def full_title(self):
        return f"{self.number}. {self.title}" if self.number else self.title

    def _cyrillic(self):
        return get_language() == "uz-kr"

    @property
    def display_title(self):
        """Title in the student's language: Cyrillic for uz-kr when filled, Latin otherwise."""
        return self.title_kr if self._cyrillic() and self.title_kr else self.title

    @property
    def display_full_title(self):
        return f"{self.number}. {self.display_title}" if self.number else self.display_title

    @property
    def display_description(self):
        return self.description_kr if self._cyrillic() and self.description_kr else self.description


class PdfMaterial(models.Model):
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="pdfs/")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

DEVICE_COOKIE = "avto_device"


_DEVICE_ID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


def get_device_id(request):
    """The browser's own id from a long-lived cookie (see login_view), so changing networks keeps it."""
    value = request.COOKIES.get(DEVICE_COOKIE, "")
    return value if _DEVICE_ID.match(value) else ""


passport_validator = RegexValidator(
    regex=re.compile(r"^[A-Z]{2} ?\d{7}$", re.IGNORECASE),
    message="Pasport raqami «AD 1234567» ko‘rinishida bo‘lishi kerak.",
)


class Branch(models.Model):
    school_name = models.CharField("Avtomaktab", max_length=150)
    name = models.CharField("Filial", max_length=150)

    class Meta:
        verbose_name = "Filial"
        verbose_name_plural = "Filiallar"
        ordering = ["school_name", "name"]

    def __str__(self):
        return f"{self.school_name} — {self.name}"


class StudyGroup(models.Model):
    CATEGORY_CHOICES = (
        ("A", _("A — mototsikl")),
        ("B", _("B — yengil avtomobil")),
        ("BC", _("BC — yengil va yuk avtomobili")),
        ("C", _("C — yuk avtomobili")),
        ("D", _("D — avtobus")),
    )

    name = models.CharField("Guruh raqami yoki nomi", max_length=50)
    category = models.CharField("Ta’lim toifasi", max_length=2, choices=CATEGORY_CHOICES)
    branch = models.ForeignKey(
        Branch, verbose_name="Filial", on_delete=models.PROTECT, related_name="groups"
    )
    lesson_days = models.CharField(
        "Dars kunlari", max_length=7, blank=True, help_text="1 = dushanba … 7 = yakshanba, masalan «135».",
    )
    lesson_start = models.TimeField("Dars boshlanishi", null=True, blank=True)
    lesson_end = models.TimeField("Dars tugashi", null=True, blank=True)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="O‘qituvchi",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        limit_choices_to={"is_staff": True},
        related_name="taught_groups",
    )

    class Meta:
        verbose_name = "O‘quv guruhi"
        verbose_name_plural = "O‘quv guruhlari"
        ordering = ["branch", "name"]

    def __str__(self):
        return f"{self.name} ({self.category}) — {self.branch}"

    LESSON_DAYS = ((1, "Du"), (2, "Se"), (3, "Chor"), (4, "Pay"), (5, "Ju"), (6, "Shan"), (7, "Yak"))

    @property
    def lesson_day_numbers(self):
        return [int(d) for d in self.lesson_days]

    @property
    def lesson_time(self):
        """Human text for lists and profiles: «Du-Chor-Ju · 19:00–21:00»."""
        names = dict(self.LESSON_DAYS)
        days = "-".join(names[n] for n in sorted(self.lesson_day_numbers))
        hours = f"{self.lesson_start:%H:%M}–{self.lesson_end:%H:%M}" if self.lesson_start and self.lesson_end else ""
        return " · ".join(part for part in (days, hours) if part)


UZ_COUNTRY_CODE = "998"
UZ_FULL_NUMBER_LENGTH = len(UZ_COUNTRY_CODE) + 9


def normalize_phone(value):
    """Digits only, without the +998 country code, so any typed format compares equal."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == UZ_FULL_NUMBER_LENGTH and digits.startswith(UZ_COUNTRY_CODE):
        digits = digits[len(UZ_COUNTRY_CODE):]
    return digits


class User(AbstractUser):
    GROUP_LANGUAGE_CHOICES = (
        ("uz", "Oʻzbek guruhi (lotin)"),
        ("uz-kr", "Ўзбек гуруҳи (кирилл)"),
        ("ru", "Русская группа"),
    )

    phone = models.CharField(max_length=20, blank=True)

    account_started_at = models.DateTimeField(null=True, blank=True)
    account_expires_at = models.DateTimeField(null=True, blank=True)
    dashboard_topics_reset_at = models.DateTimeField(null=True, blank=True)
    unlimited = models.BooleanField(default=False)

    device_limit = models.PositiveSmallIntegerField(
        "Qurilmalar soni",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
        help_text="Faqat shu talaba uchun alohida son. Bo‘sh bo‘lsa, o‘qituvchisiga berilgan son amal qiladi.",
    )

    group_language = models.CharField(
        max_length=10,
        choices=GROUP_LANGUAGE_CHOICES,
        default="uz",
        verbose_name="Guruh tili",
        help_text="Talaba savol va javoblarni shu tilda ko‘radi. Sayt interfeysi tilidan mustaqil."
    )

    group = models.ForeignKey(
        StudyGroup,
        verbose_name="O‘quv guruhi",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="students",
    )
    is_blocked = models.BooleanField(
        "Bloklangan",
        default=False,
        help_text="O‘qituvchi tomonidan o‘chirilgan hisob: muddatidan qat’i nazar kira olmaydi.",
    )
    must_change_password = models.BooleanField(default=False, db_default=False)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "self", verbose_name="Kim qo‘shgan", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Talabani panelda yaratgan xodim. Bu maydon qo‘shilishidan oldingi akkauntlarda bo‘sh.",
    )
    is_express = models.BooleanField(
        "Express kursida",
        default=False,
        help_text="Express kursi talabalari o‘qituvchi bergan kunlik test vazifasini bajaradi.",
    )
    photo = models.ImageField("Rasm", upload_to="students/", storage=student_photo_storage, blank=True, null=True)
    birth_date = models.DateField("Tug‘ilgan sana", null=True, blank=True)
    terms_accepted_at = models.DateTimeField(
        "Shartlar qabul qilingan vaqt", null=True, blank=True,
        help_text="Foydalanish shartlariga oxirgi marta rozilik bildirilgan vaqt (kirish sahifasida).",
    )
    terms_version = models.CharField("Qabul qilingan shartlar tahriri", max_length=20, blank=True)
    passport_number = models.CharField(
        "Pasport raqami",
        max_length=10,
        blank=True,
        validators=[passport_validator],
        help_text="Masalan: AD 1234567",
    )
    study_start = models.DateField("Ta’lim boshlangan sana", null=True, blank=True)
    study_end = models.DateField("Ta’lim tugaydigan sana", null=True, blank=True)

    def get_full_name(self):
        """An admin who has not entered a name yet is shown by the role, not by the login."""
        return super().get_full_name() or ("Bosh admin" if self.is_superuser else "")

    @property
    def teacher_device_limit(self):
        """What the admin allowed each student of this student's teacher."""
        teacher = self.group.teacher if self.group_id else None
        access = getattr(teacher, "teacher_access", None)
        return access.device_limit if access else DEFAULT_DEVICE_LIMIT

    @property
    def allowed_devices(self):
        return self.device_limit or self.teacher_device_limit

    @property
    def role_label(self):
        return "Bosh admin" if self.is_superuser else "O‘qituvchi" if self.is_staff else "Talaba"

    @property
    def display_name(self):
        if self.first_name and self.last_name:
            return f"{self.first_name[0]}.{self.last_name}".upper()
        return self.username

    @property
    def initial(self):
        return (self.first_name or self.username)[:1].upper()

    def clean(self):
        super().clean()
        self._clean_study_dates()
        self._clean_passport()
        if not normalize_phone(self.phone):
            if not (self.is_staff or self.is_superuser):
                raise ValidationError({"phone": "Talaba uchun telefon raqami majburiy."})
            return

        target = normalize_phone(self.phone)
        other_phones = User.objects.exclude(pk=self.pk).exclude(phone="").values_list("phone", flat=True)
        if any(normalize_phone(phone) == target for phone in other_phones):
            raise ValidationError({"phone": "Bu telefon raqami boshqa foydalanuvchida mavjud."})

    def _clean_study_dates(self):
        if self.study_start and self.study_end and self.study_end < self.study_start:
            raise ValidationError({"study_end": "Tugash sanasi boshlanish sanasidan oldin bo‘lishi mumkin emas."})

    def _clean_passport(self):
        compact = re.sub(r"\s+", "", self.passport_number).upper()
        self.passport_number = f"{compact[:2]} {compact[2:]}" if compact else ""

    def vaqt_boyicha_faolmi(self):
        if self.unlimited:
            return True
        if not self.account_started_at or not self.account_expires_at:
            return False
        now = timezone.now()
        return self.account_started_at <= now < self.account_expires_at

    def has_active_account(self):
        if self.is_superuser:
            return True
        if self.is_blocked or self.archived_at:
            return False
        return self.unlimited or self.vaqt_boyicha_faolmi()

    @property
    def access_state(self):
        """The one rule behind every status label/filter: blocked, expired or active."""
        if self.archived_at:
            return "archived"
        if self.is_blocked and not self.is_superuser:
            return "blocked"
        return "active" if self.has_active_account() else "expired"

    @property
    def phone_display(self):
        """Phone as 99-999-99-99 when it is a full Uzbek number, otherwise as stored."""
        digits = normalize_phone(self.phone)
        if len(digits) != 9:
            return self.phone
        return f"{digits[:2]}-{digits[2:5]}-{digits[5:7]}-{digits[7:]}"

    @property
    def requires_password_change(self):
        return self.is_staff and self.must_change_password

    def sync_active_status(self):
        active = self.has_active_account()
        if self.is_active != active:
            self.is_active = active
            self.save(update_fields=["is_active"])


class UserDevice(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="devices"
    )
    device_id = models.CharField(max_length=255)
    user_agent = models.TextField()
    ip_address = models.GenericIPAddressField()
    last_used = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "device_id")

    def __str__(self):
        return f"{self.user.username} | {self.device_id}"



class TestCategory(models.Model):
    nomi = models.CharField(max_length=255)
    tavsif = models.TextField(blank=True)
    tartib = models.PositiveIntegerField(default=1)
    aktiv = models.BooleanField(default=True)

    show_in_shablon = models.BooleanField(default=False)
    show_in_real = models.BooleanField(default=False)
    show_in_mavzu = models.BooleanField(default=False)
    show_in_ohshash = models.BooleanField(default=False)

    question_count = models.PositiveIntegerField(default=20)
    duration_minutes = models.PositiveIntegerField(default=25)

    class Meta:
        ordering = ["tartib"]

    def __str__(self):
        return self.nomi


class _NamedInLanguages(models.Model):
    nomi_uzb = models.CharField("Nomi (O‘zbek)", max_length=200)
    nomi_uz_kr = models.CharField("Nomi (Крил)", max_length=200, blank=True)
    nomi_rus = models.CharField("Nomi (Русский)", max_length=200, blank=True)
    tartib = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True
        ordering = ["tartib", "id"]

    def name(self, lang=None):
        lang = lang or get_language()
        if lang == "uz-kr":
            return self.nomi_uz_kr or self.nomi_uzb
        if lang == "ru":
            return self.nomi_rus or self.nomi_uzb
        return self.nomi_uzb

    def __str__(self):
        return self.nomi_uzb


class TopicGroup(_NamedInLanguages):
    """A section of the topic tests page, e.g. «Yo‘l belgilari»."""
    slug = models.SlugField(unique=True)
    icon = models.CharField("Ikonka (Tabler)", max_length=40, default="ti-book")

    class Meta(_NamedInLanguages.Meta):
        verbose_name = "Mavzular bo‘limi"
        verbose_name_plural = "Mavzular bo‘limlari"


class Topic(_NamedInLanguages):
    """A topic of the rules (e.g. «Quvib o‘tish») that bilet questions are sorted into."""
    group = models.ForeignKey(TopicGroup, on_delete=models.CASCADE, related_name="topics", verbose_name="Bo‘lim")
    slug = models.SlugField(unique=True)
    aktiv = models.BooleanField(default=True)

    class Meta(_NamedInLanguages.Meta):
        verbose_name = "Mavzu"
        verbose_name_plural = "Mavzular"


class TestType(models.Model):
    nomi = models.CharField(max_length=100)
    vaqt_daqiqa = models.PositiveIntegerField()
    savollar_soni = models.PositiveIntegerField()

    def __str__(self):
        return self.nomi




class Question(models.Model):
    placement_order = models.BigIntegerField(null=True, blank=True)
    use_in_bilet = models.BooleanField("Bilet testlarida", default=True)
    use_in_topics = models.BooleanField("Mavzulashtirilgan testlarda", default=True)
    use_in_mixed = models.BooleanField("Aralash / real imtihon va marafonda", default=True)
    auto_similar = models.BooleanField("O‘xshash savollarga avtomatik guruhlash", default=True)
    test_turi = models.ForeignKey(TestType, on_delete=models.CASCADE)
    kategoriya = models.ForeignKey(TestCategory, on_delete=models.CASCADE)
    is_archived = models.BooleanField(default=False, db_default=False)
    mavzu = models.ForeignKey(
        Topic, verbose_name="Mavzu", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="questions",
    )
    # A question may belong to more than one topic: `mavzu` is the main one, these are the others.
    extra_topics = models.ManyToManyField(
        Topic, verbose_name="Qo‘shimcha mavzular", blank=True, related_name="extra_questions",
    )

    matn_uzb = models.TextField("Savol (O‘zbek)")
    matn_uz_kr = models.TextField("Savol (Крил)")
    matn_rus = models.TextField("Savol (Русский)")

    matn = models.TextField("Savol (legacy)", blank=True)

    rasm = models.ImageField(
        upload_to="questions/images/", storage=public_storage,
        blank=True,
        null=True,
        validators=[validate_question_image],
    )

    audio_uzb = models.FileField(
        "Ovozli tushuntirish (o‘zbekcha)",
        upload_to="questions/audio/", storage=private_storage,
        blank=True,
        null=True,
        validators=[validate_audio_duration],
    )
    audio_rus = models.FileField(
        "Ovozli tushuntirish (русский)",
        upload_to="questions/audio/", storage=private_storage,
        blank=True,
        null=True,
        validators=[validate_audio_duration],
    )

    video = models.FileField(
        "Video",
        upload_to="questions/video/", storage=public_storage,
        blank=True,
        null=True,
        validators=[validate_video_file],
    )

    def get_text(self, lang=None):
        lang = lang or get_language()

        if lang in ("uz",):  # uz
            return self.matn_uzb

        elif lang in ("uz-kr",):  # uz-kr (krill)
            return self.matn_uz_kr

        elif lang in ("ru",):  # ru
            return self.matn_rus

        return self.matn_uzb

    def answers_for(self, lang=None):
        """Answers that have a text in this language (Russian may list different options than Uzbek)."""
        lang = lang or get_language()
        answers = [a for a in self.javoblar.all() if a.has_text(lang)]
        return answers or list(self.javoblar.all())

    def correct_answer_for(self, lang=None):
        return next((a for a in self.answers_for(lang) if a.togri), None)

    def explanation_for(self, lang):
        """The voice explanation in the student's language (Uzbek Latin and Cyrillic share one), or None."""
        audio = self.audio_rus if lang == "ru" else self.audio_uzb
        return audio if audio else None

    def explanation_version_for(self, lang):
        audio = self.explanation_for(lang)
        return hashlib.sha256(audio.name.encode()).hexdigest()[:16] if audio else ""


class Answer(models.Model):
    question = models.ForeignKey(
        Question,
        related_name="javoblar",
        on_delete=models.CASCADE
    )

    # A language left empty means the answer is not offered in that language.
    matn_uzb = models.TextField("Javob (O‘zbek)", blank=True)
    matn_uz_kr = models.TextField("Javob (Крил)", blank=True)
    matn_rus = models.TextField("Javob (Русский)", blank=True)

    togri = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]

    def _text(self, lang):
        if lang == "uz-kr":
            return self.matn_uz_kr
        if lang == "ru":
            return self.matn_rus
        return self.matn_uzb

    def has_text(self, lang):
        return bool(self._text(lang).strip())

    def get_text(self, lang=None):
        lang = lang or get_language()
        return self._text(lang) or self.matn_uzb or self.matn_uz_kr or self.matn_rus


class SimilarGroup(models.Model):
    """A set of look-alike questions for «O‘xshash savollar», built by `avto.similar` from the questions'
    pictures (near-identical or same-style images), wording (same question style) and topic.
    Rebuilt by `manage.py build_similar_groups`; a set whose questions did not change keeps its id,
    so students keep their results."""

    KIND = (
        ("rasm", "O‘xshash rasmlar"),
        ("matn", "O‘xshash savol uslubi"),
        ("aralash", "Mavzu bo‘yicha jamlanma"),
    )

    is_manual = models.BooleanField(default=False)
    origin_signature = models.CharField(max_length=64, blank=True)
    manual_title = models.CharField(max_length=200, blank=True)
    manual_title_ru = models.CharField(max_length=200, blank=True)

    COLLECTIONS = (("mixed", "Aralash savollar"), ("signs", "Yo‘l belgilari"), ("images", "Bir xil rasmlar"), ("answers", "Bir xil javoblar"),
                   ("texts", "O‘xshash matnlar"), ("situations", "Yo‘ldagi vaziyatlar"))
    collection = models.CharField(max_length=16, choices=COLLECTIONS, blank=True, default="")
    topic = models.ForeignKey(Topic, null=True, blank=True, on_delete=models.SET_NULL, related_name="similar_groups")
    kind = models.CharField(max_length=10, choices=KIND, default="aralash")
    number = models.PositiveIntegerField("Tartib raqami", default=1)
    aktiv = models.BooleanField(default=True)
    questions = models.ManyToManyField(Question, related_name="similar_groups")
    # Question ids in the order they are asked: look-alikes stand next to each other.
    question_order = models.JSONField(default=list)
    signature = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["number", "id"]
        verbose_name = "O‘xshash savollar to‘plami"
        verbose_name_plural = "O‘xshash savollar to‘plamlari"

    def name(self, lang=None):
        if self.manual_title:
            return (self.manual_title_ru or self.manual_title) if (lang or get_language()) == "ru" else self.manual_title
        if self.collection == "mixed":
            return _("Aralash savollar")
        if self.collection == "signs":
            return _("Belgilar bo‘yicha o‘xshash savollar")
        if self.collection == "images":
            return _("Rasmlar bo‘yicha o‘xshash savollar")
        if self.collection == "answers":
            return _("Javoblar bo‘yicha o‘xshash savollar")
        if self.collection == "texts":
            return _("Matn bo‘yicha o‘xshash savollar")
        if self.collection == "situations":
            return _("O‘xshash yo‘l vaziyatlari")
        topic = self.topic.name(lang) if self.topic_id else _("Aralash savollar")
        return f"{topic} · {self.number}"

    def __str__(self):
        return str(self.name("uz"))


class TestSession(models.Model):
    TEST_KIND = (
        ("shablon", "Shablon test"),
        ("real", "Real imtihon"),
    )

    SOURCE_KIND = (
        ("shablon", "Shablon"),
        ("mavzu", "Mavzulashtirilgan"),
        ("ohshash", "O‘xshash"),
        ("saqlangan", "Saqlangan savollar"),
        ("marafon", "Marafon"),
        ("raqamli", "Raqamli testlar"),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    category = models.ForeignKey(TestCategory, on_delete=models.CASCADE)
    # Set for topic tests, whose questions come from many bilets.
    topic = models.ForeignKey(Topic, null=True, blank=True, on_delete=models.SET_NULL)
    # Set for «O‘xshash savollar» runs: the set of look-alike questions that was solved.
    similar_group = models.ForeignKey("SimilarGroup", null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="sessions")
    assignment = models.ForeignKey(
        "Assignment", null=True, blank=True, on_delete=models.SET_NULL, related_name="sessions",
    )
    test_kind = models.CharField(max_length=20, choices=TEST_KIND)
    source = models.CharField(
        max_length=20,
        choices=SOURCE_KIND,
        default="shablon"
    )
    # Started from «Imtihonga yo‘l». Only these runs move the car; Shablon page runs never do, and vice versa.
    on_journey = models.BooleanField(default=False, db_default=False)

    questions = models.ManyToManyField(Question, blank=True)
    question_order = models.JSONField(default=list, blank=True)
    content_language = models.CharField(max_length=5, blank=True, default="", db_default="")
    duration_minutes = models.PositiveIntegerField(
        "Vaqt (daqiqa)", null=True, blank=True,
        help_text="Bo‘sh bo‘lsa — toifadagi standart vaqt (marafonda savollar soniga qarab belgilanadi).",
    )

    # Marathon only: section size (0 = all questions at once) and the 1-based section number.
    marathon_size = models.PositiveIntegerField(null=True, blank=True)
    marathon_section = models.PositiveIntegerField(null=True, blank=True)
    # «Work on mistakes» run: only the questions last answered wrong (a marathon section or size, or all when
    # no section; in «Raqamli testlar» one part).
    marathon_retry = models.BooleanField(default=False)
    # «Raqamli testlar» only: which of the two equal parts (1 or 2) was solved.
    numeric_part = models.PositiveSmallIntegerField(null=True, blank=True)
    # Pause (marathon only): while paused_at is set the clock stands still; paused_seconds is the total of earlier pauses.
    paused_at = models.DateTimeField(null=True, blank=True)
    paused_seconds = models.PositiveIntegerField(default=0)

    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    # Set when the student clears their statistics: the practice pages start from zero again, while points,
    # the ranking, the dashboard, the road and the teacher's monitoring keep counting the test.
    cleared_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user} | {self.category} | {self.source}"

    @property
    def title(self):
        """What the student practised: the topic of a topic test, the size of a real exam, otherwise the bilet."""
        if self.topic_id:
            return self.topic.name()
        if self.similar_group_id:
            return self.similar_group.name()
        if self.source == "raqamli" and self.numeric_part:
            if self.marathon_retry:
                return _("Raqamli testlar · %(n)s-qism xatolari") % {"n": self.numeric_part}
            return _("Raqamli testlar · %(n)s-qism") % {"n": self.numeric_part}
        if self.test_kind == "real":
            return _("Real imtihon · %(n)s ta savol") % {"n": len(self.question_order)}
        if self.source == "marafon" and self.marathon_retry:
            if self.marathon_section:
                return _("Marafon · %(n)s-bo‘lim xatolari") % {"n": self.marathon_section}
            if self.marathon_size:
                return _("Marafon · %(n)s talik xatolari") % {"n": self.marathon_size}
            return _("Marafon · barcha xatolar")
        if self.source == "marafon" and self.marathon_size == 0:
            return _("Marafon · barcha savollar")
        if self.source == "marafon" and self.marathon_section:
            return _("Marafon · %(n)s-bo‘lim") % {"n": self.marathon_section}
        return self.category.nomi

    @property
    def time_limit_seconds(self):
        return (self.duration_minutes or self.category.duration_minutes) * 60

    @property
    def can_pause(self):
        return self.source == "marafon"

    @property
    def is_paused(self):
        return self.paused_at is not None

    def elapsed_seconds(self, at=None):
        """Seconds of test time used up to `at` (default now), not counting pauses."""
        if not self.started_at:
            return 0
        end = self.paused_at or at or timezone.now()
        if at and at < end:
            end = at
        return max(0, int((end - self.started_at).total_seconds()) - self.paused_seconds)

    @property
    def remaining_seconds(self):
        return max(0, self.time_limit_seconds - self.elapsed_seconds())

    def pause(self):
        if self.can_pause and not self.finished_at and not self.paused_at:
            self.paused_at = timezone.now()
            self.save(update_fields=["paused_at"])

    def resume(self):
        if self.paused_at:
            self.paused_seconds += max(0, int((timezone.now() - self.paused_at).total_seconds()))
            self.paused_at = None
            self.save(update_fields=["paused_at", "paused_seconds"])




class UserAnswer(models.Model):
    session = models.ForeignKey(TestSession, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_answer = models.ForeignKey(Answer, on_delete=models.SET_NULL, null=True)
    is_correct = models.BooleanField(default=False)
    answered_at = models.DateTimeField(
        "Javob vaqti", null=True, blank=True,
        help_text="Savolga sarflangan vaqtni hisoblash uchun. Eski javoblarda bo‘sh.",
    )

    class Meta:
        unique_together = ("session", "question")




class SavedQuestion(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_questions"
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "question")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} → {self.question.id}"



class LoginEvent(models.Model):
    """One row per student sign-in — lets teachers see how often a student actually enters."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="login_events")
    at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-at"]


class LoginLock(models.Model):
    """Wrong-password counter and lock for one account (see avto/lockout.py). Deleting the row unlocks."""
    username = models.CharField(max_length=150, unique=True)
    failures = models.PositiveSmallIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=0, help_text="How many locks in a row; each next one is longer.")
    last_failure = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Bloklangan kirish"
        verbose_name_plural = "Bloklangan kirishlar"

    def __str__(self):
        return self.username


class LoginBlockAlert(models.Model):
    """One lock caused by wrong passwords, shown to the admin («Xavfsizlik»). Kept after the lock ends."""
    username = models.CharField(max_length=150, db_index=True)
    user = models.ForeignKey("User", null=True, blank=True, on_delete=models.SET_NULL, related_name="block_alerts")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=3)
    level = models.PositiveSmallIntegerField(default=1, help_text="1 = first lock in a row, 2 = second …")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    locked_until = models.DateTimeField()
    seen = models.BooleanField(default=False, db_index=True)
    unlocked_at = models.DateTimeField(null=True, blank=True)
    unlocked_by = models.ForeignKey(
        "User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Bloklash haqida xabar"
        verbose_name_plural = "Bloklash haqida xabarlar"

    def __str__(self):
        return f"{self.username} {self.created_at:%Y-%m-%d %H:%M}"


class StatisticsReset(models.Model):
    """Written when a student clears their statistics, so the teacher can see that they started over."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="statistics_resets")
    at = models.DateTimeField(default=timezone.now)
    tests = models.PositiveIntegerField(default=0)
    answers = models.PositiveIntegerField(default=0)
    topic_only = models.BooleanField(default=False)
    # False: an old reset, which deleted the tests. New ones only hide them from the practice pages.
    results_kept = models.BooleanField(default=False, db_default=False)

    class Meta:
        ordering = ["-at"]


class Assignment(models.Model):
    """An exact selection of bilets/topics, or a preserved legacy daily target."""
    AUDIENCE_CHOICES = (
        ("express", "Express kursi talabalari"),
        ("group", "Bitta guruh"),
        ("individual", "Alohida talabalar"),
    )
    CONTENT_CHOICES = (("daily", "Avvalgi kunlik reja"), ("bilet", "Biletlar"), ("topic", "Mavzulashtirilgan testlar"),
                       ("mixed", "Biletlar va mavzulashtirilgan testlar"))
    SCOPE_CHOICES = (("all", "Barcha Express talabalari"), ("selected", "Faqat tanlangan talabalar"))

    title = models.CharField("Vazifa nomi", max_length=120)
    note = models.TextField("Izoh", blank=True)
    audience = models.CharField("Kimlar uchun", max_length=10, choices=AUDIENCE_CHOICES, default="express")
    group = models.ForeignKey(
        StudyGroup, verbose_name="Guruh", null=True, blank=True,
        on_delete=models.CASCADE, related_name="assignments",
    )
    recipient_scope = models.CharField(max_length=10, choices=SCOPE_CHOICES, default="all", db_default="all")
    recipients = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="assigned_tasks")
    content_type = models.CharField("Test turi", max_length=10, choices=CONTENT_CHOICES, default="daily", db_default="daily")
    bilets = models.ManyToManyField(TestCategory, blank=True, related_name="assigned_tasks")
    topics = models.ManyToManyField(Topic, blank=True, related_name="assigned_tasks")
    selection_order = models.JSONField(default=list, blank=True, db_default=[])
    tests_per_day = models.PositiveSmallIntegerField(
        "Kuniga testlar soni", default=25,
        validators=[MinValueValidator(1), MaxValueValidator(200)],
        help_text="Bitta test — bitta tugatilgan test (masalan, 20 savoldan iborat).",
    )
    start_date = models.DateField("Boshlanish sanasi", default=timezone.localdate)
    end_date = models.DateField("Tugash sanasi", null=True, blank=True, help_text="Bo‘sh qoldirilsa — muddatsiz.")
    # Selected bilets/topics: the exact moment the work is due (set as hours or days from the start).
    # The task stays open after it; work finished later is shown to staff as late.
    deadline = models.DateTimeField("Topshirish muddati", null=True, blank=True)
    is_active = models.BooleanField("Faol", default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assignments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Vazifa"
        verbose_name_plural = "Vazifalar"
        ordering = ["-is_active", "-start_date", "-created_at"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.audience == "group" and not self.group_id:
            raise ValidationError({"group": "Guruhni tanlang."})
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "Tugash sanasi boshlanishdan oldin bo‘lishi mumkin emas."})

    def save(self, *args, **kwargs):
        if self.audience != "group":
            self.group = None
        super().save(*args, **kwargs)

    def students(self):
        """The students this task is for."""
        students = User.objects.filter(is_staff=False, is_superuser=False, archived_at__isnull=True)
        if self.audience == "express":
            students = students.filter(is_express=True)
            if self.recipient_scope == "selected":
                students = students.filter(pk__in=self.recipients.values("pk"))
                if self.created_by_id and not self.created_by.is_superuser:
                    students = students.filter(group__teacher_id=self.created_by_id)
            return students
        if self.audience == "individual":
            return students.filter(group__isnull=True, is_express=False, pk__in=self.recipients.values("pk"))
        if self.audience == "group" and self.group_id:
            return students.filter(group_id=self.group_id)
        return students.none()

    def runs_on(self, day):
        """Open for work on this day. A selected-tests task stays open after its deadline (late work is still
        recorded); a legacy daily plan ends with its end date."""
        if not (self.is_active and self.start_date <= day):
            return False
        return self.is_selection or self.end_date is None or day <= self.end_date

    @property
    def starts_at(self):
        """When the task was given: its creation, or the start of a later start date. Practice finished from
        this moment on counts toward it."""
        day_start = timezone.make_aware(datetime.datetime.combine(self.start_date, datetime.time.min))
        return max(self.created_at, day_start) if self.created_at else day_start

    @property
    def due_at(self):
        """The moment the work is due, or None. Older tasks only have a due day: it ends at midnight."""
        if self.deadline:
            return self.deadline
        if self.end_date:
            return timezone.make_aware(datetime.datetime.combine(self.end_date + datetime.timedelta(days=1), datetime.time.min))
        return None

    def is_overdue(self, now=None):
        due = self.due_at
        return bool(due and (now or timezone.now()) >= due)

    @property
    def audience_label(self):
        if self.audience == "express":
            return "Express · tanlangan talabalar" if self.recipient_scope == "selected" else "Express · barcha talabalar"
        if self.audience == "individual":
            return "Alohida talabalar"
        return f"Guruh {self.group.name}" if self.group_id else "Guruh"

    @property
    def is_selection(self):
        return self.content_type in ("bilet", "topic", "mixed")

    @property
    def content_kinds(self):
        """The kinds of tests a selected-tests task holds; a mixed task holds both."""
        return ("bilet", "topic") if self.content_type == "mixed" else (self.content_type,)

    @property
    def content_label(self):
        if self.content_type == "bilet":
            return f"{self.bilets.count()} ta bilet"
        if self.content_type == "topic":
            return f"{self.topics.count()} ta mavzu"
        if self.content_type == "mixed":
            return f"{self.bilets.count()} ta bilet, {self.topics.count()} ta mavzu"
        return f"Kuniga {self.tests_per_day} ta test"


class AssignmentCompletion(models.Model):
    """Assignment progress survives a student's practice-statistics reset.

    item_key identifies the selected bilet/topic. Its label and score are kept as
    a snapshot even if the practice session or original content is later removed.
    """
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="completions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_completions")
    item_key = models.CharField(max_length=40)
    label = models.CharField(max_length=255)
    session = models.ForeignKey(TestSession, null=True, blank=True, on_delete=models.SET_NULL)
    correct = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField()
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("assignment", "user", "item_key"), name="unique_assignment_completion")]

# Imported here so Django discovers lecture models alongside the existing models.
from .lecture_models import LectureTopic, LecturePage, LectureUpload  # noqa: E402,F401


class TopicQuestionOrder(models.Model):
    """An explicit topic sequence, independent of the question's bilet position."""
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name='question_positions')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='topic_positions')
    position = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=('topic', 'question'), name='unique_topic_question_order')]
from .news_models import News, NotificationRead  # noqa: E402,F401
from .exam_date_models import ExamDate  # noqa: E402,F401
from .device_requests import DEFAULT_DEVICE_LIMIT, MAX_DEVICE_LIMIT, DeviceLimitRequest  # noqa: E402,F401


class TeacherAccess(models.Model):
    """The admin's choice of what one teacher may do (see teacher_access.py)."""
    SCOPE_CHOICES = (("own", "Faqat o‘z guruhlari"), ("all", "Barcha talabalar"))

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="teacher_access")
    permissions = models.JSONField(default=list, blank=True)
    scope = models.CharField(max_length=4, choices=SCOPE_CHOICES, default="own")
    device_limit = models.PositiveSmallIntegerField(
        "Har bir talabaga qurilmalar soni", default=DEFAULT_DEVICE_LIMIT,
        validators=[MinValueValidator(1), MaxValueValidator(MAX_DEVICE_LIMIT)])
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    def __str__(self):
        return f"{self.user} · {len(self.permissions)} ta ruxsat"
