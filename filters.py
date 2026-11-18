"""Apply explicit phone-search filters from the latest turn."""

import re


CITY_PATTERNS = {
    "almaty": r"алмат\w*|алма[ -]ата\w*|almaty",
    "astana": r"астан\w*|нур[ -]султан\w*|astana",
    "shymkent": r"[шч][иы]мкент\w*|shymkent",
    "karaganda": r"[қк]ара[ғг]анд\w*|karaganda",
    "aktobe": r"а[қк]т[өо]б\w*|aktobe",
}
NUMBERS = {
    "нөл": 0, "бір": 1, "екі": 2, "үш": 3, "төрт": 4, "бес": 5,
    "алты": 6, "жеті": 7, "сегіз": 8, "тоғыз": 9, "он": 10,
    "жиырма": 20, "отыз": 30, "қырық": 40, "елу": 50, "алпыс": 60,
    "жетпіс": 70, "сексен": 80, "тоқсан": 90, "жүз": 100,
}
WORD = "(?:" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + ")"
WORD_NUMBER = rf"{WORD}(?:\s+{WORD}){{0,2}}"
NUMBER = rf"(?:\d{{1,3}}(?:[ .]\d{{3}}){{1,4}}|\d{{1,12}})(?:[,.]\d{{1,3}})?|{WORD_NUMBER}"
SCALE = r"миллион\w*|млн\b|м[ыі][ңн]\w*|тыс\w*|[kк](?!\w)"
AMOUNT = re.compile(rf"(?<!\w)(?P<number>{NUMBER})(?:\s*(?P<scale>{SCALE}))?(?!\w)")
STORAGE = re.compile(rf"(?<!\w)(?P<number>\d{{1,4}}|{WORD_NUMBER})\s*(?P<unit>[гg][бb]|гиг\w*|[тt][бb]|терабайт\w*)(?!\w)")
PRICE_SUBJECT = re.compile(r"бағ|бага|бюджет|цен[ауы]|ш[еэ]к")
UPPER = re.compile(r"^\s*(?:[-–—](?:дан|ден|тан|тен|нан|нен|ға|ге|қа|ке)\s*)?(?:дей[іи]н|дейн|аспасын|жоғары болмасын|қымбат болмасын)")
LOWER = re.compile(r"^\s*(?:[-–—](?:дан|ден|тан|тен|нан|нен)\s*)?(?:бастап|жоғары(?!\s+болмасын))")
RANGE = re.compile(r"\s*(?:[-–—]|[-–—](?:дан|ден|тан|тен|нан|нен)|до)\s*")
FROM_SUFFIX = re.compile(r"(?:дан|ден|тан|тен|нан|нен)$")
CLEAR = re.compile(r"алып таста|шектеу қойма|шектеусіз|убери|сними|без ограничен")
FLEXIBLE = re.compile(r"маңызды емес|бәр[іи]б[іи]р|люб(?:ая|ой|ое)|неваж|талап жоқ")


def number(value):
    if value[0].isdigit():
        value = value.replace(" ", "")
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):
            value = value.replace(".", "")
        return float(value.replace(",", "."))
    total = 0
    for word in value.split():
        if word == "жүз":
            total = max(1, total) * 100
        else:
            total += NUMBERS[word]
    return total


def amount(match, inherited_scale=None):
    scale = match["scale"] or inherited_scale
    unit = 1
    if scale:
        unit = 1_000_000 if scale.startswith(("млн", "миллион")) else 1_000
    return round(number(match["number"]) * unit)


def prices(message, current, storage_match):
    minimum, maximum = current.min_price, current.max_price
    if PRICE_SUBJECT.search(message) and (CLEAR.search(message) or FLEXIBLE.search(message)):
        if re.search(r"жоғарғы|верхн", message):
            return minimum, None
        if re.search(r"төменгі|нижн", message):
            return None, maximum
        return None, None

    amounts = []
    for match in AMOUNT.finditer(message):
        if storage_match and match.start() < storage_match.end() and match.end() > storage_match.start():
            continue
        amounts.append(match)

    for left, right in zip(amounts, amounts[1:]):
        between = message[left.end():right.start()]
        from_amount = (
            between.isspace() and FROM_SUFFIX.search(left["scale"] or "")
            and UPPER.match(message[right.end():])
        )
        if RANGE.fullmatch(between) or from_amount:
            lower = amount(left, right["scale"] if number(left["number"]) < 1000 else None)
            upper = amount(right, left["scale"] if number(right["number"]) < 1000 else None)
            if lower >= 1000 and upper >= lower:
                return lower, upper

    for match in amounts:
        before, after = message[:match.start()], message[match.end():]
        value = amount(match)
        if value < 1000:
            continue
        if LOWER.match(after) or re.search(r"\bот\s*$|төменгі\s+шегі\s*$|\bминимум\s*$", before):
            minimum = value
        elif (match["scale"] or (value >= 10000 and match["number"].isdigit()) or UPPER.match(after)
              or re.search(r"\b(?:до|максимум)\s*$", before)
              or re.search(r"₸|теңге|\bтг", after[:8]) or PRICE_SUBJECT.search(before[-18:])):
            maximum = value
    return minimum, maximum


def explicit_filters(message, current):
    message = " ".join(message.casefold().split())
    city = current.city
    locations = [
        (match.start(), key)
        for key, names in CITY_PATTERNS.items()
        for match in re.finditer(rf"(?<!\w)(?:{names})(?!\w)", message)
    ]
    if locations:
        city = max(locations)[1]
    if re.search(r"(?:бүкіл|барлық|весь|всему)\s+[қк]аза[қх]стан|қазақстан бойынша|вся страна", message):
        city = None
    if re.search(r"қала|қаласы|город", message) and (FLEXIBLE.search(message) or CLEAR.search(message)):
        city = None

    new = bool(re.search(r"(?<!\w)(?:жа[ңн]а\w*|нов(?:ый|ое|ая|ого|ые|ых|ым|ую))(?!\w)", message))
    used = bool(re.search(r"қолданылған\w*|қолданыста болған|(?<!\w)б(?:\s*/\s*)?у\b|подержан\w*", message))
    condition = current.condition
    if (new and used) or (re.search(r"состояние|күйі", message) and FLEXIBLE.search(message)):
        condition = None
    elif new or used:
        condition = "new" if new else "used"

    storage = current.storage_gb
    storage_match = STORAGE.search(message)
    if storage_match:
        scale = 1024 if storage_match["unit"].startswith(("т", "t")) else 1
        storage = round(number(storage_match["number"]) * scale)
    elif re.search(r"жад|жады|памят", message) and (FLEXIBLE.search(message) or CLEAR.search(message)):
        storage = None

    minimum, maximum = prices(message, current, storage_match)
    return {
        "city": city, "min_price": minimum, "max_price": maximum,
        "storage_gb": storage, "condition": condition,
    }


def no_phone_request(message):
    text = message.casefold().strip(" !.?,")
    if text in {"сәлем", "сәлеметсіз бе", "қайырлы күн", "привет", "здравствуйте"}:
        return True
    return bool(re.match(
        r"^(?:телефонға\s+|смартфонға\s+)?(?:қап\b|чехол\b|зарядтағыш\b|қорғаныш әйнек\b|ноутбук\b)",
        text,
    ))
