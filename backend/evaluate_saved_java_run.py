"""Evaluate an existing Java training run without retraining or test-set tuning.

The operating threshold is selected once from validation scores by maximum F1;
the held-out test split is then scored at that fixed threshold. This script only
uses saved feature vectors and pair labels produced by ``train.py``.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from transformers import RobertaConfig

from graphcodebert.model import RobertaClassificationHead
from training_data import metrics


def load_vectors(run: Path, pairs: dict) -> dict[str, np.ndarray]:
    ids = {identifier for rows in pairs.values() for pair in rows for identifier in pair[:2]}
    return {identifier: np.load(run / "features" / (hashlib.sha256(identifier.encode()).hexdigest() + ".npy"))
            for identifier in ids}


def scores(head, rows, vectors, batch_size=256):
    values = []
    head.eval()
    with torch.no_grad():
        for start in range(0, len(rows), batch_size):
            batch = rows[start:start + batch_size]
            left = torch.tensor(np.asarray([vectors[a] for a, _, _ in batch]), dtype=torch.float32)
            right = torch.tensor(np.asarray([vectors[b] for _, b, _ in batch]), dtype=torch.float32)
            values.extend(torch.softmax(head.forward_vectors(left, right), dim=-1)[:, 1].tolist())
    return np.asarray(values, dtype=float)


def select_f1_threshold(labels, scores):
    labels, scores = np.asarray(labels, dtype=int), np.asarray(scores, dtype=float)
    order = np.argsort(-scores, kind="stable")
    sorted_scores, sorted_labels = scores[order], labels[order]
    ends = np.r_[np.flatnonzero(sorted_scores[:-1] != sorted_scores[1:]), len(sorted_scores) - 1]
    true_positive = np.cumsum(sorted_labels)[ends]
    predicted = ends + 1
    false_positive = predicted - true_positive
    positives = int(labels.sum())
    false_negative = positives - true_positive
    f1 = np.divide(2 * true_positive, 2 * true_positive + false_positive + false_negative,
                   out=np.zeros_like(true_positive, dtype=float), where=(2 * true_positive + false_positive + false_negative) != 0)
    precision = np.divide(true_positive, predicted, out=np.zeros_like(true_positive, dtype=float), where=predicted != 0)
    recall = np.divide(true_positive, positives, out=np.zeros_like(true_positive, dtype=float), where=positives != 0)
    # Deterministic tie-break: F1, then precision, then recall, then higher threshold.
    index = max(range(len(ends)), key=lambda i: (float(f1[i]), float(precision[i]), float(recall[i]), float(sorted_scores[ends[i]])))
    return float(sorted_scores[ends[index]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="Existing train.py output directory")
    parser.add_argument("--output", required=True, help="New metrics JSON file")
    args = parser.parse_args()
    run, output = Path(args.run).resolve(), Path(args.output).resolve()
    if output.exists():
        raise SystemExit(f"Refusing to overwrite {output}")
    pairs = json.loads((run / "pairs.json").read_text(encoding="utf-8"))
    if not all(split in pairs for split in ("valid", "test")):
        raise SystemExit("Training run has no valid/test pair data")
    started = time.perf_counter()
    vectors = load_vectors(run, pairs)
    head = RobertaClassificationHead(RobertaConfig(hidden_size=768, hidden_dropout_prob=.1))
    head.load_state_dict(torch.load(run / "model.bin", map_location="cpu", weights_only=True), strict=True)
    valid_scores = scores(head, pairs["valid"], vectors)
    threshold = select_f1_threshold([row[2] for row in pairs["valid"]], valid_scores)
    validation = metrics([row[2] for row in pairs["valid"]], valid_scores, threshold)
    test_scores = scores(head, pairs["test"], vectors)
    test = metrics([row[2] for row in pairs["test"]], test_scores, threshold)
    report = {
        "format": "clonescope-java-heldout-evaluation-v1",
        "encoder": "microsoft/graphcodebert-base",
        "training_mode": "frozen_encoder_trained_pair_head",
        "threshold": threshold,
        "threshold_selection": "maximum validation F1; held-out test was not used for threshold selection",
        "validation": validation,
        "test": test,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "eligible_for_serving": False,
        "validated_language_pairs": ["java:java"],
        "limitations": "Java BigCloneBench sampled pilot. This measures binary Java clone labels only; it is not Python accuracy, four-type accuracy, or proof of behavior equivalence.",
        "source_training_run": run.name,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
