"""Calibrate, weight and threshold one or more GoEmotions models, then evaluate once on test.

No training: it only fits a handful of numbers to each run's saved validation logits.

    python build_ensemble.py outputs/goemotions-roberta-large outputs/goemotions-deberta-v3-large \
        --out outputs/text-emotion-ensemble

Each run folder needs model/ (with inference_config.json) and logits/{val,test}_{logits,labels}.npy
(saved by finetune_goemotions_v2.ipynb, or by export_logits.py for older runs).

Steps, all fitted on the VALIDATION split only:
  1. Temperature scaling per model (minimises validation BCE).
  2. Ensemble weights over the calibrated probabilities (grid over the simplex, minimising validation BCE).
  3. A global threshold (best validation micro F1) and per-label thresholds (best validation F1 per label;
     labels with fewer than --min-positives validation positives keep the global one).
Then the TEST split is used once to report every member and the ensemble side by side.

Output: <out>/ensemble_config.json (read by ie_models.text_emotion) plus metrics JSON and per-label CSV.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score

GRID = np.round(np.arange(0.02, 0.96, 0.01), 2)


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def bce(probs: np.ndarray, y: np.ndarray) -> float:
    p = np.clip(probs, 1e-7, 1 - 1e-7)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    lg, y = torch.tensor(logits), torch.tensor(labels)
    log_t = torch.zeros(1, requires_grad=True)
    opt = torch.optim.LBFGS([log_t], lr=0.1, max_iter=200)

    def closure():
        opt.zero_grad()
        loss = F.binary_cross_entropy_with_logits(lg / log_t.exp(), y)
        loss.backward()
        return loss

    opt.step(closure)
    return float(log_t.detach().exp())


def metrics(probs: np.ndarray, y: np.ndarray, thresholds) -> dict[str, float]:
    yt = y.astype(int)
    yp = (probs >= np.asarray(thresholds)).astype(int)
    m = {f"{a}_f1": f1_score(yt, yp, average=a, zero_division=0) for a in ("micro", "macro", "weighted", "samples")}
    m["micro_precision"] = precision_score(yt, yp, average="micro", zero_division=0)
    m["micro_recall"] = recall_score(yt, yp, average="micro", zero_division=0)
    m["macro_precision"] = precision_score(yt, yp, average="macro", zero_division=0)
    m["macro_recall"] = recall_score(yt, yp, average="macro", zero_division=0)
    m["subset_accuracy"] = float((yp == yt).all(axis=1).mean())
    present = yt.sum(axis=0) > 0
    m["macro_roc_auc"] = roc_auc_score(yt[:, present], probs[:, present], average="macro")
    m["bce"] = bce(probs, y)
    return {k: round(float(v), 4) for k, v in m.items()}


def global_threshold(probs: np.ndarray, y: np.ndarray) -> float:
    scores = [f1_score(y.astype(int), (probs >= t).astype(int), average="micro", zero_division=0) for t in GRID]
    return float(GRID[int(np.argmax(scores))])


DISABLED = 0.95  # threshold for a label that cannot meet the precision floor (effectively never shown)


def per_label_thresholds(probs: np.ndarray, y: np.ndarray, fallback: float, min_pos: int,
                         min_precision: float = 0.0) -> np.ndarray:
    """Per label, the threshold with the best validation F1 among those whose validation precision is
    at least `min_precision`. A label that cannot reach the floor gets DISABLED; a label with too few
    validation positives keeps the global threshold (if that meets the floor)."""
    th = np.full(y.shape[1], fallback, dtype=np.float64)
    for j in range(y.shape[1]):
        yt = y[:, j].astype(int)
        candidates = GRID if yt.sum() >= min_pos else np.array([fallback])
        best, best_f1 = None, -1.0
        for t in candidates:
            yp = (probs[:, j] >= t).astype(int)
            if yp.sum() == 0 or precision_score(yt, yp, zero_division=0) < min_precision:
                continue
            f = f1_score(yt, yp, zero_division=0)
            if f > best_f1:
                best, best_f1 = float(t), f
        th[j] = best if best is not None else DISABLED
    return th


def simplex(n: int, step: float = 0.05):
    k = int(round(1 / step))
    for c in itertools.product(range(k + 1), repeat=n - 1):
        if sum(c) <= k:
            yield np.array([*c, k - sum(c)], dtype=np.float64) / k


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--min-positives", type=int, default=10)
    ap.add_argument("--min-precision", type=float, default=0.5,
                    help="validation precision floor for the app's detection thresholds (0 = pure F1)")
    args = ap.parse_args()

    members, labels, max_length = [], None, 128
    for run in args.runs:
        cfg = json.loads((run / "model" / "inference_config.json").read_text())
        labels = labels or cfg["labels"]
        assert cfg["labels"] == labels, f"{run}: label order differs"
        max_length = max(max_length, int(cfg.get("max_length", 128)))
        lg = {k: np.load(run / "logits" / f"{k}.npy") for k in ("val_logits", "val_labels", "test_logits", "test_labels")}
        members.append({"run": run, "cfg": cfg, **lg})
    y_val, y_test = members[0]["val_labels"], members[0]["test_labels"]
    for m in members:
        assert np.array_equal(m["val_labels"], y_val) and np.array_equal(m["test_labels"], y_test), "splits differ"

    # 1. temperature per member
    for m in members:
        m["temperature"] = fit_temperature(m["val_logits"], y_val)
        m["val_probs"] = sigmoid(m["val_logits"] / m["temperature"])
        m["test_probs"] = sigmoid(m["test_logits"] / m["temperature"])

    # 2. weights (validation BCE of the weighted average)
    best_w, best_loss = None, float("inf")
    for w in simplex(len(members)):
        loss = bce(sum(wi * m["val_probs"] for wi, m in zip(w, members)), y_val)
        if loss < best_loss:
            best_w, best_loss = w, loss
    val_probs = sum(wi * m["val_probs"] for wi, m in zip(best_w, members))
    test_probs = sum(wi * m["test_probs"] for wi, m in zip(best_w, members))

    # 3. thresholds
    g = global_threshold(val_probs, y_val)
    th_f1 = per_label_thresholds(val_probs, y_val, g, args.min_positives)  # pure F1, for reference
    th = per_label_thresholds(val_probs, y_val, g, args.min_positives, args.min_precision)

    # Test, once: each member as originally configured, calibrated, and the ensemble.
    report = {}
    for m in members:
        name = m["run"].name
        report[f"{name} (as before: raw, threshold {m['cfg'].get('threshold')})"] = metrics(
            sigmoid(m["test_logits"]), y_test, m["cfg"].get("threshold", 0.5))
        mg = global_threshold(m["val_probs"], y_val)
        report[f"{name} (calibrated, per-label thresholds)"] = metrics(
            m["test_probs"], y_test, per_label_thresholds(m["val_probs"], y_val, mg, args.min_positives))
    report[f"ensemble (global threshold {g})"] = metrics(test_probs, y_test, g)
    report["ensemble (per-label, best F1)"] = metrics(test_probs, y_test, th_f1)
    report[f"ensemble (per-label, precision >= {args.min_precision}) [app]"] = metrics(test_probs, y_test, th)

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    yt, yp = y_test.astype(int), (test_probs >= th).astype(int)
    per_label = {
        lab: {"threshold": float(th[j]), "test_support": int(yt[:, j].sum()),
              "test_f1": round(float(f1_score(yt[:, j], yp[:, j], zero_division=0)), 4),
              "test_precision": round(float(precision_score(yt[:, j], yp[:, j], zero_division=0)), 4),
              "test_recall": round(float(recall_score(yt[:, j], yp[:, j], zero_division=0)), 4)}
        for j, lab in enumerate(labels)
    }
    config = {
        "format": "goemotions-ensemble-v1",
        "task": "multi_label_text_emotion_classification",
        "labels": labels,
        "max_length": max_length,
        "members": [
            {"name": m["run"].name, "model_dir": os.path.relpath(m["run"] / "model", out).replace("\\", "/"),
             "base_model": m["cfg"].get("base_model", ""), "temperature": round(m["temperature"], 4),
             "weight": round(float(w), 4)}
            for m, w in zip(members, best_w) if w > 0
        ],
        "threshold": g,
        "thresholds": {lab: float(t) for lab, t in zip(labels, th)},
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fitted_on": "validation split only; test used once for the metrics below",
        "min_validation_precision": args.min_precision,
        "disabled_labels": [lab for lab, t in zip(labels, th) if t >= DISABLED],
        "test_metrics": report[f"ensemble (per-label, precision >= {args.min_precision}) [app]"],
    }
    (out / "ensemble_config.json").write_text(json.dumps(config, indent=2))
    (out / "ensemble_metrics.json").write_text(json.dumps({"test": report, "per_label": per_label}, indent=2))

    print("members:", [(c["name"], c["weight"], c["temperature"]) for c in config["members"]])
    print(f"global threshold {g}; per-label thresholds {min(th):.2f}..{max(th):.2f}\n")
    keys = ("micro_f1", "macro_f1", "macro_roc_auc", "bce")
    print(f"{'TEST':<70}" + "".join(f"{k:>14}" for k in keys))
    for name, m in report.items():
        print(f"{name:<70}" + "".join(f"{m[k]:>14.4f}" for k in keys))
    print("\nper-label test F1 (ensemble):", {k: v["test_f1"] for k, v in per_label.items()})
    print("wrote", out / "ensemble_config.json")


if __name__ == "__main__":
    main()
