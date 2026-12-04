"""Re-sort the topic tests into the 38 topics of the traffic-rule chapters (avto/fixtures/topics.json).

import_bilets only gives a question a topic when it has none, so an existing database keeps the old
sorting. This one-time step brings it in line with the fixture files: topic names, sections and order
are rewritten, every bilet question gets the topic named in bilets.json, and the retired topics are
switched off. Questions and homework still pointing at a retired topic move to its replacement.
"""
import json
from pathlib import Path

from django.db import migrations

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

# Retired topic -> the topic that takes its questions.
REPLACED_BY = {
    "chorrahalarda-harakatlanish": "teng-ahamiyatli-bolmagan-chorrahalar",
    "tartibga-solingan-chorrahalar": "svetofor-ishoralari",
    "asosiy-yol-togri-yonalishda": "teng-ahamiyatli-bolmagan-chorrahalar",
    "asosiy-yol-yonalishi-ozgaradi": "teng-ahamiyatli-bolmagan-chorrahalar",
    "yotiq-chiziqlar": "yol-chiziqlari",
    "tik-chiziqlar": "yol-chiziqlari",
    "qoshimcha-axborot-belgilari": "servis-belgilari",
    "harakat-xavfsizligi-asoslari": "haydovchilarning-umumiy-vazifalari",
}


def resort(apps, schema_editor):
    TopicGroup = apps.get_model("avto", "TopicGroup")
    Topic = apps.get_model("avto", "Topic")
    Question = apps.get_model("avto", "Question")
    TestCategory = apps.get_model("avto", "TestCategory")
    Assignment = apps.get_model("avto", "Assignment")
    if not Question.objects.exists():
        return  # A fresh database: import_bilets sorts the questions as it creates them.

    topics = {}
    for g_order, group in enumerate(json.loads((FIXTURES / "topics.json").read_text(encoding="utf-8")), start=1):
        names = {"nomi_uzb": group["uz"], "nomi_uz_kr": group["kr"], "nomi_rus": group["ru"], "tartib": g_order}
        row, _ = TopicGroup.objects.update_or_create(slug=group["slug"], defaults={**names, "icon": group["icon"]})
        for t_order, topic in enumerate(group["topics"], start=1):
            names = {"nomi_uzb": topic["uz"], "nomi_uz_kr": topic["kr"], "nomi_rus": topic["ru"], "tartib": t_order}
            topics[topic["slug"]], _ = Topic.objects.update_or_create(
                slug=topic["slug"], defaults={**names, "group": row, "aktiv": True},
            )

    retired = {t.slug: t for t in Topic.objects.exclude(slug__in=topics)}
    for slug, old in retired.items():
        new = topics.get(REPLACED_BY.get(slug))
        if new:
            Question.objects.filter(mavzu=old).update(mavzu=new)
            for question in Question.objects.filter(extra_topics=old):
                question.extra_topics.remove(old)
                if question.mavzu_id != new.id:
                    question.extra_topics.add(new)
            for assignment in Assignment.objects.filter(topics=old):
                assignment.topics.add(new)
        Topic.objects.filter(pk=old.pk).update(aktiv=False)

    for bilet in json.loads((FIXTURES / "bilets.json").read_text(encoding="utf-8")):
        category = TestCategory.objects.filter(nomi=f"Bilet {bilet['bilet']}").first()
        if not category:
            continue
        questions = list(Question.objects.filter(kategoriya=category).order_by("id"))
        if len(questions) != len(bilet["questions"]):
            continue
        for question, item in zip(questions, bilet["questions"]):
            topic = topics[item["topic"]]
            if question.mavzu_id != topic.id:
                Question.objects.filter(pk=question.pk).update(mavzu=topic)
            question.extra_topics.remove(topic)


class Migration(migrations.Migration):

    dependencies = [
        ("avto", "0057_exam_dates"),
    ]

    operations = [
        migrations.RunPython(resort, migrations.RunPython.noop),
    ]
