"""Run a transparent controlled Python clone-detection evaluation.

This is intentionally an evaluation suite, not training data. It measures the
current production rules plus base GraphCodeBERT embeddings on independently
listed validation and test pairs. It must not be described as a public or
representative Python benchmark.
"""
import argparse
import json
import os
import time
from pathlib import Path

import numpy as np

from config import get_settings
from detector import UploadedFile, run_detection
from graphcodebert.engine import GraphCodeBERTEngine
from training_data import metrics


VALIDATION = [
    (1, "def add(values):\n    total = 0\n    for value in values:\n        total += value\n    return total\n",
     "def sum_items(items):\n    amount = 0\n    for item in items:\n        amount += item\n    return amount\n"),
    (1, "def even(values):\n    output = []\n    for value in values:\n        if value % 2 == 0:\n            output.append(value)\n    return output\n",
     "def evens(numbers):\n    return [number for number in numbers if number % 2 == 0]\n"),
    (1, "def factorial(number):\n    result = 1\n    for value in range(2, number + 1):\n        result *= value\n    return result\n",
     "def fact(n):\n    if n <= 1:\n        return 1\n    return n * fact(n - 1)\n"),
    (1, "def largest(values):\n    best = values[0]\n    for value in values[1:]:\n        if value > best:\n            best = value\n    return best\n",
     "def maximum(numbers):\n    return max(numbers)\n"),
    (1, "def magnitude(value):\n    if value < 0:\n        return -value\n    return value\n",
     "def absolute(number):\n    return abs(number)\n"),
    (0, "def add(values):\n    return sum(values)\n", "def product(values):\n    result = 1\n    for value in values:\n        result *= value\n    return result\n"),
    (0, "def reverse(text):\n    return text[::-1]\n", "def sort_text(text):\n    return ''.join(sorted(text))\n"),
    (0, "def count(values):\n    return len(values)\n", "def unique(values):\n    return list(dict.fromkeys(values))\n"),
    (0, "def is_even(number):\n    return number % 2 == 0\n", "def greeting(name):\n    return 'Hello ' + name\n"),
    (0, "def minimum(values):\n    return min(values)\n", "def average(values):\n    return sum(values) / len(values)\n"),
]

TEST = [
    (1, "def frequency(values):\n    result = {}\n    for value in values:\n        if value in result:\n            result[value] += 1\n        else:\n            result[value] = 1\n    return result\n",
     "def counts(items):\n    output = {}\n    for item in items:\n        output[item] = output.get(item, 0) + 1\n    return output\n"),
    (1, "def deduplicate(values):\n    output = []\n    for value in values:\n        if value not in output:\n            output.append(value)\n    return output\n",
     "def unique_items(items):\n    return list(dict.fromkeys(items))\n"),
    (1, "def triangular(number):\n    total = 0\n    for value in range(1, number + 1):\n        total += value\n    return total\n",
     "def triangle(n):\n    return n * (n + 1) // 2\n"),
    (1, "def contains(values, target):\n    for value in values:\n        if value == target:\n            return True\n    return False\n",
     "def has_item(items, needle):\n    return needle in items\n"),
    (1, "def total(values):\n    answer = 0\n    for value in values:\n        answer = answer + value\n    return answer\n",
     "def total(values):\n    amount = 0\n    for value in values:\n        amount += value\n    return amount\n"),
    (0, "def factorial(number):\n    if number <= 1:\n        return 1\n    return number * factorial(number - 1)\n", "def fibonacci(number):\n    if number < 2:\n        return number\n    return fibonacci(number - 1) + fibonacci(number - 2)\n"),
    (0, "def uppercase(text):\n    return text.upper()\n", "def parse_number(text):\n    return int(text)\n"),
    (0, "def find_index(values, target):\n    return values.index(target)\n", "def remove_item(values, target):\n    values.remove(target)\n    return values\n"),
    (0, "def all_positive(values):\n    return all(value > 0 for value in values)\n", "def any_negative(values):\n    return any(value < 0 for value in values)\n"),
    (0, "def square(value):\n    return value * value\n", "def cube(value):\n    return value * value * value\n"),
]


def run_split(cases, engine):
    labels, predictions, types = [], [], []
    for index, (label, left, right) in enumerate(cases):
        result = run_detection([UploadedFile(f"left_{index}.py", left), UploadedFile(f"right_{index}.py", right)],
                               threshold=.5, engine=engine)
        labels.append(label)
        predictions.append(1 if result.clone_pairs else 0)
        types.append(result.clone_pairs[0].clone_type if result.clone_pairs else None)
    report = metrics(labels, predictions, .5)
    report["detected_types"] = types
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="New metrics JSON destination")
    args = parser.parse_args()
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit(f"Refusing to overwrite {output}")
    # The evaluator must be reproducible offline and must not pause while a
    # transient proxy/network failure retries a model download.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    settings = get_settings()
    settings.DETECTION_ENGINE = "full"
    settings.BATCH_SIZE = 4
    started = time.perf_counter()
    real = GraphCodeBERTEngine(device="cpu", saved_model_path="")
    if not real.supports_semantics:
        raise SystemExit("GraphCodeBERT base model did not load")
    source_codes = list(dict.fromkeys(code for _, left, right in VALIDATION + TEST for code in (left, right)))
    vectors = real.embed_batch(source_codes, ["python"] * len(source_codes))
    cache = {code.strip(): vector for code, vector in zip(source_codes, vectors)}

    class CachedEngine:
        supports_semantics = True
        is_fine_tuned = False
        def embed_batch(self, codes, languages):
            return np.asarray([cache[code.strip()] for code in codes])

    engine = CachedEngine()
    report = {
        "format": "clonescope-python-controlled-evaluation-v1",
        "encoder": "microsoft/graphcodebert-base",
        "training_mode": "base GraphCodeBERT embedding detector; no Python fine-tuning",
        "threshold": .5,
        "threshold_selection": "production detector threshold; no threshold tuning on this suite",
        "validation": run_split(VALIDATION, engine),
        "test": run_split(TEST, engine),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "eligible_for_serving": False,
        "validated_language_pairs": ["python:python"],
        "limitations": "Controlled hand-authored Python suite (10 validation and 10 test pairs). It is a regression evaluation of the current detector, not a public or representative Python benchmark and not proof of behavior equivalence.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
