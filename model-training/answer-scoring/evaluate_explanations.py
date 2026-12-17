"""Do the highlighted words really drive the NLI model's decision? (faithfulness check, inference only)

For Mohler answers (computer science, not used for training) that the fine-tuned model counts as stating the
reference, the words are ranked by integrated gradients (ie_models.answer_scoring.explain). Then the top 20%
of the words (at least one) are replaced with [MASK] and the drop in P(entailment) is measured (the ERASER
"comprehensiveness" test, DeYoung et al., 2020). If the explanation is faithful, this drops the probability more
than masking the same number of random words, or of the least important ones. The opposite test keeps only the top
20% ("sufficiency"). Fixed before looking at results: 200 answers of at least 8 words, seed 0, 5 random draws.

    python model-training/answer-scoring/evaluate_explanations.py     (after evaluate_mohler.py; same environment)

Output: results/explanations_eval.json
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import time  # load time tools, to measure how long things take
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import pandas as pd  # load pandas, for data tables

from evaluate_mohler import CACHE, DATA, NLI, OUT, clean  # load CACHE, DATA, NLI, OUT, clean from evaluate_mohler
from ie_models.answer_scoring.encoders import NLIModel  # load NLIModel from our own "encoders" file
from ie_models.answer_scoring.explain import STEPS, attribute  # load STEPS, attribute from our own "explain" file

N, SHARE, DRAWS = 200, 0.2, 5  # 200 answers, hide 20% of the words, 5 random tries


def main() -> None:  # the main steps of this script
    df = pd.read_parquet(DATA).merge(pd.read_parquet(CACHE), on="id")  # read the Mohler answers and our earlier predictions
    df["answer"], df["reference"] = df.student_answer.map(clean), df.instructor_answer.map(clean)  # clean the texts
    df = df[(df.fine_tuned_nli >= 0.6) & (df.answer.str.split().str.len() >= 8)].sample(N, random_state=0)  # 200 answers that state the reference and have 8 words or more
    nli = NLIModel(NLI["fine_tuned"])  # load our fine-tuned model
    rng, mask = np.random.default_rng(0), nli.tokenizer.mask_token  # fixed random numbers, and the sign for a hidden word
    rows, errors, secs = [], [], []  # collects rows, errors and times
    for ans, ref in zip(df.answer, df.reference):  # go through the answers
        t0 = time.time()  # remember the start time
        words, score, p, err = attribute(nli, ans, ref, "entailment")  # find the influence of each word
        secs.append(time.time() - t0)  # keep the time it took
        errors.append(err)  # keep the error
        k = max(1, round(SHARE * len(words)))  # how many words to hide
        order = np.argsort(-score)  # words from most to least important
        hide = {"top": [order[:k]], "least": [order[-k:]], "random": [rng.choice(len(words), k, replace=False) for _ in range(DRAWS)]}  # hide the most important, the least important or random words
        keep = {"top": [order[:k]], "random": [rng.choice(len(words), k, replace=False) for _ in range(DRAWS)]}  # keep only the most important or random words
        texts, tags = [ans], [("full", "")]  # first the full answer
        for kind, sets, drop in (("hide", hide, True), ("keep", keep, False)):  # for hiding and for keeping
            for name, choices in sets.items():  # go through the choices
                for c in choices:  # go through the tries
                    chosen = set(c.tolist())  # the chosen words
                    texts.append(" ".join(mask if (i in chosen) == drop else w for i, w in enumerate(words)))  # replace words with the hidden sign
                    tags.append((kind, name))  # remember which test this is
        probs = nli.predict(texts, [ref] * len(texts))[:, 0]  # the chance for each changed text
        row = {}  # one row of results
        for tag in dict.fromkeys(tags):  # go through the tests
            row["_".join(tag).strip("_")] = float(np.mean([q for q, t in zip(probs, tags) if t == tag]))  # the average chance of each test
        rows.append(row)  # keep the row
    r = pd.DataFrame(rows)  # turn into a table
    boot = np.random.default_rng(42).integers(0, len(r), (2000, len(r)))  # 2,000 random samples of the rows
    gap = (r.hide_random - r.hide_top).to_numpy()  # how much more the important words matter than random ones
    result = {  # the final results
        "answers": len(r), "share_of_words": SHARE, "steps": STEPS, "mean_probability": r.mean().round(4).to_dict(),  # number of answers and average chances
        "probability_drop_when_hidden": {k: round(float((r.full - r[f"hide_{k}"]).mean()), 4) for k in ("top", "random", "least")},  # how much the chance falls when words are hidden
        "top_minus_random_drop_95": [round(float(v), 4) for v in np.percentile(gap[boot].mean(1), [2.5, 97.5])],  # the 95% range of the difference
        "top_beats_random_share": round(float((gap > 0).mean()), 4),  # how often the important words matter more
        "decision_lost_when_hidden": {k: round(float((r[f"hide_{k}"] < 0.6).mean()), 4) for k in ("top", "least")},  # how often the decision changes
        "completeness_error": {"median": round(float(np.median(errors)), 4), "p90": round(float(np.percentile(errors, 90)), 4)},  # how exact the method is
        "seconds_per_explanation_median": round(float(np.median(secs)), 2)}  # the usual time for one explanation
    (OUT / "explanations_eval.json").write_text(json.dumps(result, indent=2))  # save the results
    print(json.dumps(result, indent=2))  # print them


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
