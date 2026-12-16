"""Ma'lumotnomalarni to'ldirish: mashhur markalar va modellar, qism kategoriyalari, bayram kunlari.

    python manage.py seed_reference
    python manage.py seed_reference --only holidays --year 2027

Qayta ishga tushirish xavfsiz (idempotent): mavjud yozuvlar o'zgartirilmaydi, faqat yetishmaganlari qo'shiladi.
Admin keyin tahrirlagan nomlar ustidan yozilmaydi.
"""

import datetime as dt

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Category
from apps.core.models import Holiday
from apps.vehicles.models import Make, VehicleModel, VehicleType

# Marka → {avtomobil turi kodi: [modellar]}. Bo'sh ro'yxat — marka shu turga tegishli, modellar keyin qo'shiladi.
# Faqat keng tanilgan model nomlari; ishlab chiqarilgan yillar ataylab yozilmagan.
MAKES = {
    # --- Yengil avtomobillar ---
    "Toyota": {"car": ["Camry", "Corolla", "RAV4", "Land Cruiser 200", "Land Cruiser 300", "Land Cruiser Prado",
                       "Highlander", "Hilux", "Fortuner", "Sequoia", "Tundra", "Avalon", "Sienna", "Alphard",
                       "C-HR", "Yaris"],
               "bus": ["Coaster", "HiAce"]},
    "Lexus": {"car": ["LX", "GX", "RX", "ES", "LS", "NX", "IS"]},
    "Hyundai": {"car": ["Sonata", "Elantra", "Tucson", "Santa Fe", "Palisade", "Accent", "Creta", "Staria",
                        "Grandeur"],
                "bus": ["County", "Universe"], "truck": ["HD78", "Mighty"], "special": []},
    "Kia": {"car": ["K5", "Optima", "Sportage", "Sorento", "Carnival", "Cerato", "K8", "Seltos", "Telluride",
                    "Mohave"]},
    "Genesis": {"car": ["G70", "G80", "G90", "GV70", "GV80"]},
    "BYD": {"car": ["Song Plus", "Han", "Tang", "Seal", "Qin Plus", "Atto 3", "Dolphin", "Chazor"]},
    "Chery": {"car": ["Tiggo 4 Pro", "Tiggo 7 Pro", "Tiggo 8 Pro", "Arrizo 8"]},
    "Haval": {"car": ["H6", "Jolion", "Dargo", "F7", "H9"]},
    "Geely": {"car": ["Monjaro", "Coolray", "Atlas", "Tugella", "Emgrand", "Okavango"]},
    "Changan": {"car": ["CS35 Plus", "CS55 Plus", "CS75 Plus", "UNI-K", "UNI-V", "Eado"]},
    "Mercedes-Benz": {"car": ["C-Class", "E-Class", "S-Class", "G-Class", "GLC", "GLE", "GLS", "ML", "V-Class"],
                      "truck": ["Actros", "Axor", "Atego", "Arocs"],
                      "bus": ["Sprinter", "Tourismo", "Travego"]},
    "BMW": {"car": ["3 Series", "5 Series", "7 Series", "X3", "X5", "X6", "X7"]},
    "Audi": {"car": ["A4", "A6", "A8", "Q5", "Q7", "Q8"]},
    "Volkswagen": {"car": ["Passat", "Jetta", "Golf", "Polo", "Tiguan", "Touareg", "ID.4", "ID.6"],
                   "bus": ["Crafter", "Transporter"]},
    "Nissan": {"car": ["Patrol", "X-Trail", "Qashqai", "Teana", "Altima", "Pathfinder", "Murano", "Juke"]},
    "Infiniti": {"car": ["QX50", "QX60", "QX80", "Q50"]},
    "Honda": {"car": ["Accord", "Civic", "CR-V", "Pilot", "HR-V", "Odyssey"]},
    "Mitsubishi": {"car": ["Pajero", "Pajero Sport", "Outlander", "L200", "ASX", "Lancer", "Eclipse Cross"]},
    "Mazda": {"car": ["Mazda3", "Mazda6", "CX-5", "CX-9", "CX-30"]},
    "Subaru": {"car": ["Forester", "Outback", "XV", "Legacy", "Impreza"]},
    "Land Rover": {"car": ["Range Rover", "Range Rover Sport", "Range Rover Velar", "Range Rover Evoque",
                           "Discovery", "Defender"]},
    "Porsche": {"car": ["Cayenne", "Macan", "Panamera", "911", "Taycan"]},
    "Ford": {"car": ["Explorer", "Expedition", "F-150", "Mustang", "Ranger", "Edge", "Focus"],
             "bus": ["Transit"]},
    "Chevrolet": {"car": ["Tahoe", "Malibu", "Traverse", "Equinox", "Captiva", "Tracker", "Onix", "Cobalt",
                          "Gentra", "Lacetti", "Nexia", "Spark", "Damas", "Cruze"]},
    "Cadillac": {"car": ["Escalade", "XT5", "XT6"]},
    "GMC": {"car": ["Yukon", "Sierra"]},
    "Lincoln": {"car": ["Navigator", "Aviator"]},
    "Tesla": {"car": ["Model 3", "Model Y", "Model S", "Model X"]},
    "Li Auto": {"car": ["L6", "L7", "L8", "L9"]},
    "Zeekr": {"car": ["001", "007", "009", "X"]},
    "Voyah": {"car": ["Free", "Dreamer"]},
    "JAC": {"car": ["J7", "JS4"], "truck": []},
    "Hongqi": {"car": ["H5", "H9", "HS5", "HS7", "E-HS9"]},
    "Tank": {"car": ["300", "500"]},
    "Jetour": {"car": ["X70", "X90", "Dashing", "T2"]},
    "Exeed": {"car": ["TXL", "VX", "LX", "RX"]},
    "Volvo": {"car": ["XC40", "XC60", "XC90", "S60", "S90"], "truck": ["FH", "FM", "FMX"], "bus": [],
              "special": []},
    "Skoda": {"car": ["Octavia", "Superb", "Kodiaq", "Karoq", "Rapid"]},
    "Renault": {"car": ["Duster", "Logan", "Sandero", "Arkana", "Kaptur"]},
    "Peugeot": {"car": ["301", "308", "408", "508", "3008", "5008"]},
    "Jeep": {"car": ["Grand Cherokee", "Wrangler", "Cherokee", "Compass"]},
    "Dodge": {"car": ["Durango", "Charger", "Challenger"]},
    "RAM": {"car": ["1500"]},
    "Dongfeng": {"car": [], "truck": []},
    # --- Yuk avtomobillari ---
    "MAN": {"truck": ["TGS", "TGX", "TGM", "TGL"], "bus": ["Lion's Coach"]},
    "Scania": {"truck": ["R-series", "S-series", "G-series", "P-series"], "bus": []},
    "DAF": {"truck": ["XF", "CF", "LF"]},
    "Iveco": {"truck": ["Stralis", "S-Way", "Trakker", "Eurocargo", "Daily"]},
    "Isuzu": {"truck": ["NPR", "NQR", "Elf", "Forward", "Giga"], "bus": []},
    "Hino": {"truck": ["300", "500", "700"]},
    "Sinotruk HOWO": {"truck": ["A7", "T5G", "T7H"]},
    "Shacman": {"truck": ["X3000", "F3000", "H3000", "X6000"]},
    "FAW": {"truck": ["J6", "J7"]},
    "Foton": {"truck": ["Auman", "Aumark", "Ollin"]},
    "Kamaz": {"truck": ["5490", "65115", "6520", "43118"]},
    "MAZ": {"truck": ["5440", "6430"]},
    "GAZ": {"truck": ["GAZelle Next", "GAZon Next"]},
    # --- Avtobuslar ---
    "Yutong": {"bus": []},
    "Higer": {"bus": []},
    "King Long": {"bus": []},
    "Golden Dragon": {"bus": []},
    # --- Maxsus texnika ---
    "Caterpillar": {"special": ["320", "330", "950", "966"]},
    "Komatsu": {"special": ["PC200", "PC300"]},
    "JCB": {"special": ["3CX", "4CX"]},
    "Hitachi": {"special": ["ZX200", "ZX330"]},
    "Doosan": {"special": []},
    "XCMG": {"special": []},
    "Liugong": {"special": []},
    "SDLG": {"special": []},
    "Shantui": {"special": ["SD16", "SD22"]},
    "Sany": {"special": []},
    "Zoomlion": {"special": []},
    "Liebherr": {"special": []},
    "John Deere": {"special": []},
    "Case": {"special": []},
    "New Holland": {"special": []},
}

# (slug, uz, uz-cyrl, ru, en)
CATEGORIES = [
    ("engine", "Dvigatel", "Двигатель", "Двигатель", "Engine"),
    ("transmission", "Transmissiya", "Трансмиссия", "Трансмиссия", "Transmission"),
    ("suspension", "Osma (podveska)", "Осма (подвеска)", "Подвеска", "Suspension"),
    ("brakes", "Tormoz tizimi", "Тормоз тизими", "Тормозная система", "Brakes"),
    ("steering", "Rul boshqaruvi", "Руль бошқаруви", "Рулевое управление", "Steering"),
    ("electrical", "Elektr jihozlari", "Электр жиҳозлари", "Электрооборудование", "Electrical"),
    ("cooling", "Sovutish tizimi", "Совутиш тизими", "Система охлаждения", "Cooling"),
    ("fuel-system", "Yonilg‘i tizimi", "Ёнилғи тизими", "Топливная система", "Fuel system"),
    ("exhaust", "Chiqarish tizimi", "Чиқариш тизими", "Выхлопная система", "Exhaust"),
    ("body", "Kuzov", "Кузов", "Кузов", "Body"),
    ("lighting", "Yoritish (faralar)", "Ёритиш (фаралар)", "Освещение (фары)", "Lighting"),
    ("filters", "Filtrlar", "Фильтрлар", "Фильтры", "Filters"),
    ("interior", "Salon", "Салон", "Салон", "Interior"),
    ("climate", "Konditsioner va isitish", "Кондиционер ва иситиш", "Климат и кондиционер", "Climate / AC"),
    ("wheels", "G‘ildiraklar va disklar", "Ғилдираклар ва дисклар", "Колёса и диски", "Wheels"),
]

# O'zbekiston Mehnat kodeksidagi sanasi o'zgarmas bayramlar: (oy, kun, uz, uz-cyrl, ru, en).
# Ramazon va Qurbon hayit sanalari har yili e'lon qilinadi — admin qo'lda qo'shadi.
HOLIDAYS = [
    (1, 1, "Yangi yil", "Янги йил", "Новый год", "New Year's Day"),
    (3, 8, "Xalqaro xotin-qizlar kuni", "Халқаро хотин-қизлар куни", "Международный женский день",
     "International Women's Day"),
    (3, 21, "Navro‘z bayrami", "Наврўз байрами", "Праздник Навруз", "Navruz"),
    (5, 9, "Xotira va qadrlash kuni", "Хотира ва қадрлаш куни", "День памяти и почестей",
     "Day of Remembrance and Honour"),
    (9, 1, "Mustaqillik kuni", "Мустақиллик куни", "День независимости", "Independence Day"),
    (10, 1, "O‘qituvchi va murabbiylar kuni", "Ўқитувчи ва мураббийлар куни", "День учителя и наставника",
     "Teachers' and Mentors' Day"),
    (12, 8, "Konstitutsiya kuni", "Конституция куни", "День Конституции", "Constitution Day"),
]

# Avvalgi versiyalardagi imlo xatolari (o'zbek kirill): bazada eski qiymat turgan bo'lsa tuzatiladi.
# Admin o'zgartirgan nomlarga tegilmaydi — faqat aynan eski xato qiymat almashtiriladi.
CYRILLIC_FIXES = {
    "category": {"engine": ("Двигател", "Двигатель"), "steering": ("Рул бошқаруви", "Руль бошқаруви")},
    "vehicle_type": {"car": ("Енгил автомобил", "Енгил автомобиль")},
}

SECTIONS = ("makes", "categories", "holidays")
MIN_YEAR, MAX_YEAR = 2000, 2100


class Command(BaseCommand):
    help = "Markalar va modellar, qism kategoriyalari va bayram kunlarini qo'shadi (qayta ishga tushirish xavfsiz)."

    def add_arguments(self, parser):
        parser.add_argument("--only", choices=SECTIONS, action="append", help="faqat shu bo'lim (bir necha marta)")
        parser.add_argument(
            "--year", type=int, action="append",
            help="bayramlar yili (standart: joriy va keyingi yil). Har yili dekabrda Celery beat keyingi yilni "
                 "o'zi qo'shadi (seed_next_year_holidays)",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        sections = options["only"] or SECTIONS
        if "makes" in sections:
            self.seed_makes()
        if "categories" in sections:
            self.seed_categories()
        if "holidays" in sections:
            this_year = timezone.localdate().year
            years = options["year"] or [this_year, this_year + 1]
            bad = [y for y in years if not MIN_YEAR <= y <= MAX_YEAR]
            if bad:
                raise CommandError(f"Noto'g'ri yil: {bad[0]} (ruxsat: {MIN_YEAR}–{MAX_YEAR}).")
            self.seed_holidays(years)
        self.fix_spelling()

    def seed_makes(self):
        types = {t.code: t for t in VehicleType.objects.all()}
        makes_created = models_created = 0
        for make_name, by_type in MAKES.items():
            make = Make.objects.filter(name__iexact=make_name).first()
            if make is None:
                make = Make.objects.create(name=make_name)
                makes_created += 1
            for type_code, model_names in by_type.items():
                vehicle_type = types.get(type_code)
                if vehicle_type is None:
                    self.stderr.write(f"Avtomobil turi topilmadi: {type_code}")
                    continue
                make.vehicle_types.add(vehicle_type)
                for model_name in model_names:
                    if make.models.filter(name__iexact=model_name).exists():
                        continue
                    VehicleModel.objects.create(make=make, name=model_name, vehicle_type=vehicle_type)
                    models_created += 1
        self.stdout.write(
            self.style.SUCCESS(f"Markalar: +{makes_created} (jami {Make.objects.count()}), "
                               f"modellar: +{models_created} (jami {VehicleModel.objects.count()})")
        )

    def seed_categories(self):
        created = 0
        for index, (slug, uz, cyrl, ru, en) in enumerate(CATEGORIES, 1):
            _obj, was_created = Category.objects.get_or_create(
                slug=slug,
                defaults=dict(
                    name=uz, name_uz=uz, name_uz_cyrl=cyrl, name_ru=ru, name_en=en, sort_order=index * 10
                ),
            )
            created += was_created
        self.stdout.write(self.style.SUCCESS(f"Kategoriyalar: +{created} (jami {Category.objects.count()})"))

    def fix_spelling(self):
        fixed = 0
        for slug, (old, new) in CYRILLIC_FIXES["category"].items():
            fixed += Category.objects.filter(slug=slug, name_uz_cyrl=old).update(name_uz_cyrl=new)
        for code, (old, new) in CYRILLIC_FIXES["vehicle_type"].items():
            fixed += VehicleType.objects.filter(code=code, name_uz_cyrl=old).update(name_uz_cyrl=new)
        if fixed:
            self.stdout.write(self.style.SUCCESS(f"Imlo tuzatildi: {fixed} ta nom"))

    def seed_holidays(self, years):
        created = 0
        for year in sorted(set(years)):
            for month, day, uz, cyrl, ru, en in HOLIDAYS:
                _obj, was_created = Holiday.objects.get_or_create(
                    date=dt.date(year, month, day),
                    defaults=dict(name=uz, name_uz=uz, name_uz_cyrl=cyrl, name_ru=ru, name_en=en),
                )
                created += was_created
        self.stdout.write(self.style.SUCCESS(f"Bayramlar ({', '.join(map(str, sorted(set(years))))}): +{created}"))
        self.stdout.write(
            self.style.WARNING(
                "DIQQAT: Ramazon hayit va Qurbon hayit sanalari (har yili e'lon qilinadi), hukumat qarori bilan "
                "ko'chiriladigan dam olish kunlari va qo'shimcha bayram kunlarini admin panelda "
                "(Bayram kunlari bo'limi) qo'lda qo'shing."
            )
        )
