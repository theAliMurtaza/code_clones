"""Read validated offline and live evaluation runs for the Benchmarks screen.

This module intentionally reports only metrics that an experiment or live
evaluation recorded from labelled pairs. It never estimates precision/recall
from unlabelled user uploads and never fabricates dummy figures.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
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


def _empty(live_telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "runs": [],
        "summary": {
            "evaluation_count": 0,
            "macro": None,
            "pooled": None,
            "by_language": {},
            "average_experiment_seconds": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        "live_telemetry": live_telemetry,
    }


def _artifact_paths(artifact: Path | None) -> list[Path]:
    if artifact is not None:
        return [artifact]
    paths = []
    if EVALUATION_REPORTS.is_dir():
        paths.extend(sorted(EVALUATION_REPORTS.glob("*.json")))
    if ARTIFACT.is_file():
        paths.append(ARTIFACT)
    unique = []
    for path in paths:
        if path not in unique:
            unique.append(path)
    return unique


def _live_telemetry(db=None, user_id=None) -> dict[str, Any] | None:
    if db is None:
        return None
    import models
    query = db.query(models.Job).filter(models.Job.status == models.JobStatus.DONE)
    if user_id is not None:
        query = query.filter(models.Job.user_id == user_id)
    jobs = query.order_by(models.Job.completed_at.desc()).all()
    runtimes = [float(j.runtime_seconds) for j in jobs if j.runtime_seconds is not None and j.runtime_seconds >= 0]
    runtimes_sorted = sorted(runtimes)
    median_rt = None
    if runtimes_sorted:
        mid = len(runtimes_sorted) // 2
        median_rt = (
            runtimes_sorted[mid]
            if len(runtimes_sorted) % 2 == 1
            else 0.5 * (runtimes_sorted[mid - 1] + runtimes_sorted[mid])
        )
    latest_ts = None
    if jobs:
        ts = jobs[0].completed_at or jobs[0].created_at
        if ts is not None:
            latest_ts = ts.isoformat()
    return {
        "completed_analyses": len(jobs),
        "total_pairs_detected": sum(int(j.total_pairs or 0) for j in jobs),
        "total_fragments_analyzed": sum(int(j.total_fragments or 0) for j in jobs),
        "avg_runtime_seconds": round(sum(runtimes) / len(runtimes), 3) if runtimes else None,
        "median_runtime_seconds": round(median_rt, 3) if median_rt is not None else None,
        "latest_runtime_seconds": round(runtimes[0], 3) if runtimes else None,
        "last_analysis_at": latest_ts,
    }


def _db_runs(db) -> list[dict[str, Any]]:
    if db is None:
        return []
    import models
    rows = db.query(models.EvaluationRun).order_by(models.EvaluationRun.created_at.desc()).all()
    out = []
    for row in rows:
        language_pairs = row.language_pairs if isinstance(row.language_pairs, list) else []
        if not _is_project_language_evaluation(language_pairs):
            continue
        evals = []
        if isinstance(row.evaluations, list):
            for entry in row.evaluations:
                if isinstance(entry, dict) and entry.get("split") in _SPLITS:
                    validated = _evaluation(entry["split"], {entry["split"]: entry})
                    if validated:
                        evals.append(validated)
        if not evals:
            continue
        out.append({
            "id": str(row.id)[:12],
            "artifact": row.name,
            "source": "live_evaluation",
            "encoder": row.encoder,
            "training_mode": row.training_mode,
            "language_pairs": language_pairs,
            "eligible_for_serving": bool(row.eligible_for_serving),
            "scope": row.scope,
            "experiment_seconds": row.experiment_seconds,
            "recorded_at": row.created_at.isoformat() if row.created_at else None,
            "evaluations": evals,
        })
    return out


def load_benchmarks(artifact: Path | None = None, db=None, user_id=None) -> dict[str, Any]:
    """Return only valid measured evaluations plus transparent aggregate values."""
    runs: list[dict[str, Any]] = []
    seen_digests = set()
    seen_signatures = set()

    def _signature(language_pairs, evals):
        return (
            tuple(sorted(language_pairs)),
            tuple((e["split"], e["tp"], e["fp"], e["fn"], e["tn"]) for e in evals),
        )

    # 1. Dynamic live/recorded evaluation runs from the database (newest first)
    if artifact is None and db is not None:
        for run in _db_runs(db):
            runs.append(run)

    # 2. Published metrics-only evaluation reports on disk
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
        sig = _signature(language_pairs, evaluations)
        if sig in seen_signatures:
            continue
        seen_signatures.add(sig)
        mtime = datetime.fromtimestamp(candidate.stat().st_mtime, tz=timezone.utc).isoformat()
        runs.append({
            "id": digest,
            "artifact": (str(candidate.relative_to(EVALUATION_REPORTS)) if candidate.is_relative_to(EVALUATION_REPORTS)
                         else candidate.name),
            "source": "artifact",
            "encoder": raw.get("encoder", "unknown"),
            "training_mode": raw.get("training_mode", "unknown"),
            "language_pairs": language_pairs,
            "eligible_for_serving": raw.get("eligible_for_serving") is True,
            "scope": raw.get("limitations", "No evaluation scope recorded."),
            "experiment_seconds": elapsed if elapsed is not None and elapsed >= 0 else None,
            "recorded_at": raw.get("recorded_at") or mtime,
            "evaluations": evaluations,
        })

    telemetry = _live_telemetry(db=db, user_id=user_id)
    rows = [evaluation for run in runs for evaluation in run["evaluations"]]
    if not rows:
        return _empty(live_telemetry=telemetry)

    macro = {key: sum(row[key] for row in rows) / len(rows)
             for key in ("precision", "recall", "f1")}

    # Per-language breakdown (Java vs Python)
    by_language: dict[str, dict[str, Any]] = {}
    for lang in ("java", "python"):
        lang_rows = [
            evaluation
            for run in runs
            if any(lang in lp.split(":") for lp in run["language_pairs"])
            for evaluation in run["evaluations"]
        ]
        if lang_rows:
            by_language[lang] = {
                "evaluation_count": len(lang_rows),
                "macro": {key: sum(r[key] for r in lang_rows) / len(lang_rows) for key in ("precision", "recall", "f1")},
                "pooled": _combined(lang_rows),
            }

    durations = [run["experiment_seconds"] for run in runs if run["experiment_seconds"] is not None]
    return {
        "runs": runs,
        "summary": {
            "evaluation_count": len(rows),
            "macro": macro,
            "pooled": _combined(rows),
            "by_language": by_language,
            "average_experiment_seconds": sum(durations) / len(durations) if durations else None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        "live_telemetry": telemetry,
    }
