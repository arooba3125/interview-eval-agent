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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import re  # load regular expressions, to search for text patterns
import sys  # load Python system tools
import time  # load time tools, to measure how long things take
from datetime import datetime, timezone  # load datetime, timezone from datetime
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import pandas as pd  # load pandas, for data tables
from sklearn.isotonic import IsotonicRegression  # load IsotonicRegression from sklearn.isotonic
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, precision_score, recall_score, roc_auc_score  # load these names from scikit-learn scoring functions
from sklearn.model_selection import GroupKFold  # load GroupKFold from sklearn.model_selection

REPO = Path(__file__).resolve().parents[2]  # the main project folder
sys.path.insert(0, str(REPO / "models"))  # let Python find our own model package
from ie_models.answer_scoring.scorer import AnswerScorer, split_sentences  # noqa: E402

DATA = REPO / "models" / "data" / "mohler" / "data" / "raw-oe-00001.parquet"  # the Mohler data file
CKPT = REPO / "models" / "checkpoints"  # the folder with the models
OUT = Path(__file__).parent / "results"  # where the results are saved
CACHE = OUT / "cache" / "mohler_predictions.parquet"  # saved predictions, to save time
NLI = {"zero_shot": CKPT / "nli-deberta-v3-base", "fine_tuned": CKPT / "nli-deberta-v3-base-scientsbank"}  # the original and our fine-tuned model
CORRECT = 4.0  # average mark counted as "correct" in the main decision check
BOOTSTRAP = 2000  # number of random samples


def clean(text: str) -> str:  # clean a text
    """Drop the HTML line breaks of the original course system."""
    return " ".join(re.sub(r"<\s*/?\s*br\s*/?\s*>", " ", text, flags=re.I).split())  # remove line break marks and extra spaces


def words(text: str) -> set[str]:  # the words of a text
    return set(re.findall(r"[a-z0-9+#]+", text.lower()))  # in small letters, each word once


def predict(df: pd.DataFrame) -> pd.DataFrame:  # make all predictions
    if CACHE.is_file():  # were they saved before?
        return pd.read_parquet(CACHE)  # use them again
    q, ref, ans = df.question.tolist(), df.reference.tolist(), df.answer.tolist()  # questions, reference answers and student answers
    out = pd.DataFrame({"id": df.id})  # the result table
    out["word_overlap"] = [len(words(r) & words(a)) / max(len(words(r)), 1) for r, a in zip(ref, ans)]  # simple method: the share of shared words
    for name, folder in NLI.items():  # go through both models
        scorer = AnswerScorer(CKPT / "bge-base-en-v1.5", folder)  # load the scorer
        if "bge_cosine" not in out:  # not done yet?
            out["bge_cosine"] = (scorer.encoder.encode(ref) * scorer.encoder.encode(ans)).sum(1)  # simple method: how close the meanings are
        t0 = time.time()  # remember the start time
        out[f"{name}_nli"] = scorer.nli.predict(ans, ref)[:, 0]  # the model's chance that the answer states the reference
        out[f"{name}_nli_with_question"] = scorer.nli.predict([f"{a} {b}" for a, b in zip(q, ans)],  # the same with the question added to the answer
                                                              [f"{a} {b}" for a, b in zip(q, ref)])[:, 0]  # and to the reference
        points = [scorer.check_points([(s, "core") for s in split_sentences(r) or [r]], a) for r, a in zip(ref, ans)]  # check each sentence of the reference like the app does
        out[f"{name}_app"] = [float(np.mean([p.entailment for p in ps])) for ps in points]  # the average chance
        out[f"{name}_app_covered"] = [float(np.mean([p.covered for p in ps])) for ps in points]  # the share of covered points
        print(f"{name}: {len(df)} answers in {time.time() - t0:.0f} s", flush=True)  # print how long it took
    CACHE.parent.mkdir(parents=True, exist_ok=True)  # make the folder
    out.to_parquet(CACHE)  # save the predictions
    return out  # give back the result


def pearson(x: np.ndarray, y: np.ndarray) -> float:  # how well two lists of numbers move together
    return float(np.corrcoef(x, y)[0, 1])  # the Pearson correlation


def spearman(x: np.ndarray, y: np.ndarray) -> float:  # the same, but only for the order
    return pearson(pd.Series(x).rank().to_numpy(), pd.Series(y).rank().to_numpy())  # use the ranks


def within_question(x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> float:  # the correlation inside each question
    """Mean Pearson correlation inside each question (questions with constant marks or scores are skipped)."""
    rs = [pearson(x[groups == g], y[groups == g]) for g in np.unique(groups)  # go through the questions
          if x[groups == g].std() > 1e-9 and y[groups == g].std() > 1e-9]  # skip those where all values are the same
    return float(np.mean(rs))  # the average


def cv_rmse(x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> float:  # the usual error in marks
    pred = np.zeros(len(y))  # an empty list of predictions
    for tr, te in GroupKFold(5).split(x, y, groups):  # split the questions into 5 groups
        pred[te] = IsotonicRegression(y_min=0, y_max=5, out_of_bounds="clip").fit(x[tr], y[tr]).predict(x[te])  # learn the marks on 4 groups and predict the fifth
    return float(np.sqrt(np.mean((pred - y) ** 2)))  # the size of the error


def resamples(groups: np.ndarray) -> list[np.ndarray]:  # random samples of whole questions
    rng = np.random.default_rng(42)  # fixed random numbers
    rows = [np.where(groups == g)[0] for g in np.unique(groups)]  # the answers of each question
    return [np.concatenate([rows[i] for i in rng.integers(0, len(rows), len(rows))]) for _ in range(BOOTSTRAP)]  # choose questions at random, again and again


def interval(values: list[float]) -> list[float]:  # the 95% range
    return [round(float(v), 4) for v in np.percentile(values, [2.5, 97.5])]  # cut off 2.5% at both ends


def decision(y: np.ndarray, p: np.ndarray) -> dict[str, float]:  # how good the yes/no decisions are
    m = {"accuracy": accuracy_score(y, p), "balanced_accuracy": balanced_accuracy_score(y, p),  # the share of right decisions, also balanced
         "macro_f1": f1_score(y, p, average="macro", zero_division=0),  # the average F1 score
         "precision_correct": precision_score(y, p, zero_division=0), "recall_correct": recall_score(y, p, zero_division=0)}  # how exact and how complete "correct" is
    return {k: round(float(v), 4) for k, v in m.items()}  # rounded numbers


def main() -> None:  # the main steps of this script
    df = pd.read_parquet(DATA)  # read the data
    df["answer"], df["reference"] = df.student_answer.map(clean), df.instructor_answer.map(clean)  # clean the texts
    empty = df.answer == ""  # empty answers
    df = df[~empty].reset_index(drop=True)  # remove them
    pred = predict(df)  # make the predictions
    assert pred.id.tolist() == df.id.tolist(), "cached predictions are for other data: delete results/cache/mohler_predictions.parquet"  # stop if the saved predictions belong to other data
    y, groups = df.score_avg.to_numpy(float), df.id.str[:7].to_numpy()  # the human marks and the question of each answer
    boots = resamples(groups)  # the random samples

    scores = {}  # collects the results
    for name in [c for c in pred if c != "id"]:  # go through the methods
        x = pred[name].to_numpy(float)  # its values
        scores[name] = {  # all measures for it
            "pearson": round(pearson(x, y), 4), "pearson_95": interval([pearson(x[b], y[b]) for b in boots]),  # the correlation with its range
            "spearman": round(spearman(x, y), 4), "pearson_within_question": round(within_question(x, y, groups), 4),  # by order, and inside the questions
            "rmse_cross_validated": round(cv_rmse(x, y, groups), 4),  # the usual error
            "auc": {f"mark >= {t:g}": round(float(roc_auc_score(y >= t, x)), 4) for t in (3, 4, 5)}}  # how well it separates good and weak answers

    gain = {}  # the improvement through fine-tuning
    for kind in ("nli", "nli_with_question", "app"):  # for the three ways of using the model
        a, b = pred[f"fine_tuned_{kind}"].to_numpy(float), pred[f"zero_shot_{kind}"].to_numpy(float)  # values of our model and of the original one
        gain[kind] = {"pearson_difference": round(pearson(a, y) - pearson(b, y), 4),  # the difference
                      "95": interval([pearson(a[i], y[i]) - pearson(b[i], y[i]) for i in boots])}  # its 95% range

    thresholds = {n: AnswerScorer(CKPT / "bge-base-en-v1.5", d).cal.entailment for n, d in NLI.items()}  # the cut-off of each model
    decisions = {}  # collects the decisions
    for t in (CORRECT, 3.0, 5.0):  # for three meanings of "correct"
        yt = y >= t  # which answers are really correct
        decisions[f"mark >= {t:g}"] = {  # save the results
            "share_correct": round(float(yt.mean()), 4), "always_correct": decision(yt, np.ones(len(y), bool)),  # the share, and the result of always saying "correct"
            **{f"{n}_{k}": decision(yt, pred[f"{n}_{k}"].to_numpy() >= thresholds[n])  # the decisions of each model
               for n in NLI for k in ("nli", "nli_with_question")},  # with and without the question
            **{f"{n}_app (at least half the points covered)": decision(yt, pred[f"{n}_app_covered"].to_numpy() >= 0.5) for n in NLI}}  # the decisions of the app

    # Exams (E11, E12) were marked out of 10.
    scale = np.where(df.id.str[:3].isin(["E11", "E12"]), 0.5, 1.0)  # exams had 10 points, so divide by 2
    g1, g2 = df.score_grader_1.to_numpy(float) * scale, df.score_grader_2.to_numpy(float) * scale  # the marks of both graders
    humans = {"pearson": round(pearson(g1, g2), 4), "pearson_95": interval([pearson(g1[b], g2[b]) for b in boots]),  # how well the two people agree
              "pearson_within_question": round(within_question(g1, g2, groups), 4),  # inside the questions
              "rmse": round(float(np.sqrt(np.mean((g1 - g2) ** 2))), 4), "mean_mark": [round(float(g1.mean()), 3), round(float(g2.mean()), 3)]}  # their difference and average marks

    length = df.reference.str.split().str.len().to_numpy()  # the length of each reference
    by_length = {}  # collects results by length
    for label, mask in (("reference up to 5 words", length <= 5), ("6 to 15 words", (length > 5) & (length <= 15)),  # short and medium references
                        ("over 15 words", length > 15)):  # and long ones
        by_length[label] = {"answers": int(mask.sum()), **{c: round(pearson(pred[c].to_numpy(float)[mask], y[mask]), 4)  # the number of answers and the correlation
                            for c in ("zero_shot_nli", "fine_tuned_nli", "fine_tuned_nli_with_question", "fine_tuned_app", "bge_cosine")}}  # for these methods

    result = {"dataset": "Mohler et al. 2011, open-ended questions (nkazi/MohlerASAG, revision dac0673), CC BY 4.0",  # the final results with the source of the data
              "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "answers": len(df),  # the date and the number of answers
              "dropped_empty": int(empty.sum()), "questions": len(np.unique(groups)), "mean_mark": round(float(y.mean()), 4),  # removed answers, questions and average mark
              "mark_sd": round(float(y.std()), 4), "trained_or_tuned_on_this_data": False, "thresholds": thresholds,  # nothing was trained on this data
              "human_agreement": humans, "scores": scores, "fine_tuned_minus_zero_shot": gain, "decisions": decisions,  # all results
              "pearson_by_reference_length": by_length}  # also by length
    OUT.mkdir(exist_ok=True)  # make the results folder if needed
    (OUT / "mohler_eval.json").write_text(json.dumps(result, indent=2))  # save them

    print(f"\n{len(df)} answers, {result['questions']} questions. Humans: {humans}")  # print the overview
    print(pd.DataFrame({k: {m: v for m, v in s.items() if m != "auc"} | {"auc>=4": s["auc"]["mark >= 4"]} for k, s in scores.items()}).T.to_string())  # print the table
    print("\nFine-tuned minus zero-shot:", json.dumps(gain))  # print the improvement
    for t, d in decisions.items():  # go through the decisions
        print(f"\n{t} ({d['share_correct']:.1%} of answers)\n", pd.DataFrame({k: v for k, v in d.items() if k != "share_correct"}).T.to_string())  # print each table
    print("\n", pd.DataFrame(by_length).T.to_string())  # print the results by length


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
