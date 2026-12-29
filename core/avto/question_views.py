"""Admin panel: «Savollar» — search, add, edit and archive exam questions (/admin/questions/).

Questions and answers are shown exactly as stored: the order never changes here (only students'
exam pages shuffle the options).
"""
import re
from io import BytesIO

from django import forms
from django.core.files.base import ContentFile
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from PIL import Image

from .models import Answer, Question, TestCategory, TestType, Topic, TopicGroup, SimilarGroup
from .admin_access import content_permission_required
from .teacher_access import can
from .student_views import _page
from .views import serve_audio
from .question_placement import ordered, ordered_topic, place, assign_sets, topic_question_pool

PAGE_SIZE = 25
ANSWER_LIMIT = 8
BILET_QUESTION = re.compile(r"^(\d+)\s*[-–./]\s*(\d+)$")  # «10-12» = bilet 10, question 12


def _bilets():
    return TestCategory.objects.annotate(total=Count("question", filter=Q(question__use_in_bilet=True, question__is_archived=False))).order_by("tartib", "id")


def _topics():
    return Topic.objects.filter(aktiv=True).select_related("group").order_by("group__tartib", "tartib", "id")


def _topic_choices(topics):
    """Group by identity so sections with equal names still have separate choices."""
    groups = {}
    for topic in topics:
        groups.setdefault(topic.group_id, (topic.group.name("uz"), []))[1].append((topic.pk, topic.name("uz")))
    return list(groups.values())


def _topic_labels(topics):
    languages = ("uz", "uz-kr", "ru")
    return {
        topic.pk: {
            "topic": {lang: topic.name(lang) for lang in languages},
            "group": {lang: topic.group.name(lang) for lang in languages},
        }
        for topic in topics
    }


def _with_numbers(questions):
    positions = {}
    for question_id, bilet_id in ordered(Question.objects.filter(use_in_bilet=True, is_archived=False)).values_list("id", "kategoriya_id"):
        positions.setdefault(bilet_id, []).append(question_id)
    place = {qid: n for ids in positions.values() for n, qid in enumerate(ids, start=1)}
    for question in questions:
        question.number = place.get(question.pk)
    return questions


@content_permission_required("questions_view")
def question_list(request):
    query = request.GET.get("q", "").strip()
    bilet_id = request.GET.get("bilet", "")
    topic_id = request.GET.get("topic", "")
    picture = request.GET.get("picture", "")

    questions = Question.objects.select_related("kategoriya", "mavzu").prefetch_related("extra_topics", "javoblar", "similar_groups")
    if query:
        pair = BILET_QUESTION.match(query)
        if pair:
            bilet = TestCategory.objects.filter(nomi__iregex=rf"(^|\D){int(pair[1])}$").first()
            ids = list(ordered(Question.objects.filter(kategoriya=bilet, use_in_bilet=True, is_archived=False)).values_list("id", flat=True)) if bilet else []
            number = int(pair[2])
            questions = questions.filter(pk=ids[number - 1] if 0 < number <= len(ids) else 0)
        else:
            questions = questions.filter(pk__in=_matching_ids(query))
    if bilet_id.isdigit():
        questions = questions.filter(kategoriya_id=bilet_id)
    if topic_id == "none":
        questions = questions.filter(mavzu__isnull=True, extra_topics__isnull=True)
    elif topic_id.isdigit():
        questions = questions.filter(Q(mavzu_id=topic_id) | Q(extra_topics=topic_id))
    if picture == "yes":
        questions = questions.exclude(Q(rasm="") | Q(rasm__isnull=True))
    elif picture == "no":
        questions = questions.filter(Q(rasm="") | Q(rasm__isnull=True))

    listing = ordered(questions.distinct())
    if topic_id.isdigit():
        listing = ordered_topic(questions.distinct(), topic_id)
    else:
        listing = listing.order_by("kategoriya__tartib", "kategoriya_id", "_placement_order", "pk")
    page = Paginator(listing, PAGE_SIZE).get_page(request.GET.get("page"))
    _with_numbers(page.object_list)
    if topic_id.isdigit():
        ids = list(ordered_topic(topic_question_pool(topic_id), topic_id).values_list("pk", flat=True))
        positions = {pk: n for n, pk in enumerate(ids, 1)}
        for item in page.object_list:
            item.topic_number = positions.get(item.pk)
    _search_hits(page.object_list, query)
    topics = list(_topics())
    return render(request, "admin/questions/list.html", _page(
        request, "Savollar", page=page, query=query, bilet_id=bilet_id, topic_id=topic_id, picture=picture,
        bilets=_bilets(), topic_choices=_topic_choices(topics), topic_labels=_topic_labels(topics),
        total=Question.objects.count(),
        no_topic=Question.objects.filter(mavzu__isnull=True, extra_topics__isnull=True).distinct().count(),
        filtered=bool(query or bilet_id or topic_id or picture),
    ))


def _matching_ids(query):
    """Questions whose text or any answer contains the query, ignoring case in every alphabet.

    Matched in Python: SQLite only folds the case of Latin letters, so Cyrillic «первый» would miss «Первый».
    """
    needle = query.casefold()
    ids = set()
    for rows in (
        Question.objects.values_list("id", "matn_uzb", "matn_uz_kr", "matn_rus"),
        Answer.objects.values_list("question_id", "matn_uzb", "matn_uz_kr", "matn_rus"),
    ):
        ids.update(pk for pk, *texts in rows if any(needle in text.casefold() for text in texts))
    return ids


def _search_hits(questions, query):
    """For each listed question: the text to show (in the language the query was found in) and the answers it is in."""
    needle = query.casefold()
    for question in questions:
        texts = (question.matn_uzb, question.matn_uz_kr, question.matn_rus)
        question.shown_text = next((t for t in texts if needle and needle in t.casefold()), question.matn_uzb)
        question.matching_answers = [
            {"text": text, "correct": answer.togri}
            for answer in question.javoblar.all()
            for text in (answer.matn_uzb, answer.matn_uz_kr, answer.matn_rus)
            if needle and text and needle in text.casefold()
        ]


IMAGE_SIZE = (945, 530)
IMAGE_MAX_MB = 10


class QuestionImageField(forms.ImageField):
    """Accepts any 16:9 picture and stores it as the 945×530 WebP the exam pages expect."""

    def clean(self, data, initial=None):
        upload = super().clean(data, initial)
        if not upload or not hasattr(upload, "size"):
            return upload
        if upload.size > IMAGE_MAX_MB * 1024 * 1024:
            raise forms.ValidationError(f"Rasm hajmi {IMAGE_MAX_MB} MB dan oshmasligi kerak.")
        with Image.open(upload) as picture:
            width, height = picture.size
            if abs(width / height - IMAGE_SIZE[0] / IMAGE_SIZE[1]) > 0.03:
                raise forms.ValidationError(
                    f"Rasm 16:9 nisbatda bo‘lishi kerak (sizniki {width}×{height}). Masalan 1920×1080 yoki 945×530."
                )
            buffer = BytesIO()
            picture.convert("RGB").resize(IMAGE_SIZE, Image.LANCZOS).save(buffer, "WEBP", quality=82)
        return ContentFile(buffer.getvalue(), name="question.webp")


class QuestionForm(forms.ModelForm):
    rasm = QuestionImageField(label="Savol rasmi", required=False)
    position = forms.IntegerField(label="Joylashuv raqami", min_value=1, required=False, help_text="12 va 13 orasiga qo‘shish uchun 13 yozing. Bo‘sh: yangi savol oxiriga, tahrirda avvalgi joyida qoladi.")
    order_scope = forms.ChoiceField(label="Tartib qayerda?", choices=(("bilet", "Tanlangan bilet"), ("topic", "Asosiy mavzu")), required=False)
    collections = forms.ModelMultipleChoiceField(label="O‘xshash / aralash jamlanmalar", queryset=SimilarGroup.objects.none(), required=False, widget=forms.CheckboxSelectMultiple)
    collection_position = forms.IntegerField(label="Jamlanmadagi joylashuv raqami", min_value=1, required=False, help_text="Tanlangan har bir jamlanmaga shu raqamda kiritiladi. Bo‘sh: oxiriga; mavjud savol o‘z joyida qoladi.")
    new_set_name = forms.CharField(label="Yangi aralash jamlanma nomi (ixtiyoriy)", max_length=200, required=False)
    new_set_name_ru = forms.CharField(label="Yangi jamlanma nomi (ruscha, ixtiyoriy)", max_length=200, required=False)

    class Meta:
        model = Question
        fields = ("use_in_bilet", "use_in_topics", "use_in_mixed", "auto_similar", "kategoriya", "mavzu", "extra_topics", "matn_uzb", "matn_uz_kr", "matn_rus", "rasm", "audio_uzb", "audio_rus")
        labels = {
            "kategoriya": "Bilet", "mavzu": "Asosiy mavzu", "extra_topics": "Qo‘shimcha mavzular",
            "matn_uzb": "Savol — o‘zbekcha (lotin)", "matn_uz_kr": "Савол — ўзбекча (кирилл)",
            "matn_rus": "Вопрос — русский",         }
        help_texts = {
            "mavzu": "Mavzulashtirilgan testlarda savol shu mavzudan chiqadi.",
            "extra_topics": "Savol boshqa mavzularga ham tegishli bo‘lsa, belgilang (ixtiyoriy).",
            "rasm": "Ixtiyoriy. Istalgan 16:9 rasm (masalan 1920×1080) — o‘zi 945×530 ga keltiriladi. Rasm bo‘lmasa, savolda AvtoIbrat logotipi ko‘rinadi.",
        }
        widgets = {
            "matn_uzb": forms.Textarea(attrs={"rows": 3}),
            "matn_uz_kr": forms.Textarea(attrs={"rows": 3}),
            "matn_rus": forms.Textarea(attrs={"rows": 3}),
            "extra_topics": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        # Preserve old API callers; the new browser form sends an explicit marker.
        if args and args[0] is not None and "placement_controls" not in args[0]:
            data = args[0].copy()
            instance = kwargs.get("instance")
            if instance and instance.pk:
                data.setlist("collections", list(instance.similar_groups.filter(aktiv=True, collection__in=("signs", "images", "answers", "texts", "mixed")).values_list("pk", flat=True)))
            for key in ("use_in_bilet", "use_in_topics", "use_in_mixed", "auto_similar"):
                if getattr(instance, key, True):
                    data[key] = "on"
            args = (data, *args[1:])
        super().__init__(*args, **kwargs)
        self.fields["collections"].queryset = SimilarGroup.objects.filter(aktiv=True, collection__in=("signs", "images", "answers", "texts", "mixed"))
        if self.instance.pk:
            self.fields["collections"].initial = self.instance.similar_groups.filter(aktiv=True)
        self.fields["kategoriya"].queryset = TestCategory.objects.order_by("tartib", "id")
        self.fields["kategoriya"].empty_label = None if self.instance.pk else "— biletni tanlang —"
        self.fields["mavzu"].required = False
        self.fields["mavzu"].empty_label = "— mavzuni tanlang —"
        topics = _topics()
        self.topic_labels = _topic_labels(topics)
        choices = _topic_choices(topics)
        self.fields["mavzu"].choices = [("", "— mavzuni tanlang —")] + choices
        self.fields["extra_topics"].queryset = topics
        self.fields["extra_topics"].choices = [(pk, name) for _, items in choices for pk, name in items]
        self.fields["rasm"].widget = forms.FileInput(attrs={"accept": "image/*", "data-image-input": ""})
        for name in ("audio_uzb", "audio_rus"):
            self.fields[name].widget = forms.FileInput(attrs={"accept": "audio/*", "data-audio-input": ""})

    def clean(self):
        data = super().clean()
        main = data.get("mavzu")
        if data.get("use_in_topics") and not main:
            self.add_error("mavzu", "Mavzulashtirilgan testlar uchun asosiy mavzuni tanlang.")
        if not any(data.get(k) for k in ("use_in_bilet", "use_in_topics", "use_in_mixed", "auto_similar", "collections", "new_set_name")):
            raise forms.ValidationError("Savol chiqadigan kamida bitta joyni tanlang.")
        if data.get("position"):
            scope = data.get("order_scope") or "bilet"
            if scope == "topic" and (not main or not data.get("use_in_topics")):
                self.add_error("position", "Mavzu tartibi uchun asosiy mavzu va mavzulashtirilgan testlarni tanlang.")
            if scope == "bilet" and not data.get("use_in_bilet"):
                self.add_error("position", "Bilet tartibi uchun «Bilet testlarida» ni tanlang.")
        if data.get("position") and data.get("kategoriya"):
            pool = Question.objects.exclude(pk=self.instance.pk).filter(is_archived=False)
            if (data.get("order_scope") or "bilet") == "topic" and main:
                pool = topic_question_pool(main).exclude(pk=self.instance.pk)
            else:
                pool = pool.filter(kategoriya=data["kategoriya"], use_in_bilet=True)
            maximum = pool.count()+1
            if data["position"] > maximum:
                self.add_error("position", f"Joylashuv 1 dan {maximum} gacha bo‘lishi kerak.")
        if data.get("collection_position"):
            selected = data.get("collections")
            if not selected and not data.get("new_set_name"):
                self.add_error("collection_position", "Avval jamlanmani tanlang.")
            for group in selected or []:
                maximum = len([pk for pk in group.question_order if pk != self.instance.pk])+1
                if data["collection_position"] > maximum:
                    self.add_error("collection_position", f"{group.name()}: joylashuv 1–{maximum} oralig‘ida bo‘lishi kerak.")
        if main and main in data.get("extra_topics", []):
            data["extra_topics"] = [t for t in data["extra_topics"] if t != main]
        return data


def _read_answers(post, prefix, languages):
    """The posted answer rows of one list: [{"id", <language>: text…, "correct"}]."""
    rows = []
    ids = post.getlist(f"{prefix}_id")
    correct = post.get(f"{prefix}_correct", "")
    keys = {lang: post.getlist(f"{prefix}_{lang}") for lang in languages}
    for index, row_id in enumerate(ids):
        texts = {lang: (keys[lang][index] if index < len(keys[lang]) else "").strip() for lang in languages}
        if not any(texts.values()):
            continue  # an empty row is just an unused slot
        rows.append({"id": int(row_id) if row_id.isdigit() else None, **texts, "correct": correct == str(index)})
    return rows


def _check_answers(rows, languages, label, errors):
    if len(rows) < 2:
        errors.append(f"{label}: kamida 2 ta javob kerak.")
        return
    if any(not row[lang] for row in rows for lang in languages):
        errors.append(f"{label}: har bir javob matni to‘liq (barcha tillarda) yozilishi kerak.")
    if sum(row["correct"] for row in rows) != 1:
        errors.append(f"{label}: to‘g‘ri javobni belgilang (to‘ldirilgan javoblardan bittasi).")


def _initial_answers(question):
    """Rows for the two answer lists of an existing question, in stored order."""
    uz, ru = [], []
    for answer in question.javoblar.all():
        if answer.matn_uzb.strip() or answer.matn_uz_kr.strip():
            uz.append({"id": answer.pk, "uz": answer.matn_uzb, "kr": answer.matn_uz_kr, "correct": answer.togri})
        if answer.matn_rus.strip():
            ru.append({"id": answer.pk, "ru": answer.matn_rus, "correct": answer.togri})
    return uz, ru


def _save_answers(question, uz_rows, ru_rows):
    """Update rows in place (so students' answer history keeps pointing at them), add new ones, drop removed ones."""
    existing = {a.pk: a for a in question.javoblar.all()}
    kept = set()
    for row in uz_rows:
        answer = existing.get(row["id"]) if row["id"] not in kept else None
        answer = answer or Answer(question=question)
        answer.matn_uzb, answer.matn_uz_kr, answer.matn_rus, answer.togri = row["uz"], row["kr"], "", row["correct"]
        answer.save()
        kept.add(answer.pk)
    for row in ru_rows:
        answer = existing.get(row["id"]) if row["id"] not in kept else None
        answer = answer or Answer(question=question)
        answer.matn_uzb, answer.matn_uz_kr, answer.matn_rus, answer.togri = "", "", row["ru"], row["correct"]
        answer.save()
        kept.add(answer.pk)
    question.javoblar.exclude(pk__in=kept).delete()


@content_permission_required("questions_add")
def question_create(request):
    return _question_form(request)


@content_permission_required("questions_edit")
def question_edit(request, pk):
    return _question_form(request, pk)


def _question_form(request, pk=None):
    question = get_object_or_404(Question.objects.prefetch_related("javoblar"), pk=pk) if pk else None
    old_category = question.kategoriya_id if question else None
    stored_voices = {lang: question.explanation_for(lang).name if question and question.explanation_for(lang) else "" for lang in ("uz", "ru")}
    voice_versions = {lang: question.explanation_version_for(lang) if question else "" for lang in ("uz", "ru")}
    initial = {}
    if not question:
        initial = {k: request.GET[k] for k in ("kategoriya", "mavzu", "position") if request.GET.get(k, "").isdigit()}
    if request.GET.get("order_scope") in ("bilet", "topic"):
        initial["order_scope"] = request.GET["order_scope"]
    form = QuestionForm(request.POST or None, request.FILES or None, instance=question, initial=initial)

    if request.method == "POST":
        uz_rows = _read_answers(request.POST, "uz", ("uz", "kr"))
        ru_rows = _read_answers(request.POST, "ru", ("ru",))
        problems = []
        _check_answers(uz_rows, ("uz", "kr"), "O‘zbekcha javoblar", problems)
        _check_answers(ru_rows, ("ru",), "Русские ответы", problems)
        valid = form.is_valid()
        for problem in problems:
            form.add_error(None, problem)
        if valid and not problems:
            with transaction.atomic():
                list(TestCategory.objects.select_for_update().order_by("pk").values_list("pk", flat=True))
                selected_sets = list(form.cleaned_data["collections"])
                if SimilarGroup.objects.filter(pk__in=[g.pk for g in selected_sets], aktiv=True).count() != len(selected_sets):
                    messages.error(request, "Jamlanma boshqa tahrirda o‘zgardi. Sahifani qayta ochib saqlang.")
                    return redirect(request.path)
                old_counts = {b.pk: (b.question_count, Question.objects.filter(kategoriya=b, use_in_bilet=True, is_archived=False).count()) for b in TestCategory.objects.filter(pk__in=[old_category, form.cleaned_data["kategoriya"].pk])}
                saved = form.save(commit=False)
                if old_category and old_category != saved.kategoriya_id:
                    saved.placement_order = None
                if request.POST.get("remove_picture") and not request.FILES.get("rasm"):
                    saved.rasm = None
                if not saved.pk:
                    saved.test_turi = TestType.objects.order_by("id").first() or TestType.objects.create(
                        nomi="Bilet", vaqt_daqiqa=25, savollar_soni=20)
                saved.save()
                form.save_m2m()
                _save_answers(saved, uz_rows, ru_rows)
                if question is None or form.cleaned_data["position"] is not None or old_category != saved.kategoriya_id:
                    place(saved, form.cleaned_data["position"], form.cleaned_data.get("order_scope") or "bilet")
                assign_sets(saved, selected_sets, form.cleaned_data["collection_position"], form.cleaned_data["new_set_name"], form.cleaned_data["new_set_name_ru"])
                for bilet_id, (limit, previous) in old_counts.items():
                    current = Question.objects.filter(kategoriya_id=bilet_id, use_in_bilet=True, is_archived=False).count()
                    if limit == previous and current:
                        TestCategory.objects.filter(pk=bilet_id).update(question_count=current)
            number = _with_numbers([saved])[0].number
            location = f"{saved.kategoriya.nomi}" + (f", {number}-savol" if number else "")
            messages.success(request, f"Savol saqlandi: {location}.")
            if request.POST.get("add_another") and can(request.user, "questions_add"):
                return redirect(f"{reverse('questions:create')}?kategoriya={saved.kategoriya_id}&mavzu={saved.mavzu_id}")
            return redirect(f"{reverse('questions:list')}?bilet={saved.kategoriya_id}")
    elif question:
        uz_rows, ru_rows = _initial_answers(question)
    else:
        uz_rows, ru_rows = [], []

    blank = {"id": "", "uz": "", "kr": "", "ru": "", "correct": False}
    uz_rows = uz_rows + [blank] * max(0, 4 - len(uz_rows))
    ru_rows = ru_rows + [blank] * max(0, 4 - len(ru_rows))
    return render(request, "admin/questions/form.html", _page(
        request, "Savolni tahrirlash" if question else "Yangi savol", form=form, question=question,
        uz_rows=uz_rows, ru_rows=ru_rows, answer_limit=ANSWER_LIMIT,
        stored_voices=stored_voices, voice_versions=voice_versions,
        bilet_counts={b.pk: b.total for b in _bilets()},
        list_url=f"{reverse('questions:list')}?bilet={form['kategoriya'].value()}" if str(form['kategoriya'].value()).isdigit() else reverse('questions:list'),
        number=_with_numbers([question])[0].number if question else None,
    ))


class PictureForm(forms.ModelForm):
    rasm = QuestionImageField(label="Savol rasmi", required=True)

    class Meta:
        model = Question
        fields = ("rasm",)


@content_permission_required("questions_edit")
@require_POST
def question_picture(request, pk):
    """Change (or remove) only the picture; the texts, answers and topics stay untouched."""
    question = get_object_or_404(Question, pk=pk)
    back = request.POST.get("next", "")
    target = back if back.startswith("/admin/questions/") else reverse("questions:list")
    if request.POST.get("remove"):
        question.rasm.delete(save=False)
        Question.objects.filter(pk=pk).update(rasm="")
        messages.success(request, "Rasm o‘chirildi — savolda logotip ko‘rinadi.")
        return redirect(target)
    form = PictureForm(request.POST, request.FILES, instance=question)
    if form.is_valid():
        form.save()
        messages.success(request, "Savol rasmi almashtirildi.")
    else:
        messages.error(request, " ".join(form.errors["rasm"]))
    return redirect(target)


@content_permission_required("questions_edit")
def question_audio(request, pk, language):
    """Lets a teacher listen to the stored explanation while editing (students use a gated view)."""
    if language not in ("uz", "ru"):
        raise Http404
    question = get_object_or_404(Question, pk=pk)
    audio = question.explanation_for(language)
    if not audio:
        raise Http404
    with audio.open("rb") as handle:
        response = serve_audio(request, handle)
    extension = audio.name.rsplit(".", 1)[-1].lower()
    if extension not in {"mp3", "m4a", "mp4", "aac", "ogg", "oga", "opus", "webm", "wav"}:
        extension = "mp3"
    disposition = "attachment" if request.GET.get("download") == "1" else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="tushuntirish.{extension}"'
    return response


@content_permission_required("questions_edit")
@require_POST
def question_audio_delete(request, pk, language):
    """Delete the stored explanation at once (file and field), so a new one can be recorded."""
    if language not in ("uz", "ru"):
        raise Http404
    question = get_object_or_404(Question, pk=pk)
    name = "audio_rus" if language == "ru" else "audio_uzb"
    getattr(question, name).delete(save=False)
    Question.objects.filter(pk=pk).update(**{name: ""})
    return JsonResponse({"ok": True})


@content_permission_required("questions_archive")
@require_POST
def question_archive(request, pk):
    _set_archived(pk, True)
    messages.success(request, "Savol arxivlandi.")
    return redirect("questions:list")


@content_permission_required("questions_archive")
@require_POST
def question_restore(request, pk):
    _set_archived(pk, False)
    messages.success(request, "Savol arxivdan qaytarildi.")
    return redirect("questions:list")


def _set_archived(pk, archived):
    with transaction.atomic():
        question = get_object_or_404(Question, pk=pk)
        category = TestCategory.objects.select_for_update().get(pk=question.kategoriya_id)
        previous = Question.objects.filter(kategoriya=category, use_in_bilet=True, is_archived=False).count()
        if question.is_archived == archived:
            return
        question.is_archived = archived
        question.save(update_fields=["is_archived"])
        current = Question.objects.filter(kategoriya=category, use_in_bilet=True, is_archived=False).count()
        if category.question_count == previous and current:
            category.question_count = current
            category.save(update_fields=["question_count"])
