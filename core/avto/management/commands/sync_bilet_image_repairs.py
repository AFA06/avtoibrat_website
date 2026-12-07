"""Apply the source-verified bilet picture corrections in bilet_image_repairs.json."""
import json
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from avto.models import TestCategory

FIXTURE_DIR = Path(__file__).resolve().parents[2] / 'fixtures'
MANIFEST = FIXTURE_DIR / 'bilet_image_repairs.json'
IMAGE_DIR = FIXTURE_DIR / 'bilet_images'


class Command(BaseCommand):
    help = 'Apply verified Intalim bilet image additions, reassignments and removals.'

    def handle(self, *args, **options):
        repairs = json.loads(MANIFEST.read_text())
        bank = {b['bilet']: b['questions'] for b in json.loads((FIXTURE_DIR / 'bilets.json').read_text())}
        actions = [('set', *pair) for pair in repairs['set']] + [('clear', *pair) for pair in repairs['clear']]
        questions = {}
        for action, bilet, number in actions:
            if (bilet, number) in questions:
                raise CommandError(f'Duplicate action for Bilet {bilet}, question {number}')
            source = IMAGE_DIR / f'{bilet}-{number}.webp'
            if action == 'set' and not source.exists():
                raise CommandError(f'Missing bundled image: {source}')
            if action == 'clear' and source.exists():
                raise CommandError(f'Image should be absent: {source}')
            category = TestCategory.objects.filter(nomi=f'Bilet {bilet}').first()
            if category is None:
                raise CommandError(f'Bilet {bilet} not found')
            ordered = list(category.question_set.order_by('id'))
            expected = bank[bilet][number - 1]['uz']
            matches = [q for q in ordered if q.matn_uzb.strip() == expected.strip()]
            if len(matches) == 1:
                questions[(bilet, number)] = matches[0]
            elif len(ordered) == 20 and ordered[number - 1].matn_uzb.strip() == expected.strip():
                questions[(bilet, number)] = ordered[number - 1]
            else:
                raise CommandError(f'Cannot identify Bilet {bilet}, question {number} safely')

        with transaction.atomic():
            for action, bilet, number in actions:
                question = questions[(bilet, number)]
                if action == 'clear':
                    question.rasm = ''
                    question.save(update_fields=['rasm'])
                    continue
                name = f'questions/images/bilet-{bilet}-{number}.webp'
                disk = question.rasm.storage.disk
                if disk.exists(name):
                    disk.delete(name)
                saved = disk.save(name, ContentFile((IMAGE_DIR / f'{bilet}-{number}.webp').read_bytes()))
                question.rasm = saved
                question.save(update_fields=['rasm'])
        self.stdout.write(self.style.SUCCESS(f"Updated {len(repairs['set'])} pictures; cleared {len(repairs['clear'])} misplaced pictures."))
