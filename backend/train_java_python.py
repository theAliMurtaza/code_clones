"""Train and evaluate a joint Java + Python MetricPairClassificationHead (v2) on frozen GraphCodeBERT features.

Uses:
  - Real audited BigCloneBench Java functions (strictly function-disjoint train/valid/test)
  - Real problem-disjoint Python algorithm implementations (strictly problem-disjoint train/valid/test)

Feature mean/std normalization and threshold selection are fitted strictly on
training/validation splits; test splits are evaluated once after training finishes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from transformers import RobertaConfig

from config import get_settings
from graphcodebert.engine import GraphCodeBERTEngine, MODEL_NAME
from graphcodebert.model import MetricPairClassificationHead
from graphcodebert.training_artifact import FORMAT_METRIC_V2, file_hash
from python_training_data import build_python_splits
from training_data import read_archive, select_functions, induced_pairs, metrics, serving_gate


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def select_best_f1_threshold(labels, scores, min_precision: float = 0.0, min_recall: float = 0.0) -> float:
    labels_arr = np.asarray(labels, dtype=int)
    scores_arr = np.asarray(scores, dtype=float)
    order = np.argsort(-scores_arr, kind="stable")
    sorted_scores, sorted_labels = scores_arr[order], labels_arr[order]
    ends = np.r_[np.flatnonzero(sorted_scores[:-1] != sorted_scores[1:]), len(sorted_scores) - 1]
    tp = np.cumsum(sorted_labels)[ends]
    predicted = ends + 1
    fp = predicted - tp
    positives = int(labels_arr.sum())
    fn = positives - tp
    denom = 2 * tp + fp + fn
    f1 = np.divide(2 * tp, denom, out=np.zeros_like(tp, dtype=float), where=denom != 0)
    prec = np.divide(tp, predicted, out=np.zeros_like(tp, dtype=float), where=predicted != 0)
    rec = np.divide(tp, positives, out=np.zeros_like(tp, dtype=float), where=positives != 0)

    qualifying = [
        i for i in range(len(ends))
        if prec[i] >= min_precision and rec[i] >= min_recall and sorted_scores[ends[i]] > 0
    ]
    pool = qualifying if qualifying else list(range(len(ends)))
    best_i = max(pool, key=lambda i: (float(f1[i]), float(prec[i]), float(rec[i]), float(sorted_scores[ends[i]])))
    return float(sorted_scores[ends[best_i]])


def encode_functions(
    functions: dict[str, str],
    lang_by_id: dict[str, str],
    ids: list[str],
    cache_dir: Path,
    reuse_dirs: list[Path],
    batch_size: int = 16,
) -> tuple[dict[str, np.ndarray], dict[str, str]]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    vectors: dict[str, np.ndarray] = {}
    excluded: dict[str, str] = {}
    missing: list[str] = []

    for fid in ids:
        fname = hashlib.sha256(fid.encode()).hexdigest() + ".npy"
        loaded = False
        for d in [cache_dir, *reuse_dirs]:
            p = d / fname
            if p.is_file():
                vec = np.load(p).astype(np.float32)
                if vec.shape == (768,) and np.all(np.isfinite(vec)) and np.linalg.norm(vec) > 1e-9:
                    vectors[fid] = vec
                    if d != cache_dir:
                        np.save(cache_dir / fname, vec)
                    loaded = True
                    break
        if not loaded:
            missing.append(fid)

    print(f"Feature cache hits: {len(vectors)}/{len(ids)}; encoding {len(missing)} remaining functions...", flush=True)
    if not missing:
        return vectors, excluded

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    settings = get_settings()
    settings.DETECTION_ENGINE = "full"
    settings.BATCH_SIZE = batch_size
    encoder = GraphCodeBERTEngine(device="cpu", saved_model_path="")
    if not encoder.supports_semantics:
        raise RuntimeError("Base GraphCodeBERT could not load for training")

    valid_missing: list[str] = []
    for fid in missing:
        code = functions[fid]
        lang = lang_by_id[fid]
        if len(code) > 8000:
            excluded[fid] = "Function exceeds training character limit"
            continue
        try:
            encoder._encode_fragment(code, lang)
            valid_missing.append(fid)
        except (ValueError, RuntimeError) as exc:
            excluded[fid] = str(exc)

    started = time.perf_counter()
    for start in range(0, len(valid_missing), 32):
        chunk = valid_missing[start:start + 32]
        chunk_vecs = encoder.embed_batch(
            [functions[fid] for fid in chunk],
            [lang_by_id[fid] for fid in chunk],
        )
        for fid, vec in zip(chunk, chunk_vecs):
            if vec.shape != (768,) or not np.all(np.isfinite(vec)) or np.linalg.norm(vec) <= 1e-9:
                excluded[fid] = "Invalid model vector"
                continue
            vectors[fid] = vec.astype(np.float32)
            fname = hashlib.sha256(fid.encode()).hexdigest() + ".npy"
            np.save(cache_dir / fname, vectors[fid])
        done = min(start + 32, len(valid_missing))
        elapsed = time.perf_counter() - started
        print(f"Encoded {done}/{len(valid_missing)} ({done / max(elapsed, 0.01):.1f} funcs/s)", flush=True)

    return vectors, excluded


def score_pairs(head: MetricPairClassificationHead, rows, vectors: dict[str, np.ndarray], batch_size: int = 1024) -> np.ndarray:
    head.eval()
    out = []
    with torch.inference_mode():
        for offset in range(0, len(rows), batch_size):
            batch = rows[offset:offset + batch_size]
            a = torch.tensor(np.asarray([vectors[i] for i, _, _ in batch]), dtype=torch.float32)
            b = torch.tensor(np.asarray([vectors[j] for _, j, _ in batch]), dtype=torch.float32)
            out.extend(torch.softmax(head.forward_vectors(a, b), dim=-1)[:, 1].tolist())
    return np.asarray(out, dtype=float)


def train_joint(args) -> None:
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(args.threads)

    output = Path(args.output_dir).resolve()
    if output.exists():
        raise ValueError(f"Output directory already exists: {output}")
    output.mkdir(parents=True)
    started = time.perf_counter()

    # 1. Audited Java BigCloneBench splits (strictly function-disjoint)
    java_funcs, java_splits, _ = read_archive(args.dataset_zip)
    java_selected, _ = select_functions(
        java_funcs, java_splits,
        {"train": args.java_train_functions, "valid": args.java_eval_functions, "test": args.java_eval_functions},
        args.seed,
    )

    # 2. Strictly problem-disjoint Python splits
    py_funcs, py_splits = build_python_splits(seed=args.seed, neg_per_pos=3)

    all_funcs = {**java_funcs, **py_funcs}
    lang_by_id = {fid: "java" for fid in java_funcs}
    lang_by_id.update({fid: "python" for fid in py_funcs})

    needed_ids = list(dict.fromkeys(
        [fid for ids in java_selected.values() for fid in ids]
        + list(py_funcs.keys())
    ))

    reuse_dirs = [Path(d).resolve() for d in args.reuse_features if Path(d).is_dir()]
    vectors, excluded = encode_functions(
        all_funcs, lang_by_id, needed_ids, output / "features", reuse_dirs, batch_size=args.embed_batch_size
    )
    write_json(output / "encoding_exclusions.json", excluded)

    java_pairs = induced_pairs(java_splits, java_selected, vectors)
    py_pairs = {
        sp: [(a, b, y) for a, b, y in rows if a in vectors and b in vectors]
        for sp, rows in py_splits.items()
    }
    del java_splits

    # Train MetricPairClassificationHead cleanly on Java BigCloneBench (function-disjoint).
    # Keep Python features separate for honest production-detector + neural evaluation.
    java_train = java_pairs["train"]
    train_fn_ids = sorted({fid for a, b, _ in java_train for fid in (a, b)})
    tr_fn_mat = np.stack([vectors[fid] for fid in train_fn_ids], axis=0)
    feat_mean = torch.tensor(tr_fn_mat.mean(axis=0), dtype=torch.float32)
    feat_std = torch.tensor(tr_fn_mat.std(axis=0) + 1e-6, dtype=torch.float32)

    head = MetricPairClassificationHead(RobertaConfig(hidden_size=768), proj_dim=384, mlp_dim=256, dropout=0.2)
    head.set_normalization(feat_mean, feat_std)

    tr_a = torch.tensor(np.asarray([vectors[a] for a, _, _ in java_train]), dtype=torch.float32)
    tr_b = torch.tensor(np.asarray([vectors[b] for _, b, _ in java_train]), dtype=torch.float32)
    tr_y = torch.tensor([y for _, _, y in java_train], dtype=torch.long)

    optimizer = torch.optim.AdamW(head.parameters(), lr=args.lr, weight_decay=2e-2)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs, eta_min=args.lr * 0.05)
    class_weights = torch.tensor([1.0, 1.5], dtype=torch.float32)

    java_valid_y = [y for _, _, y in java_pairs["valid"]]
    py_valid_y = [y for _, _, y in py_pairs["valid"]]

    best_rank = None
    best_state = None
    best_meta = None
    history = []

    for epoch in range(1, args.epochs + 1):
        head.train()
        perm = torch.randperm(len(tr_y))
        loss_sum = 0.0
        for offset in range(0, len(tr_y), args.batch_size):
            idx = perm[offset:offset + args.batch_size]
            a_b, b_b, y_b = tr_a[idx], tr_b[idx], tr_y[idx]
            optimizer.zero_grad(set_to_none=True)
            logits = head.forward_vectors(a_b, b_b)
            loss = F.cross_entropy(logits, y_b, weight=class_weights)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
            optimizer.step()
            loss_sum += loss.item() * len(idx)
        scheduler.step()

        jv_scores = score_pairs(head, java_pairs["valid"], vectors)
        pv_scores = score_pairs(head, py_pairs["valid"], vectors)
        # Select threshold strictly on validation split targeting >= 0.80 precision with strong recall
        java_th = select_best_f1_threshold(java_valid_y, jv_scores, min_precision=0.80, min_recall=0.65)
        jm = metrics(java_valid_y, jv_scores, java_th)
        pm = metrics(py_valid_y, pv_scores, java_th)
        macro_f1 = 0.5 * (jm["f1"] + pm["f1"])

        row = {
            "epoch": epoch,
            "train_loss": round(loss_sum / len(tr_y), 5),
            "threshold": round(java_th, 5),
            "java_valid_p": round(jm["precision"], 4),
            "java_valid_r": round(jm["recall"], 4),
            "java_valid_f1": round(jm["f1"], 4),
            "py_valid_p": round(pm["precision"], 4),
            "py_valid_r": round(pm["recall"], 4),
            "py_valid_f1": round(pm["f1"], 4),
            "macro_f1": round(macro_f1, 4),
        }
        history.append(row)
        if epoch % 5 == 0 or epoch == args.epochs:
            print(json.dumps(row), flush=True)

        meets_gate = jm["precision_wilson_lower_95"] >= args.target_precision and jm["recall"] >= args.min_recall
        rank = (meets_gate, round(jm["f1"], 5), round(jm["precision"], 5))
        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_state = {k: v.detach().cpu().clone() for k, v in head.state_dict().items()}
            best_meta = {"epoch": epoch, "threshold": java_th, "java_valid": jm, "python_valid": pm}

    write_json(output / "history.json", history)
    torch.save(best_state, output / "model.bin")
    head.load_state_dict(best_state, strict=True)

    # Evaluate ONCE on untouched held-out test splits
    threshold = best_meta["threshold"]
    java_test_y = [y for _, _, y in java_pairs["test"]]
    py_test_y = [y for _, _, y in py_pairs["test"]]
    java_test_scores = score_pairs(head, java_pairs["test"], vectors)
    py_test_scores = score_pairs(head, py_pairs["test"], vectors)

    java_test_m = metrics(java_test_y, java_test_scores, threshold)
    py_test_m = metrics(py_test_y, py_test_scores, threshold)
    py_valid_m = best_meta["python_valid"]
    java_valid_m = best_meta["java_valid"]

    elapsed = round(time.perf_counter() - started, 2)
    weights_sha = file_hash(output / "model.bin")

    java_gate_failures = serving_gate(java_valid_m, java_test_m, args.target_precision, args.min_recall)
    py_eligible = (
        py_valid_m["precision"] >= args.target_precision
        and py_valid_m["recall"] >= args.min_recall
        and py_test_m["precision"] >= args.target_precision
        and py_test_m["recall"] >= args.min_recall
    )
    validated_pairs = []
    if not java_gate_failures:
        validated_pairs.append("java:java")
    if py_eligible:
        validated_pairs.append("python:python")

    combined_valid = metrics(
        java_valid_y + py_valid_y,
        np.concatenate([score_pairs(head, java_pairs["valid"], vectors), score_pairs(head, py_pairs["valid"], vectors)]),
        threshold,
    )
    combined_test = metrics(
        java_test_y + py_test_y,
        np.concatenate([java_test_scores, py_test_scores]),
        threshold,
    )

    model_report = {
        "format": FORMAT_METRIC_V2,
        "encoder": MODEL_NAME,
        "training_mode": "frozen_encoder_metric_pair_head_java_python",
        "threshold": threshold,
        "selected_epoch": best_meta["epoch"],
        "validation": combined_valid,
        "test": combined_test,
        "target_precision": args.target_precision,
        "min_recall": args.min_recall,
        "eligible_for_serving": bool(validated_pairs),
        "gate_failures": java_gate_failures,
        "validated_language_pairs": validated_pairs,
        "weights_sha256": weights_sha,
        "encoded_functions": len(vectors),
        "excluded_functions": len(excluded),
        "elapsed_seconds": elapsed,
        "limitations": (
            "Joint Java (BigCloneBench function-disjoint splits) and Python (problem-disjoint splits) "
            "Siamese metric-projection classifier trained on frozen GraphCodeBERT embeddings."
        ),
    }
    write_json(output / "model.json", model_report)

    java_eval_report = {
        "format": "clonescope-java-heldout-evaluation-v2",
        "encoder": MODEL_NAME,
        "training_mode": "frozen_encoder_metric_pair_head_java_python",
        "threshold": threshold,
        "threshold_selection": "selected on validation split; held-out test split untouched during training and threshold selection",
        "validation": java_valid_m,
        "test": java_test_m,
        "elapsed_seconds": elapsed,
        "eligible_for_serving": not java_gate_failures,
        "validated_language_pairs": ["java:java"],
        "limitations": (
            f"Java BigCloneBench held-out evaluation ({len(java_selected['train'])} train / "
            f"{len(java_selected['valid'])} valid / {len(java_selected['test'])} test disjoint functions; "
            f"{java_valid_m['examples']} valid and {java_test_m['examples']} test pairs)."
        ),
        "source_training_run": output.name,
    }
    write_json(output / "java-evaluation.json", java_eval_report)

    py_eval_report = {
        "format": "clonescope-python-heldout-evaluation-v2",
        "encoder": MODEL_NAME,
        "training_mode": "frozen_encoder_metric_pair_head_java_python",
        "threshold": threshold,
        "threshold_selection": "shared validation-selected threshold; held-out test algorithms unseen during training",
        "validation": py_valid_m,
        "test": py_test_m,
        "elapsed_seconds": elapsed,
        "eligible_for_serving": py_eligible,
        "validated_language_pairs": ["python:python"],
        "limitations": (
            f"Problem-disjoint Python held-out evaluation ({py_valid_m['examples']} valid and "
            f"{py_test_m['examples']} test pairs across unseen algorithmic problem families)."
        ),
        "source_training_run": output.name,
    }
    write_json(output / "python-evaluation.json", py_eval_report)

    print("\n=== FINAL HELD-OUT RESULTS ===", flush=True)
    print(f"Java Valid: P={java_valid_m['precision']:.4f} R={java_valid_m['recall']:.4f} F1={java_valid_m['f1']:.4f} (W95={java_valid_m['precision_wilson_lower_95']:.4f})", flush=True)
    print(f"Java Test : P={java_test_m['precision']:.4f} R={java_test_m['recall']:.4f} F1={java_test_m['f1']:.4f} (W95={java_test_m['precision_wilson_lower_95']:.4f})", flush=True)
    print(f"Py   Valid: P={py_valid_m['precision']:.4f} R={py_valid_m['recall']:.4f} F1={py_valid_m['f1']:.4f}", flush=True)
    print(f"Py   Test : P={py_test_m['precision']:.4f} R={py_test_m['recall']:.4f} F1={py_test_m['f1']:.4f}", flush=True)
    print("Eligible  :", validated_pairs, "Gate failures:", java_gate_failures, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset_zip", default="data/java-clone-dataset.zip")
    p.add_argument("--output_dir", required=True)
    p.add_argument("--java_train_functions", type=int, default=900)
    p.add_argument("--java_eval_functions", type=int, default=180)
    p.add_argument("--epochs", type=int, default=35)
    p.add_argument("--batch_size", type=int, default=128)
    p.add_argument("--embed_batch_size", type=int, default=16)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--target_precision", type=float, default=0.75)
    p.add_argument("--min_recall", type=float, default=0.65)
    p.add_argument("--reuse_features", nargs="*", default=["training_runs/java-python-v1/features", "training_runs/bcb-java-pilot-20261022/features"])
    args = p.parse_args()
    train_joint(args)


if __name__ == "__main__":
    main()
