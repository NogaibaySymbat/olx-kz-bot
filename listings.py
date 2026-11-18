"""Read the public OLX.kz search page through Jina Reader."""

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urljoin, urlsplit
from urllib.request import Request, urlopen

from bot import olx_url
from filters import CITY_PATTERNS


READER = "https://r.jina.ai/"
OLX = "https://www.olx.kz/"
RESULT_LIMIT = 6
VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())
FIELDS = {"ad-card-title": "title", "ad-price": "price", "location-date": "location"}
CONDITIONS = {"б/у": "used", "новый": "new", "қолданылған": "used", "жаңа": "new"}
PRICE = re.compile(r"(\d+(?:[ \xa0\u202f]\d{3})*)(?:[,.](\d{1,2}))?\s*(?:тг\.?|₸|теңге)", re.I)
MODEL = re.compile(r"[a-z]*\d+[a-z]*")
CAPACITY = re.compile(r"(?<!\d)(\d{1,4})\s*(gb|гб|tb|тб)\b", re.I)


class ListingsError(Exception):
    pass


def safe_url(value, image=False):
    try:
        url = urlsplit(urljoin(OLX, value))
        host = url.hostname or ""
        if image:
            allowed = host.endswith(".olxcdn.com") and url.path.startswith("/v1/files/")
        else:
            allowed = host in {"www.olx.kz", "olx.kz"} and "/d/" in url.path
        if allowed and url.scheme == "https" and url.username is None and url.port in (None, 443):
            return url.geturl()
    except ValueError:
        pass
    return None


@dataclass
class Listing:
    title: list = field(default_factory=list)
    price: list = field(default_factory=list)
    location: list = field(default_factory=list)
    url: str | None = None
    image: str | None = None
    condition: str | None = None


class ListingParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.card = None
        self.depth = 0
        self.cards = []
        self.has_grid = False

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        kind = attrs.get("data-testid")
        if tag not in VOID_TAGS:
            self.stack.append((tag, kind))
        if kind == "listing-grid":
            self.has_grid = True
        if kind == "l-card":
            self.card = Listing()
            self.depth = len(self.stack)
        if self.card is None:
            return
        if tag == "a" and not self.card.url:
            self.card.url = safe_url(attrs.get("href") or "")
        if tag == "img" and not self.card.image:
            sources = [part.split()[0] for part in (attrs.get("srcset") or "").split(",") if part.strip()]
            sources = [*reversed(sources), attrs.get("src") or ""]
            self.card.image = next((url for source in sources if (url := safe_url(source, image=True))), None)
        if tag == "span" and attrs.get("title"):
            self.card.condition = CONDITIONS.get(attrs["title"].casefold(), self.card.condition)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break
        if self.card is not None and len(self.stack) < self.depth:
            self.cards.append(self.card)
            self.card = None

    def handle_data(self, data):
        if self.card is None or not data.strip():
            return
        for tag, kind in reversed(self.stack):
            if tag in {"style", "script", "svg"}:
                return
            if kind in FIELDS:
                getattr(self.card, FIELDS[kind]).append(data)
                return


def model_tokens(text):
    text = text.casefold()
    text = re.sub(r"(iphone|айфон|pixel|пиксель|galaxy|note|redmi|honor|poco|realme)(?=\d)", r"\1 ", text)
    text = re.sub(r"\b([асехм])(?=\d)", lambda match: match[1].translate(str.maketrans("асехм", "acexm")), text)
    return set(MODEL.findall(text))


def listing_price(parts):
    match = PRICE.search("".join(parts))
    if not match:
        return None
    whole, fraction = match.groups()
    amount = int("".join(whole.split()))
    return amount + float(f"0.{fraction}") if fraction else amount


def read_cards(html, search):
    parser = ListingParser()
    parser.feed(html)
    parser.close()
    cards = {}
    wanted_model = model_tokens(search.query)
    for card in parser.cards:
        title = " ".join("".join(card.title).split())
        if not (title and card.url and card.image) or not wanted_model <= model_tokens(title):
            continue
        if search.storage_gb:
            capacities = {
                int(size) * (1024 if unit.casefold() in {"tb", "тб"} else 1)
                for size, unit in CAPACITY.findall(title)
            }
            if capacities and search.storage_gb not in capacities:
                continue
        price = listing_price(card.price)
        if not price or (search.min_price and price < search.min_price) or (search.max_price and price > search.max_price):
            continue
        city = re.split(r",|\s+-\s+", "".join(card.location).strip(), maxsplit=1)[0]
        if search.city and not re.fullmatch(CITY_PATTERNS[search.city], city, re.I):
            continue
        if search.condition and card.condition != search.condition:
            continue
        cards[card.url] = {"title": title, "price": price, "city": city, "condition": card.condition,
                           "url": card.url, "image": card.image}
        if len(cards) >= RESULT_LIMIT:
            break
    if not parser.has_grid and not parser.cards:
        empty = re.search(r"ничего не найдено|(?:нашли|найдено) 0 объявлени|нет объявлений|хабарландыру табылмады", html, re.I)
        if not empty:
            raise ListingsError("provider_unavailable")
    return list(cards.values())


def same_search(expected, actual):
    try:
        target, received = urlsplit(expected), urlsplit(actual)
        return (
            received.scheme == "https" and received.hostname in {"www.olx.kz", "olx.kz"}
            and unquote(received.path).rstrip("/") == unquote(target.path).rstrip("/")
            and parse_qs(received.query) == parse_qs(target.query)
        )
    except ValueError:
        return False


def search_listings(search):
    target = olx_url(search)
    request = Request(READER + target, headers={
        "Accept": "application/json",
        "X-Respond-With": "html",
        "X-Target-Selector": "#mainContent",
        "X-Cache-Tolerance": "120",
        "X-Timeout": "15",
    })
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read(4_000_000))
    except HTTPError as error:
        with error:
            status = error.code
        raise ListingsError("rate_limit" if status == 429 else "provider_unavailable") from error
    except (URLError, TimeoutError, ValueError) as error:
        raise ListingsError("provider_unavailable") from error
    data = payload.get("data") if isinstance(payload, dict) and payload.get("code") == 200 else None
    if not isinstance(data, dict):
        raise ListingsError("provider_unavailable")
    final = data.get("finalUrl") or data.get("url")
    html = data.get("html") or data.get("content")
    if not isinstance(final, str) or not same_search(target, final) or not isinstance(html, str):
        raise ListingsError("provider_unavailable")
    return read_cards(html, search)
