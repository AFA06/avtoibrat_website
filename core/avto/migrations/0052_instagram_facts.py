"""Real school details from the owner's Instagram (@avtoibrat, read on 2026-12-02), replacing the demo values.

Only fields that still hold the demo value from 0034_public_site_demo are changed, so anything entered in the
admin is kept. The demo graduates / pass-rate numbers and course prices are not touched: Instagram does not
state them, and the site keeps its «namuna» label until the owner confirms them.
"""
from django.db import migrations

DEMO_TO_REAL = {
    "instructor_name": ("Ibrat", "Ahmadjonov Ibrat"),
    "years_experience": (12, 7),
    "instagram": ("https://instagram.com/", "https://www.instagram.com/avtoibrat/"),
    "telegram": ("https://t.me/", ""),  # no Telegram account is published; an empty link was a dead button
    "headline": ("Ishonchli haydovchi bo‘lishni biz bilan boshlang", "Prava imtihonidan bittada o‘ting"),
    "headline_kr": ("Ишончли ҳайдовчи бўлишни биз билан бошланг", "Права имтиҳонидан биттада ўтинг"),
    "headline_ru": ("Станьте уверенным водителем вместе с нами", "Сдайте экзамен на права с первого раза"),
    "intro": (
        "Toshkentdagi haydovchilik maktabi: tajribali instruktor, aniq dastur va o‘quvchilar uchun "
        "onlayn imtihon platformasi — rasmiy savollar bilan uyda ham mashq qilasiz.",
        "Oliy ma’lumotli avtotest mentori Ahmadjonov Ibrat — avtotest bo‘yicha 7 yillik tajriba. "
        "Toshkentda prava imtihoniga tayyorlaymiz: ekspress kurs, uyga borib o‘rgatish va o‘quvchilar uchun "
        "onlayn imtihon platformasi — rasmiy savollar bilan uyda ham mashq qilasiz.",
    ),
    "intro_kr": (
        "Тошкентдаги ҳайдовчилик мактаби: тажрибали инструктор, аниқ дастур ва ўқувчилар учун "
        "онлайн имтиҳон платформаси — расмий саволлар билан уйда ҳам машқ қиласиз.",
        "Олий маълумотли автотест ментори Аҳмаджонов Ибрат — автотест бўйича 7 йиллик тажриба. "
        "Тошкентда права имтиҳонига тайёрлаймиз: экспресс курс, уйга бориб ўргатиш ва ўқувчилар учун "
        "онлайн имтиҳон платформаси — расмий саволлар билан уйда ҳам машқ қиласиз.",
    ),
    "intro_ru": (
        "Автошкола в Ташкенте: опытный инструктор, понятная программа и онлайн-платформа "
        "для учеников — тренируйтесь на официальных вопросах даже дома.",
        "Автотест-ментор с высшим образованием Ахмаджонов Ибрат — 7 лет опыта подготовки к автотесту. "
        "Готовим к экзамену на права в Ташкенте: экспресс-курс, выезд на дом и онлайн-платформа "
        "для учеников — тренируйтесь на официальных вопросах даже дома.",
    ),
}

FAQS = [
    ("Ekspress kurs bormi?",
     "Ha. Avtotest bo‘yicha ekspress kursimiz bor: yo‘l belgilari, chorrahalar va imtihon savollari qisqa muddatda "
     "tushuntiriladi. Batafsil: +998 77 110 05 02 yoki +998 94 627 41 11."),
    ("Uyga borib o‘rgatish xizmati bormi?",
     "Ha, uyga borib o‘rgatish xizmatimiz ham bor. Murojaat uchun: +998 97 430 94 90."),
]


def apply(apps, schema_editor):
    SchoolProfile = apps.get_model("avto", "SchoolProfile")
    FAQ = apps.get_model("avto", "FAQ")
    profile = SchoolProfile.objects.order_by("pk").first()
    if profile is not None:
        changed = []
        for field, (demo, real) in DEMO_TO_REAL.items():
            if getattr(profile, field) == demo:
                setattr(profile, field, real)
                changed.append(field)
        if changed:
            profile.save(update_fields=changed)
    last = FAQ.objects.order_by("-order").values_list("order", flat=True).first() or 0
    for offset, (question, answer) in enumerate(FAQS, start=1):
        if not FAQ.objects.filter(question=question).exists():
            FAQ.objects.create(question=question, answer=answer, order=last + offset)


class Migration(migrations.Migration):
    dependencies = [("avto", "0051_numeric_tests")]
    operations = [migrations.RunPython(apply, migrations.RunPython.noop)]
