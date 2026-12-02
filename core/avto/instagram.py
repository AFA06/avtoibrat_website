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
