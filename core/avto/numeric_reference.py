"""The two parts of «Raqamli testlar», copied 1:1 (questions and order) from avtotest-begzod.uz/digital-test.

Each entry is the Uzbek text of one of our questions; it is looked up by text, so it works on any copy of the
question bank. Their part 1 has 50 questions: 3 of them are not in our bank yet and are left out.
"""

PART_1 = (
    'Harakat ikki tomonlama bo‘lgan, uch tasmali yo‘lda Siz o‘ngga burilishingiz zarur. Ushbu harakatni qaysi tasmadan amalga oshirasiz?',  # 241
    'Aholi punktlaridan tashqarida yengil avtomobillarning qanday eng katta tezlik bilan harakatlanishiga ruxsat etiladi?',  # 251
    'M2, M3 toifadagi avtotransport vositalarining shina protektori naqshlarining balandligi quyidagilardan kam bo‘lmasligi kerak:',  # 804
    "Tirkamali yengil avtomobillarga yo'lning shu yo'l belgisi o'rnatilgan qismida qanday eng katta tezlik bilan harakatlanishga ruxsat etiladi?",  # 261
    "Ushbu belgilar aholi punktlarida xavfli yo'l qismi boshlanishdan qancha masofa oldin o'rnatiladi?",  # 257
    'Qattiq ulagich transport vositalari orasida qanchadan ortiq bo‘lmagan masofani ta’minlashi kerak?',  # 273
    'Bir tirkamali avtopoyezdning qanday eng katta uzunligida DYHXX ruxsatisiz harakatlanishiga yo‘l qo‘yiladi?',  # 294
    "Shunday yo'l belgisi bo'lgan yo'l qismlarida ruxsat etilgan to'la vazni 3,5 tonnadan oshmaydigan yuk avtomobillariga qanday eng katta tezlik bilan harakat qilishga ruxsat etiladi?",  # 291
    'Qoidalarga ko‘ra shatakka olish vaqtida bir-biriga ulangan mexanik transport vositalari tarkibining qanday umumiy uzunligiga yo‘l qo‘yiladi?',  # 313
    'Qoidalar bo‘yicha necha yoshdan boshlab yengil avtomobilni boshqarishga ruxsat etiladi?',  # 314
    'N2; N3 toifadagi avtotransport vositalarining boshqaruv qurilmasida qanday eng katta umumiy lyuft yig‘indisiga yo‘l qo‘yiladi?',  # 324
    "Temir yo'l kesishmasida umumiy xatar ishorasi sifatida quyidagi ishoralar turkumi xizmat qiladi:",  # 328
    'Qarama-qarshi yo‘nalishdagi transportlar oqimi ikkita sidirg‘a chiziqlar bilan ajratilgan yo‘l nechta harakatlanish tasmasiga ega?',  # 337
    'M1 toifadagi transport vositalari shinalari protektori naqshining qoldiq balandligi necha mm.dan kam bo‘lmasligi kerak?',  # 374
    'Transport vositalaridan qanday shartlarda foydalanishga ruxsat etiladi?',  # 384
    'Mototsikl shinalari naqshining qoldiq chuqurligi qanchadan kam bo‘lmasligi kerak?',  # 394
    'To‘xtash yo‘li deb nimaga aytiladi?',  # 421
    'Aholi punktidan tashqarida tirkamali yengil avtomobil haydovchisiga eng katta tezlikni soatiga necha kilometrdan oshirmasdan harakatlanishga ruxsat etiladi?',  # 471
    'Haydovchi yaqinlashib kelayotgan poyezdni o‘tkazib yuborishi uchun “To‘xtash” yotiq chizig‘i yoki “To‘xtamasdan harakatlanish taqiqlangan” belgisidan qanday masofada to‘xtashi kerak?',  # 480
    'N2, N3, O3, O4 toifadagi avtotransport vositalari shina protektori naqshlarining qoldiq balandligi qanchadan kam bo‘lmasligi kerak?',  # 513
    'Ushbu belgi o‘rnatilgan joyda shatakka olishni amalga oshirishning eng yuqori tezligi qanday?',  # 510
    'Qanday joylarda to‘xtab turish taqiqlanadi?',  # 532
    'Bu yotiq chiziq nimani anglatadi?',  # 535
    'Tashilayotgan yuk DYHX xizmatining ruxsatisiz yuk avtomobillarining oldi va orqa nuqtasidan qancha eng katta uzunlikda chiqib turishi mumkin?',  # 544
    'DYHX xizmatining ruxsatisiz transport vositasining yuk bilan yoki yuksiz yo‘l sathidan qanday eng yuqori o‘lchamdagi balandlik bilan harakatlanishiga yo‘l qo‘yiladi?',  # 554
    'Tormoz yo‘li deb nimaga aytiladi?',  # 553
    "Avtomobilning taniqlik belgisi bo'lganda, yo'lning mazkur qismida qanday yuqori tezlik bilan harakatlanishiga ruxsat etiladi?",  # 562
    "Bunday yo'l belgisi o'rnatilgan yo'l qismlarida mototsikllarga qanday yuqori tezlik bilan harakatlanishga ruxsat etiladi?",  # 571
    'Shunday yo‘l belgisi bilan belgilangan yo‘l qismlarida shaharlararo bo‘lmagan avtobuslarning qanday yuqori tezlik bilan harakatlanishiga ruxsat etiladi?',  # 581
    'DYHXX xizmati ruxsatisiz transport vositasining yuk bilan yoki yuksiz holda harakatlanishiga qanday yuqori maksimal kenglikda yo‘l qo‘yiladi?',  # 674
    'Transport vositalarining temir yo‘l kesishmasiga qanchadan kam masofa qolganda to‘xtab turishlari ta’qiqlanadi?',  # 702
    'Agar pnevmatik uzatmaning zichligi buzilib, kompressor ishlamay turganda boshqaruv asboblarining erkin holatida havo bosimining 30 daqiqada qancha Mpa ga pasayishiga sabab bo‘lsa, tormoz tizimi nosoz hisoblanadi?',  # 714
    'Egiluvchan ulagichda shatakka olganda transport vositalari orasidagi masofa qanday bo‘lishi kerak?',  # 753
    'Sekin yurar transport vositalarining temir yo‘l kesishmasi orqali harakatlanishiga faqat temir yo‘l distansiyasi boshlig‘ining ruxsati bilan harakat tezligi quyidagidan kam bo‘lganda yo‘l qo‘yiladi:',  # 768
    "Bunday yo'l belgisi bilan belgilangan yo'l qismlarida shaharlararo qatnaydigan avtobuslarning qanday eng yuqori tezlikda harakatlanishiga ruxsat etiladi?",  # 772
    'Uzunasiga ketgan sidirg‘a chizig‘i bilan to‘xtagan transport vositalari o‘rtasidagi masofa quyidagidan kam bo‘lgan joylarda transport vositalarining to‘xtashi va to‘xtab turishi taqiqlanadi:',  # 292
    'Kesishma orqali harakatlanish hollarida haydovchi “To‘xtash chizig‘i”, 2.5 “To‘xtamasdan harakatlanish taqiqlangan” yo‘l belgisi yoki svetofor bo‘lmaganda, o‘tib ketayotgan poyezdni o‘tkazib yuborishga qoida bo‘yicha shlagbaumgacha kamida qancha masofa qolganda to‘xtash kerak?',  # 788
    'Og‘ir vaznli va katta o‘lchamli yuklarni tashiyotgan transport vositalarining aholi punktlaridan tashqarida qanday tezlik bilan harakatlanishiga ruxsat etiladi?',  # 790
    'Aholi punktlarida “Avariya sababli to‘xtash” belgisi transport vositasidan (yon kajavasiz mototsikldan tashqari) kamida qanday masofada qo‘yilishi kerak?',  # 831
    'Ikkinchi daraja ta’mirlash yo‘li bilan tiklangan shinalarni M1 toifadagi avtotransport vositalariga o‘rnatishga ruxsat etiladimi?',  # 844
    'Yengil avtomobilning oldingi o‘rindig‘ida bolalarni ushlab turuvchi maxsus qurilma o‘rnatilmagan bo‘lsa, ularni tashish qaysi yoshdan ruxsat etiladi?',  # 880
    'Egiluvchan ulagichda shatakka olinganda qanday yuqori tezlik bilan harakatlanishga ruxsat etilgan?',  # 890
    'Qattiq ulagichda shatakka olishda transport vositalari orasidagi masofa qancha bo‘lganda harakatlanishi mumkin?',  # 1464
    '108 km/s tezlikda harakatlanayotgan transport vositasi 1 soniyada qancha masofani bosib o‘tadi?',  # 940
    '72 km/soat tezlikda harakatlanayotgan transport vositasi 1 sekundda qancha masofani bosib o‘tadi?',  # 943
    '«Quvib o‘tish» atamasi nimani bildiradi?',  # 735
    '90 km/soat tezlikda harakatlanayotgan transport vositasi 1 soniyada qancha masofani bosib o‘tadi?',  # 982
)

PART_2 = (
    'To‘xtab turish tormoz tizimi N toifadagi avtotransport vositalarini aslahalangan holatda qanday qiyalikda harakatsiz holatda ushlab tura olmasa foydalanish taqiqlanadi?',  # 1019
    'Arterial qon ketish alomatlarini ko‘rsating:',  # 1051
    'Venoz qon ketish alomatlarini ko‘rsating:',  # 1056
    'Yo‘l harakati qoidalariga ko‘ra yo‘l belgilari nechta guruhga bo‘linadi?',  # 1073
    'Aholi punktlaridan tashqarida tirkamali yuk avtomobillari qanday yuqori tezlik bilan harakatlanishi mumkin?',  # 1072
    'M3 toifadagi avtotransport vositalarining boshqaruv qurilmasidagi qanday eng katta lyuft yig‘indisiga yo‘l quyiladi:',  # 941
    'Haydovchining o‘rtacha reaksiya vaqti deb qabul qilingan:',  # 1076
    'Turar joy dahalarida qanday eng katta tezlikda harakatlanishga ruxsat etiladi?',  # 1086
    'M2 toifadagi avtotransport vositalarining boshqaruv qurilmasidagi qanday eng katta lyuft yig‘indisiga yo‘l quyiladi:',  # 1085
    'Haydovchi o‘zidan oldinda harakatlanayotgan transport vositasi bilan qancha oraliq masofa saqlab harakatlanishi kerak?',  # 1149
    '108 km/s tezlikda harakatlanayotgan transport vositasi 1 soniyada qancha masofani bosib o‘tadi?',  # 940
    'Mexanik transport vositalarini shatakka olishda egiluvchan ulagichga kamida nechta ogohlantiruvchi qurilma o‘rnatiladi?',  # 1167
    'Ushbu yo‘l nechta qatnov qismiga ega?',  # 1115
    'N1 toifadagi avtotransport vositalarining boshqaruv qurilmasidagi qanday eng katta lyuft yig‘indisiga yo‘l qo‘yiladi?',  # 1118
    'Yengil avtomobilning tom qismiga o‘rnatilgan yukxonasidagi yukning balandligi (maxsus moslamalar bilan mustahkamlangan holda velosipedlarni tashish bundan mustasno) necha metrdan oshmasligi kerak?',  # 248
    'Odam tashish uchun mo‘ljallangan yuk avtomobili yukxonasiga o‘rnatilgan o‘rindiqlar, yukxona pastki qismidan qancha balandlikda mahkamlangan bo‘lishi kerak?',  # 262
    'Kesishayotgan qatnov qismi chetiga qanchadan kam masofa qolganda to‘xtash taqiqlanadi?',  # 655
    'Transport vositalarining qayrilib olish joylarida va unga yetmasdan yoki o‘tib qanchadan kam masofada to‘xtashi taqiqlanadi?',  # 551
    'Odam tashish uchun mo‘ljallangan yuk avtomobili yukxonasi bortining balandligi:',  # 212
    'Tegishli yo‘l belgilari o‘rnatilgan maktab va maktabgacha ta’lim tashkilotlariga yetmasdan va o‘tib ketib 300 metrdan kam masofada qanday eng yuqori tezlikda harakatlanishga ruxsat etiladi?',  # 514
    'Yengil avtomobilning tom qismiga o‘rnatilgan yukxonasida yuk tashishda, yukning uzunligi avtomobilning gabaritidan necha metrdan oshmasa tashishga yo‘l qo‘yiladi?',  # 625
    'Piyodalar o‘tish joyiga qancha masofa yetmasdan to‘xtash va to‘xtab turishga ruxsat beriladi?',  # 654
    'Bekat maydonchalaridan harakatlanish yo‘nalishi bo‘ylab qanchadan kam masofada (yetmasdan va o‘tib ketib) to‘xtash va to‘xtab turish taqiqlanadi?',  # 442
    'Qoidalarga ko‘ra shatakka olish vaqtida bir-biriga ulangan mexanik transport vositalari tarkibining qanday umumiy uzunligiga yo‘l qo‘yiladi?',  # 313
    'Velosipedlarda yuk tashilganda gabaritidan bo‘yiga va eniga qanchadan ortiq chiqib tursa, yuk tashish taqiqlanadi?',  # 1231
    'Qoidalarda nechta asosiy tushuncha va atamalardan foydalaniladi?',  # 1262
    'Ushbu belgi aholi punktlarida xavfli yo‘l qismi boshlanishidan qancha masofada oldin o‘rnatiladi?',  # 1280
    'Velosiped yo‘lkasi bilan kesishuvga qanchadan kam masofa qolganda to‘xtash taqiqlanadi?',  # 1299
    'Ushbu vaziyatda haydovchilar birinchi temir yo‘l iziga eng kamida necha metr qolganda to‘xtashlari kerak?',  # 1302
)
