"""Kazakh-language search for phones on OLX.kz."""

import argparse
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote, urlencode

from filters import explicit_filters, no_phone_request


ROOT = Path(__file__).resolve().parent
MODEL_ID = "mlx-community/Qwen3-1.7B-4bit"
DEFAULT_ADAPTER = ROOT / "adapter"
CITIES = {
    "almaty": ("Алматы", "alma-ata"),
    "astana": ("Астана", "astana"),
    "shymkent": ("Шымкент", "shymkent"),
    "karaganda": ("Қарағанды", "karaganda"),
    "aktobe": ("Ақтөбе", "aktobe"),
}
OLX_PHONES = "https://www.olx.kz/elektronika/telefony-i-aksesuary/mobilnye-telefony-smartfony"
OLX_CAPACITIES = {4: 1, 8: 2, 16: 3, 32: 4, 64: 5, 128: 6, 256: 7, 512: 8, 1024: 9}
SYSTEM = """Turn Kazakh and Russian messages into a search for phones.
Input: current_search and message. Return the updated search as a flat JSON object.
Use exactly six top-level keys. Do not wrap the output in current_search.
Example: «Алматыда Pixel 6 керек, 90 мыңға дейін» →
{"query":"Google Pixel 6","city":"almaty","min_price":null,"max_price":90000,"storage_gb":null,"condition":null}
query: concise phone brand and model, or the Russian name of a general phone category.
Leave query null if a phone is not requested.
city: almaty, astana, shymkent, karaganda, aktobe, or null.
Prices: integer tenge. мың, тыс and к after a price mean thousand. дейін, аспасын and до set max_price;
бастап and от set min_price. A single stated budget is max_price.
storage_gb: phone storage in GB, separate from query. 1 TB = 1024 GB.
condition: new, used, or null. Keep unspecified fields null.
Preserve fields on corrections and follow-ups. Clear an explicitly removed filter.
A request for a different phone changes query; keep the other search filters.
For accessories, instructions about language, or greetings, keep the current search."""


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class Search:
    query: str | None = None
    city: str | None = None
    min_price: int | None = None
    max_price: int | None = None
    storage_gb: int | None = None
    condition: str | None = None

    @classmethod
    def parse(cls, response, filters=None):
        response = response.strip()
        if response.startswith("```") and response.endswith("```"):
            response = response.split("\n", 1)[-1][:-3].strip()
        value = json.loads(response)
        if not isinstance(value, dict) or set(value) != set(asdict(cls())):
            raise ValueError("Unexpected search fields")
        if filters is not None:
            value.update(filters)
        query = value["query"]
        if query is not None:
            if not isinstance(query, str) or not 0 < len(query.strip()) <= 100:
                raise ValueError("Invalid search phrase")
            value["query"] = " ".join(query.split())
        if value["city"] is not None and value["city"] not in tuple(CITIES):
            raise ValueError("Unknown city")
        if value["condition"] not in (None, "new", "used"):
            raise ValueError("Unknown condition")
        for field in ("min_price", "max_price", "storage_gb"):
            number = value[field]
            if number is not None and (type(number) is not int or number <= 0):
                raise ValueError(f"Invalid {field}")
        minimum, maximum = value["min_price"], value["max_price"]
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError("Inverted price range")
        return cls(**value)


def messages(current, message):
    return [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": json_text({"current_search": asdict(current), "message": message}),
        },
    ]


def olx_url(search):
    if not search.query:
        return None
    path = OLX_PHONES
    if search.city:
        path += "/" + CITIES[search.city][1]
    keywords = search.query.casefold()
    capacity = OLX_CAPACITIES.get(search.storage_gb)
    if search.storage_gb and capacity is None:
        keywords += f" {search.storage_gb}"
    path += "/q-" + quote("-".join(keywords.split()), safe="") + "/"
    filters = {
        "search[filter_float_price:from]": search.min_price,
        "search[filter_float_price:to]": search.max_price,
        "search[filter_enum_state][0]": search.condition,
        "search[filter_enum_capacity][0]": capacity,
    }
    params = urlencode({key: value for key, value in filters.items() if value is not None})
    return f"{path}?{params}" if params else path


class Model:
    def __init__(self, model_path, adapter_path=None, apply_filters=True):
        os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "huggingface"))
        from mlx_lm import generate, load

        self.generate = generate
        self.apply_filters = apply_filters
        self.model, self.tokenizer = load(model_path, adapter_path=adapter_path)

    def predict(self, current, message):
        if self.apply_filters and no_phone_request(message):
            return current
        prompt = self.tokenizer.apply_chat_template(
            messages(current, message.strip()),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        response = self.generate(
            self.model, self.tokenizer, prompt=prompt, max_tokens=160, verbose=False
        )
        filters = explicit_filters(message, current) if self.apply_filters else None
        return Search.parse(response, filters)


def describe(search):
    details = [search.query]
    if search.city:
        details.append(CITIES[search.city][0])
    if search.storage_gb:
        details.append(f"{search.storage_gb} ГБ")
    if search.min_price:
        details.append(f"{search.min_price:,} ₸ бастап".replace(",", " "))
    if search.max_price:
        details.append(f"{search.max_price:,} ₸ дейін".replace(",", " "))
    if search.condition:
        details.append("жаңа" if search.condition == "new" else "қолданылған")
    return " · ".join(details)


def add_model_options(parser):
    parser.add_argument("--model", default=MODEL_ID, help="Local model path or Hugging Face ID")
    adapters = parser.add_mutually_exclusive_group()
    adapters.add_argument("--adapter", help="Path to a trained MLX adapter")
    adapters.add_argument("--base", action="store_true", help="Load the base model")


def adapter_path(args):
    if not args.base and args.adapter is None and (DEFAULT_ADAPTER / "adapters.safetensors").is_file():
        return str(DEFAULT_ADAPTER)
    return args.adapter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_model_options(parser)
    args = parser.parse_args()
    print("Qwen жүктелуде…", flush=True)
    model = Model(args.model, adapter_path(args))
    current = Search()
    print("Қандай телефон іздейсіз? /new — жаңа іздеу · /quit — шығу")
    while True:
        try:
            message = input("Сіз > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if message == "/quit":
            return
        if message == "/new":
            current = Search()
            print("Бот > Қандай телефон іздейсіз?")
            continue
        if not message:
            continue
        if len(message) > 500:
            print("Бот > Сұрағыңызды 500 таңбаға дейін қысқартыңыз.")
            continue
        try:
            current = model.predict(current, message)
        except (ValueError, TypeError):
            print("Бот > Сұрағыңызды басқаша жазып көріңіз.")
            continue
        if link := olx_url(current):
            print(f"Бот > {describe(current)}\n{link}")
        else:
            print("Бот > Қандай телефон іздейсіз? Моделін немесе брендін жазыңыз.")


if __name__ == "__main__":
    main()
