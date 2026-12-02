"""Fit and evaluate the answer-scoring thresholds on SciEntsBank (SemEval-2013 Task 7). No training.

SciEntsBank pairs a question and a reference answer with student answers graded by experts as
correct, contradictory, partially_correct_incomplete, irrelevant or non_domain. It is the closest
public benchmark to what the scorer does: deciding whether an answer states the reference
content, contradicts it, or neither.

What is evaluated (same models and decision rules as ie_models.answer_scoring):

- Content, 3-way (standard SemEval setting): correct / contradictory / incorrect
  (partially_correct_incomplete + irrelevant + non_domain). NLI premise = student answer,
  hypothesis = reference answer: entailment >= t_e -> correct; else two-way contradiction >= t_c
  -> contradictory; else incorrect. Also reported 2-way (correct vs not).
- Relevance: cosine(question, answer) separating irrelevant + non_domain from the rest (reported
  only: these answers are on topic but miss the point). The app's off-topic threshold is set from
  the interview rubrics instead (each question vs its own and the other questions' references).
- Speed and accuracy of the NLI model in float32 vs dynamic int8 quantisation.

Thresholds are fitted on the train split only; the three test splits (unseen answers, unseen
questions, unseen domains) are used once. Output: results/scientsbank_eval.json, and the fitted
thresholds in models/ie_models/answer_scoring/calibration.json.

    python evaluate_scientsbank.py            (text venv: needs pandas, scikit-learn, torch, transformers)
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "models"))
from ie_models.answer_scoring.encoders import NLIModel, SentenceEncoder  # noqa: E402
from ie_models.answer_scoring.scorer import load_rubrics  # noqa: E402

DATA = REPO / "models" / "data" / "scientsbank" / "data"
CKPT = REPO / "models" / "checkpoints"
OUT = Path(__file__).parent / "results"
CACHE = OUT / "cache"
CAL_PATH = REPO / "models" / "ie_models" / "answer_scoring" / "calibration.json"
LABELS = ["correct", "contradictory", "partially_correct_incomplete", "irrelevant", "non_domain"]
SPLITS = {"train": "train-00001", "test_unseen_answers": "test-ua-00001",
          "test_unseen_questions": "test-uq-00001", "test_unseen_domains": "test-ud-00001"}


def three_way(label: str) -> str:
    return label if label in ("correct", "contradictory") else "incorrect"


def features(df: pd.DataFrame, enc: SentenceEncoder, nli: NLIModel, name: str) -> dict[str, np.ndarray]:
    path = CACHE / f"{name}.npz"
    if path.is_file():
        return dict(np.load(path))
    t0 = time.time()
    q = enc.encode(df.question.tolist(), query=True)
    a = enc.encode(df.student_answer.tolist())
    fwd = nli.predict(df.student_answer.tolist(), df.reference_answer.tolist(), batch_size=32)
    rev = np.zeros(len(df))
    idx = np.where(fwd[:, 2] >= 0.5)[0]  # every contradiction threshold tried is >= 0.5
    if len(idx):
        r = nli.predict(df.reference_answer.iloc[idx].tolist(), df.student_answer.iloc[idx].tolist(), batch_size=32)
        rev[idx] = r[:, 2]
    feats = {"cos": (q * a).sum(1), "ent": fwd[:, 0], "con2": np.minimum(fwd[:, 2], rev)}
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(path, **feats)
    print(f"{name}: {len(df)} answers in {time.time() - t0:.0f}s", flush=True)
    return feats


def predict(f: dict, t_e: float, t_c: float) -> np.ndarray:
    return np.where(f["ent"] >= t_e, "correct", np.where(f["con2"] >= t_c, "contradictory", "incorrect"))


def content_metrics(y: np.ndarray, p: np.ndarray) -> dict:
    yc, pc = (y == "correct"), (p == "correct")
    m = {
        "accuracy_3way": accuracy_score(y, p),
        "macro_f1_3way": f1_score(y, p, average="macro", zero_division=0),
        "weighted_f1_3way": f1_score(y, p, average="weighted", zero_division=0),
        "accuracy_2way": accuracy_score(yc, pc),
        "f1_correct_2way": f1_score(yc, pc, zero_division=0),
        "contradiction_precision": precision_score(y == "contradictory", p == "contradictory", zero_division=0),
        "contradiction_recall": recall_score(y == "contradictory", p == "contradictory", zero_division=0),
    }
    return {k: round(float(v), 4) for k, v in m.items()}


def majority_baseline(y: np.ndarray, majority: str) -> dict:
    return content_metrics(y, np.full(len(y), majority))


def main() -> None:
    dfs = {k: pd.read_parquet(DATA / f"{v}.parquet") for k, v in SPLITS.items()}
    for df in dfs.values():
        df["label_name"] = [LABELS[i] if isinstance(i, (int, np.integer)) else i for i in df.label]
        df["y3"] = df.label_name.map(three_way)
        df["irrelevant"] = df.label_name.isin(["irrelevant", "non_domain"])

    enc = SentenceEncoder(CKPT / "bge-base-en-v1.5")
    nli = NLIModel(CKPT / "nli-deberta-v3-base")
    feats = {k: features(df, enc, nli, k) for k, df in dfs.items()}

    # ---- fit on train -------------------------------------------------------------------
    tr, ytr = feats["train"], dfs["train"].y3.to_numpy()
    grid_e, grid_c = np.round(np.arange(0.05, 0.96, 0.05), 2), np.round(np.arange(0.5, 0.96, 0.05), 2)
    best = max(((f1_score(ytr, predict(tr, e, c), average="macro"), e, c) for e in grid_e for c in grid_c))
    _, t_e_f1, t_c = best
    # The app checks short single key points and should only give credit it is sure of: use the
    # lowest entailment threshold whose train precision for "correct" is at least 0.75.
    yc = ytr == "correct"
    t_e = next(float(e) for e in grid_e if precision_score(yc, tr["ent"] >= e, zero_division=0) >= 0.75)

    # ---- relevance threshold from the interview rubrics ---------------------------------
    # SciEntsBank's "irrelevant" answers are on the question's topic but miss the point, so they
    # cannot calibrate an off-topic check. Instead: each question vs its own reference answer
    # (core points) and vs the 27 other questions' references.
    rubrics, _ = load_rubrics()
    qs = list(rubrics)
    sims = enc.encode(qs, query=True) @ enc.encode([" ".join(rubrics[q]["core"]) for q in qs]).T
    own, other = np.diag(sims), sims[~np.eye(len(qs), dtype=bool)]
    t_r = round(float(np.floor(own.min() * 100) / 100), 2)  # every reference on topic for its own question
    low, high = float(np.round(other.mean(), 2)), float(np.round(own.mean(), 2))

    # ---- test, once ---------------------------------------------------------------------
    majority = pd.Series(ytr).mode()[0]
    report = {}
    for k in SPLITS:
        if k == "train":
            continue
        f, df = feats[k], dfs[k]
        y = df.y3.to_numpy()
        irr_t = df.irrelevant.to_numpy()
        rel = {"auc_irrelevant_vs_rest": round(float(roc_auc_score(~irr_t, f["cos"])), 4) if irr_t.any() else None,
               "balanced_accuracy": round(float(0.5 * (((f["cos"] < t_r) & irr_t).sum() / max(irr_t.sum(), 1)
                                                       + ((f["cos"] >= t_r) & ~irr_t).sum() / (~irr_t).sum())), 4),
               "irrelevant_answers": int(irr_t.sum())}
        report[k] = {"answers": len(df), "content_app_thresholds": content_metrics(y, predict(f, t_e, t_c)),
                     "content_best_f1_thresholds": content_metrics(y, predict(f, t_e_f1, t_c)),
                     "majority_baseline": majority_baseline(y, majority), "relevance": rel}

    # ---- float32 vs int8 NLI on unseen answers ------------------------------------------
    import torch

    ua = dfs["test_unseen_answers"]
    sample = ua.iloc[:200]
    quant = NLIModel(CKPT / "nli-deberta-v3-base")
    quant.model = torch.ao.quantization.quantize_dynamic(quant.model, {torch.nn.Linear}, dtype=torch.qint8)
    speed = {}
    for name, m in (("float32", nli), ("int8", quant)):
        t0 = time.time()
        pr = m.predict(sample.student_answer.tolist(), sample.reference_answer.tolist(), batch_size=32)
        dt = time.time() - t0
        rv = m.predict(sample.reference_answer.tolist(), sample.student_answer.tolist(), batch_size=32)[:, 2]
        fq = {"ent": pr[:, 0], "con2": np.minimum(pr[:, 2], rv)}
        speed[name] = {"ms_per_pair": round(1000 * dt / len(sample), 1),
                       "macro_f1_3way_first_200": content_metrics(sample.y3.to_numpy(), predict(fq, t_e, t_c))["macro_f1_3way"]}

    interview = {"questions": len(qs), "mean_cos_own_reference": round(float(own.mean()), 4),
                 "mean_cos_other_reference": round(float(other.mean()), 4),
                 "own_reference_ranked_first_pct": round(100 * float((sims.argmax(1) == np.arange(len(qs))).mean()), 1),
                 "own_reference_on_topic_pct": round(100 * float((own >= t_r).mean()), 1),
                 "other_reference_off_topic_pct": round(100 * float((other < t_r).mean()), 1)}

    thresholds = {"entailment": float(t_e), "contradiction": float(t_c), "relevance_threshold": t_r,
                  "relevance_low": round(low, 4), "relevance_high": round(high, 4)}
    CAL_PATH.write_text(json.dumps({
        "thresholds": thresholds,
        "fitted_on": "SciEntsBank train split (4,969 graded answers); see model-training/answer-scoring",
        "train_macro_f1_3way_best": round(float(best[0]), 4),
        "best_f1_entailment": float(t_e_f1),
        "notes": "entailment: lowest threshold with train precision >= 0.75 for 'correct'; contradiction: "
                 "best train macro F1; relevance: from the interview rubrics (own vs other questions).",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=2))
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"dataset": "SciEntsBank (SemEval-2013 Task 7), CC BY 4.0", "models": ["BAAI/bge-base-en-v1.5",
              "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"], "zero_shot": True, "thresholds": thresholds,
              "test": report, "nli_float32_vs_int8": speed, "interview_rubric_relevance": interview}
    (OUT / "scientsbank_eval.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
