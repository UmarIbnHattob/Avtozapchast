"""Oferta va maxfiylik siyosati sahifalarining qoralama matnlari (4 tilda).

⚠️ Matnlar qoralama: huquqshunos tekshiruvidan o'tishi kerak (docs/06-huquqiy-va-moliyaviy.md).
Sahifalarda "qoralama" belgisi yoqilgan holda yaratiladi. Mavjud sahifalar `--force` berilmasa o'zgartirilmaydi.
Saqlash muddatlari `BusinessSettings.photo_retention_days` dan olinadi (`{photo_days}`, `{stale_days}`).
"""

from django.core.management.base import BaseCommand

from apps.core.models import BusinessSettings
from apps.notifications.tasks import STALE_INQUIRY_MULTIPLIER
from apps.pages.models import Page

PRIVACY = {
    "uz": (
        "Maxfiylik siyosati",
        """## Umumiy qoidalar

autozapchast.uz sayti (keyingi o'rinlarda — Sayt) buyurtmani bajarish uchun zarur bo'lgan eng kam shaxsiy ma'lumotlarni yig'adi. Ma'lumotlar O'zbekiston Respublikasining "Shaxsga doir ma'lumotlar to'g'risida"gi Qonuniga muvofiq qayta ishlanadi.

## Qaysi ma'lumotlarni yig'amiz

- telefon raqami — siz bilan bog'lanish va buyurtma holatini xabar qilish uchun;
- ism — murojaat qilish uchun;
- viloyat, tuman va yetkazish manzili — qismni yetkazib berish uchun;
- avtomobil ma'lumoti (VIN yoki kuzov raqami, marka, model, yil) — to'g'ri qismni topish uchun;
- Telegram ID — agar Telegram orqali kirsangiz yoki xabarlarni Telegramda olishni tanlasangiz;
- Telegram yoki Instagram foydalanuvchi nomi — agar biz bilan o'sha yerda yozishsangiz;
- mijoz turi va ustaxona nomi — ustaxonalar uchun (kelishilgan chegirma uchun).

Biometrik va genetik ma'lumotlar yig'ilmaydi.

## Rasmlar

Texpasport va eski qism rasmlarini yuklash ixtiyoriy. Rasmlarni faqat menejer ko'radi, ular ochiq havola orqali berilmaydi.

## Qancha muddat saqlanadi

- rasmlar — so'rov yoki buyurtma yopilgandan keyin {photo_days} kun o'tgach avtomatik o'chiriladi; javobsiz qolgan (yopilmagan) so'rov rasmlari — oxirgi o'zgarishdan {stale_days} kun o'tgach;
- telefon, ism, manzil va buyurtmalar tarixi — xizmatdan foydalanayotganingiz davomida saqlanadi. Siz istalgan vaqtda ularni o'chirishni so'rashingiz mumkin (qonun bo'yicha saqlanishi shart bo'lgan to'lov yozuvlari bundan mustasno);
- saytga kirish kodlari va havolalari — bir kundan keyin o'chiriladi.

## Garaj

Ro'yxatdan o'tmagan foydalanuvchining garaji (avtomobillar ro'yxati) faqat uning brauzerida saqlanadi va serverga yuborilmaydi. Saytga kirgan foydalanuvchining garaji hisobiga bog'lanadi.

## Ma'lumotlardan foydalanish

Ma'lumotlar faqat so'rovni ko'rib chiqish, buyurtmani bajarish, yetkazish va siz bilan bog'lanish uchun ishlatiladi. Ular reklama maqsadida uchinchi shaxslarga berilmaydi. Yetkazish uchun haydovchi yoki kuryerga faqat ism, telefon va manzil beriladi.

## Saqlash joyi

Sayt serveri O'zbekistondan tashqarida joylashgan.

## Sizning huquqlaringiz

Siz o'zingiz haqingizdagi ma'lumotlarni ko'rish, tuzatish yoki o'chirishni so'rashingiz mumkin. Buning uchun "Aloqa" sahifasidagi telefon yoki Telegram orqali murojaat qiling.

## Rozilik

So'rov yuborish yoki saytga kirishda "roziman" belgisini qo'yib, Telegram botda so'rovni tasdiqlab yoki saytga kirish uchun telefon raqamingizni ulashib, siz ushbu siyosatga muvofiq ma'lumotlaringiz qayta ishlanishiga rozilik bildirasiz.""",
    ),
    "uz_cyrl": (
        "Махфийлик сиёсати",
        """## Умумий қоидалар

autozapchast.uz сайти (кейинги ўринларда — Сайт) буюртмани бажариш учун зарур бўлган энг кам шахсий маълумотларни йиғади. Маълумотлар Ўзбекистон Республикасининг "Шахсга доир маълумотлар тўғрисида"ги Қонунига мувофиқ қайта ишланади.

## Қайси маълумотларни йиғамиз

- телефон рақами — сиз билан боғланиш ва буюртма ҳолатини хабар қилиш учун;
- исм — мурожаат қилиш учун;
- вилоят, туман ва етказиш манзили — қисмни етказиб бериш учун;
- автомобиль маълумоти (VIN ёки кузов рақами, марка, модель, йил) — тўғри қисмни топиш учун;
- Telegram ID — агар Telegram орқали кирсангиз ёки хабарларни Telegramда олишни танласангиз;
- Telegram ёки Instagram фойдаланувчи номи — агар биз билан ўша ерда ёзишсангиз;
- мижоз тури ва устахона номи — устахоналар учун (келишилган чегирма учун).

Биометрик ва генетик маълумотлар йиғилмайди.

## Расмлар

Техпаспорт ва эски қисм расмларини юклаш ихтиёрий. Расмларни фақат менежер кўради, улар очиқ ҳавола орқали берилмайди.

## Қанча муддат сақланади

- расмлар — сўров ёки буюртма ёпилгандан кейин {photo_days} кун ўтгач автоматик ўчирилади; жавобсиз қолган (ёпилмаган) сўров расмлари — охирги ўзгаришдан {stale_days} кун ўтгач;
- телефон, исм, манзил ва буюртмалар тарихи — хизматдан фойдаланаётганингиз давомида сақланади. Сиз исталган вақтда уларни ўчиришни сўрашингиз мумкин (қонун бўйича сақланиши шарт бўлган тўлов ёзувлари бундан мустасно);
- сайтга кириш кодлари ва ҳаволалари — бир кундан кейин ўчирилади.

## Гараж

Рўйхатдан ўтмаган фойдаланувчининг гаражи (автомобиллар рўйхати) фақат унинг браузерида сақланади ва серверга юборилмайди. Сайтга кирган фойдаланувчининг гаражи ҳисобига боғланади.

## Маълумотлардан фойдаланиш

Маълумотлар фақат сўровни кўриб чиқиш, буюртмани бажариш, етказиш ва сиз билан боғланиш учун ишлатилади. Улар реклама мақсадида учинчи шахсларга берилмайди. Етказиш учун ҳайдовчи ёки курьерга фақат исм, телефон ва манзил берилади.

## Сақлаш жойи

Сайт сервери Ўзбекистондан ташқарида жойлашган.

## Сизнинг ҳуқуқларингиз

Сиз ўзингиз ҳақингиздаги маълумотларни кўриш, тузатиш ёки ўчиришни сўрашингиз мумкин. Бунинг учун "Алоқа" саҳифасидаги телефон ёки Telegram орқали мурожаат қилинг.

## Розилик

Сўров юбориш ёки сайтга киришда "розиман" белгисини қўйиб, Telegram ботда сўровни тасдиқлаб ёки сайтга кириш учун телефон рақамингизни улашиб, сиз ушбу сиёсатга мувофиқ маълумотларингиз қайта ишланишига розилик билдирасиз.""",
    ),
    "ru": (
        "Политика конфиденциальности",
        """## Общие положения

Сайт autozapchast.uz (далее — Сайт) собирает минимум персональных данных, необходимых для выполнения заказа. Данные обрабатываются в соответствии с Законом Республики Узбекистан «О персональных данных».

## Какие данные мы собираем

- номер телефона — чтобы связаться с вами и сообщать о статусе заказа;
- имя — чтобы обращаться к вам;
- область, район и адрес доставки — чтобы доставить запчасть;
- данные автомобиля (VIN или номер кузова, марка, модель, год) — чтобы подобрать правильную деталь;
- Telegram ID — если вы входите через Telegram или выбрали уведомления в Telegram;
- имя пользователя в Telegram или Instagram — если вы пишете нам там;
- тип клиента и название автосервиса — для автосервисов (для согласованной скидки).

Биометрические и генетические данные не собираются.

## Фотографии

Загрузка фото техпаспорта и старой детали необязательна. Фото видит только менеджер, они не доступны по открытой ссылке.

## Сколько хранятся данные

- фотографии — автоматически удаляются через {photo_days} дн. после закрытия запроса или заказа; фото запросов, оставшихся без движения (не закрытых), — через {stale_days} дн. после последнего изменения;
- телефон, имя, адрес и история заказов — хранятся, пока вы пользуетесь сервисом. Вы можете в любое время попросить удалить их (кроме платёжных записей, которые мы обязаны хранить по закону);
- коды и ссылки для входа на сайт — удаляются через сутки.

## Гараж

Гараж (список автомобилей) незарегистрированного пользователя хранится только в его браузере и не отправляется на сервер. У вошедшего пользователя гараж привязан к его аккаунту.

## Использование данных

Данные используются только для обработки запроса, выполнения заказа, доставки и связи с вами. Они не передаются третьим лицам в рекламных целях. Водителю или курьеру для доставки передаются только имя, телефон и адрес.

## Место хранения

Сервер сайта находится за пределами Узбекистана.

## Ваши права

Вы можете запросить просмотр, исправление или удаление своих данных. Для этого свяжитесь с нами по телефону или в Telegram, указанным на странице «Контакты».

## Согласие

Отмечая «согласен» при отправке запроса или входе на сайт, подтверждая запрос в Telegram-боте или делясь номером телефона для входа на сайт, вы даёте согласие на обработку своих данных в соответствии с этой политикой.""",
    ),
    "en": (
        "Privacy policy",
        """## General provisions

The autozapchast.uz website (the Website) collects the minimum personal data needed to fulfil an order. Data is processed in accordance with the Law of the Republic of Uzbekistan "On Personal Data".

## What data we collect

- phone number — to contact you and notify you about the order status;
- name — to address you;
- region, district and delivery address — to deliver the part;
- vehicle details (VIN or frame number, make, model, year) — to find the right part;
- Telegram ID — if you log in with Telegram or choose to receive messages in Telegram;
- Telegram or Instagram username — if you write to us there;
- customer type and workshop name — for workshops (for an agreed discount).

No biometric or genetic data is collected.

## Photos

Uploading photos of the vehicle registration certificate or the old part is optional. Photos are seen only by the manager and are not available via public links.

## How long data is kept

- photos — deleted automatically {photo_days} days after the request or order is closed; photos of requests left without activity (not closed) — {stale_days} days after the last change;
- phone, name, address and order history — kept while you use the service. You can ask us to delete them at any time (except payment records that we must keep by law);
- website login codes and links — deleted after one day.

## Garage

The garage (list of vehicles) of a user who is not logged in is stored only in their browser and is not sent to the server. For a logged-in user the garage is linked to the account.

## How we use data

Data is used only to process requests, fulfil orders, deliver parts and contact you. It is not passed to third parties for advertising. Only the name, phone and address are given to the driver or courier for delivery.

## Where data is stored

The Website's server is located outside Uzbekistan.

## Your rights

You can ask to see, correct or delete your data. Contact us by phone or Telegram listed on the "Contacts" page.

## Consent

By ticking "I agree" when sending a request or logging in, by confirming a request in our Telegram bot or by sharing your phone number to log in, you consent to the processing of your data under this policy.""",
    ),
}

OFERTA = {
    "uz": (
        "Ommaviy oferta",
        """## Qoralama

Ommaviy oferta matni tayyorlanmoqda. Sotuvchi ma'lumotlari (nomi, STIR, manzil) yuridik shakl aniqlangandan keyin qo'shiladi.

Hozircha buyurtma, oldindan to'lov, yetkazish va qaytarish shartlari "Yetkazish", "To'lov" va "Qaytarish" sahifalarida yozilgan.""",
    ),
    "uz_cyrl": (
        "Оммавий оферта",
        """## Қоралама

Оммавий оферта матни тайёрланмоқда. Сотувчи маълумотлари (номи, СТИР, манзил) юридик шакл аниқлангандан кейин қўшилади.

Ҳозирча буюртма, олдиндан тўлов, етказиш ва қайтариш шартлари "Етказиш", "Тўлов" ва "Қайтариш" саҳифаларида ёзилган.""",
    ),
    "ru": (
        "Публичная оферта",
        """## Черновик

Текст публичной оферты готовится. Реквизиты продавца (наименование, ИНН, адрес) будут добавлены после определения юридической формы.

Пока условия заказа, предоплаты, доставки и возврата описаны на страницах «Доставка», «Оплата» и «Возврат».""",
    ),
    "en": (
        "Public offer",
        """## Draft

The public offer is being prepared. Seller details (name, taxpayer number, address) will be added once the legal form is decided.

Until then, the order, advance payment, delivery and return terms are described on the "Delivery", "Payment" and "Returns" pages.""",
    ),
}

PAGES = {"privacy": PRIVACY, "oferta": OFERTA}


class Command(BaseCommand):
    help = "Oferta va maxfiylik siyosati sahifalarini (qoralama) 4 tilda yaratadi."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Mavjud sahifalar matnini qayta yozish")

    def handle(self, *args, force=False, **options):
        # Muddatlar kodda yozilmaydi — sozlamadan olinadi. Sozlama o'zgarsa: seed_pages --force
        # (yoki admin panelda matnni tahrirlang).
        days = BusinessSettings.get().photo_retention_days
        values = {"photo_days": days, "stale_days": days * STALE_INQUIRY_MULTIPLIER}
        for slug, texts in PAGES.items():
            page = Page.objects.filter(slug=slug).first()
            if page and not force:
                self.stdout.write(f"{slug}: mavjud, o'zgartirilmadi")
                continue
            page = page or Page(slug=slug)
            for lang, (title, body) in texts.items():
                setattr(page, f"title_{lang}", title)
                setattr(page, f"body_{lang}", body.strip().format(**values))
            page.title = texts["uz"][0]
            page.body = texts["uz"][1].strip().format(**values)
            page.is_published = True
            page.is_draft_notice = True
            page.save()
            self.stdout.write(self.style.SUCCESS(f"{slug}: saqlandi"))
