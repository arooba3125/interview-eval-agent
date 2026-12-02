"""Install and check the NLI model fine-tuned in finetune_nli_scientsbank.ipynb (inference only).

1. Unpacks downloads/nli-scientsbank.zip into models/checkpoints/nli-deberta-v3-base-scientsbank and copies the
   Colab results into results/.
2. Reproduction check: re-runs the model on CPU on the unseen-answers test split and compares its
   probabilities and metrics with the ones computed on Colab (catches a wrong model or reordered outputs).
3. Interview check: scores the same sample interview answers with the zero-shot and the fine-tuned model,
   so you can see how key-point and STAR decisions change on this app's own kind of answers.

    model-training\\text\\.venv\\Scripts\\python model-training\\answer-scoring\\check_finetuned.py

The app keeps using the zero-shot model until ANSWER_NLI_DIR points at the new folder (see the notebook's end).
"""
from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "models"))
from ie_models.answer_scoring.encoders import NLIModel  # noqa: E402
from ie_models.answer_scoring.scorer import AnswerScorer, Calibration  # noqa: E402

HERE = Path(__file__).resolve().parent
ZIP = HERE / "downloads" / "nli-scientsbank.zip"
CKPT = REPO / "models" / "checkpoints"
ZERO_SHOT_DIR, FT_DIR = CKPT / "nli-deberta-v3-base", CKPT / "nli-deberta-v3-base-scientsbank"
ENCODER_DIR = CKPT / "bge-base-en-v1.5"
DATA = REPO / "models" / "data" / "scientsbank" / "data"
OUT = HERE / "results"
GRADES = ["correct", "contradictory", "partially_correct_incomplete", "irrelevant", "non_domain"]

SAMPLES = [
    ("Explain database indexing and when an index can hurt performance.",
     "An index is a structure, usually a B-tree, that lets the database find rows without scanning the whole "
     "table, so filtered queries are faster. But every insert or update must also update the index, so writes "
     "are slower, and indexes use extra disk space."),
    ("Explain database indexing and when an index can hurt performance.",
     "Indexes make every query faster and they never slow anything down, so you should index every column."),
    ("Explain database indexing and when an index can hurt performance.",
     "I enjoy hiking on weekends and I have a dog who loves the park."),
    ("Tell me about a time you disagreed with a teammate. How did you resolve it?",
     "Last year a teammate wanted to rewrite our API in a new framework, and I thought it was too risky before a "
     "release. My job was to get the release out on time. I listened to his reasons and we agreed to build a small "
     "prototype first. The prototype showed the rewrite would take three months, so we postponed it and shipped on time."),
]


def unpack() -> dict:
    if not ZIP.is_file():
        sys.exit(f"Put nli-scientsbank.zip (from the Colab notebook) in {ZIP.parent} first.")
    tmp = HERE / "downloads" / "nli-scientsbank"
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(ZIP) as z:
        for name in z.namelist():  # refuse paths that would escape the folder
            if Path(name).is_absolute() or ".." in Path(name).parts:
                sys.exit(f"Unexpected path in the zip: {name}")
        z.extractall(tmp)
    if FT_DIR.exists():
        shutil.rmtree(FT_DIR)
    shutil.copytree(tmp / "model", FT_DIR)
    OUT.mkdir(exist_ok=True)
    shutil.copy2(tmp / "nli-scientsbank_results.json", OUT / "nli-scientsbank_results.json")
    print("Installed", FT_DIR)
    return {"results": json.loads((tmp / "nli-scientsbank_results.json").read_text()),
            "preds": dict(np.load(tmp / "test_predictions.npz"))}


def reproduce(colab: dict) -> dict:
    df = pd.read_parquet(DATA / "test-ua-00001.parquet")
    df["grade"] = [GRADES[i] for i in df.label]
    y = df.grade.where(df.grade.isin(["correct", "contradictory"]), "incorrect").to_numpy()
    nli = NLIModel(FT_DIR)
    fwd = nli.predict(df.student_answer.tolist(), df.reference_answer.tolist())
    rev = nli.predict(df.reference_answer.tolist(), df.student_answer.tolist())
    ent, con2 = fwd[:, 0], np.minimum(fwd[:, 2], rev[:, 2])
    cal = Calibration.load(nli_dir=FT_DIR)
    pred = np.where(ent >= cal.entailment, "correct", np.where(con2 >= cal.contradiction, "contradictory", "incorrect"))
    from sklearn.metrics import f1_score

    local_f1 = round(float(f1_score(y, pred, average="macro")), 4)
    colab_f1 = colab["results"]["fine_tuned"]["splits"]["test_unseen_answers"]["app_thresholds"]["macro_f1_3way"]
    diff = float(np.abs(ent - colab["preds"]["test_unseen_answers_ent"]).max())
    ok = diff < 0.05 and abs(local_f1 - colab_f1) < 0.02
    print(f"Reproduction on unseen answers: macro F1 local {local_f1} vs Colab {colab_f1}; "
          f"max |P(entailment) difference| {diff:.4f} -> {'OK' if ok else 'MISMATCH'}")
    return {"macro_f1_local_cpu": local_f1, "macro_f1_colab": colab_f1, "max_entailment_diff": round(diff, 4), "ok": ok}


def interview_check() -> list[dict]:
    rows = []
    scorers = {"zero-shot": AnswerScorer(ENCODER_DIR, ZERO_SHOT_DIR), "fine-tuned": AnswerScorer(ENCODER_DIR, FT_DIR)}
    for q, a in SAMPLES:
        row = {"question": q, "answer": a[:70] + "..."}
        for name, s in scorers.items():
            r = s.score(q, a)
            row[name] = {"on_topic": r.on_topic, "completeness": r.completeness, "depth": r.depth,
                         "conflicts": sum(k.conflict for k in r.key_points), "knowledge_level": r.knowledge_level,
                         "star": sum(k.covered for k in r.star) if r.star else None,
                         "covered": [k.text for k in r.key_points if k.covered]}
        rows.append(row)
        print(f"\n{q}\n  {row['answer']}")
        for name in scorers:
            v = row[name]
            print(f"  {name:>10}: completeness {v['completeness']}, depth {v['depth']}, conflicts {v['conflicts']}, "
                  f"level {v['knowledge_level']}, STAR {v['star']}")
    return rows


def main() -> None:
    colab = unpack()
    comparison = pd.DataFrame(colab["results"]["comparison"]).set_index("split")
    print("\nSciEntsBank test, macro F1 (app thresholds):\n", comparison.round(3).to_string())
    check = {"reproduction": reproduce(colab), "interview_samples": interview_check()}
    (OUT / "nli-scientsbank_check.json").write_text(json.dumps(check, indent=2))
    print(f"\nWrote {OUT / 'nli-scientsbank_check.json'}")


if __name__ == "__main__":
    main()
