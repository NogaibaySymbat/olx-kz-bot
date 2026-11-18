"""Build synthetic Kazakh and mixed-language examples for the phone search."""

from dataclasses import asdict, replace

from bot import ROOT, Search, json_text, messages


PHONES = (
    ("айфон он бір", "iPhone 11", 64),
    ("айфон 12 мини", "iPhone 12 mini", 128),
    ("айфон 14 про", "iPhone 14 Pro", 128),
    ("iPhone 16 Pro Max", "iPhone 16 Pro Max", 256),
    ("самсунг s21", "Samsung Galaxy S21", 128),
    ("Galaxy A14", "Samsung Galaxy A14", 64),
    ("S24 Ultra", "Samsung Galaxy S24 Ultra", 512),
    ("самсунг А35", "Samsung Galaxy A35", 256),
    ("редми ноут 12", "Xiaomi Redmi Note 12", 128),
    ("редми 13с", "Xiaomi Redmi 13C", 128),
    ("поко X6", "POCO X6", 256),
    ("гугл пиксель 7", "Google Pixel 7", 128),
    ("Nothing Phone 2", "Nothing Phone 2", 256),
    ("онор 90", "Honor 90", 256),
    ("оппо рено 10", "OPPO Reno 10", 256),
    ("OnePlus 12", "OnePlus 12", 512),
    ("realme C55", "realme C55", 128),
    ("виво Y36", "vivo Y36", 128),
    ("моторола edge 40", "Motorola Edge 40", 256),
    ("Huawei Nova 11", "Huawei Nova 11", 256),
)

CITIES = (
    ("Алматы", "Алматыдан", "almaty"),
    ("Астана", "Астанадан", "astana"),
    ("Шымкент", "Шымкенттен", "shymkent"),
    ("Қарағанды", "Қарағандыдан", "karaganda"),
    ("Ақтөбе", "Ақтөбеден", "aktobe"),
)


def synthetic_examples(phones):
    for index, (name, canonical, storage) in enumerate(phones):
        city, origin, city_key = CITIES[index % len(CITIES)]
        new_city, new_origin, new_city_key = CITIES[(index + 1) % len(CITIES)]
        other_name, other_canonical, _ = phones[(index + 1) % len(phones)]
        budget = 80 + 10 * index
        minimum = budget - 35
        newer_budget = budget - 15
        empty = Search()
        item = Search(query=canonical)
        with_city = replace(item, city=city_key)
        capped = replace(with_city, max_price=budget * 1000)
        with_range = replace(capped, min_price=minimum * 1000)
        full = replace(with_range, storage_gb=storage, condition="used")
        yield empty, f"{name} керек", item
        yield empty, f"{name} іздеймін, {city}", with_city
        yield empty, f"{origin} {budget} мыңға дейін {name} керек", capped
        yield empty, f"{city}, {name}, бюджет до {budget} тыс тенге", capped
        yield empty, f"{name} бар ма? {budget} мыңнан аспасын, {origin} қараймын", capped
        yield empty, f"{name} {city} бағасы {minimum} мыңнан {budget} мыңға дейін", with_range
        yield empty, f"{origin} {name}, {storage} гб, б/у. {minimum}–{budget} мың", full
        yield empty, f"{city} {name} {storage}GB жаңа болса", replace(
            with_city, storage_gb=storage, condition="new"
        )
        yield capped, f"Тек {storage} ГБ болсын", replace(capped, storage_gb=storage)
        yield capped, f"Жоқ, {newer_budget} мыңнан аспасын", replace(
            capped, max_price=newer_budget * 1000
        )
        yield capped, f"{new_origin} ше?", replace(capped, city=new_city_key)
        yield full, f"Поменяй город на {new_city}", replace(full, city=new_city_key)
        yield full, "Қала маңызды емес", replace(full, city=None)
        yield full, "Бағасына шектеу қойма", replace(full, min_price=None, max_price=None)
        yield full, "Память любая", replace(full, storage_gb=None)
        yield full, "Жаңа да, қолданылған да болады", replace(full, condition=None)
        yield full, "Жаңасын ғана көрсет", replace(full, condition="new")
        yield capped, f"Төменгі шегі {minimum} мың болсын", with_range
        yield capped, f"Енді {other_name} ізде", replace(capped, query=other_canonical)


# Manually written test dialogues, with phone models separate from training rows.
TEST_DIALOGUES = [
    [
        ("Алматыдан 180 мыңға дейін iPhone 13 керек",
         Search("iPhone 13", "almaty", max_price=180000)),
        ("Тек 128 ГБ болсын", Search("iPhone 13", "almaty", max_price=180000, storage_gb=128)),
        ("Ал 150 мыңға дейін ше?", Search("iPhone 13", "almaty", max_price=150000, storage_gb=128)),
    ],
    [
        ("Астанада Pixel 8 іздеп жүрмін, жүз елу мыңға дейін",
         Search("Google Pixel 8", "astana", max_price=150000)),
        ("Қолданылғаны жарайды", Search("Google Pixel 8", "astana", max_price=150000, condition="used")),
        ("Бүкіл Қазақстан бойынша қарашы", Search("Google Pixel 8", max_price=150000, condition="used")),
    ],
    [
        ("Қарағандыда 95к-ға дейін редми ноут 11 бар ма?",
         Search("Xiaomi Redmi Note 11", "karaganda", max_price=95000)),
        ("128 гиг болса жақсы", Search("Xiaomi Redmi Note 11", "karaganda", max_price=95000, storage_gb=128)),
    ],
    [
        ("Шымкентте S23 Ultra керек, 200-ден 250 мыңға дейін, б/у",
         Search("Samsung Galaxy S23 Ultra", "shymkent", 200000, 250000, condition="used")),
        ("Жоғарғы шекті алып таста", Search("Samsung Galaxy S23 Ultra", "shymkent", 200000, condition="used")),
        ("Енді Алматыны қара", Search("Samsung Galaxy S23 Ultra", "almaty", 200000, condition="used")),
    ],
    [
        ("Ақтөбеде новый Poco F5 бар ма, максимум 160000",
         Search("POCO F5", "aktobe", max_price=160000, condition="new")),
        ("Жаңа немесе б/у — бәрібір", Search("POCO F5", "aktobe", max_price=160000)),
    ],
    [
        ("Сәлем", Search()),
        ("Айфон 15 про макс, бір терабайт іздеймін",
         Search("iPhone 15 Pro Max", storage_gb=1024)),
        ("Тек Астанадан. 500 мыңнан жоғары болмасын",
         Search("iPhone 15 Pro Max", "astana", max_price=500000, storage_gb=1024)),
    ],
    [
        ("Самсунг A52, Шымкент. Бюджет 70 мың",
         Search("Samsung Galaxy A52", "shymkent", max_price=70000)),
        ("А52 орнына тек A53", Search("Samsung Galaxy A53", "shymkent", max_price=70000)),
    ],
    [
        ("Жаңа смартфон іздеймін, бюджет елу мың",
         Search("смартфон", max_price=50000, condition="new")),
    ],
    [
        ("Ақтөбеден Айфон SE 2022, 64 гб, 75 000-нан қымбат болмасын",
         Search("iPhone SE 2022", "aktobe", max_price=75000, storage_gb=64)),
        ("Жадына талап жоқ", Search("iPhone SE 2022", "aktobe", max_price=75000)),
    ],
    [
        ("Қараганды Honor 200 керек 160мынга дейн",
         Search("Honor 200", "karaganda", max_price=160000)),
    ],
    [
        ("OnePlus 11, от 120 до 190 тыс в Алматы",
         Search("OnePlus 11", "almaty", 120000, 190000)),
        ("Бюджетті алып тасташы", Search("OnePlus 11", "almaty")),
    ],
    [
        ("Телефонға қап іздеймін", Search()),
    ],
]

BOT_DIALOGUES = [
    [
        ("Шымкенттен қырық бес мыңға дейін Galaxy A22 қараймын",
         Search("Samsung Galaxy A22", "shymkent", max_price=45000)),
        ("Астанаға ауыстыр, жады 64 гб",
         Search("Samsung Galaxy A22", "astana", max_price=45000, storage_gb=64)),
    ],
    [
        ("Алматыда iPhone 12 бар ма, бағасы 110–145 мың",
         Search("iPhone 12", "almaty", 110000, 145000)),
        ("Бағасы маңызды емес", Search("iPhone 12", "almaty")),
    ],
    [
        ("Нужен новый Redmi 12 на 128 GB в Караганде до 100 тыс",
         Search("Xiaomi Redmi 12", "karaganda", max_price=100000, storage_gb=128, condition="new")),
        ("Күйі бәрібір, 90 мыңнан қымбат болмасын",
         Search("Xiaomi Redmi 12", "karaganda", max_price=90000, storage_gb=128)),
    ],
    [
        ("Ақтөбеден 256 гиг iPhone 14 керек, 220 мыңнан аспасын",
         Search("iPhone 14", "aktobe", max_price=220000, storage_gb=256)),
        ("512 GB болсын. Баға өзгермесін",
         Search("iPhone 14", "aktobe", max_price=220000, storage_gb=512)),
    ],
    [
        ("Pixel 7a іздеймін. Жетпіс бес мыңға дейін",
         Search("Google Pixel 7a", max_price=75000)),
        ("Астана ғана, б/у болса", Search("Google Pixel 7a", "astana", max_price=75000, condition="used")),
    ],
    [
        ("Samsung Galaxy S20 FE, 160 000 теңгеге дейін, Алматы",
         Search("Samsung Galaxy S20 FE", "almaty", max_price=160000)),
        ("Алматыдан емес, Ақтөбеден қара", Search("Samsung Galaxy S20 FE", "aktobe", max_price=160000)),
    ],
    [
        ("Honor X8, 64 ГБ, бюджет 50 000", Search("Honor X8", max_price=50000, storage_gb=64)),
        ("Енді 70 мыңға дейін ғана", Search("Honor X8", max_price=70000, storage_gb=64)),
    ],
    [("Привет!", Search()), ("Зарядтағыш керек", Search())],
]


def rows(examples):
    for current, user, expected in examples:
        reply = {"role": "assistant", "content": json_text(asdict(expected))}
        yield {"messages": [*messages(current, user), reply]}


def write(name, records):
    with (ROOT / "data" / f"{name}.jsonl").open("w", encoding="utf-8") as file:
        for row in records:
            file.write(json_text(row) + "\n")


def write_dialogues(name, dialogues):
    write(name, (
        {"turns": [{"message": user, "expected": asdict(expected)} for user, expected in dialogue]}
        for dialogue in dialogues
    ))


def main():
    extra = [
        (Search(), "Жаңа телефон керек, 85 мыңға дейін",
         Search("смартфон", max_price=85000, condition="new")),
        (Search(), "жана смартфон караймын Алматдан 100мынга дейн",
         Search("смартфон", "almaty", max_price=100000, condition="new")),
        (Search(), "Қолданылған смартфон, 65к, Астана",
         Search("смартфон", "astana", max_price=65000, condition="used")),
        (Search(), "Кнопкалы телефон іздеймін", Search("кнопочный телефон")),
        (Search(), "Samsung Galaxy S22. Жүз мыңнан аспасын",
         Search("Samsung Galaxy S22", max_price=100000)),
        (Search(), "Қолданылған Asus Zenfone 9, тоқсан мыңға дейін",
         Search("ASUS Zenfone 9", max_price=90000, condition="used")),
        (Search(), "iPhone 14 Pro Max 1 терабайт Ақтөбе",
         Search("iPhone 14 Pro Max", "aktobe", storage_gb=1024)),
        (Search(), "iPhone 13 Pro 1 TB",
         Search("iPhone 13 Pro", storage_gb=1024)),
        (Search(), "Самсунг s22 плюс 128гб, бағасы 120к-ға дейін",
         Search("Samsung Galaxy S22 Plus", max_price=120000, storage_gb=128)),
        (Search(), "Сәлеметсіз бе!", Search()),
        (Search(), "Қайырлы күн", Search()),
        (Search(), "Ноутбук керек", Search()),
        (Search(), "iPhone 11-ге зарядтағыш керек", Search()),
        (Search(), "Телефон сатамын", Search()),
        (Search(), "Смартфонға қорғаныш әйнек қараймын", Search()),
    ]
    write("train", rows([*synthetic_examples(PHONES[:16]), *extra]))
    write("valid", rows(synthetic_examples(PHONES[16:])))
    write_dialogues("evaluation", TEST_DIALOGUES)
    write_dialogues("bot_evaluation", BOT_DIALOGUES)


if __name__ == "__main__":
    main()
