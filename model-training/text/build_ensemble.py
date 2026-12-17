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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import argparse  # load tools to read command-line options
import itertools  # load loop helper tools
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import os  # load operating system tools
from datetime import datetime, timezone  # load datetime, timezone from datetime
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import torch  # load PyTorch, the deep learning library
import torch.nn.functional as F  # load PyTorch maths functions for networks
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score  # load f1_score, precision_score, recall_score, roc_auc_score from scikit-learn scoring functions

GRID = np.round(np.arange(0.02, 0.96, 0.01), 2)  # cut-offs to try: 0.02 to 0.95


def sigmoid(x: np.ndarray) -> np.ndarray:  # turn model outputs into chances
    return 1.0 / (1.0 + np.exp(-x))  # the sigmoid formula


def bce(probs: np.ndarray, y: np.ndarray) -> float:  # binary cross-entropy: how wrong the chances are
    p = np.clip(probs, 1e-7, 1 - 1e-7)  # avoid exactly 0 and 1
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())  # the formula


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:  # find the best temperature
    lg, y = torch.tensor(logits), torch.tensor(labels)  # as PyTorch numbers
    log_t = torch.zeros(1, requires_grad=True)  # start with temperature 1
    opt = torch.optim.LBFGS([log_t], lr=0.1, max_iter=200)  # the method that searches for the best value

    def closure():  # one step of the search
        opt.zero_grad()  # clear the old gradients
        loss = F.binary_cross_entropy_with_logits(lg / log_t.exp(), y)  # the error with this temperature
        loss.backward()  # find the direction of improvement
        return loss  # give back the error

    opt.step(closure)  # run the search
    return float(log_t.detach().exp())  # give back the temperature


def metrics(probs: np.ndarray, y: np.ndarray, thresholds) -> dict[str, float]:  # all quality measures
    yt = y.astype(int)  # the true labels
    yp = (probs >= np.asarray(thresholds)).astype(int)  # the detected labels
    m = {f"{a}_f1": f1_score(yt, yp, average=a, zero_division=0) for a in ("micro", "macro", "weighted", "samples")}  # four kinds of F1 score
    m["micro_precision"] = precision_score(yt, yp, average="micro", zero_division=0)  # how exact, over all decisions
    m["micro_recall"] = recall_score(yt, yp, average="micro", zero_division=0)  # how complete, over all decisions
    m["macro_precision"] = precision_score(yt, yp, average="macro", zero_division=0)  # how exact, each emotion equal
    m["macro_recall"] = recall_score(yt, yp, average="macro", zero_division=0)  # how complete, each emotion equal
    m["subset_accuracy"] = float((yp == yt).all(axis=1).mean())  # comments where every label is right
    present = yt.sum(axis=0) > 0  # emotions that appear in the data
    m["macro_roc_auc"] = roc_auc_score(yt[:, present], probs[:, present], average="macro")  # the score that needs no cut-off
    m["bce"] = bce(probs, y)  # the error of the chances
    return {k: round(float(v), 4) for k, v in m.items()}  # rounded numbers


def global_threshold(probs: np.ndarray, y: np.ndarray) -> float:  # one cut-off for all emotions
    scores = [f1_score(y.astype(int), (probs >= t).astype(int), average="micro", zero_division=0) for t in GRID]  # the F1 score of each cut-off
    return float(GRID[int(np.argmax(scores))])  # the best one


DISABLED = 0.95  # threshold for a label that cannot meet the precision floor (effectively never shown)


def per_label_thresholds(probs: np.ndarray, y: np.ndarray, fallback: float, min_pos: int,  # an own cut-off for each emotion
                         min_precision: float = 0.0) -> np.ndarray:  # at least this exact
    """Per label, the threshold with the best validation F1 among those whose validation precision is
    at least `min_precision`. A label that cannot reach the floor gets DISABLED; a label with too few
    validation positives keeps the global threshold (if that meets the floor)."""
    th = np.full(y.shape[1], fallback, dtype=np.float64)  # start with the general cut-off
    for j in range(y.shape[1]):  # go through the emotions
        yt = y[:, j].astype(int)  # the true labels of this emotion
        candidates = GRID if yt.sum() >= min_pos else np.array([fallback])  # try all cut-offs only if there are enough examples
        best, best_f1 = None, -1.0  # nothing found yet
        for t in candidates:  # go through the cut-offs
            yp = (probs[:, j] >= t).astype(int)  # what would be detected
            if yp.sum() == 0 or precision_score(yt, yp, zero_division=0) < min_precision:  # nothing detected, or not exact enough?
                continue  # skip to the next one
            f = f1_score(yt, yp, zero_division=0)  # the F1 score
            if f > best_f1:  # is it better?
                best, best_f1 = float(t), f  # remember it
        th[j] = best if best is not None else DISABLED  # use the best one, or switch the emotion off
    return th  # give back the cut-offs


def simplex(n: int, step: float = 0.05):  # all ways to share the votes
    k = int(round(1 / step))  # number of steps, 20 for 5% each
    for c in itertools.product(range(k + 1), repeat=n - 1):  # go through the combinations
        if sum(c) <= k:  # is the sum not too large?
            yield np.array([*c, k - sum(c)], dtype=np.float64) / k  # give back the shares, which add up to 1


def main() -> None:  # the main steps of this script
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)  # set up the options this script accepts
    ap.add_argument("runs", nargs="+", type=Path)  # option: the folders of the models
    ap.add_argument("--out", type=Path, required=True)  # option: where to save
    ap.add_argument("--min-positives", type=int, default=10)  # option: how many examples are enough
    ap.add_argument("--min-precision", type=float, default=0.5,  # option: how exact a detection must be
                    help="validation precision floor for the app's detection thresholds (0 = pure F1)")  # help text
    args = ap.parse_args()  # read the options that were typed

    members, labels, max_length = [], None, 128  # no models yet, 128 tokens
    for run in args.runs:  # go through the models
        cfg = json.loads((run / "model" / "inference_config.json").read_text())  # read its settings
        labels = labels or cfg["labels"]  # the names of the emotions
        assert cfg["labels"] == labels, f"{run}: label order differs"  # all models must use the same order
        max_length = max(max_length, int(cfg.get("max_length", 128)))  # the longest text
        lg = {k: np.load(run / "logits" / f"{k}.npy") for k in ("val_logits", "val_labels", "test_logits", "test_labels")}  # read the saved outputs and true labels
        members.append({"run": run, "cfg": cfg, **lg})  # keep the model
    y_val, y_test = members[0]["val_labels"], members[0]["test_labels"]  # the true labels for validation and test
    for m in members:  # go through the models
        assert np.array_equal(m["val_labels"], y_val) and np.array_equal(m["test_labels"], y_test), "splits differ"  # all must use the same data

    # 1. temperature per member
    for m in members:  # go through the models
        m["temperature"] = fit_temperature(m["val_logits"], y_val)  # find its temperature
        m["val_probs"] = sigmoid(m["val_logits"] / m["temperature"])  # corrected chances for validation
        m["test_probs"] = sigmoid(m["test_logits"] / m["temperature"])  # corrected chances for the test

    # 2. weights (validation BCE of the weighted average)
    best_w, best_loss = None, float("inf")  # nothing found yet
    for w in simplex(len(members)):  # go through all ways to share the votes
        loss = bce(sum(wi * m["val_probs"] for wi, m in zip(w, members)), y_val)  # the error of this mix
        if loss < best_loss:  # is it better?
            best_w, best_loss = w, loss  # remember it
    val_probs = sum(wi * m["val_probs"] for wi, m in zip(best_w, members))  # the mixed chances for validation
    test_probs = sum(wi * m["test_probs"] for wi, m in zip(best_w, members))  # the mixed chances for the test

    # 3. thresholds
    g = global_threshold(val_probs, y_val)  # the general cut-off
    th_f1 = per_label_thresholds(val_probs, y_val, g, args.min_positives)  # pure F1, for reference
    th = per_label_thresholds(val_probs, y_val, g, args.min_positives, args.min_precision)  # the cut-offs for the app

    # Test, once: each member as originally configured, calibrated, and the ensemble.
    report = {}  # collects the test results
    for m in members:  # go through the models
        name = m["run"].name  # its name
        report[f"{name} (as before: raw, threshold {m['cfg'].get('threshold')})"] = metrics(  # its result without corrections
            sigmoid(m["test_logits"]), y_test, m["cfg"].get("threshold", 0.5))  # with the first cut-off
        mg = global_threshold(m["val_probs"], y_val)  # its own general cut-off
        report[f"{name} (calibrated, per-label thresholds)"] = metrics(  # its result with corrections
            m["test_probs"], y_test, per_label_thresholds(m["val_probs"], y_val, mg, args.min_positives))  # and with a cut-off per emotion
    report[f"ensemble (global threshold {g})"] = metrics(test_probs, y_test, g)  # both models together, one cut-off
    report["ensemble (per-label, best F1)"] = metrics(test_probs, y_test, th_f1)  # both models together, best F1 score
    report[f"ensemble (per-label, precision >= {args.min_precision}) [app]"] = metrics(test_probs, y_test, th)  # both models together, as used in the app

    out = args.out  # the output folder
    out.mkdir(parents=True, exist_ok=True)  # make it
    yt, yp = y_test.astype(int), (test_probs >= th).astype(int)  # true and detected labels
    per_label = {  # the result of each emotion
        lab: {"threshold": float(th[j]), "test_support": int(yt[:, j].sum()),  # its cut-off and number of examples
              "test_f1": round(float(f1_score(yt[:, j], yp[:, j], zero_division=0)), 4),  # its F1 score
              "test_precision": round(float(precision_score(yt[:, j], yp[:, j], zero_division=0)), 4),  # how exact
              "test_recall": round(float(recall_score(yt[:, j], yp[:, j], zero_division=0)), 4)}  # how complete
        for j, lab in enumerate(labels)  # go through the emotions
    }  # end of per_label
    config = {  # the settings file for the app
        "format": "goemotions-ensemble-v1",  # the kind of file
        "task": "multi_label_text_emotion_classification",  # the task
        "labels": labels,  # the names of the emotions
        "max_length": max_length,  # the longest text
        "members": [  # the models
            {"name": m["run"].name, "model_dir": os.path.relpath(m["run"] / "model", out).replace("\\", "/"),  # its name and folder
             "base_model": m["cfg"].get("base_model", ""), "temperature": round(m["temperature"], 4),  # its base model and temperature
             "weight": round(float(w), 4)}  # its share of the vote
            for m, w in zip(members, best_w) if w > 0  # only models with a share
        ],  # end of members
        "threshold": g,  # the general cut-off
        "thresholds": {lab: float(t) for lab, t in zip(labels, th)},  # the cut-off of each emotion
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # the date
        "fitted_on": "validation split only; test used once for the metrics below",  # how it was made
        "min_validation_precision": args.min_precision,  # how exact detections must be
        "disabled_labels": [lab for lab, t in zip(labels, th) if t >= DISABLED],  # the emotions that are switched off
        "test_metrics": report[f"ensemble (per-label, precision >= {args.min_precision}) [app]"],  # the test result
    }  # end of config
    (out / "ensemble_config.json").write_text(json.dumps(config, indent=2))  # save the settings
    (out / "ensemble_metrics.json").write_text(json.dumps({"test": report, "per_label": per_label}, indent=2))  # save the results

    print("members:", [(c["name"], c["weight"], c["temperature"]) for c in config["members"]])  # print the models
    print(f"global threshold {g}; per-label thresholds {min(th):.2f}..{max(th):.2f}\n")  # print the cut-offs
    keys = ("micro_f1", "macro_f1", "macro_roc_auc", "bce")  # the measures to print
    print(f"{'TEST':<70}" + "".join(f"{k:>14}" for k in keys))  # print the heading
    for name, m in report.items():  # go through the results
        print(f"{name:<70}" + "".join(f"{m[k]:>14.4f}" for k in keys))  # print one row
    print("\nper-label test F1 (ensemble):", {k: v["test_f1"] for k, v in per_label.items()})  # print the result of each emotion
    print("wrote", out / "ensemble_config.json")  # tell where the file is


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
