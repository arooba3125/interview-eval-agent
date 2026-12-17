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
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from evaluate_mohler import CACHE, DATA, NLI, OUT, clean
from ie_models.answer_scoring.encoders import NLIModel
from ie_models.answer_scoring.explain import STEPS, attribute

N, SHARE, DRAWS = 200, 0.2, 5


def main() -> None:
    df = pd.read_parquet(DATA).merge(pd.read_parquet(CACHE), on="id")
    df["answer"], df["reference"] = df.student_answer.map(clean), df.instructor_answer.map(clean)
    df = df[(df.fine_tuned_nli >= 0.6) & (df.answer.str.split().str.len() >= 8)].sample(N, random_state=0)
    nli = NLIModel(NLI["fine_tuned"])
    rng, mask = np.random.default_rng(0), nli.tokenizer.mask_token
    rows, errors, secs = [], [], []
    for ans, ref in zip(df.answer, df.reference):
        t0 = time.time()
        words, score, p, err = attribute(nli, ans, ref, "entailment")
        secs.append(time.time() - t0)
        errors.append(err)
        k = max(1, round(SHARE * len(words)))
        order = np.argsort(-score)
        hide = {"top": [order[:k]], "least": [order[-k:]], "random": [rng.choice(len(words), k, replace=False) for _ in range(DRAWS)]}
        keep = {"top": [order[:k]], "random": [rng.choice(len(words), k, replace=False) for _ in range(DRAWS)]}
        texts, tags = [ans], [("full", "")]
        for kind, sets, drop in (("hide", hide, True), ("keep", keep, False)):
            for name, choices in sets.items():
                for c in choices:
                    chosen = set(c.tolist())
                    texts.append(" ".join(mask if (i in chosen) == drop else w for i, w in enumerate(words)))
                    tags.append((kind, name))
        probs = nli.predict(texts, [ref] * len(texts))[:, 0]
        row = {}
        for tag in dict.fromkeys(tags):
            row["_".join(tag).strip("_")] = float(np.mean([q for q, t in zip(probs, tags) if t == tag]))
        rows.append(row)
    r = pd.DataFrame(rows)
    boot = np.random.default_rng(42).integers(0, len(r), (2000, len(r)))
    gap = (r.hide_random - r.hide_top).to_numpy()
    result = {
        "answers": len(r), "share_of_words": SHARE, "steps": STEPS, "mean_probability": r.mean().round(4).to_dict(),
        "probability_drop_when_hidden": {k: round(float((r.full - r[f"hide_{k}"]).mean()), 4) for k in ("top", "random", "least")},
        "top_minus_random_drop_95": [round(float(v), 4) for v in np.percentile(gap[boot].mean(1), [2.5, 97.5])],
        "top_beats_random_share": round(float((gap > 0).mean()), 4),
        "decision_lost_when_hidden": {k: round(float((r[f"hide_{k}"] < 0.6).mean()), 4) for k in ("top", "least")},
        "completeness_error": {"median": round(float(np.median(errors)), 4), "p90": round(float(np.percentile(errors, 90)), 4)},
        "seconds_per_explanation_median": round(float(np.median(secs)), 2)}
    (OUT / "explanations_eval.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
