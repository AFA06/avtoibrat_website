"""Overwrite the stored bilet pictures with the bundled ones (avto/fixtures/bilet_images), nothing else.

Use after the bundled pictures change (e.g. the new logo badge) on a server whose media folder is kept
between deploys. Unlike `import_bilets --force`, question texts, answers and teachers' edits are untouched.

    python manage.py refresh_bilet_pictures
"""
import re

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from avto.models import Question

from .import_bilets import IMAGE_DIR

BILET_PICTURE = re.compile(r"bilet-(\d+)-(\d+)(?:_[A-Za-z0-9]+)?\.webp$")


class Command(BaseCommand):
    help = "Replace stored bilet pictures with the bundled versions (texts are not touched)."

    def handle(self, *args, **options):
        replaced = 0
        for question in Question.objects.exclude(rasm="").exclude(rasm__isnull=True).only("id", "rasm"):
            match = BILET_PICTURE.search(question.rasm.name)
            if not match:
                continue
            source = IMAGE_DIR / f"{match[1]}-{match[2]}.webp"
            if not source.exists():
                continue
            storage = question.rasm.storage.disk  # bundled pictures live on disk
            if storage.exists(question.rasm.name):
                storage.delete(question.rasm.name)
            storage.save(question.rasm.name, ContentFile(source.read_bytes()))
            replaced += 1
        self.stdout.write(self.style.SUCCESS(f"{replaced} ta bilet rasmi yangilandi."))
