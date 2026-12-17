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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import sys  # load Python system tools
import time  # load time tools, to measure how long things take
from datetime import datetime, timezone  # load datetime, timezone from datetime
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import pandas as pd  # load pandas, for data tables
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score  # load these names from scikit-learn scoring functions

REPO = Path(__file__).resolve().parents[2]  # the main project folder
sys.path.insert(0, str(REPO / "models"))  # let Python find our own model package
from ie_models.answer_scoring.encoders import NLIModel, SentenceEncoder  # noqa: E402
from ie_models.answer_scoring.scorer import load_rubrics  # noqa: E402

DATA = REPO / "models" / "data" / "scientsbank" / "data"  # the folder of the dataset
CKPT = REPO / "models" / "checkpoints"  # the folder with the models
OUT = Path(__file__).parent / "results"  # where the results are saved
CACHE = OUT / "cache"  # the folder for saved predictions
CAL_PATH = REPO / "models" / "ie_models" / "answer_scoring" / "calibration.json"  # the file with the cut-off values
LABELS = ["correct", "contradictory", "partially_correct_incomplete", "irrelevant", "non_domain"]  # the five grades
SPLITS = {"train": "train-00001", "test_unseen_answers": "test-ua-00001",  # the data files: training and new answers
          "test_unseen_questions": "test-uq-00001", "test_unseen_domains": "test-ud-00001"}  # and new questions and new subjects


def three_way(label: str) -> str:  # make three groups from five grades
    return label if label in ("correct", "contradictory") else "incorrect"  # keep correct and contradictory, all others are incorrect


def features(df: pd.DataFrame, enc: SentenceEncoder, nli: NLIModel, name: str) -> dict[str, np.ndarray]:  # get the model values for all answers
    path = CACHE / f"{name}.npz"  # the file with saved values
    if path.is_file():  # does it exist?
        return dict(np.load(path))  # use it again
    t0 = time.time()  # remember the start time
    q = enc.encode(df.question.tolist(), query=True)  # number lists of the questions
    a = enc.encode(df.student_answer.tolist())  # number lists of the answers
    fwd = nli.predict(df.student_answer.tolist(), df.reference_answer.tolist(), batch_size=32)  # does the answer state or contradict the reference?
    rev = np.zeros(len(df))  # chances for the other direction, zero at first
    idx = np.where(fwd[:, 2] >= 0.5)[0]  # every contradiction threshold tried is >= 0.5
    if len(idx):  # are there possible conflicts?
        r = nli.predict(df.reference_answer.iloc[idx].tolist(), df.student_answer.iloc[idx].tolist(), batch_size=32)  # compare them the other way round
        rev[idx] = r[:, 2]  # save the chances
    feats = {"cos": (q * a).sum(1), "ent": fwd[:, 0], "con2": np.minimum(fwd[:, 2], rev)}  # closeness, "states it" and two-way conflict
    CACHE.mkdir(parents=True, exist_ok=True)  # make the folder
    np.savez(path, **feats)  # save the values
    print(f"{name}: {len(df)} answers in {time.time() - t0:.0f}s", flush=True)  # print how long it took
    return feats  # give them back


def predict(f: dict, t_e: float, t_c: float) -> np.ndarray:  # decide the group of each answer
    return np.where(f["ent"] >= t_e, "correct", np.where(f["con2"] >= t_c, "contradictory", "incorrect"))  # first correct, then contradictory, otherwise incorrect


def content_metrics(y: np.ndarray, p: np.ndarray) -> dict:  # how good the decisions are
    yc, pc = (y == "correct"), (p == "correct")  # only "correct or not"
    m = {  # all measures
        "accuracy_3way": accuracy_score(y, p),  # share of right decisions with three groups
        "macro_f1_3way": f1_score(y, p, average="macro", zero_division=0),  # average F1 score of the groups
        "weighted_f1_3way": f1_score(y, p, average="weighted", zero_division=0),  # F1 score weighted by group size
        "accuracy_2way": accuracy_score(yc, pc),  # share of right decisions with two groups
        "f1_correct_2way": f1_score(yc, pc, zero_division=0),  # F1 score of "correct"
        "contradiction_precision": precision_score(y == "contradictory", p == "contradictory", zero_division=0),  # how often a found conflict is real
        "contradiction_recall": recall_score(y == "contradictory", p == "contradictory", zero_division=0),  # how many conflicts are found
    }  # end of m
    return {k: round(float(v), 4) for k, v in m.items()}  # rounded numbers


def majority_baseline(y: np.ndarray, majority: str) -> dict:  # result of always giving the most common answer
    return content_metrics(y, np.full(len(y), majority))  # measure it


def main() -> None:  # the main steps of this script
    dfs = {k: pd.read_parquet(DATA / f"{v}.parquet") for k, v in SPLITS.items()}  # read the four data files
    for df in dfs.values():  # go through them
        df["label_name"] = [LABELS[i] if isinstance(i, (int, np.integer)) else i for i in df.label]  # the names of the grades
        df["y3"] = df.label_name.map(three_way)  # the three groups
        df["irrelevant"] = df.label_name.isin(["irrelevant", "non_domain"])  # answers that miss the question

    enc = SentenceEncoder(CKPT / "bge-base-en-v1.5")  # load the sentence model
    nli = NLIModel(CKPT / "nli-deberta-v3-base")  # load the original comparison model
    feats = {k: features(df, enc, nli, k) for k, df in dfs.items()}  # get the values for all four data files

    # ---- fit on train -------------------------------------------------------------------
    tr, ytr = feats["train"], dfs["train"].y3.to_numpy()  # the training values and true groups
    grid_e, grid_c = np.round(np.arange(0.05, 0.96, 0.05), 2), np.round(np.arange(0.5, 0.96, 0.05), 2)  # the cut-offs to try
    best = max(((f1_score(ytr, predict(tr, e, c), average="macro"), e, c) for e in grid_e for c in grid_c))  # the pair of cut-offs with the best F1 score
    _, t_e_f1, t_c = best  # keep both
    # The app checks short single key points and should only give credit it is sure of: use the
    # lowest entailment threshold whose train precision for "correct" is at least 0.75.
    yc = ytr == "correct"  # which training answers are correct?
    t_e = next(float(e) for e in grid_e if precision_score(yc, tr["ent"] >= e, zero_division=0) >= 0.75)  # the lowest cut-off where at least 75% of "correct" is right

    # ---- relevance threshold from the interview rubrics ---------------------------------
    # SciEntsBank's "irrelevant" answers are on the question's topic but miss the point, so they
    # cannot calibrate an off-topic check. Instead: each question vs its own reference answer
    # (core points) and vs the 27 other questions' references.
    rubrics, _ = load_rubrics()  # read all key points
    qs = list(rubrics)  # the interview questions
    sims = enc.encode(qs, query=True) @ enc.encode([" ".join(rubrics[q]["core"]) for q in qs]).T  # closeness of every question to every set of points
    own, other = np.diag(sims), sims[~np.eye(len(qs), dtype=bool)]  # to its own points, and to the points of others
    t_r = round(float(np.floor(own.min() * 100) / 100), 2)  # every reference on topic for its own question
    low, high = float(np.round(other.mean(), 2)), float(np.round(own.mean(), 2))  # the values that will become 0 and 1

    # ---- test, once ---------------------------------------------------------------------
    majority = pd.Series(ytr).mode()[0]  # the most common group
    report = {}  # collects the results
    for k in SPLITS:  # go through the data files
        if k == "train":  # skip the training data
            continue  # skip to the next one
        f, df = feats[k], dfs[k]  # the values and the data of this test
        y = df.y3.to_numpy()  # the true groups
        irr_t = df.irrelevant.to_numpy()  # answers that miss the question
        rel = {"auc_irrelevant_vs_rest": round(float(roc_auc_score(~irr_t, f["cos"])), 4) if irr_t.any() else None,  # how well closeness finds them
               "balanced_accuracy": round(float(0.5 * (((f["cos"] < t_r) & irr_t).sum() / max(irr_t.sum(), 1)  # share of right decisions, part 1
                                                       + ((f["cos"] >= t_r) & ~irr_t).sum() / (~irr_t).sum())), 4),  # share of right decisions, part 2
               "irrelevant_answers": int(irr_t.sum())}  # number of such answers
        report[k] = {"answers": len(df), "content_app_thresholds": content_metrics(y, predict(f, t_e, t_c)),  # save the results of this test
                     "content_best_f1_thresholds": content_metrics(y, predict(f, t_e_f1, t_c)),  # also with the cut-off for the best F1 score
                     "majority_baseline": majority_baseline(y, majority), "relevance": rel}  # and the simple comparison

    # ---- float32 vs int8 NLI on unseen answers ------------------------------------------
    import torch  # load PyTorch, the deep learning library

    ua = dfs["test_unseen_answers"]  # the test with new answers
    sample = ua.iloc[:200]  # the first 200
    quant = NLIModel(CKPT / "nli-deberta-v3-base")  # load the model once more
    quant.model = torch.ao.quantization.quantize_dynamic(quant.model, {torch.nn.Linear}, dtype=torch.qint8)  # make it smaller with 8-bit numbers
    speed = {}  # collects the times
    for name, m in (("float32", nli), ("int8", quant)):  # go through both versions
        t0 = time.time()  # remember the start time
        pr = m.predict(sample.student_answer.tolist(), sample.reference_answer.tolist(), batch_size=32)  # predict
        dt = time.time() - t0  # the time it took
        rv = m.predict(sample.reference_answer.tolist(), sample.student_answer.tolist(), batch_size=32)[:, 2]  # the other direction
        fq = {"ent": pr[:, 0], "con2": np.minimum(pr[:, 2], rv)}  # the values for the decision
        speed[name] = {"ms_per_pair": round(1000 * dt / len(sample), 1),  # time per pair
                       "macro_f1_3way_first_200": content_metrics(sample.y3.to_numpy(), predict(fq, t_e, t_c))["macro_f1_3way"]}  # and the F1 score

    interview = {"questions": len(qs), "mean_cos_own_reference": round(float(own.mean()), 4),  # how well closeness works on our own questions
                 "mean_cos_other_reference": round(float(other.mean()), 4),  # closeness to other questions' points
                 "own_reference_ranked_first_pct": round(100 * float((sims.argmax(1) == np.arange(len(qs))).mean()), 1),  # how often the own points are the closest
                 "own_reference_on_topic_pct": round(100 * float((own >= t_r).mean()), 1),  # how often the own points count as on topic
                 "other_reference_off_topic_pct": round(100 * float((other < t_r).mean()), 1)}  # how often other points count as off topic

    thresholds = {"entailment": float(t_e), "contradiction": float(t_c), "relevance_threshold": t_r,  # the chosen cut-off values
                  "relevance_low": round(low, 4), "relevance_high": round(high, 4)}  # and the values for 0 and 1
    CAL_PATH.write_text(json.dumps({  # save them for the app
        "thresholds": thresholds,  # the cut-offs
        "fitted_on": "SciEntsBank train split (4,969 graded answers); see model-training/answer-scoring",  # where they come from
        "train_macro_f1_3way_best": round(float(best[0]), 4),  # the best F1 score in training
        "best_f1_entailment": float(t_e_f1),  # the cut-off with the best F1 score
        "notes": "entailment: lowest threshold with train precision >= 0.75 for 'correct'; contradiction: "  # how the first cut-offs were chosen
                 "best train macro F1; relevance: from the interview rubrics (own vs other questions).",  # how the others were chosen
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),  # the date
    }, indent=2))  # end of the cut-off file
    OUT.mkdir(parents=True, exist_ok=True)  # make the results folder
    result = {"dataset": "SciEntsBank (SemEval-2013 Task 7), CC BY 4.0", "models": ["BAAI/bge-base-en-v1.5",  # the final results with the source of the data
              "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"], "zero_shot": True, "thresholds": thresholds,  # the model that was used, without training
              "test": report, "nli_float32_vs_int8": speed, "interview_rubric_relevance": interview}  # all results
    (OUT / "scientsbank_eval.json").write_text(json.dumps(result, indent=2))  # save them
    print(json.dumps(result, indent=2))  # print them


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
