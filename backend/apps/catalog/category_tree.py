"""Qismlar kategoriyalari daraxti (Guruh → Kategoriya → Subkategoriya) — 4 tilda, oddiy so'zlar bilan.

`python manage.py seed_categories` shu ro'yxatni bazaga yozadi (qayta ishga tushirish xavfsiz, slug bo'yicha).

Qoidalar:
- slug — barqaror, faqat ASCII; o'zgartirilmaydi (URL va narx qoidalari shunga bog'liq). Nomini o'zgartirish mumkin.
- Har bir qism daraxtda faqat BITTA joyda turadi. Boshqa yo'l bilan qidirilsa — `keywords` (kalit so'zlar) orqali topiladi.
- `keywords` — sinonimlar, so'zlashuvdagi nomlar va ko'p uchraydigan xato yozilishlar (vergul bilan). Faqat qidiruvda
  ishlatiladi, sarlavha sifatida ko'rsatilmaydi. Format: "o'zbekcha (lotin) | ruscha | inglizcha".
  O'zbek kirill kalit so'zlari lotinchadan avtomatik yasaladi; qidiruv kirill yozuvni baribir lotinga o'giradi.
- O'zbek lotin: o‘ g‘ — U+2018, tutuq ’ — U+2019.
- Ikonka (Lucide nomi) faqat yuqori guruhlarga beriladi — bolalar ota guruh ikonkasini oladi.
"""

from __future__ import annotations

from typing import Iterator, NamedTuple


class Node(NamedTuple):
    slug: str
    uz: str
    uz_cyrl: str
    ru: str
    en: str
    keywords_uz: str
    keywords_ru: str
    keywords_en: str
    icon: str
    children: tuple["Node", ...]


def N(slug: str, uz: str, cyrl: str, ru: str, en: str, kw: str = "", icon: str = "", children=()) -> Node:
    """Qisqa yozuv: kw = "uz kalit so'zlar | ru | en"."""
    parts = [p.strip() for p in kw.split("|")] + ["", "", ""]
    return Node(slug, uz, cyrl, ru, en, parts[0], parts[1], parts[2], icon, tuple(children))


# Eng ko'pi bilan 3 daraja. Tartib (sort_order) ro'yxatdagi o'rniga qarab beriladi: 10, 20, 30...
CATEGORY_TREE: tuple[Node, ...] = (
    # 1 ---------------------------------------------------------------------------------------------
    N("tyres-wheels", "Shinalar va disklar", "Шиналар ва дисклар", "Шины и диски", "Tyres and wheels",
      "balon, ballon, pokrishka, rezina, shina, g‘ildirak, koleso, kolyosa, disk, diska"
      " | резина, баллоны, покрышки, колёса, колеса | tires, tire, tyre, wheels, rims",
      icon="circle-dot", children=(
          N("tyres", "Avtomobil shinalari", "Автомобиль шиналари", "Автомобильные шины", "Car tyres",
            "balon, ballon, pokrishka, rezina, shina, shinalar, balonlar"
            " | резина, баллон, покрышка, покрышки, шина | tires, tire, tyre", children=(
                N("tyres-summer", "Yozgi shinalar", "Ёзги шиналар", "Летние шины", "Summer tyres",
                  "yozgi balon, yozgi rezina, letnyaya rezina | летняя резина, летние баллоны | summer tires"),
                N("tyres-winter", "Qishki shinalar", "Қишки шиналар", "Зимние шины", "Winter tyres",
                  "qishki balon, qishki rezina, shipovka, shipli balon, lipuchka"
                  " | зимняя резина, шипованная резина, липучка | winter tires, studded tires, snow tires"),
                N("tyres-all-season", "Har faslga mos shinalar", "Ҳар фаслга мос шиналар", "Всесезонные шины",
                  "All-season tyres",
                  "vsesezonka, vsesezon balon, hamma faslga | всесезонка, всесезонная резина | all season tires"),
                N("tyres-suv", "Jip va krossover shinalari", "Жип ва кроссовер шиналари",
                  "Шины для внедорожников", "SUV and 4x4 tyres",
                  "jip balon, vnedorojnik balon, AT balon, MT balon, gryazevoy"
                  " | внедорожная резина, грязевая резина, шины для джипа | 4x4 tires, off-road tires, mud tires"),
                N("tyres-truck", "Yuk mashinasi va avtobus shinalari", "Юк машинаси ва автобус шиналари",
                  "Шины для грузовиков и автобусов", "Truck and bus tyres",
                  "gruzovoy balon, fura balon, kamaz balon, avtobus balon"
                  " | грузовая резина, грузовые шины, шины для фуры | truck tires, bus tires, TBR"),
            )),
          N("inner-tubes", "Kameralar (ichki shina)", "Камералар (ички шина)", "Камеры для шин", "Inner tubes",
            "kamera, kamerasi, balon kamerasi | камера, камера для колеса | tube, inner tube"),
          N("rims", "G‘ildirak disklari", "Ғилдирак дисклари", "Колёсные диски", "Wheel rims",
            "disk, diska, disklar, kolesniy disk | диски, колёсные диски, литьё | rims, wheels", children=(
                N("rims-alloy", "Quyma disklar", "Қуйма дисклар", "Литые диски", "Alloy wheels",
                  "lityo, litoy disk, quyma diska, legkosplav, kovanniy | литьё, литые диски, кованые диски"
                  " | alloy rims, mags, forged wheels"),
                N("rims-steel", "Shtampovka (temir) disklar", "Штамповка (темир) дисклар",
                  "Стальные (штампованные) диски", "Steel wheels",
                  "shtampovka, temir diska, temir disk | штамповка, железные диски | steel rims"),
            )),
          N("wheel-bolts-nuts", "G‘ildirak boltlari va gaykalari", "Ғилдирак болтлари ва гайкалари",
            "Колёсные болты и гайки", "Wheel bolts and nuts",
            "bolt, gayka, sekretka, shpilka, g‘ildirak bolti | секретки, шпильки, колёсные гайки"
            " | lug nuts, lug bolts, wheel studs, locking nuts"),
          N("wheel-caps", "Kolpaklar va disk qopqoqlari", "Колпаклар ва диск қопқоқлари", "Колпаки",
            "Hubcaps and centre caps",
            "kolpak, kalpak, disk qopqog‘i | колпаки на колёса, заглушки дисков | wheel covers, center caps"),
          N("spare-wheel", "Zapas g‘ildirak va dokatka", "Запас ғилдирак ва докатка", "Запасное колесо и докатка",
            "Spare wheels", "zapaska, dokatka, zapas balon | запаска, докатка | spare tire, space saver"),
          N("tyre-valves-tpms", "Ventil va bosim datchiklari (TPMS)", "Вентиль ва босим датчиклари (TPMS)",
            "Вентили и датчики давления (TPMS)", "Valves and pressure sensors (TPMS)",
            "nippel, ventil, balon datchigi, davlenie datchigi | ниппель, датчик давления в шинах"
            " | tire pressure sensor, valve stem"),
      )),
    # 2 ---------------------------------------------------------------------------------------------
    N("engine", "Dvigatel", "Двигатель", "Двигатель", "Engine",
      "motor, dvigatel, dvigitel, dvs | мотор, двс | motor", icon="cog", children=(
          N("pistons-rings", "Porshen va halqalar", "Поршень ва ҳалқалар", "Поршни и кольца", "Pistons and rings",
            "porshen, porshin, kolsa, porshen kolsa, porshen halqasi, palets"
            " | поршневые кольца, поршень, палец | piston rings, piston pin"),
          N("conrods-bearings", "Shatun va vkladishlar", "Шатун ва вкладишлар", "Шатуны и вкладыши",
            "Connecting rods and bearings", "shatun, vkladish, vkladishi | вкладыши коренные, шатунные вкладыши"
            " | conrod, crank bearings, main bearings"),
          N("crankshafts", "Tirsakli val", "Тирсакли вал", "Коленчатые валы", "Crankshafts",
            "kolenval, kolenchatiy val | коленвал | crank"),
          N("camshafts", "Taqsimlash vali", "Тақсимлаш вали", "Распределительные валы", "Camshafts",
            "raspredval, raspred val, kulachokli val | распредвал | cam"),
          N("valves-lifters", "Klapanlar va gidrokompensatorlar", "Клапанлар ва гидрокомпенсаторлар",
            "Клапаны и гидрокомпенсаторы", "Valves and lifters",
            "klapan, gidrokompensator, kolpachok, maslosyomniy kolpachok, rokker"
            " | гидрокомпенсаторы, маслосъёмные колпачки, коромысло | hydraulic lifters, valve stem seals, rocker arm"),
          N("cylinder-heads", "Silindrlar kallagi (golovka)", "Цилиндрлар каллаги (головка)",
            "Головки блока цилиндров", "Cylinder heads", "golovka, gbts, kallak, blok golovkasi | ГБЦ, головка | head"),
          N("engine-blocks", "Silindrlar bloki", "Цилиндрлар блоки", "Блоки цилиндров", "Engine blocks",
            "blok, gilza, blok tsilindrov | гильзы, блок | short block, cylinder liner"),
          N("engine-gaskets", "Prokladkalar", "Прокладкалар", "Прокладки двигателя", "Engine gaskets",
            "prokladka, golovka prokladkasi, klapan qopqog‘i prokladkasi, prokladka komplekt"
            " | прокладка ГБЦ, прокладка клапанной крышки, комплект прокладок | head gasket, gasket set"),
          N("oil-seals", "Salniklar", "Сальниклар", "Сальники", "Oil seals",
            "salnik, salniklar | сальник коленвала, сальник распредвала | shaft seal"),
          N("timing", "GRM: remen, zanjir va roliklar", "ГРМ: ремень, занжир ва роликлар", "ГРМ: ремень, цепь и ролики",
            "Timing belts, chains and rollers",
            "grm, remen grm, grm komplekt | ремень ГРМ, цепь ГРМ, комплект ГРМ | timing kit", children=(
                N("timing-belts", "GRM remeni va komplekti", "ГРМ ремени ва комплекти", "Ремни ГРМ и комплекты",
                  "Timing belts and kits", "grm remeni, remen grm | ремень ГРМ | timing belt, cambelt"),
                N("timing-chains", "GRM zanjiri va komplekti", "ГРМ занжири ва комплекти", "Цепи ГРМ и комплекты",
                  "Timing chains and kits", "tsep, sep, zanjir, grm zanjiri, uspokoitel, bashmak"
                  " | цепь ГРМ, успокоитель цепи, башмак | timing chain, chain guide"),
                N("tensioners-rollers", "Roliklar va taranglagichlar", "Роликлар ва таранглагичлар",
                  "Ролики и натяжители", "Rollers and tensioners",
                  "rolik, natyajitel, natyajnoy rolik, obvodnoy rolik | натяжитель, обводной ролик, натяжной ролик"
                  " | idler pulley, tensioner"),
            )),
          N("drive-belts", "Generator va agregat remenlari", "Генератор ва агрегат ременлари", "Приводные ремни",
            "Drive belts", "remen, generator remeni, polikanoviy, ruchey remen, konditsioner remeni"
            " | ремень генератора, поликлиновой ремень, ручейковый | serpentine belt, V-belt, fan belt"),
          N("engine-mounts", "Dvigatel yostiqchalari (podushka)", "Двигатель ёстиқчалари (подушка)",
            "Опоры (подушки) двигателя", "Engine mounts",
            "podushka, podushka dvigatelya, motor podushkasi, opora dvigatelya, dvigatel yostiqchasi"
            " | подушка двигателя, опора двигателя | motor mount"),
          N("turbochargers", "Turbina (turbokompressor)", "Турбина (турбокомпрессор)", "Турбины (турбокомпрессоры)",
            "Turbochargers", "turbina, turbo, turba, kartridj turbini | турбо, картридж турбины | turbo, turbocharger"),
          N("oil-pumps", "Moy nasosi", "Мой насоси", "Масляные насосы", "Oil pumps",
            "maslyaniy nasos, maslonasos, moy nasos | маслонасос | oil pump"),
          N("oil-sumps", "Moy idishi (poddon)", "Мой идиши (поддон)", "Поддоны картера", "Oil sumps (oil pans)",
            "poddon, karter, moy poddoni | поддон, картер | oil pan"),
          N("intake-manifolds", "So‘rish kollektori", "Сўриш коллектори", "Впускные коллекторы", "Intake manifolds",
            "vpusknoy kollektor, kollektor | впуск, коллектор | intake"),
          N("valve-covers", "Klapan qopqog‘i", "Клапан қопқоғи", "Клапанные крышки", "Valve covers",
            "klapanniy kryshka, klapan krishkasi | клапанная крышка | rocker cover"),
          N("pulleys-dampers", "Shkivlar va dempferlar", "Шкивлар ва демпферлар", "Шкивы и демпферы",
            "Pulleys and dampers", "shkiv, dempfer, kolenval shkivi | шкив коленвала | crank pulley, harmonic balancer"),
          N("complete-engines", "Dvigatel yig‘ilgan holda (kontrakt)", "Двигатель йиғилган ҳолда (контракт)",
            "Двигатели в сборе (контрактные)", "Complete engines",
            "kontrakt motor, kontraktniy dvigatel, motor v sbore, motor sborka, butun motor"
            " | контрактный двигатель, двс в сборе, мотор в сборе | engine assembly, used engine, long block"),
      )),
    # 3 ---------------------------------------------------------------------------------------------
    N("ignition", "O‘t oldirish tizimi", "Ўт олдириш тизими", "Система зажигания", "Ignition",
      "zajiganie, o‘t oldirish | зажигание | ignition system", icon="zap", children=(
          N("spark-plugs", "Svechalar (shamlar)", "Свечалар (шамлар)", "Свечи зажигания", "Spark plugs",
            "svecha, svechi, sham, shamlar, svecha zajiganiya, iridiy svecha | свечи, свеча, иридиевые свечи"
            " | plugs, iridium plugs"),
          N("ignition-coils", "O‘t oldirish g‘altaklari (katushka)", "Ўт олдириш ғалтаклари (катушка)",
            "Катушки зажигания", "Ignition coils",
            "katushka, katushka zajiganiya, modul zajiganiya, g‘altak | катушка, модуль зажигания | coil pack"),
          N("glow-plugs", "Cho‘g‘lanish svechalari (dizel)", "Чўғланиш свечалари (дизель)",
            "Свечи накаливания (дизель)", "Glow plugs (diesel)",
            "svecha nakala, nakal svecha, dizel svecha | свечи накала | glow plug"),
          N("ignition-leads", "Yuqori kuchlanish simlari", "Юқори кучланиш симлари", "Высоковольтные провода",
            "Ignition leads", "bronoprovod, vv provod, svecha simi, provod svechi | бронепровода, ВВ провода"
            " | HT leads, spark plug wires"),
          N("distributors", "Trambler", "Трамблёр", "Трамблёры (распределители)", "Distributors",
            "trambler, tramblyor, raspredelitel zajiganiya | трамблер | distributor cap"),
          N("ignition-switches", "O‘t oldirish qulfi (zamok)", "Ўт олдириш қулфи (замок)", "Замки зажигания",
            "Ignition switches", "zamok zajiganiya, kontaktnaya gruppa, kalit qulfi | контактная группа"
            " | ignition lock, ignition barrel"),
      )),
    # 4 ---------------------------------------------------------------------------------------------
    N("fuel-system", "Yoqilg‘i tizimi", "Ёқилғи тизими", "Топливная система", "Fuel system",
      "yonilg‘i, yoqilg‘i, benzin, dizel, toplivo, solyarka | топливо, бензин, дизель, солярка | petrol, gas, diesel",
      icon="fuel", children=(
          N("fuel-pumps", "Yoqilg‘i nasoslari (benzonasos)", "Ёқилғи насослари (бензонасос)",
            "Топливные насосы (бензонасосы)", "Fuel pumps",
            "benzonasos, benzin nasosi, toplivniy nasos, tnvd | бензонасос, ТНВД, насос высокого давления"
            " | high pressure fuel pump, injection pump"),
          N("fuel-injectors", "Forsunkalar (injektor)", "Форсункалар (инжектор)", "Форсунки", "Fuel injectors",
            "forsunka, forsunkalar, injektor, inzhektor, nasos-forsunka | инжектор, насос-форсунка"
            " | injector, nozzle"),
          N("throttle-bodies", "Drossel zaslonkasi", "Дроссель заслонкаси", "Дроссельные заслонки", "Throttle bodies",
            "drossel, zaslonka, drossel zaslonka | дроссель | throttle"),
          N("carburettors", "Karbyurator", "Карбюратор", "Карбюраторы", "Carburettors",
            "karburator, karbyurator, karbirator | карбюратор | carburetor, carb"),
          N("fuel-tanks", "Yoqilg‘i baki va qopqog‘i", "Ёқилғи баки ва қопқоғи", "Топливные баки и крышки",
            "Fuel tanks and caps", "bak, benzobak, bak qopqog‘i, bak krishkasi | бензобак, крышка бака, лючок"
            " | gas tank, filler cap"),
          N("fuel-lines", "Yoqilg‘i shlanglari va quvurlari", "Ёқилғи шланглари ва қувурлари",
            "Топливные шланги и трубки", "Fuel lines", "toplivniy shlang, benzin shlangi, trubka"
            " | топливный шланг, топливная трубка | fuel hose"),
          N("fuel-senders", "Yoqilg‘i sathi datchigi", "Ёқилғи сатҳи датчиги", "Датчики уровня топлива",
            "Fuel level senders", "poplavok, benzin datchigi, datchik urovnya topliva | поплавок"
            " | fuel gauge sender"),
          N("gas-equipment", "Gaz ballon uskunasi (metan, propan)", "Газ баллон ускунаси (метан, пропан)",
            "Газобаллонное оборудование (метан, пропан)", "Gas equipment (CNG/LPG)",
            "gaz, metan, propan, gbo, gaz uskunasi, gazovoe oborudovanie | ГБО, газ, метан, пропан"
            " | CNG, LPG, autogas", children=(
                N("gas-cylinders", "Gaz ballonlari", "Газ баллонлари", "Газовые баллоны", "Gas cylinders",
                  "gaz ballon, metan ballon, propan ballon, gaz balon, metan balon, propan balon"
                  " | баллон метан, баллон пропан, газовый баллон | CNG cylinder, LPG tank"),
                N("gas-reducers", "Reduktorlar (bug‘latgich)", "Редукторлар (буғлатгич)", "Редукторы (испарители)",
                  "Gas reducers (vaporisers)", "reduktor, gaz reduktor, isparitel, metan reduktor"
                  " | газовый редуктор, испаритель | pressure regulator"),
                N("gas-injectors", "Gaz forsunkalari", "Газ форсункалари", "Газовые форсунки", "Gas injectors",
                  "gaz forsunka, gaz rampa, rampa | рампа форсунок | LPG injector rail"),
                N("gas-valves-ecu", "Gaz klapanlari va boshqaruv bloklari", "Газ клапанлари ва бошқарув блоклари",
                  "Клапаны, мультиклапаны и блоки ГБО", "Gas valves, multivalves and ECUs",
                  "multiklapan, ventil, gaz bloki, gaz mozgi, gaz pereklyuchatel, elektroklapan"
                  " | мультиклапан, вентиль, электроклапан, мозги ГБО | multivalve, solenoid valve, LPG ECU"),
            )),
      )),
    # 5 ---------------------------------------------------------------------------------------------
    N("filters", "Filtrlar", "Фильтрлар", "Фильтры", "Filters",
      "filtr, filtri, filter | фильтр | filter", icon="filter", children=(
          N("oil-filters", "Moy filtrlari", "Мой фильтрлари", "Масляные фильтры", "Oil filters",
            "moy filtri, moy filtr, maslyaniy filtr, masla filtr | масляный фильтр | oil filter"),
          N("air-filters", "Havo filtrlari", "Ҳаво фильтрлари", "Воздушные фильтры", "Air filters",
            "havo filtri, havo filtr, vozdushniy filtr, vozdushka | воздушник, воздушный фильтр | engine air filter"),
          N("cabin-filters", "Salon filtrlari", "Салон фильтрлари", "Салонные фильтры", "Cabin filters",
            "salon filtri, salon filtr, konditsioner filtri, salonniy filtr | фильтр кондиционера, угольный фильтр"
            " | pollen filter, AC filter"),
          N("fuel-filters", "Yoqilg‘i filtrlari", "Ёқилғи фильтрлари", "Топливные фильтры", "Fuel filters",
            "benzin filtri, yoqilg‘i filtri, toplivniy filtr, dizel filtr, separator"
            " | сепаратор, фильтр грубой очистки | diesel filter, water separator"),
          N("transmission-filters", "Karobka filtrlari", "Каробка фильтрлари", "Фильтры АКПП и вариатора",
            "Transmission filters", "avtomat karobka filtri, akpp filtr, variator filtri, karobka filtri"
            " | фильтр АКПП, фильтр вариатора | ATF filter, CVT filter"),
          N("gas-filters", "Gaz uskunasi filtrlari", "Газ ускунаси фильтрлари", "Фильтры ГБО", "Gas (CNG/LPG) filters",
            "gaz filtri, metan filtr, propan filtr | фильтр ГБО, фильтр газа | LPG filter"),
          N("service-kits", "Texnik xizmat to‘plamlari", "Техник хизмат тўпламлари", "Комплекты для ТО",
            "Service kits", "TO, texobslujivanie, komplekt TO, filtrlar to‘plami | ТО, комплект ТО"
            " | maintenance kit, filter kit"),
      )),
    # 6 ---------------------------------------------------------------------------------------------
    N("oils-fluids", "Moylar va suyuqliklar", "Мойлар ва суюқликлар", "Масла и жидкости", "Oils and fluids",
      "moy, maslo, masla, suyuqlik | масло, жидкость | oil, fluid, lubricant", icon="droplet", children=(
          N("engine-oil", "Motor moyi", "Мотор мойи", "Моторное масло", "Engine oil",
            "motor moyi, motor moy, dvigatel moyi, motornoe maslo, sintetika, 5w30, 5w40, 0w20, 10w40"
            " | моторка, синтетика, полусинтетика | motor oil, synthetic oil"),
          N("transmission-oil", "Transmissiya moyi", "Трансмиссия мойи", "Трансмиссионное масло", "Transmission oil",
            "karobka moyi, atf, avtomat moyi, variator moyi, most moyi, transmissionka"
            " | масло АКПП, масло в коробку, трансмиссионка | gear oil, ATF, CVT fluid"),
          N("antifreeze", "Antifriz va tosol", "Антифриз ва тосол", "Антифриз и тосол", "Antifreeze (coolant)",
            "antifriz, tosol, sovutish suyuqligi | тосол, охлаждающая жидкость | coolant"),
          N("brake-fluid", "Tormoz suyuqligi", "Тормоз суюқлиги", "Тормозная жидкость", "Brake fluid",
            "tormoz moyi, tormoz suyuqligi, dot4, dot 4, tormoznaya jidkost | тормозуха | DOT4"),
          N("power-steering-fluid", "Gidrokuchaytirgich (GUR) moyi", "Гидрокучайтиргич (ГУР) мойи", "Жидкость ГУР",
            "Power steering fluid", "gur moyi, gidrach moyi, rul moyi | масло ГУР | PSF"),
          N("washer-fluid", "Oyna yuvish suyuqligi", "Ойна ювиш суюқлиги", "Омывающая жидкость", "Screen wash",
            "omivayka, omivatel, nezamerzayka, oyna suvi | незамерзайка, омывайка | washer fluid"),
          N("greases", "Surtma moylar (solidol, litol)", "Суртма мойлар (солидол, литол)", "Смазки (солидол, литол)",
            "Greases", "solidol, litol, smazka, shrus smazka | смазка, литол, солидол | grease, lubricant"),
          N("car-chemicals", "Avtokimyo va qo‘shimchalar", "Автокимё ва қўшимчалар", "Автохимия и присадки",
            "Car chemicals and additives", "prisadka, ochistitel, germetik, wd40, vd40 | присадки, очиститель, герметик"
            " | additive, cleaner, sealant, WD-40"),
      )),
    # 7 ---------------------------------------------------------------------------------------------
    N("cooling", "Sovutish tizimi", "Совутиш тизими", "Система охлаждения", "Cooling",
      "sovutish, oxlajdenie | охлаждение | cooling system", icon="thermometer", children=(
          N("radiators", "Radiatorlar", "Радиаторлар", "Радиаторы охлаждения", "Radiators",
            "radiator, radiyator, radiatr, sovutish radiatori | радиатор | rad"),
          N("water-pumps", "Suv nasosi (pompa)", "Сув насоси (помпа)", "Помпы (водяные насосы)", "Water pumps",
            "pompa, vodyanoy nasos, suv nasosi | помпа | coolant pump"),
          N("thermostats", "Termostatlar", "Термостатлар", "Термостаты", "Thermostats",
            "termostat | термостат | thermostat"),
          N("cooling-fans", "Ventilyatorlar va muftalar", "Вентиляторлар ва муфталар", "Вентиляторы и вискомуфты",
            "Cooling fans and fan clutches", "ventilyator, pervak, propeller, viskomufta, krilchatka, diffuzor"
            " | вискомуфта, крыльчатка, диффузор | radiator fan, fan clutch"),
          N("coolant-hoses", "Patrubkalar va shlanglar", "Патрубкалар ва шланглар", "Патрубки и шланги",
            "Coolant hoses", "patrubka, patrubok, radiator shlangi | патрубок | radiator hose"),
          N("expansion-tanks", "Kengaytirish bachogi", "Кенгайтириш бачоги", "Расширительные бачки",
            "Expansion tanks", "bachok, rasshiritelniy bachok, antifriz bachogi | бачок | coolant reservoir"),
          N("intercoolers", "Interkulerlar", "Интеркулерлар", "Интеркулеры", "Intercoolers",
            "interkuler, intercooler | | charge air cooler"),
          N("oil-coolers", "Moy radiatorlari", "Мой радиаторлари", "Масляные радиаторы", "Oil coolers",
            "maslyaniy radiator, teploobmennik | теплообменник | oil cooler"),
      )),
    # 8 ---------------------------------------------------------------------------------------------
    N("exhaust", "Chiqarish tizimi", "Чиқариш тизими", "Выхлопная система", "Exhaust",
      "glushitel, vixlop, vyhlop, tutun | глушитель, выхлоп | exhaust system", icon="wind", children=(
          N("mufflers", "Glushitellar", "Глушителлар", "Глушители", "Mufflers (silencers)",
            "glushitel, glushak, rezonator, shovqin so‘ndirgich | резонатор, глушак | silencer, resonator"),
          N("catalytic-converters", "Katalizatorlar", "Катализаторлар", "Катализаторы", "Catalytic converters",
            "katalizator, katalizatr | | cat"),
          N("dpf", "Saja filtrlari (DPF)", "Сажа фильтрлари (DPF)", "Сажевые фильтры (DPF)",
            "Diesel particulate filters (DPF)", "sajeviy filtr, saja filtri, dpf, fap | сажевик | DPF"),
          N("exhaust-pipes", "Quvurlar va gofralar", "Қувурлар ва гофралар", "Трубы и гофры",
            "Exhaust pipes and flex pipes", "truba, gofra, priyomnaya truba, shtani | гофра, приёмная труба, штаны"
            " | flex pipe, downpipe"),
          N("exhaust-manifolds", "Chiqarish kollektori", "Чиқариш коллектори", "Выпускные коллекторы",
            "Exhaust manifolds", "vypusknoy kollektor, vipusknoy kollektor | паук | header"),
          N("exhaust-gaskets-mounts", "Prokladkalar va osmalar", "Прокладкалар ва осмалар",
            "Прокладки и крепления глушителя", "Exhaust gaskets and mounts",
            "glushitel prokladkasi, xomut, podves, rezinka glushitelya | хомут, подвес глушителя"
            " | exhaust hanger, clamp"),
          N("oxygen-sensors", "Lyambda-zond (kislorod datchigi)", "Лямбда-зонд (кислород датчиги)",
            "Лямбда-зонды (датчики кислорода)", "Oxygen (lambda) sensors",
            "lyambda, lambda, lyambda zond, kislorod datchigi | датчик кислорода | O2 sensor"),
          N("egr-valves", "EGR klapanlari", "EGR клапанлари", "Клапаны EGR", "EGR valves",
            "egr, egr klapan | ЕГР | EGR"),
          N("adblue", "AdBlue tizimi (mochevina)", "AdBlue тизими (мочевина)", "Система AdBlue (мочевина)",
            "AdBlue (SCR) system", "adblue, mochevina | мочевина | urea, DEF"),
      )),
    # 9 ---------------------------------------------------------------------------------------------
    N("transmission", "Transmissiya", "Трансмиссия", "Трансмиссия", "Transmission",
      "karobka, korobka, kpp | коробка, КПП | gearbox", icon="settings", children=(
          N("clutch", "Ilashish (stseplenie)", "Илашиш (сцепление)", "Сцепление", "Clutch",
            "stseplenie, sceplenie, sepleniye, ilashish | сцепление | clutch", children=(
                N("clutch-kits", "Ilashish to‘plamlari", "Илашиш тўпламлари", "Комплекты сцепления", "Clutch kits",
                  "stseplenie komplekt, komplekt stsepleniya | комплект сцепления | clutch kit"),
                N("clutch-discs", "Ilashish disklari", "Илашиш дисклари", "Диски сцепления", "Clutch discs",
                  "disk stsepleniya, vedomiy disk, stseplenie diski | ведомый диск | friction disc"),
                N("clutch-covers", "Ilashish savatchalari (korzina)", "Илашиш саватчалари (корзина)",
                  "Корзины сцепления", "Clutch pressure plates", "korzina, savatcha | корзина | pressure plate"),
                N("release-bearings", "Ajratish podshipniklari (vijimnoy)", "Ажратиш подшипниклари (выжимной)",
                  "Выжимные подшипники", "Release bearings",
                  "vijimnoy, vyjimnoy, vijimnoy podshipnik | выжимной | throwout bearing"),
                N("clutch-cylinders", "Ilashish silindrlari", "Илашиш цилиндрлари", "Цилиндры сцепления",
                  "Clutch cylinders", "glavniy tsilindr stsepleniya, rabochiy tsilindr stsepleniya"
                  " | главный цилиндр сцепления, рабочий цилиндр сцепления | clutch master cylinder, slave cylinder"),
                N("flywheels", "Maxoviklar", "Маховиклар", "Маховики", "Flywheels",
                  "maxovik, mahovik, dvuxmassoviy | двухмассовый маховик | dual mass flywheel"),
            )),
          N("manual-gearbox", "Mexanik karobka (MKPP)", "Механик каробка (МКПП)", "Механическая КПП и детали",
            "Manual gearbox parts", "mexanika, mkpp, sinxronizator, kulisa, mexanik karobka"
            " | МКПП, синхронизатор, кулиса | manual transmission, synchro, shifter"),
          N("automatic-gearbox", "Avtomat karobka (AKPP)", "Автомат каробка (АКПП)", "АКПП и детали",
            "Automatic transmission parts",
            "avtomat, akpp, gidroblok, solenoid, friksion, gidrotransformator, bublik, avtomat karobka"
            " | АКПП, гидроблок, соленоид, фрикционы, гидротрансформатор, бублик"
            " | automatic gearbox, valve body, torque converter"),
          N("cvt", "Variator (CVT)", "Вариатор (CVT)", "Вариаторы (CVT) и детали", "CVT parts",
            "variator, cvt, variator remeni | ремень вариатора | CVT belt"),
          N("driveshafts", "Kardan vallari", "Кардан валлари", "Карданные валы", "Driveshafts (propeller shafts)",
            "kardan, krestovina, podvesnoy podshipnik | крестовина, подвесной подшипник | prop shaft, U-joint"),
          N("cv-joints", "Granatalar (SHRUS)", "Гранаталар (ШРУС)", "ШРУСы (гранаты)", "CV joints",
            "granata, shrus, shrus pilnik, pilnik | граната, пыльник ШРУСа | CV boot"),
          N("axle-shafts", "Yarim o‘qlar va privodlar", "Ярим ўқлар ва приводлар", "Полуоси и приводы",
            "Axle shafts and drive shafts", "poluos, privod, yarim o‘q | привод, полуось | half shaft, CV axle"),
          N("differentials", "Differensial va reduktor (most)", "Дифференциал ва редуктор (мост)",
            "Дифференциалы и редукторы моста", "Differentials and final drives",
            "differensial, differentsial, most, reduktor mosta, zadniy most | редуктор, мост | diff, axle"),
          N("transfer-cases", "Razdatka", "Раздатка", "Раздаточные коробки", "Transfer cases",
            "razdatka, razdatochnaya korobka | раздатка | transfer box, 4x4"),
          N("gearbox-mounts", "Karobka yostiqchalari", "Каробка ёстиқчалари", "Опоры КПП", "Gearbox mounts",
            "karobka podushkasi, podushka korobki | подушка КПП | transmission mount"),
      )),
    # 10 --------------------------------------------------------------------------------------------
    N("suspension", "Osma (podveska)", "Осма (подвеска)", "Подвеска", "Suspension",
      "podveska, xodovoy, xodovka | ходовая | chassis", icon="move-vertical", children=(
          N("shock-absorbers", "Amortizatorlar", "Амортизаторлар", "Амортизаторы", "Shock absorbers",
            "amortizator, amortizatr, amortisator, amartizator, stoyka amortizatora"
            " | стойка, амортизаторная стойка | shocks, struts"),
          N("strut-mounts", "Amortizator tayanchlari (opora)", "Амортизатор таянчлари (опора)",
            "Опоры амортизаторов и пыльники", "Strut mounts and dust boots",
            "opora, opora amortizatora, pilnik amortizatora, otboynik, chashka | опора стойки, отбойник, пыльник"
            " | top mount, bump stop"),
          N("coil-springs", "Prujinalar", "Пружиналар", "Пружины подвески", "Coil springs",
            "prujina, pruzhina | пружина | springs"),
          N("leaf-springs", "Ressoralar", "Рессоралар", "Рессоры", "Leaf springs",
            "ressora, ressor listi, serga, stremyanka | серьга рессоры, стремянка | spring leaf"),
          N("control-arms", "Richaglar", "Ричаглар", "Рычаги подвески", "Control arms",
            "richag, rychag, richak | рычаг | wishbone, A-arm"),
          N("ball-joints", "Sharovoy tayanchlar", "Шаровой таянчлар", "Шаровые опоры", "Ball joints",
            "sharovoy, sharovaya, sharavoy, sharovaya opora | шаровая | ball joint"),
          N("silent-blocks", "Saylentbloklar", "Сайлентблоклар", "Сайлентблоки", "Silent blocks (bushings)",
            "saylentblok, saylent blok, sayletblok, silentblok | сайлент | bushing"),
          N("stabilizer-parts", "Stabilizator tyagasi va vtulkalari", "Стабилизатор тягаси ва втулкалари",
            "Стойки и втулки стабилизатора", "Anti-roll bar links and bushings",
            "stoyka stabilizatora, stabilizator, tyaga stabilizatora, vtulka stabilizatora, kostochka"
            " | стойка стабилизатора, косточка, втулка стабилизатора | sway bar link, stabilizer link"),
          N("hubs-bearings", "Stupitsa va podshipniklar", "Ступица ва подшипниклар", "Ступицы и подшипники",
            "Wheel hubs and bearings", "stupitsa, stupica, podshipnik, podshibnik, stupitsa podshipnigi"
            " | ступичный подшипник, ступица | wheel bearing, hub"),
          N("steering-knuckles", "Burilish mushtlari (kulak)", "Бурилиш муштлари (кулак)", "Поворотные кулаки и цапфы",
            "Steering knuckles", "kulak, povorotniy kulak, tsapfa | кулак, цапфа | spindle"),
          N("air-suspension", "Pnevmo osma", "Пневмо осма", "Пневмоподвеска", "Air suspension",
            "pnevmopodveska, pnevmoballon, pnevmo podushka, kompressor pnevmopodveski"
            " | пневмобаллон, пневмостойка | air spring, air strut, airbag suspension"),
          N("beams-subframes", "Balka va podramnik", "Балка ва подрамник", "Балки и подрамники", "Beams and subframes",
            "balka, podramnik | балка, подрамник | subframe, axle beam"),
      )),
    # 11 --------------------------------------------------------------------------------------------
    N("steering", "Rul boshqaruvi", "Руль бошқаруви", "Рулевое управление", "Steering",
      "rul, rulevoe | руль | steering", icon="life-buoy", children=(
          N("steering-racks", "Rul reykasi", "Руль рейкаси", "Рулевые рейки", "Steering racks",
            "reyka, rulevaya reyka, rul reykasi | рейка | rack and pinion"),
          N("steering-gearboxes", "Rul mexanizmi (reduktor)", "Руль механизми (редуктор)", "Рулевые редукторы",
            "Steering gearboxes", "rul reduktori, rulevoy mexanizm, rulevoy reduktor | рулевой редуктор"
            " | steering box"),
          N("tie-rods", "Rul tyagalari", "Руль тягалари", "Рулевые тяги", "Tie rods",
            "tyaga, rul tyagasi, rulevaya tyaga | тяга | inner tie rod"),
          N("tie-rod-ends", "Rul uchliklari (nakonechnik)", "Руль учликлари (наконечник)", "Рулевые наконечники",
            "Tie rod ends", "nakonechnik, rulevoy nakonechnik, rul nakonechnigi | наконечник | tie rod end"),
          N("power-steering-pumps", "GUR nasosi", "ГУР насоси", "Насосы ГУР", "Power steering pumps",
            "gur, gur nasos, gidrach, gidrokuchaytirgich nasosi | насос гидроусилителя | PS pump"),
          N("electric-power-steering", "Elektr kuchaytirgich (EUR)", "Электр кучайтиргич (ЭУР)",
            "Электроусилители руля (ЭУР)", "Electric power steering", "eur, elektrousilitel | ЭУР | EPS"),
          N("steering-columns", "Rul kolonkasi va kardanchasi", "Руль колонкаси ва карданчаси",
            "Рулевые колонки и карданчики", "Steering columns and joints",
            "rul kolonka, kardancha, rulevoy val | рулевой карданчик, рулевой вал | steering shaft"),
          N("steering-wheels", "Rul g‘ildiragi", "Руль ғилдираги", "Рулевые колёса", "Steering wheels",
            "rul, baranka, chambarak, rul g‘ilofi | баранка, оплётка | steering wheel cover"),
          N("power-steering-hoses", "GUR shlanglari va bachogi", "ГУР шланглари ва бачоги", "Шланги и бачки ГУР",
            "Power steering hoses and reservoirs", "gur shlang, gur bachok | шланг ГУР, бачок ГУР | PS hose"),
      )),
    # 12 --------------------------------------------------------------------------------------------
    N("brakes", "Tormoz tizimi", "Тормоз тизими", "Тормозная система", "Brakes",
      "tormoz, tormoza | тормоза | brake", icon="disc", children=(
          N("brake-pads", "Tormoz kolodkalari", "Тормоз колодкалари", "Тормозные колодки", "Brake pads",
            "kolodka, kolodki, kolodkasi, kolodkalar, kalotka, tormoz kolodka, tormoz kolodkasi"
            " | колодки, тормозные колодки | pads, brake pad"),
          N("brake-shoes", "Baraban kolodkalari", "Барабан колодкалари", "Барабанные колодки", "Brake shoes",
            "baraban kolodka, orqa kolodka | барабанные колодки | brake shoe"),
          N("brake-discs", "Tormoz disklari", "Тормоз дисклари", "Тормозные диски", "Brake discs",
            "tormoz diski, tormoz disk, tormoznoy disk | диски тормозные | rotors, brake rotor"),
          N("brake-drums", "Tormoz barabanlari", "Тормоз барабанлари", "Тормозные барабаны", "Brake drums",
            "baraban, tormoz barabani | барабан | drum"),
          N("brake-calipers", "Supportlar", "Суппортлар", "Суппорты", "Brake calipers",
            "support, suport, supor, skoba, porshen supporta, napravlyayushiy"
            " | суппорт, скоба, направляющие | caliper"),
          N("brake-hoses", "Tormoz shlanglari va quvurlari", "Тормоз шланглари ва қувурлари",
            "Тормозные шланги и трубки", "Brake hoses and lines",
            "tormoz shlang, tormoz trubka | тормозной шланг, тормозная трубка | brake line"),
          N("brake-master-cylinders", "Bosh tormoz silindri va vakuum", "Бош тормоз цилиндри ва вакуум",
            "Главные тормозные цилиндры и вакуумные усилители", "Master cylinders and brake boosters",
            "glavniy tormoz tsilindr, gtts, vakuum, vakuumnik, vakuumniy usilitel | ГТЦ, вакуумник | brake booster"),
          N("wheel-cylinders", "G‘ildirak tormoz silindrlari", "Ғилдирак тормоз цилиндрлари",
            "Рабочие тормозные цилиндры", "Wheel cylinders",
            "rabochiy tormoz tsilindr, tormoz tsilindr | рабочий цилиндр | wheel cylinder"),
          N("abs", "ABS bloklari va datchiklari", "ABS блоклари ва датчиклари", "Блоки и датчики ABS",
            "ABS units and sensors", "abs, abs datchik, abs blok, abs datchigi | датчик АБС, АБС, блок АБС"
            " | wheel speed sensor, ABS pump"),
          N("handbrake", "Qo‘l tormozi va troslari", "Қўл тормози ва трослари", "Стояночный тормоз и тросы",
            "Handbrakes and cables", "ruchnik, ruchnoy tormoz, tros ruchnika, qo‘l tormoz"
            " | ручник, трос ручника | parking brake, e-brake"),
          N("brake-repair-kits", "Ta’mirlash to‘plamlari", "Таъмирлаш тўпламлари", "Ремкомплекты тормозов",
            "Brake repair kits", "remkomplekt, remkomplekt supporta, iznos datchigi, pilnik supporta"
            " | ремкомплект суппорта, датчик износа колодок | wear sensor, caliper repair kit"),
          N("air-brakes", "Pnevmatik tormozlar (yuk mashinasi)", "Пневматик тормозлар (юк машинаси)",
            "Пневматические тормоза (грузовики)", "Air brakes (trucks and buses)",
            "pnevmo tormoz, tormoz krani, energoakkumulyator, tormoz kamerasi | пневмотормоза"
            " | air brake", children=(
                N("brake-valves", "Tormoz kranlari", "Тормоз кранлари", "Тормозные краны", "Brake valves",
                  "kran, tormoz krani, ruchnoy kran, nojnoy kran, uskoritelniy klapan"
                  " | тормозной кран, ускорительный клапан, ручной кран | foot valve, relay valve"),
                N("brake-chambers", "Tormoz kameralari va energoakkumulyatorlar",
                  "Тормоз камералари ва энергоаккумуляторлар", "Тормозные камеры и энергоаккумуляторы",
                  "Brake chambers and spring brakes", "energoakkumulyator, energoak, tormoz kamera"
                  " | энергоак, тормозная камера | spring brake chamber"),
                N("slack-adjusters", "Tormoz rostlagichlari (treshotka)", "Тормоз ростлагичлари (трещотка)",
                  "Регулировочные рычаги (трещотки)", "Slack adjusters", "treshotka, tresotka | трещотка"
                  " | slack adjuster"),
            )),
      )),
    # 13 --------------------------------------------------------------------------------------------
    N("electrical", "Elektr jihozlari", "Электр жиҳозлари", "Электрооборудование", "Electrical",
      "elektrika, elektr | электрика | electrics", icon="battery", children=(
          N("batteries", "Akkumulyatorlar", "Аккумуляторлар", "Аккумуляторы", "Batteries",
            "akkumulyator, akumulyator, akkumlyator, akb, akkum | АКБ, аккум | car battery"),
          N("alternators", "Generatorlar", "Генераторлар", "Генераторы", "Alternators",
            "generator, genarator, dinamo, diod ko‘prigi, rele regulyator | диодный мост, регулятор напряжения"
            " | alternator, voltage regulator"),
          N("starters", "Starterlar", "Стартерлар", "Стартеры", "Starters",
            "starter, startr, startyor, bendiks, vtyagivayushiy rele | бендикс, втягивающее реле"
            " | starter motor, solenoid"),
          N("sensors", "Datchiklar", "Датчиклар", "Датчики", "Sensors", "datchik, sensor | датчик | sensor", children=(
              N("crank-cam-sensors", "Tirsakli val va taqsimlash vali datchiklari",
                "Тирсакли вал ва тақсимлаш вали датчиклари", "Датчики коленвала и распредвала",
                "Crankshaft and camshaft sensors", "dpkv, kolenval datchigi, raspredval datchigi | ДПКВ, ДПРВ"
                " | CKP sensor, CMP sensor"),
              N("temperature-sensors", "Harorat datchiklari", "Ҳарорат датчиклари", "Датчики температуры",
                "Temperature sensors", "temperatura datchigi, harorat datchigi | датчик температуры"
                " | coolant temperature sensor"),
              N("pressure-sensors", "Bosim datchiklari", "Босим датчиклари", "Датчики давления",
                "Pressure sensors", "moy datchigi, davleniya datchigi, map datchik | датчик давления масла, ДАД"
                " | oil pressure switch, MAP sensor"),
              N("maf-sensors", "Havo sarfi datchiklari (MAF)", "Ҳаво сарфи датчиклари (MAF)",
                "Датчики расхода воздуха (ДМРВ)", "Mass air flow sensors (MAF)",
                "dmrv, rasxodomer, maf | ДМРВ, расходомер | MAF"),
              N("parking-sensors", "Parkovka datchiklari (parktronik)", "Парковка датчиклари (парктроник)",
                "Парктроники и датчики парковки", "Parking sensors",
                "parktronik, parkovka datchigi | парктроник | PDC, reverse sensor"),
              N("knock-sensors", "Detonatsiya datchiklari", "Детонация датчиклари", "Датчики детонации",
                "Knock sensors", "detonatsiya datchigi | датчик детонации | knock sensor"),
              N("speed-position-sensors", "Tezlik va holat datchiklari", "Тезлик ва ҳолат датчиклари",
                "Датчики скорости и положения", "Speed and position sensors",
                "drossel datchigi, tps, tezlik datchigi, spidometr datchigi | ДПДЗ, датчик скорости | TPS, VSS"),
          )),
          N("relays-fuses", "Rele va saqlagichlar", "Реле ва сақлагичлар", "Реле и предохранители",
            "Relays and fuses", "rele, predoxranitel, saqlagich, blok predoxraniteley | предохранитель"
            " | fuse box, relay"),
          N("wiring", "Simlar va ulagichlar", "Симлар ва улагичлар", "Проводка и разъёмы", "Wiring and connectors",
            "provodka, sim, fishka, razyom, kosa | фишка, разъём, коса | harness, connector"),
          N("ecu", "Boshqaruv bloklari (ECU)", "Бошқарув блоклари (ECU)", "Электронные блоки управления (ЭБУ)",
            "Electronic control units (ECU)", "mozgi, blok upravleniya, ebu, kompyuter, ecu | мозги, ЭБУ"
            " | ECU, ECM, computer"),
          N("switches", "Tugmalar va pereklyuchatellar", "Тугмалар ва переключателлар", "Кнопки и переключатели",
            "Switches and buttons", "knopka, tugma, podrulevoy pereklyuchatel, pereklyuchatel povorota,"
            " steklopodyomnik knopkasi | подрулевой переключатель, кнопка стеклоподъёмника"
            " | stalk switch, window switch"),
          N("horns", "Signal (klakson)", "Сигнал (клаксон)", "Звуковые сигналы", "Horns",
            "signal, klakson, gudok | гудок, клаксон | horn"),
          N("alarms-keys", "Signalizatsiya va kalitlar", "Сигнализация ва калитлар",
            "Сигнализации, центральный замок и ключи", "Alarms, central locking and keys",
            "signalizatsiya, tsentralniy zamok, brelok, kalit, klyuch, chip | брелок, ключ, чип"
            " | key fob, smart key"),
          N("multimedia", "Multimedia va kameralar", "Мультимедиа ва камералар", "Мультимедиа и камеры",
            "Multimedia and cameras", "magnitola, monitor, orqa kamera, registrator | магнитола, камера заднего вида,"
            " регистратор | head unit, dashcam, reversing camera"),
      )),
    # 14 --------------------------------------------------------------------------------------------
    N("lighting", "Yoritish (faralar)", "Ёритиш (фаралар)", "Освещение (фары)", "Lighting",
      "chiroq, svet, optika | оптика, свет | lights", icon="lightbulb", children=(
          N("headlights", "Old faralar", "Олд фаралар", "Фары", "Headlights",
            "fara, fari, faralar, old fara, linza | фары, линза | headlamp"),
          N("tail-lights", "Orqa chiroqlar (stop)", "Орқа чироқлар (стоп)", "Задние фонари (стопы)", "Tail lights",
            "stop, stop chiroq, stopi, orqa fara, fonar | стопы, фонарь | rear light, brake light"),
          N("fog-lights", "Tumanga qarshi chiroqlar", "Туманга қарши чироқлар", "Противотуманные фары", "Fog lights",
            "tumanka, protivotumanka, ptf | туманки, ПТФ | fog lamp"),
          N("bulbs", "Lampochkalar (galogen, LED, ksenon)", "Лампочкалар (галоген, LED, ксенон)",
            "Лампы (галоген, LED, ксенон)", "Bulbs (halogen, LED, xenon)",
            "lampochka, lampa, ksenon, led, galogen, h4, h7 | лампочки, ксенон, диодные лампы | bulb, HID"),
          N("turn-signals", "Burilish chiroqlari (povorotnik)", "Бурилиш чироқлари (поворотник)",
            "Указатели поворота (поворотники)", "Turn signals", "povorot, povorotnik, migalka | поворотник"
            " | indicator, blinker"),
          N("daytime-running-lights", "Kunduzgi chiroqlar", "Кундузги чироқлар", "Дневные ходовые огни",
            "Daytime running lights", "dxo, xodoviye ogni, drl | ДХО | DRL"),
          N("interior-lights", "Salon va nomer chiroqlari", "Салон ва номер чироқлари", "Подсветка салона и номера",
            "Interior and licence plate lights", "plafon, podsvetka, nomer chirog‘i | плафон, подсветка номера"
            " | dome light"),
          N("ballasts-levelling", "Ksenon bloklari va korrektorlar", "Ксенон блоклари ва корректорлар",
            "Блоки розжига и корректоры фар", "Ballasts and headlight levelling",
            "blok rozjiga, ignitor, korrektor far | блок розжига, корректор фар | ballast, igniter"),
      )),
    # 15 --------------------------------------------------------------------------------------------
    N("body", "Kuzov", "Кузов", "Кузов", "Body",
      "kuzov detallari | кузовщина, кузовные детали | body panels", icon="car", children=(
          N("bumpers", "Bamperlar", "Бамперлар", "Бамперы", "Bumpers",
            "bamper, bumper, usilitel bampera, bamper kronshteyni | усилитель бампера, клыки"
            " | bumper reinforcement"),
          N("fenders", "Qanotlar (krilo)", "Қанотлар (крыло)", "Крылья и подкрылки", "Fenders (wings)",
            "krilo, krylo, qanot, podkrilnik, podkrylnik, lokir | подкрылки, локер | wing, fender liner"),
          N("bonnets", "Kapot", "Капот", "Капоты", "Bonnets (hoods)",
            "kapot, kapot amortizatori, kapot trosi | упор капота | hood"),
          N("doors", "Eshiklar", "Эшиклар", "Двери", "Doors", "eshik, dver, dvar | дверь | door"),
          N("boot-lids", "Bagajnik qopqog‘i", "Багажник қопқоғи", "Крышки и двери багажника",
            "Boot lids and tailgates", "bagajnik, krishka bagajnika, lyada | ляда | trunk lid, liftgate"),
          N("mirrors", "Yon ko‘zgular", "Ён кўзгулар", "Боковые зеркала", "Side mirrors",
            "zerkalo, ko‘zgu, kozgu, oyna ko‘zgu, zerkalo elementi | зеркальный элемент, корпус зеркала"
            " | wing mirror, mirror glass"),
          N("glass", "Oynalar", "Ойналар", "Стёкла", "Glass", "oyna, steklo | стекло | glass", children=(
              N("windscreens", "Old oyna (lobovoy)", "Олд ойна (лобовой)", "Лобовые стёкла", "Windscreens",
                "lobovoy, lobovoe steklo, old oyna, lobovuxa | лобовуха, лобовое | windshield"),
              N("side-windows", "Yon oynalar", "Ён ойналар", "Боковые стёкла", "Side windows",
                "yon oyna, bokovoe steklo, fortochka | форточка | door glass"),
              N("rear-windows", "Orqa oyna", "Орқа ойна", "Задние стёкла", "Rear windows",
                "orqa oyna, zadnee steklo | заднее стекло | back glass"),
          )),
          N("window-regulators", "Oyna ko‘targichlar", "Ойна кўтаргичлар", "Стеклоподъёмники", "Window regulators",
            "steklopodyomnik, stekloped, steklopodemnik, oyna ko‘targich | стеклопод | power window motor"),
          N("grilles", "Radiator panjarasi (reshotka)", "Радиатор панжараси (решётка)", "Решётки радиатора",
            "Grilles", "reshotka, reshetka, panjara | решётка | radiator grille"),
          N("door-handles", "Eshik tutqichlari (ruchka)", "Эшик тутқичлари (ручка)", "Дверные ручки", "Door handles",
            "ruchka, ruchka dveri, eshik ruchkasi, tutqich | ручка двери | handle"),
          N("locks", "Qulflar (zamok)", "Қулфлар (замок)", "Замки и личинки", "Locks",
            "zamok, zamok dveri, lichinka, qulf | личинка, замок двери | door lock actuator"),
          N("emblems", "Emblemalar va yozuvlar", "Эмблемалар ва ёзувлар", "Эмблемы и надписи", "Emblems and badges",
            "emblema, znachok, logotip | значок, шильдик | badge, logo"),
          N("weatherstrips", "Rezina zichlagichlar (uplotnitel)", "Резина зичлагичлар (уплотнитель)", "Уплотнители",
            "Weatherstrips and seals", "uplotnitel, rezinka, eshik rezinkasi | резинка двери | door seal, weatherstrip"),
          N("body-panels", "Kuzov panellari va ostonalar", "Кузов панеллари ва остоналар", "Кузовные панели и пороги",
            "Body panels and sills", "porog, ostona, panel, televizor, lonjeron | пороги, телевизор, лонжерон"
            " | sill, radiator support"),
          N("mouldings", "Moldinglar va bezaklar", "Молдинглар ва безаклар", "Молдинги и накладки",
            "Mouldings and trim", "molding, nakladka, xrom | накладки | trim"),
          N("mudflaps-protection", "Loy qaytargichlar va himoya", "Лой қайтаргичлар ва ҳимоя",
            "Брызговики и защита картера", "Mud flaps and underbody protection",
            "bryzgovik, brizgovik, zashita kartera, zashita | защита картера | splash guard, skid plate"),
          N("roof-sunroof", "Tom, lyuk va reylinglar", "Том, люк ва рейлинглар", "Крыша, люк и рейлинги",
            "Roof, sunroof and rails", "lyuk, reyling, bagajnik na krishu | люк, рейлинги | sunroof, roof rack"),
      )),
    # 16 --------------------------------------------------------------------------------------------
    N("interior", "Salon", "Салон", "Салон", "Interior",
      "ichki, salon | интерьер | cabin", icon="armchair", children=(
          N("seats", "O‘rindiqlar", "Ўриндиқлар", "Сиденья", "Seats",
            "o‘rindiq, sidenya, kreslo | кресло | seat"),
          N("seat-covers", "O‘rindiq g‘iloflari (chexol)", "Ўриндиқ ғилофлари (чехол)", "Чехлы на сиденья",
            "Seat covers", "chexol, chehol, g‘ilof | чехлы | covers"),
          N("floor-mats", "Gilamchalar (kovrik)", "Гиламчалар (коврик)", "Коврики", "Floor mats",
            "kovrik, gilamcha, polik | полики | car mats"),
          N("dashboard", "Old panel (torpeda)", "Олд панель (торпеда)", "Панель приборов (торпеда)",
            "Dashboard parts", "torpeda, panel, pribornaya panel, spidometr, bardachok"
            " | торпеда, приборка, бардачок, спидометр | instrument cluster, glovebox"),
          N("airbags", "Xavfsizlik yostiqlari (Airbag)", "Хавфсизлик ёстиқлари (Airbag)",
            "Подушки безопасности (Airbag)", "Airbags",
            "airbag, eyrbeg, podushka bezopasnosti, srs | подушка безопасности, SRS | SRS"),
          N("seat-belts", "Xavfsizlik kamarlari", "Хавфсизлик камарлари", "Ремни безопасности", "Seat belts",
            "remen bezopasnosti, kamar, xavfsizlik kamari | ремень безопасности | belt, pretensioner"),
          N("interior-trim", "Salon qoplamalari (obshivka)", "Салон қопламалари (обшивка)",
            "Обшивка салона и карты дверей", "Interior trim and door panels",
            "obshivka, karta dveri, potolok | обшивка, карта двери, потолок | door card, headliner"),
          N("armrests-handles", "Tutqichlar va qo‘ltiqtayanchlar", "Тутқичлар ва қўлтиқтаянчлар",
            "Ручки салона и подлокотники", "Interior handles and armrests",
            "podlokotnik, ruchka salona, ichki ruchka | подлокотник | armrest"),
          N("sun-visors-mirrors", "Salon ko‘zgusi va quyosh to‘sgichlari", "Салон кўзгуси ва қуёш тўсгичлари",
            "Салонные зеркала и козырьки", "Rear-view mirrors and sun visors",
            "kozirek, salon zerkalo, salon ko‘zgusi | козырёк | sun visor"),
          N("pedals", "Pedallar", "Педаллар", "Педали", "Pedals",
            "pedal, gaz pedali, tormoz pedali | педаль газа | accelerator pedal"),
      )),
    # 17 --------------------------------------------------------------------------------------------
    N("climate", "Konditsioner va isitish", "Кондиционер ва иситиш", "Кондиционер и отопление",
      "Air conditioning and heating",
      "konditsioner, kondey, kondisioner, pechka, klimat, isitish | кондей, печка, климат | AC, A/C, heater, HVAC",
      icon="fan", children=(
          N("ac-compressors", "Konditsioner kompressorlari", "Кондиционер компрессорлари",
            "Компрессоры кондиционера", "A/C compressors",
            "kompressor, kondey kompressor, kompressor konditsionera, mufta kompressora | муфта компрессора"
            " | AC compressor, AC clutch"),
          N("ac-condensers", "Konditsioner radiatorlari (kondensator)", "Кондиционер радиаторлари (конденсатор)",
            "Радиаторы кондиционера (конденсаторы)", "A/C condensers",
            "kondensator, konditsioner radiatori | радиатор кондиционера | condenser"),
          N("evaporators", "Bug‘latgichlar (isparitel)", "Буғлатгичлар (испаритель)", "Испарители", "Evaporators",
            "isparitel, konditsioner isparitel | | evaporator"),
          N("heater-cores", "Pechka radiatorlari", "Печка радиаторлари", "Радиаторы печки", "Heater cores",
            "pechka radiatori, otopitel radiatori | радиатор отопителя | heater matrix"),
          N("blower-motors", "Pechka motorlari", "Печка моторлари", "Моторы печки (вентиляторы салона)",
            "Blower motors", "pechka motori, motor pechki, rezistor pechki | моторчик печки, резистор печки"
            " | heater fan, blower resistor"),
          N("ac-pipes-valves", "Konditsioner quvurlari va klapanlari", "Кондиционер қувурлари ва клапанлари",
            "Трубки и клапаны кондиционера", "A/C pipes and valves",
            "trubka konditsionera, trv, osushitel konditsionera | ТРВ, осушитель | AC hose, expansion valve,"
            " receiver drier"),
          N("climate-controls", "Iqlim boshqaruv bloklari", "Иқлим бошқарув блоклари",
            "Блоки управления климатом", "Climate control panels",
            "blok klimata, zaslonka pechki, motorchik zaslonki | моторчик заслонки | HVAC actuator"),
          N("parking-heaters", "Avtonom isitgichlar", "Автоном иситгичлар", "Автономные отопители",
            "Parking heaters", "vebasto, webasto, avtonomka, planar | вебасто, автономка | webasto, eberspacher"),
      )),
    # 18 --------------------------------------------------------------------------------------------
    N("wipers", "Oyna tozalagichlar (dvornik)", "Ойна тозалагичлар (дворник)", "Стеклоочистители (дворники)",
      "Wipers and washers", "dvornik, dvorniki, oyna tozalagich | дворники | wiper", icon="cloud-rain", children=(
          N("wiper-blades", "Dvornik cho‘tkalari", "Дворник чўткалари", "Щётки стеклоочистителя", "Wiper blades",
            "dvornik, shotka, cho‘tka, dvornik rezinkasi | щётки, дворники | wiper blade"),
          N("wiper-arms", "Dvornik richaglari", "Дворник ричаглари", "Поводки стеклоочистителя", "Wiper arms",
            "povodok, dvornik richagi | поводок | wiper arm"),
          N("wiper-motors", "Dvornik motorlari va trapetsiyalari", "Дворник моторлари ва трапециялари",
            "Моторы и трапеции дворников", "Wiper motors and linkages",
            "motor dvornika, trapetsiya, dvornik motori | трапеция | wiper linkage"),
          N("washer-pumps", "Oyna yuvish nasoslari va bachoklari", "Ойна ювиш насослари ва бачоклари",
            "Насосы и бачки омывателя", "Washer pumps and reservoirs",
            "omivatel nasosi, bachok omivatelya, forsunka omivatelya | форсунка омывателя | washer jet"),
      )),
    # 19 --------------------------------------------------------------------------------------------
    N("truck-bus", "Yuk mashinalari va avtobuslar uchun", "Юк машиналари ва автобуслар учун",
      "Для грузовиков и автобусов", "Truck and bus parts",
      "gruzovik, fura, kamaz, avtobus, tyagach, pritsep, yuk mashina | фура, тягач, прицеп, грузовик"
      " | HGV, lorry, trailer", icon="truck", children=(
          N("pneumatic-system", "Pnevmatik tizim", "Пневматик тизим", "Пневмосистема", "Pneumatic system",
            "pnevmatika, pnevmo, vozdux | пневматика, воздушная система | air system", children=(
                N("air-compressors", "Havo kompressorlari", "Ҳаво компрессорлари", "Компрессоры пневмосистемы",
                  "Air compressors", "pnevmo kompressor, havo kompressori | воздушный компрессор"
                  " | air compressor"),
                N("air-dryers", "Havo quritgichlari", "Ҳаво қуритгичлари", "Осушители воздуха и картриджи",
                  "Air dryers and cartridges", "osushitel, kartridj osushitelya, vlagootdelitel | влагоотделитель"
                  " | air dryer cartridge"),
                N("air-valves", "Pnevmo klapanlar", "Пневмо клапанлар", "Пневмоклапаны", "Air valves",
                  "pnevmo klapan, 4 konturniy klapan, regulyator davleniya | четырёхконтурный клапан"
                  " | protection valve"),
                N("air-hoses-fittings", "Pnevmo shlanglar va ulagichlar", "Пневмо шланглар ва улагичлар",
                  "Пневмошланги и фитинги", "Air lines and fittings",
                  "pnevmo shlang, fiting, palma, rukav | фитинг, пальма | air coupling, gladhand"),
            )),
          N("fifth-wheels", "Egar qurilmalari (sedelka)", "Эгар қурилмалари (седелка)", "Седельно-сцепные устройства",
            "Fifth wheels", "sedelka, sedlo, shkvoren | седло, шкворень | kingpin"),
          N("cab-suspension", "Kabina osmasi va ko‘targichi", "Кабина осмаси ва кўтаргичи", "Подвеска и подъём кабины",
            "Cab suspension and tilt", "kabina amortizatori, kabina podushkasi, kabina nasosi"
            " | амортизатор кабины, насос подъёма кабины | cab tilt pump"),
          N("retarders", "Retarder va tog‘ tormozi", "Ретардер ва тоғ тормози", "Ретардеры и горный тормоз",
            "Retarders and exhaust brakes", "retarder, gorniy tormoz, intarder | горный тормоз"
            " | engine brake, intarder"),
          N("trailer-parts", "Tirkama (pritsep) qismlari", "Тиркама (прицеп) қисмлари", "Запчасти для прицепов",
            "Trailer parts", "pritsep, polupritsep, tirkama, pritsep o‘qi | ось прицепа, полуприцеп"
            " | semi-trailer axle"),
          N("cab-parts", "Kabina qismlari", "Кабина қисмлари", "Детали кабины", "Cab parts",
            "kabina, podnojka, kabina zerkalosi | подножка | cab step"),
          N("bus-door-mechanisms", "Avtobus eshik mexanizmlari", "Автобус эшик механизмлари",
            "Дверные механизмы автобусов", "Bus door mechanisms",
            "avtobus eshigi, pnevmo eshik | пневмодверь | door actuator"),
          N("pto-hydraulics", "Quvvat olish qutisi va gidravlika", "Қувват олиш қутиси ва гидравлика",
            "Коробки отбора мощности и гидравлика", "PTO and hydraulics",
            "kom, korobka otbora, gidronasos, gidravlika, samosval | КОМ, гидронасос, самосвал"
            " | PTO, hydraulic pump, tipper"),
      )),
    # 20 --------------------------------------------------------------------------------------------
    N("accessories", "Aksessuarlar va asboblar", "Аксессуарлар ва асбоблар", "Аксессуары и инструменты",
      "Accessories and tools", "aksessuar, instrument, asbob | инструмент | tools", icon="wrench", children=(
          N("jacks", "Domkratlar", "Домкратлар", "Домкраты", "Jacks", "domkrat | домкрат | car jack"),
          N("tow-ropes", "Shatak arqonlari (tros)", "Шатак арқонлари (трос)", "Буксировочные тросы", "Tow ropes",
            "tros, buksir, shatak | буксир | tow strap"),
          N("first-aid-kits", "Aptechkalar", "Аптечкалар", "Автомобильные аптечки", "First aid kits",
            "aptechka, dori qutisi | аптечка | first aid"),
          N("fire-extinguishers", "O‘t o‘chirgichlar", "Ўт ўчиргичлар", "Огнетушители", "Fire extinguishers",
            "ognetushitel, o‘t o‘chirgich | огнетушитель | extinguisher"),
          N("warning-triangles", "Avariya belgisi (uchburchak)", "Авария белгиси (учбурчак)",
            "Знаки аварийной остановки", "Warning triangles",
            "znak avariynoy ostanovki, uchburchak, avariyka | аварийка, треугольник | warning triangle"),
          N("chargers-boosters", "Zaryadlovchi va ishga tushiruvchi qurilmalar",
            "Зарядловчи ва ишга туширувчи қурилмалар", "Зарядные и пусковые устройства",
            "Battery chargers and jump starters",
            "zaryadka, zaryadnoe, buster, prikurivatel, provod prikurivaniya | бустер, провода прикуривания"
            " | jump leads, booster"),
          N("hand-tools", "Qo‘l asboblari", "Қўл асбоблари", "Ручной инструмент", "Hand tools",
            "kalit, golovka, nabor instrumentov, ballon kaliti | ключи, набор инструментов, балонник"
            " | wrench, socket set"),
          N("tyre-inflators", "Shina nasoslari (kompressor)", "Шина насослари (компрессор)", "Автокомпрессоры и насосы",
            "Tyre inflators", "nasos, avtokompressor, balon nasosi | насос для шин | tire inflator"),
          N("interior-accessories", "Salon aksessuarlari", "Салон аксессуарлари", "Аксессуары для салона",
            "Car interior accessories", "telefon ushlagich, derjatel, aromatizator, organayzer"
            " | держатель телефона, ароматизатор | phone holder"),
          N("tow-bars", "Tirkama moslamalari (farkop)", "Тиркама мосламалари (фаркоп)", "Фаркопы", "Tow bars",
            "farkop, farkop sharigi | фаркоп | towbar, tow hitch"),
      )),
)

# Oldingi versiyadagi (15 ta yuqori kategoriya) slug → yangi daraxtdagi slug.
# Ko'pchiligi o'zgarmagan (identik) — mavjud qismlar va narx qoidalari o'z kategoriyasida qoladi.
LEGACY_SLUGS: dict[str, str] = {
    "engine": "engine",
    "transmission": "transmission",
    "suspension": "suspension",
    "brakes": "brakes",
    "steering": "steering",
    "electrical": "electrical",
    "cooling": "cooling",
    "fuel-system": "fuel-system",
    "exhaust": "exhaust",
    "body": "body",
    "lighting": "lighting",
    "filters": "filters",
    "interior": "interior",
    "climate": "climate",
    "wheels": "tyres-wheels",  # "G'ildiraklar va disklar" → "Shinalar va disklar"
}

# Oldingi versiya yozgan nomlar (slug → (uz, uz-cyrl, ru, en)). Admin o'zgartirmagan (aynan shu qiymat turgan)
# nomlar yangilanadi; admin tahrirlagan nomlarga `--keep-edits` rejimida tegilmaydi.
LEGACY_NAMES: dict[str, tuple[str, str, str, str]] = {
    "engine": ("Dvigatel", "Двигатель", "Двигатель", "Engine"),
    "transmission": ("Transmissiya", "Трансмиссия", "Трансмиссия", "Transmission"),
    "suspension": ("Osma (podveska)", "Осма (подвеска)", "Подвеска", "Suspension"),
    "brakes": ("Tormoz tizimi", "Тормоз тизими", "Тормозная система", "Brakes"),
    "steering": ("Rul boshqaruvi", "Руль бошқаруви", "Рулевое управление", "Steering"),
    "electrical": ("Elektr jihozlari", "Электр жиҳозлари", "Электрооборудование", "Electrical"),
    "cooling": ("Sovutish tizimi", "Совутиш тизими", "Система охлаждения", "Cooling"),
    "fuel-system": ("Yonilg‘i tizimi", "Ёнилғи тизими", "Топливная система", "Fuel system"),
    "exhaust": ("Chiqarish tizimi", "Чиқариш тизими", "Выхлопная система", "Exhaust"),
    "body": ("Kuzov", "Кузов", "Кузов", "Body"),
    "lighting": ("Yoritish (faralar)", "Ёритиш (фаралар)", "Освещение (фары)", "Lighting"),
    "filters": ("Filtrlar", "Фильтрлар", "Фильтры", "Filters"),
    "interior": ("Salon", "Салон", "Салон", "Interior"),
    "climate": ("Konditsioner va isitish", "Кондиционер ва иситиш", "Климат и кондиционер", "Climate / AC"),
    "wheels": ("G‘ildiraklar va disklar", "Ғилдираклар ва дисклар", "Колёса и диски", "Wheels"),
}


def iter_nodes(nodes=CATEGORY_TREE, parent: Node | None = None, level: int = 0) -> Iterator[tuple[Node, Node | None, int, int]]:
    """Daraxtni chuqurlik bo'yicha aylanadi: (tugun, ota tugun, daraja 0..2, sort_order). Ota har doim boladan oldin."""
    for index, node in enumerate(nodes, 1):
        yield node, parent, level, index * 10
        yield from iter_nodes(node.children, node, level + 1)
