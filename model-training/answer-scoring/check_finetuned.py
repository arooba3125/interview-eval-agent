"""Install and check the NLI model fine-tuned in finetune_nli_scientsbank.ipynb (inference only).

1. Unpacks downloads/nli-scientsbank.zip into models/checkpoints/nli-deberta-v3-base-scientsbank and copies the
   Colab results into results/.
2. Reproduction check: re-runs the model on CPU on the unseen-answers test split and compares its
   probabilities and metrics with the ones computed on Colab (catches a wrong model or reordered outputs).
3. Interview threshold: sets the fine-tuned model's entailment threshold so that it gives no more false
   credit on the interview rubrics than the zero-shot model (see interview_threshold).
4. Interview check: scores the same sample interview answers with the zero-shot and the fine-tuned model,
   so you can see how key-point and STAR decisions change on this app's own kind of answers.

    model-training\\text\\.venv\\Scripts\\python model-training\\answer-scoring\\check_finetuned.py

The app keeps using the zero-shot model until ANSWER_NLI_DIR points at the new folder (see the notebook's end).
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import shutil  # load file copying tools
import sys  # load Python system tools
import zipfile  # load ZIP file tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import pandas as pd  # load pandas, for data tables

REPO = Path(__file__).resolve().parents[2]  # the main project folder
sys.path.insert(0, str(REPO / "models"))  # let Python find our own model package
from ie_models.answer_scoring.encoders import NLIModel  # noqa: E402
from ie_models.answer_scoring.scorer import MODEL_CALIBRATION, AnswerScorer, Calibration, load_rubrics  # noqa: E402

HERE = Path(__file__).resolve().parent  # the folder of this file
ZIP = HERE / "downloads" / "nli-scientsbank.zip"  # the file downloaded from Google Colab
CKPT = REPO / "models" / "checkpoints"  # the folder with the models
ZERO_SHOT_DIR, FT_DIR = CKPT / "nli-deberta-v3-base", CKPT / "nli-deberta-v3-base-scientsbank"  # folders of the original model and our fine-tuned model
ENCODER_DIR = CKPT / "bge-base-en-v1.5"  # folder of the sentence meaning model
DATA = REPO / "models" / "data" / "scientsbank" / "data"  # folder of the SciEntsBank dataset
OUT = HERE / "results"  # where the results are saved
GRADES = ["correct", "contradictory", "partially_correct_incomplete", "irrelevant", "non_domain"]  # the five grades used in the dataset

SAMPLES = [  # example interview answers: question and answer
    ("Explain database indexing and when an index can hurt performance.",  # question 1
     "An index is a structure, usually a B-tree, that lets the database find rows without scanning the whole "  # a good answer, part 1
     "table, so filtered queries are faster. But every insert or update must also update the index, so writes "  # a good answer, part 2
     "are slower, and indexes use extra disk space."),  # a good answer, part 3
    ("Explain database indexing and when an index can hurt performance.",  # the same question
     "Indexes make every query faster and they never slow anything down, so you should index every column."),  # an answer with wrong statements
    ("Explain database indexing and when an index can hurt performance.",  # the same question
     "I enjoy hiking on weekends and I have a dog who loves the park."),  # an answer about something else
    ("Tell me about a time you disagreed with a teammate. How did you resolve it?",  # a behavioural question
     "Last year a teammate wanted to rewrite our API in a new framework, and I thought it was too risky before a "  # a good story, part 1
     "release. My job was to get the release out on time. I listened to his reasons and we agreed to build a small "  # a good story, part 2
     "prototype first. The prototype showed the rewrite would take three months, so we postponed it and shipped on time."),  # a good story, part 3
]  # end of SAMPLES


def unpack() -> dict:  # unpack the trained model
    if not ZIP.is_file():  # is the file missing?
        sys.exit(f"Put nli-scientsbank.zip (from the Colab notebook) in {ZIP.parent} first.")  # tell the user where to put it
    tmp = HERE / "downloads" / "nli-scientsbank"  # a temporary folder
    shutil.rmtree(tmp, ignore_errors=True)  # delete an older one
    with zipfile.ZipFile(ZIP) as z:  # open the ZIP file
        for name in z.namelist():  # refuse paths that would escape the folder
            if Path(name).is_absolute() or ".." in Path(name).parts:  # does a name point outside the folder?
                sys.exit(f"Unexpected path in the zip: {name}")  # stop for safety
        z.extractall(tmp)  # unpack everything
    if FT_DIR.exists():  # is there an older model?
        shutil.rmtree(FT_DIR)  # delete it
    shutil.copytree(tmp / "model", FT_DIR)  # copy the new model to its place
    OUT.mkdir(exist_ok=True)  # make the results folder if needed
    shutil.copy2(tmp / "nli-scientsbank_results.json", OUT / "nli-scientsbank_results.json")  # copy the training results
    print("Installed", FT_DIR)  # tell that it is done
    return {"results": json.loads((tmp / "nli-scientsbank_results.json").read_text()),  # give back the training results
            "preds": dict(np.load(tmp / "test_predictions.npz"))}  # and the predictions made on Colab


def reproduce(colab: dict) -> dict:  # check that the model gives the same results here
    df = pd.read_parquet(DATA / "test-ua-00001.parquet")  # read the test answers
    df["grade"] = [GRADES[i] for i in df.label]  # turn the grade numbers into names
    y = df.grade.where(df.grade.isin(["correct", "contradictory"]), "incorrect").to_numpy()  # make three groups: correct, contradictory, incorrect
    nli = NLIModel(FT_DIR)  # load our model
    fwd = nli.predict(df.student_answer.tolist(), df.reference_answer.tolist())  # does the student answer state the reference?
    rev = nli.predict(df.reference_answer.tolist(), df.student_answer.tolist())  # the same the other way round
    ent, con2 = fwd[:, 0], np.minimum(fwd[:, 2], rev[:, 2])  # the chances for "states it" and for a two-way conflict
    cal = Calibration.load(nli_dir=FT_DIR)  # read the cut-off values
    pred = np.where(ent >= cal.entailment, "correct", np.where(con2 >= cal.contradiction, "contradictory", "incorrect"))  # decide the group of each answer
    from sklearn.metrics import f1_score  # load f1_score from scikit-learn scoring functions

    local_f1 = round(float(f1_score(y, pred, average="macro")), 4)  # the F1 score on this computer
    colab_f1 = colab["results"]["fine_tuned"]["splits"]["test_unseen_answers"]["app_thresholds"]["macro_f1_3way"]  # the F1 score from Colab
    diff = float(np.abs(ent - colab["preds"]["test_unseen_answers_ent"]).max())  # the largest difference in the chances
    ok = diff < 0.05 and abs(local_f1 - colab_f1) < 0.02  # are both almost the same?
    print(f"Reproduction on unseen answers: macro F1 local {local_f1} vs Colab {colab_f1}; "  # print both scores
          f"max |P(entailment) difference| {diff:.4f} -> {'OK' if ok else 'MISMATCH'}")  # and if they match
    return {"macro_f1_local_cpu": local_f1, "macro_f1_colab": colab_f1, "max_entailment_diff": round(diff, 4), "ok": ok}  # give back the numbers


def interview_check() -> list[dict]:  # compare both models on the example answers
    rows = []  # collects the results
    scorers = {"zero-shot": AnswerScorer(ENCODER_DIR, ZERO_SHOT_DIR), "fine-tuned": AnswerScorer(ENCODER_DIR, FT_DIR)}  # a scorer with each model
    for q, a in SAMPLES:  # go through the examples
        row = {"question": q, "answer": a[:70] + "..."}  # the question and the start of the answer
        for name, s in scorers.items():  # go through both models
            r = s.score(q, a)  # score the answer
            row[name] = {"on_topic": r.on_topic, "completeness": r.completeness, "depth": r.depth,  # save the shares
                         "conflicts": sum(k.conflict for k in r.key_points), "knowledge_level": r.knowledge_level,  # the number of conflicts and the level
                         "star": sum(k.covered for k in r.star) if r.star else None,  # the number of STAR (Situation, Task, Action, Result) parts
                         "covered": [k.text for k in r.key_points if k.covered]}  # the points that were covered
        rows.append(row)  # keep the row
        print(f"\n{q}\n  {row['answer']}")  # print the example
        for name in scorers:  # go through both models
            v = row[name]  # its result
            print(f"  {name:>10}: completeness {v['completeness']}, depth {v['depth']}, conflicts {v['conflicts']}, "  # print the shares and conflicts
                  f"level {v['knowledge_level']}, STAR {v['star']}")  # print the level and STAR parts
    return rows  # give back all rows


def rubric_false_credit(scorer: AnswerScorer) -> np.ndarray:  # how often is credit given by mistake?
    """P(entailment) the app would use for each rubric key point when the 'answer' is the question's
    other key points: on topic, but not stating this point. A credit here is (almost always) false."""
    rubrics, _ = load_rubrics()  # read all key points
    out = []  # collects the chances
    for r in rubrics.values():  # go through the questions
        pts = [(t, "core") for t in r["core"]] + [(t, "advanced") for t in r.get("advanced", [])]  # all points of the question
        for i, point in enumerate(pts):  # go through the points
            others = " ".join(t for j, (t, _) in enumerate(pts) if j != i)  # use all the other points as the answer
            out.append(scorer.check_points([point], others)[0].entailment)  # the chance that this point is stated
    return np.array(out)  # give back all chances


def interview_threshold(colab: dict) -> dict:  # choose the cut-off for interviews
    """SciEntsBank is school science; the app checks short interview key points, where the fine-tuned model
    is more lenient. Rule: the lowest entailment threshold at which its false-credit rate on the interview
    rubrics is no higher than the zero-shot model's at the app's current threshold."""
    zs = AnswerScorer(ENCODER_DIR, ZERO_SHOT_DIR)  # the scorer with the original model
    zs_rate = float((rubric_false_credit(zs) >= zs.cal.entailment).mean())  # how often the original model gives wrong credit
    ft_ent = rubric_false_credit(AnswerScorer(ENCODER_DIR, FT_DIR))  # the same chances with our model
    grid = np.round(np.arange(0.45, 0.96, 0.05), 2)  # cut-offs to try: 0.45 to 0.95
    rates = {float(t): round(float((ft_ent >= t).mean()), 4) for t in grid}  # the wrong credit at each cut-off
    t_e = next(t for t, r in rates.items() if r <= zs_rate)  # the lowest cut-off that is not worse than the original model

    # The fine-tuned model's SciEntsBank test results at that threshold (from the Colab predictions).
    from sklearn.metrics import accuracy_score, f1_score, precision_score  # load accuracy_score, f1_score, precision_score from scikit-learn scoring functions

    t_c = Calibration.load(nli_dir=FT_DIR).contradiction  # the cut-off for conflicts
    test = {}  # collects the test results
    for key, f in (("test_unseen_answers", "test-ua"), ("test_unseen_questions", "test-uq"), ("test_unseen_domains", "test-ud")):  # go through the three tests
        g = np.array([GRADES[i] for i in pd.read_parquet(DATA / f"{f}-00001.parquet").label])  # the true grades
        y = np.where(np.isin(g, ["correct", "contradictory"]), g, "incorrect")  # as three groups
        e, c = colab["preds"][f"{key}_ent"], colab["preds"][f"{key}_con2"]  # the chances calculated on Colab
        p = np.where(e >= t_e, "correct", np.where(c >= t_c, "contradictory", "incorrect"))  # decide with the new cut-off
        test[key] = {"macro_f1_3way": round(float(f1_score(y, p, average="macro")), 4),  # the F1 score
                     "accuracy_2way": round(float(accuracy_score(y == "correct", p == "correct")), 4),  # the share of right decisions
                     "correct_precision": round(float(precision_score(y == "correct", p == "correct")), 4)}  # how often "correct" is really correct

    path = FT_DIR / MODEL_CALIBRATION  # the settings file of the model
    cal = json.loads(path.read_text())  # read it
    cal["thresholds"]["entailment"] = t_e  # set the new cut-off
    cal["entailment_rule"] = ("lowest threshold whose false-credit rate on the interview rubrics is no higher than the "  # write down the rule
                              f"zero-shot model's ({zs_rate:.1%}); the SciEntsBank validation value was "  # with the number of the original model
                              f"{colab['results']['fine_tuned']['thresholds']['entailment']}")  # and the old cut-off
    path.write_text(json.dumps(cal, indent=2))  # save it
    print(f"\nInterview false credit: zero-shot {zs_rate:.1%} at {zs.cal.entailment}; fine-tuned {rates}")  # print the wrong credit
    print(f"Entailment threshold for the fine-tuned model: {t_e} (written to {path.name})")  # print the new cut-off
    print("SciEntsBank test at that threshold:", json.dumps(test))  # print the test results
    return {"zero_shot_rate": round(zs_rate, 4), "zero_shot_threshold": zs.cal.entailment, "points": len(ft_ent),  # give back the numbers
            "fine_tuned_rates": rates, "entailment_threshold": t_e, "scientsbank_test": test}  # and all rates


def main() -> None:  # the main steps of this script
    colab = unpack()  # unpack the model
    comparison = pd.DataFrame(colab["results"]["comparison"]).set_index("split")  # the table from Colab
    print("\nSciEntsBank test, macro F1 (app thresholds):\n", comparison.round(3).to_string())  # print it
    check = {"reproduction": reproduce(colab), "interview_threshold": interview_threshold(colab),  # do the first two checks
             "interview_samples": interview_check()}  # and compare the examples
    (OUT / "nli-scientsbank_check.json").write_text(json.dumps(check, indent=2))  # save the results
    print(f"\nWrote {OUT / 'nli-scientsbank_check.json'}")  # tell where they are


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
