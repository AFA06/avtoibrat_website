"""Posts from the school's Instagram (@avtoibrat) shown on the homepage.

Covers were saved from the public profile on 2026-12-02 (static/site/studio/img/instagram/<code>.webp);
each card opens the post on Instagram. Captions are shortened from the owner's own post text.
To add a post: save its cover as <code>.webp (360x640) and add a line here.
"""
from django.utils.translation import get_language

PROFILE_URL = "https://www.instagram.com/avtoibrat/"
FOLLOWERS = "27,5K"

# (code, kind, Uzbek, Cyrillic, Russian)
POSTS = [
    ("DcG09ueo6Ua", "reel", "Bittada o‘tgan o‘quvchilarimiz natijalari", "Биттада ўтган ўқувчиларимиз натижалари",
     "Результаты учеников, сдавших с первого раза"),
    ("Df147W7Ow3A", "reel", "Prava imtihonidan bittada o‘tish sirlari", "Права имтиҳонидан биттада ўтиш сирлари",
     "Как сдать экзамен на права с первого раза"),
    ("DeUKA0iuhI7", "reel", "Vajdeniya imtihoni uchun yangilik", "Вождения имтиҳони учун янгилик",
     "Новость об экзамене по вождению"),
    ("Dfme2RsOGIB", "reel", "Pravaga o‘qing — ONIX yutib oling", "Правага ўқинг — ONIX ютиб олинг",
     "Учитесь на права — выиграйте ONIX"),
    ("DeAFjpQOY7y", "reel", "Ustozlarimizga o‘quvchilarimizdan sovg‘a", "Устозларимизга ўқувчиларимиздан совға",
     "Подарок нашим учителям от учеников"),
    ("DdHqLqgOfav", "reel", "40 soniyada 3 ta avtotest savoli", "40 сонияда 3 та автотест саволи",
     "3 вопроса автотеста за 40 секунд"),
    ("DcRfwt8usRI", "reel", "Taqiqlovchi va buyuruvchi belgilarni farqlash", "Тақиқловчи ва буюрувчи белгиларни фарқлаш",
     "Как отличить запрещающие и предписывающие знаки"),
    ("DcouLAcjl6J", "p", "Yo‘l belgilarining 4 ta asosiy guruhi", "Йўл белгиларининг 4 та асосий гуруҳи",
     "4 основные группы дорожных знаков"),
]


def posts():
    column = {"uz-kr": 3, "ru": 4}.get(get_language() or "uz", 2)
    return [
        {"url": f"https://www.instagram.com/{row[1]}/{row[0]}/", "image": f"site/studio/img/instagram/{row[0]}.webp",
         "title": row[column], "is_video": row[1] == "reel"}
        for row in POSTS
    ]


RESULTS_REEL = "https://www.instagram.com/reel/DcG09ueo6Ua/"
# Frames from the results reel (16 Aug 2026): express-course students outside the exam centre with the sheets they passed on.
RESULT_PHOTOS = [f"site/studio/img/instagram/result-{n}.webp" for n in range(1, 6)]

# Students' own messages shown in the «Otziv» and «Online Prava» highlights (spelling tidied, words kept).
# (quote uz, quote kr, quote ru, who uz, who kr, who ru, context uz, context kr, context ru)
REVIEWS = [
    ("Albatta! Men sizning eng namunali o‘quvchingizman-ku — nazariydan ham, amaliydan ham bittada o‘tib olganman, ustoz.",
     "Албатта! Мен сизнинг энг намунали ўқувчингизман-ку — назариядан ҳам, амалиётдан ҳам биттада ўтиб олганман, устоз.",
     "Конечно! Я же ваш самый примерный ученик — сдал и теорию, и практику с первого раза, устоз.",
     "O‘quvchimiz", "Ўқувчимиз", "Наш ученик",
     "Nazariy va amaliy imtihondan birinchi urinishda o‘tgan", "Назарий ва амалий имтиҳондан биринчи уринишда ўтган",
     "Сдал теорию и вождение с первой попытки"),
    ("Rahmat, akam!", "Раҳмат, акам!", "Спасибо, брат!",
     "Shavkat", "Шавкат", "Шавкат",
     "Onlayn kursni tugatib, avtotest imtihonidan bittada o‘tgan", "Онлайн курсни тугатиб, автотест имтиҳонидан биттада ўтган",
     "После онлайн-курса сдал автотест с первого раза"),
]

MENTOR_PHOTO = "site/studio/img/instagram/ibrat-portrait.webp"
CLASS_PHOTO = "site/studio/img/instagram/ibrat-class.webp"


def reviews():
    i = {"uz-kr": 1, "ru": 2}.get(get_language() or "uz", 0)
    return [{"quote": r[i], "who": r[3 + i], "context": r[6 + i]} for r in REVIEWS]
