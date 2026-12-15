"""Evaluate the answer-scoring models on the Mohler dataset (inference only, nothing is tuned on it).

Mohler et al. (2011): 2,273 student answers to 81 open questions from a university data structures
course, each marked 0-5 by two graders. None of the app's models was trained on it, and computer
science is closer to the app's technical questions than SciEntsBank's school science.

Compared, all as predictors of the average human mark:

- NLI, zero-shot and fine-tuned on SciEntsBank: P(entailment) of the reference answer given the
  student answer. Premise and hypothesis are used as they are, as in training. Many references here
  are fragments ("push and pop"), so a second version puts the question in front of both sides.
- App pipeline with each NLI model: the reference's sentences are the key points, checked with the
  app's own AnswerScorer.check_points; score = mean P(entailment) of the points.
- Baselines: BGE cosine similarity and word overlap (share of the reference's words in the answer).
- Humans: grader 1 against grader 2.

Fixed before looking at any result:

- Main measure: Pearson correlation with the average mark. Also Spearman, the mean correlation
  within each question, and RMSE after an isotonic mapping to marks fitted on other questions (5 folds).
- Decision check: "correct" = average mark >= 4, at the app's own thresholds. >= 3 and = 5 are also reported.
- 95% intervals: bootstrap over questions (answers to one question are not independent).

Download the data (CC BY 4.0) from the repository root, with the revision used here:

    python -c "from huggingface_hub import snapshot_download as d; d('nkazi/MohlerASAG', repo_type='dataset',
      revision='dac06732b42d01a5169f543f6d272f1476cced3e', local_dir='models/data/mohler')"
    python model-training/answer-scoring/evaluate_mohler.py     (needs pandas, pyarrow and scikit-learn)

Output: results/mohler_eval.json. Per-answer predictions go to results/cache/ (git-ignored).
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import GroupKFold

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "models"))
from ie_models.answer_scoring.scorer import AnswerScorer, split_sentences  # noqa: E402

DATA = REPO / "models" / "data" / "mohler" / "data" / "raw-oe-00001.parquet"
CKPT = REPO / "models" / "checkpoints"
OUT = Path(__file__).parent / "results"
CACHE = OUT / "cache" / "mohler_predictions.parquet"
NLI = {"zero_shot": CKPT / "nli-deberta-v3-base", "fine_tuned": CKPT / "nli-deberta-v3-base-scientsbank"}
CORRECT = 4.0  # average mark counted as "correct" in the main decision check
BOOTSTRAP = 2000


def clean(text: str) -> str:
    """Drop the HTML line breaks of the original course system."""
    return " ".join(re.sub(r"<\s*/?\s*br\s*/?\s*>", " ", text, flags=re.I).split())


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", text.lower()))


def predict(df: pd.DataFrame) -> pd.DataFrame:
    if CACHE.is_file():
        return pd.read_parquet(CACHE)
    q, ref, ans = df.question.tolist(), df.reference.tolist(), df.answer.tolist()
    out = pd.DataFrame({"id": df.id})
    out["word_overlap"] = [len(words(r) & words(a)) / max(len(words(r)), 1) for r, a in zip(ref, ans)]
    for name, folder in NLI.items():
        scorer = AnswerScorer(CKPT / "bge-base-en-v1.5", folder)
        if "bge_cosine" not in out:
            out["bge_cosine"] = (scorer.encoder.encode(ref) * scorer.encoder.encode(ans)).sum(1)
        t0 = time.time()
        out[f"{name}_nli"] = scorer.nli.predict(ans, ref)[:, 0]
        out[f"{name}_nli_with_question"] = scorer.nli.predict([f"{a} {b}" for a, b in zip(q, ans)],
                                                              [f"{a} {b}" for a, b in zip(q, ref)])[:, 0]
        points = [scorer.check_points([(s, "core") for s in split_sentences(r) or [r]], a) for r, a in zip(ref, ans)]
        out[f"{name}_app"] = [float(np.mean([p.entailment for p in ps])) for ps in points]
        out[f"{name}_app_covered"] = [float(np.mean([p.covered for p in ps])) for ps in points]
        print(f"{name}: {len(df)} answers in {time.time() - t0:.0f} s", flush=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(CACHE)
    return out


def pearson(x: np.ndarray, y: np.ndarray) -> float:
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x: np.ndarray, y: np.ndarray) -> float:
    return pearson(pd.Series(x).rank().to_numpy(), pd.Series(y).rank().to_numpy())


def within_question(x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> float:
    """Mean Pearson correlation inside each question (questions with constant marks or scores are skipped)."""
    rs = [pearson(x[groups == g], y[groups == g]) for g in np.unique(groups)
          if x[groups == g].std() > 1e-9 and y[groups == g].std() > 1e-9]
    return float(np.mean(rs))


def cv_rmse(x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> float:
    pred = np.zeros(len(y))
    for tr, te in GroupKFold(5).split(x, y, groups):
        pred[te] = IsotonicRegression(y_min=0, y_max=5, out_of_bounds="clip").fit(x[tr], y[tr]).predict(x[te])
    return float(np.sqrt(np.mean((pred - y) ** 2)))


def resamples(groups: np.ndarray) -> list[np.ndarray]:
    rng = np.random.default_rng(42)
    rows = [np.where(groups == g)[0] for g in np.unique(groups)]
    return [np.concatenate([rows[i] for i in rng.integers(0, len(rows), len(rows))]) for _ in range(BOOTSTRAP)]


def interval(values: list[float]) -> list[float]:
    return [round(float(v), 4) for v in np.percentile(values, [2.5, 97.5])]


def decision(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    m = {"accuracy": accuracy_score(y, p), "balanced_accuracy": balanced_accuracy_score(y, p),
         "macro_f1": f1_score(y, p, average="macro", zero_division=0),
         "precision_correct": precision_score(y, p, zero_division=0), "recall_correct": recall_score(y, p, zero_division=0)}
    return {k: round(float(v), 4) for k, v in m.items()}


def main() -> None:
    df = pd.read_parquet(DATA)
    df["answer"], df["reference"] = df.student_answer.map(clean), df.instructor_answer.map(clean)
    empty = df.answer == ""
    df = df[~empty].reset_index(drop=True)
    pred = predict(df)
    assert pred.id.tolist() == df.id.tolist(), "cached predictions are for other data: delete results/cache/mohler_predictions.parquet"
    y, groups = df.score_avg.to_numpy(float), df.id.str[:7].to_numpy()
    boots = resamples(groups)

    scores = {}
    for name in [c for c in pred if c != "id"]:
        x = pred[name].to_numpy(float)
        scores[name] = {
            "pearson": round(pearson(x, y), 4), "pearson_95": interval([pearson(x[b], y[b]) for b in boots]),
            "spearman": round(spearman(x, y), 4), "pearson_within_question": round(within_question(x, y, groups), 4),
            "rmse_cross_validated": round(cv_rmse(x, y, groups), 4),
            "auc": {f"mark >= {t:g}": round(float(roc_auc_score(y >= t, x)), 4) for t in (3, 4, 5)}}

    gain = {}
    for kind in ("nli", "nli_with_question", "app"):
        a, b = pred[f"fine_tuned_{kind}"].to_numpy(float), pred[f"zero_shot_{kind}"].to_numpy(float)
        gain[kind] = {"pearson_difference": round(pearson(a, y) - pearson(b, y), 4),
                      "95": interval([pearson(a[i], y[i]) - pearson(b[i], y[i]) for i in boots])}

    thresholds = {n: AnswerScorer(CKPT / "bge-base-en-v1.5", d).cal.entailment for n, d in NLI.items()}
    decisions = {}
    for t in (CORRECT, 3.0, 5.0):
        yt = y >= t
        decisions[f"mark >= {t:g}"] = {
            "share_correct": round(float(yt.mean()), 4), "always_correct": decision(yt, np.ones(len(y), bool)),
            **{f"{n}_{k}": decision(yt, pred[f"{n}_{k}"].to_numpy() >= thresholds[n])
               for n in NLI for k in ("nli", "nli_with_question")},
            **{f"{n}_app (at least half the points covered)": decision(yt, pred[f"{n}_app_covered"].to_numpy() >= 0.5) for n in NLI}}

    # Exams (E11, E12) were marked out of 10.
    scale = np.where(df.id.str[:3].isin(["E11", "E12"]), 0.5, 1.0)
    g1, g2 = df.score_grader_1.to_numpy(float) * scale, df.score_grader_2.to_numpy(float) * scale
    humans = {"pearson": round(pearson(g1, g2), 4), "pearson_95": interval([pearson(g1[b], g2[b]) for b in boots]),
              "pearson_within_question": round(within_question(g1, g2, groups), 4),
              "rmse": round(float(np.sqrt(np.mean((g1 - g2) ** 2))), 4), "mean_mark": [round(float(g1.mean()), 3), round(float(g2.mean()), 3)]}

    length = df.reference.str.split().str.len().to_numpy()
    by_length = {}
    for label, mask in (("reference up to 5 words", length <= 5), ("6 to 15 words", (length > 5) & (length <= 15)),
                        ("over 15 words", length > 15)):
        by_length[label] = {"answers": int(mask.sum()), **{c: round(pearson(pred[c].to_numpy(float)[mask], y[mask]), 4)
                            for c in ("zero_shot_nli", "fine_tuned_nli", "fine_tuned_nli_with_question", "fine_tuned_app", "bge_cosine")}}

    result = {"dataset": "Mohler et al. 2011, open-ended questions (nkazi/MohlerASAG, revision dac0673), CC BY 4.0",
              "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "answers": len(df),
              "dropped_empty": int(empty.sum()), "questions": len(np.unique(groups)), "mean_mark": round(float(y.mean()), 4),
              "mark_sd": round(float(y.std()), 4), "trained_or_tuned_on_this_data": False, "thresholds": thresholds,
              "human_agreement": humans, "scores": scores, "fine_tuned_minus_zero_shot": gain, "decisions": decisions,
              "pearson_by_reference_length": by_length}
    OUT.mkdir(exist_ok=True)
    (OUT / "mohler_eval.json").write_text(json.dumps(result, indent=2))

    print(f"\n{len(df)} answers, {result['questions']} questions. Humans: {humans}")
    print(pd.DataFrame({k: {m: v for m, v in s.items() if m != "auc"} | {"auc>=4": s["auc"]["mark >= 4"]} for k, s in scores.items()}).T.to_string())
    print("\nFine-tuned minus zero-shot:", json.dumps(gain))
    for t, d in decisions.items():
        print(f"\n{t} ({d['share_correct']:.1%} of answers)\n", pd.DataFrame({k: v for k, v in d.items() if k != "share_correct"}).T.to_string())
    print("\n", pd.DataFrame(by_length).T.to_string())


if __name__ == "__main__":
    main()
