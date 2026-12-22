"""Read validated offline evaluation artifacts for the Benchmarks screen.

This module intentionally reports only metrics that an experiment recorded from
labelled pairs. It never estimates precision/recall from user uploads and never
ships literature baseline figures as if they were CloneScope measurements.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ARTIFACT = Path(__file__).resolve().parent / "saved_models" / "model.json"
EVALUATION_REPORTS = Path(__file__).resolve().parent / "evaluation_reports"
_SPLITS = ("validation", "test")
_PROJECT_LANGUAGES = frozenset({"java", "python"})


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _evaluation(split: str, source: dict[str, Any]) -> dict[str, Any] | None:
    row = source.get(split)
    if not isinstance(row, dict):
        return None
    try:
        tp, fp, fn, tn = (int(row[key]) for key in ("tp", "fp", "fn", "tn"))
        examples = int(row["examples"])
    except (KeyError, TypeError, ValueError):
        return None
    precision, recall, f1 = (_number(row.get(key)) for key in ("precision", "recall", "f1"))
    if (min(tp, fp, fn, tn, examples) < 0 or examples != tp + fp + fn + tn
            or precision is None or recall is None or f1 is None
            or not all(0 <= value <= 1 for value in (precision, recall, f1))):
        return None
    return {
        "split": split,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn, "examples": examples,
        "precision": precision, "recall": recall, "f1": f1,
        "precision_wilson_lower_95": _number(row.get("precision_wilson_lower_95")),
    }


def _combined(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not rows:
        return None
    tp = sum(row["tp"] for row in rows)
    fp = sum(row["fp"] for row in rows)
    fn = sum(row["fn"] for row in rows)
    tn = sum(row["tn"] for row in rows)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "examples": tp + fp + fn + tn,
            "precision": precision, "recall": recall, "f1": f1}


def _language_pairs(raw: dict[str, Any]) -> list[str]:
    """Read explicit language metadata, with a conservative legacy fallback."""
    pairs = raw.get("validated_language_pairs")
    if isinstance(pairs, list) and all(isinstance(pair, str) for pair in pairs) and pairs:
        return pairs
    description = " ".join(str(raw.get(key, "")) for key in ("scope", "limitations", "training_mode")).lower()
    if "java" in description:
        return ["java:java"]
    if "python" in description:
        return ["python:python"]
    if "c" in description:
        return ["c:c"]
    return []


def _is_project_language_evaluation(pairs: list[str]) -> bool:
    return bool(pairs) and all(set(pair.split(":")) <= _PROJECT_LANGUAGES for pair in pairs)


def _empty() -> dict[str, Any]:
    return {"runs": [], "summary": {"evaluation_count": 0, "macro": None, "pooled": None,
                                       "average_experiment_seconds": None}}


def _artifact_paths(artifact: Path | None) -> list[Path]:
    if artifact is not None:
        return [artifact]
    paths = [ARTIFACT]
    if EVALUATION_REPORTS.is_dir():
        paths.extend(sorted(EVALUATION_REPORTS.glob("*.json")))
    # Training runs are intentionally local/ignored; only published metrics-only
    # reports belong in the hosted application.
    unique = []
    for path in paths:
        if path not in unique:
            unique.append(path)
    return unique


def load_benchmarks(artifact: Path | None = None) -> dict[str, Any]:
    """Return only valid measured evaluations plus transparent aggregate values."""
    runs = []
    seen_digests = set()
    for candidate in _artifact_paths(artifact):
        if not candidate.is_file():
            continue
        try:
            contents = candidate.read_bytes()
            raw = json.loads(contents.decode("utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        evaluations = [entry for split in _SPLITS if (entry := _evaluation(split, raw))]
        if not evaluations:
            continue
        digest = hashlib.sha256(contents).hexdigest()[:12]
        if digest in seen_digests:
            continue
        seen_digests.add(digest)
        elapsed = _number(raw.get("elapsed_seconds"))
        language_pairs = _language_pairs(raw)
        if not _is_project_language_evaluation(language_pairs):
            continue
        runs.append({
            "id": digest,
            "artifact": (str(candidate.relative_to(EVALUATION_REPORTS)) if candidate.is_relative_to(EVALUATION_REPORTS)
                         else candidate.name),
            "encoder": raw.get("encoder", "unknown"),
            "training_mode": raw.get("training_mode", "unknown"),
            "language_pairs": language_pairs,
            "eligible_for_serving": raw.get("eligible_for_serving") is True,
            "scope": raw.get("limitations", "No evaluation scope recorded."),
            # This is whole-experiment wall-clock time, deliberately not inference latency.
            "experiment_seconds": elapsed if elapsed is not None and elapsed >= 0 else None,
            "evaluations": evaluations,
        })
    rows = [evaluation for run in runs for evaluation in run["evaluations"]]
    if not rows:
        return _empty()
    macro = {key: sum(row[key] for row in rows) / len(rows)
             for key in ("precision", "recall", "f1")}
    durations = [run["experiment_seconds"] for run in runs if run["experiment_seconds"] is not None]
    return {
        "runs": runs,
        "summary": {
            "evaluation_count": len(rows),
            "macro": macro,
            "pooled": _combined(rows),
            "average_experiment_seconds": sum(durations) / len(durations) if durations else None,
        },
    }
