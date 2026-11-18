"""Score a model checkpoint on held-out Kazakh and Russian search dialogues."""

import argparse
import json
import re
from dataclasses import asdict
from time import perf_counter

from bot import MODEL_ID, ROOT, Model, Search


def normalized_query(value):
    if value is None:
        return None
    value = " ".join(value.casefold().split())
    for brand in ("samsung galaxy ", "samsung ", "google ", "xiaomi "):
        if value.startswith(brand):
            value = value.removeprefix(brand)
            break
    value = re.sub(r"(?<=\w)[- ]+(?=\d)", "", value)
    return {"телефон": "смартфон", "мобильный телефон": "смартфон"}.get(value, value)


def run(model, dialogues):
    turns = exact = correct_dialogues = invalid = 0
    fields = dict.fromkeys(asdict(Search()), 0)
    errors = []
    started = perf_counter()
    for dialogue in dialogues:
        current = Search()
        all_correct = True
        for turn in dialogue["turns"]:
            turns += 1
            expected = turn["expected"]
            try:
                current = model.predict(current, turn["message"])
                actual = asdict(current)
            except (ValueError, TypeError) as error:
                invalid += 1
                all_correct = False
                errors.append({"message": turn["message"], "invalid": str(error)})
                continue
            mismatches = {}
            for key, value in expected.items():
                predicted = actual[key]
                matched = predicted == value
                if key == "query":
                    matched = normalized_query(predicted) == normalized_query(value)
                if matched:
                    fields[key] += 1
                else:
                    mismatches[key] = {"expected": value, "actual": predicted}
            if mismatches:
                all_correct = False
                errors.append({"message": turn["message"], "mismatches": mismatches})
            else:
                exact += 1
        correct_dialogues += all_correct
    return {
        "turns": turns,
        "exact_turns": exact,
        "invalid_turns": invalid,
        "dialogues": len(dialogues),
        "exact_dialogues": correct_dialogues,
        "correct_by_field": fields,
        "seconds": round(perf_counter() - started, 1),
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=MODEL_ID)
    parser.add_argument("--adapter")
    parser.add_argument("--raw", action="store_true", help="Score Qwen without explicit filter rules")
    parser.add_argument("--dataset", type=str, default=str(ROOT / "data/evaluation.jsonl"))
    args = parser.parse_args()
    with open(args.dataset, encoding="utf-8") as file:
        dialogues = [json.loads(line) for line in file]
    result = run(Model(args.model, args.adapter, apply_filters=not args.raw), dialogues)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
