"""What a teacher may do in the admin panel — chosen by the school admin per teacher.

The owner (superuser) can do everything. A teacher (staff, not superuser) can do exactly the actions
switched on in their TeacherAccess row, on the students the row's scope allows: only their own groups,
or every student of the school. Every view checks `can()` on the server; the sidebar and buttons use the
same answers only to hide what would be refused anyway.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect

# Sections of the teacher form, in panel order: (key, title, icon, [(code, label, help)]).
SECTIONS = (
    ("students", "Talabalar", "fa-user-graduate", (
        ("students_view", "Ro‘yxatni ko‘rish", "Talabalar ro‘yxati, telefon va holatini ko‘radi."),
        ("students_add", "Yangi talaba qo‘shish", "Akkaunt yaratadi va login-parolini beradi."),
        ("students_edit", "Ma’lumotlarni tahrirlash", "Ism, guruh, parolni yangilash, qurilmalarni o‘chirish."),
        ("students_access", "Kirish muddatini boshqarish", "Muddatni uzaytirish, bloklash va faollashtirish."),
        ("students_archive", "Arxivlash", "Talabani arxivga olish va arxivdan qaytarish."),
    )),
    ("groups", "Guruhlar", "fa-users", (
        ("groups_view", "Guruhlarni ko‘rish", "Guruhlar va ulardagi talabalar reytingi."),
        ("groups_manage", "Guruh yaratish, tahrirlash, o‘chirish", "Yaratgan guruhi avtomatik unga biriktiriladi."),
        ("groups_members", "Talabani guruhga qo‘shish / chiqarish", "Guruhsiz talabalarni ham o‘z guruhiga qo‘sha oladi."),
    )),
    ("tasks", "Vazifalar", "fa-tasks", (
        ("tasks_view", "Vazifalarni ko‘rish", "Berilgan vazifalar va kim bajargani."),
        ("tasks_manage", "Vazifa berish, tahrirlash, o‘chirish", ""),
    )),
    ("questions", "Savollar", "fa-question-circle", (
        ("questions_view", "Savollarni ko‘rish", "Umumiy savollar bazasini ko‘radi va qidiradi."),
        ("questions_add", "Savol qo‘shish", "Savol, javoblar, rasm, audio va testlardagi joylashuvini belgilaydi."),
        ("questions_edit", "Savolni tahrirlash", "Mavjud savolning javoblari, media fayllari va testlardagi joylashuvini o‘zgartiradi."),
        ("questions_archive", "Savolni arxivlash va tiklash", "Savolni testlardan olib tashlaydi yoki qaytaradi."),
    )),
    ("topics", "Mavzulashtirilgan testlar", "fa-list-alt", (
        ("topics_view", "Mavzu va bo‘limlarni ko‘rish", ""),
        ("topics_add", "Mavzu va bo‘lim qo‘shish", ""),
        ("topics_edit", "Mavzu va bo‘limlarni tahrirlash", "Nomlar, tartib va mavzuning faolligini o‘zgartiradi."),
        ("topics_delete", "Mavzu va bo‘limlarni o‘chirish", "Bo‘lim o‘chirilsa, uning mavzulari ham o‘chiriladi."),
    )),
    ("express", "Express", "fa-bolt", (
        ("express_manage", "Express talabalarini boshqarish", "Express kursiga qo‘shish va chiqarish."),
    )),
    ("monitoring", "Monitoring", "fa-chart-line", (
        ("monitoring_view", "Monitoringni ko‘rish", "Kim qancha test yechgani, har bir testning javoblari."),
    )),
    ("leaderboard", "Reyting", "fa-trophy", (
        ("leaderboard_view", "Reytingni ko‘rish", ""),
    )),
    ("news", "Yangiliklar", "fa-bullhorn", (
        ("news_manage", "Yangilik e’lon qilish", "Barcha talabalarga ko‘rinadigan e’lonlarni yozadi va o‘chiradi."),
    )),
    ("exams", "Imtihon sanasi", "fa-hourglass-half", (
        ("exams_manage", "Imtihon sanasini belgilash",
         "Talabalar bosh sahifasida imtihongacha qolgan vaqt hisoblanadi. O‘z guruhlari va talabalari uchun."),
    )),
)

ALL = tuple(code for _, _, _, perms in SECTIONS for code, _, _ in perms)
LABELS = {code: label for _, _, _, perms in SECTIONS for code, label, _ in perms}

# An action needs the matching view (you cannot edit a list you cannot open).
REQUIRES = {
    "students_add": "students_view", "students_edit": "students_view",
    "students_access": "students_view", "students_archive": "students_view",
    "groups_manage": "groups_view", "groups_members": "groups_view",
    "tasks_manage": "tasks_view",
    "questions_add": "questions_view", "questions_edit": "questions_view", "questions_archive": "questions_view",
    "topics_add": "topics_view", "topics_edit": "topics_view", "topics_delete": "topics_view",
}

PRESETS = {
    "viewer": ("Faqat kuzatuvchi", ("students_view", "groups_view", "tasks_view", "monitoring_view", "leaderboard_view")),
    "teacher": ("Standart o‘qituvchi", (
        "students_view", "students_add", "students_edit", "students_access",
        "groups_view", "tasks_view", "tasks_manage", "monitoring_view", "leaderboard_view",
    )),
    "manager": ("Kengaytirilgan", ALL),
}
DEFAULT = PRESETS["teacher"][1]  # what every teacher could do before permissions existed

SCOPES = (
    ("own", "Faqat o‘z guruhlari", "Faqat unga biriktirilgan guruhlardagi talabalarni ko‘radi va boshqaradi."),
    ("all", "Barcha talabalar", "Maktabdagi barcha talaba va guruhlar bilan ishlaydi."),
)


def normalize(codes):
    """Known codes only, plus whatever they require, in panel order."""
    chosen = {c for c in codes if c in ALL}
    chosen |= {REQUIRES[c] for c in chosen if c in REQUIRES}
    return [c for c in ALL if c in chosen]


def access_of(user):
    """The TeacherAccess row of a teacher (cached on the user object), or None."""
    if not getattr(user, "is_authenticated", False) or user.is_superuser or not user.is_staff:
        return None
    if not hasattr(user, "_teacher_access_cache"):
        from .models import TeacherAccess
        user._teacher_access_cache = TeacherAccess.objects.filter(user=user).first()
    return user._teacher_access_cache


def can(user, code):
    if not getattr(user, "is_authenticated", False) or not user.is_active or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    access = access_of(user)
    # No row yet (a teacher made outside this panel): the standard teacher set, until the admin saves theirs.
    return code in (access.permissions if access else DEFAULT)


def sees_all(user):
    """Whether a staff user works with every student (owner, or teacher with «Barcha talabalar»)."""
    if user.is_superuser:
        return True
    access = access_of(user)
    return bool(access and access.scope == "all")


def permissions_for(user):
    """{code: bool} for templates (sidebar, buttons)."""
    return {code: can(user, code) for code in ALL}


def teacher_can(*codes):
    """View decorator: staff with at least one of `codes`. Others go back to the dashboard with a message."""
    def decorator(view):
        @staff_member_required
        @wraps(view)
        def checked(request, *args, **kwargs):
            if not any(can(request.user, code) for code in codes):
                messages.error(request, "Sizda bu amal uchun ruxsat yo‘q. Administrator bilan bog‘laning.")
                return redirect("admin:index")
            return view(request, *args, **kwargs)
        return checked
    return decorator
