# Text emotion model training

The project's transfer-learning component. `finetune_goemotions.ipynb` fine-tunes
`bert-base-uncased` for **multi-label** text emotion classification (27 emotions + neutral;
a comment can have several) and saves the model, tokenizer and evaluation results.
The app uses the v2 ensemble below.

## Setup (Windows PowerShell)

Training runs on Google Colab (GPU). For a local environment (inference and evaluation scripts), from the repository root:

```powershell
cd model-training\text
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
jupyter notebook finetune_goemotions.ipynb
```

On Google Colab, upload the notebook, pick a GPU runtime and run all cells; the first cell
installs what Colab is missing.

## Runs

| Setting | Data | Purpose | Time |
|---|---|---|---|
| `SMALL_RUN = True` (default) | 2,000 train, 500 validation, 500 test, 5 epochs at learning rate 5e-5 | check the pipeline end to end | about 2 min on a Colab T4 |
| `SMALL_RUN = False` | full official splits (43,410 / 5,426 / 5,427), up to 4 epochs with early stopping | real model | about 15–25 min per epoch on a Colab T4 GPU |

Splits, subsets and training use a fixed seed (42), and every run writes its config and
library versions into its metrics file.

## Outputs

```
model-training/text/
  outputs/<run>/model/            weights, config (id2label), tokenizer, inference_config.json   (git-ignored)
  outputs/<run>/checkpoints/      Trainer checkpoints                                            (git-ignored)
  results/<run>_metrics.json      validation + test metrics, tuned threshold, config, versions   (commit)
  results/<run>_per_label.csv     per-emotion precision / recall / F1 on test                    (commit)
  downloads/<run>.zip             model/ + results/ in one file; on Colab it downloads itself    (git-ignored)
```

On Colab these paths are under `/content/` and are deleted when the runtime stops, so the
last cells download the two results files and the zip to your computer (and optionally
copy them to Google Drive with `SAVE_TO_DRIVE = True`).

`<run>` is `bert-goemotions-small` or `bert-goemotions-full`.

## Evaluation

The best epoch is chosen by validation macro ROC-AUC, which doesn't depend on a threshold
(F1 at 0.5 is often 0 for every epoch early in training, which would make the choice arbitrary). Reported on the test split, at threshold 0.5 and
at a single threshold tuned on validation: micro / macro / weighted / samples F1, micro and
macro precision and recall, subset accuracy, Hamming loss and macro ROC-AUC, plus a
per-emotion report. Reference point: the GoEmotions paper's BERT baseline reaches about
0.46 macro F1 on this 28-label setup.

## Input/output pattern

```
predict_emotions(texts: list[str]) -> list[{text, labels, scores, top}]
```

`labels` are the emotions at or above the saved threshold, `scores` holds a probability per
emotion. These are emotions expressed in the wording, not a judgement of how the candidate feels.

## v2: larger models, calibration and an ensemble (used by the app)

`finetune_goemotions_v2.ipynb` trains one large backbone per run on Colab (T4 GPU):
`MODEL_KEY = 'roberta-large'` or `'deberta-v3-large'`. Techniques: layer-wise learning-rate
decay (0.9), warmup + linear decay, fp16 mixed precision with float32 weights, gradient
accumulation (effective batch 32), early stopping on validation macro ROC-AUC, checkpoints in
Google Drive so a disconnected run resumes. It works with transformers 4.x and 5.x.

Then, locally and without training:

```powershell
# older runs only (BERT): write validation/test logits
python export_logits.py outputs\bert-goemotions-full
# temperature per model, ensemble weights, per-label thresholds (all on validation), test once
python build_ensemble.py outputs\goemotions-roberta-large outputs\bert-goemotions-full --out outputs\text-emotion-ensemble
```

The backend loads `outputs/text-emotion-ensemble` if it exists (then the calibrated BERT, then
the original BERT). Per-label thresholds keep a validation precision of at least 0.5; labels
that cannot reach it are disabled.

Test split (5,427 comments, used once):

| Model | Micro F1 | Macro F1 | Macro ROC-AUC |
|---|---|---|---|
| BERT-base, single threshold (v1) | 0.602 | 0.437 | 0.897 |
| BERT-base, calibrated, app thresholds (precision ≥ 0.5) | 0.609 | 0.442 | 0.897 |
| RoBERTa-large alone, calibrated, best-F1 thresholds | 0.610 | 0.537 | 0.939 |
| DeBERTa-v3-large alone, calibrated, best-F1 thresholds † | 0.600 | 0.488 | 0.928 |
| **Ensemble RoBERTa-large (0.75) + BERT (0.25), app thresholds** | **0.627** | **0.512** | **0.939** |
| Ensemble RoBERTa-large (0.55) + DeBERTa-v3-large (0.25) + BERT (0.20), app thresholds † | 0.628 | 0.515 | 0.939 |

RoBERTa-large and BERT were retrained on 13 December 2026 with the same settings; their rows and the
2-model ensemble are from that run. † From the earlier runs (November and December 2026): DeBERTa was
not retrained, and the 3-model ensemble uses the earlier RoBERTa and BERT weights. The comparison of
the two ensembles below is also from the earlier runs.

The 3-model ensemble (`outputs/text-emotion-ensemble-3`) is marginally better on test and has
better-calibrated probabilities (validation BCE 0.0793 vs 0.0798), but slightly lower validation F1
(macro 0.534 vs 0.537) and is more than twice as slow (about 7 s vs 3 s for a long answer on CPU).
The differences are within noise, so the app keeps the 2-model ensemble.

Results: `results/text-emotion-ensemble_metrics.json` (per label too) and
`results/text-emotion-ensemble_config.json`. The model is trained on Reddit comments, so
results on spoken interview answers may differ; the feature stays experimental.

Note: with transformers 5.x, `group_by_length` also reorders evaluation/prediction outputs. The
notebook now predicts in dataset order and checks it. The logits of the earlier RoBERTa-large run were
regenerated locally with `export_logits.py` for that reason; the current run saved them in the right order.

# Answer-scoring NLI model (fine-tuning)

`model-training/answer-scoring/finetune_nli_scientsbank.ipynb` fine-tunes the NLI cross-encoder the
app uses for key points (`MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`) on SciEntsBank's graded
student answers. The fine-tuned model is a drop-in replacement: the same architecture and labels,
and the same speed in the app.

- Labels map onto the existing NLI head: correct → entailment, contradictory → contradiction,
  other grades → neutral. Premise = student answer, hypothesis = reference answer, as in the app.
- Contradictory pairs are added in reverse as well (contradiction is symmetric).
- 4,000 MNLI pairs are mixed in (rehearsal) to limit forgetting.
- Training uses class-weighted cross-entropy, layer-wise learning-rate decay, warmup with linear
  decay, fp16 and early stopping.
- Validation is all answers to 15% of the training questions, held out. It is used for model
  selection, temperature scaling (folded into the classifier layer) and the thresholds.
- Three seeds are trained and the best on validation is kept; the spread is reported.
- The zero-shot model is evaluated in the same run with thresholds from the same validation split,
  so the before/after comparison on the three test splits is fair. MNLI accuracy before and after
  shows how much general NLI was kept.

Run it on Colab with a T4 GPU (about 10–15 minutes per seed); it downloads `nli-scientsbank.zip`.
Then, on your computer:

```powershell
mkdir model-training\answer-scoring\downloads   # put nli-scientsbank.zip here
model-training	ext\.venv\Scripts\python model-training\answer-scoring\check_finetuned.py
```

`check_finetuned.py` installs the model to `models/checkpoints/nli-deberta-v3-base-scientsbank`.
It checks that a CPU run reproduces the Colab results on the unseen-answers split, and prints the
zero-shot and fine-tuned scores side by side for sample interview answers. To use the model, set
`ANSWER_NLI_DIR=../models/checkpoints/nli-deberta-v3-base-scientsbank` in `backend/.env`. Its
thresholds come from `answer_calibration.json` in the model folder. The backend now picks the
fine-tuned folder automatically when it exists.

The script also sets the model's entailment threshold for interview answers. It uses the lowest
value at which the model gives no more false credit on the interview rubrics than the zero-shot
model. In this run that was 0.6. Results: docs/MODELS.md, `results/nli-scientsbank_results.json`
and `results/nli-scientsbank_check.json`.

## Ablation study

`model-training/answer-scoring/ablation_nli_scientsbank.ipynb` (Colab, T4) trains the model again with one thing changed at
a time: only the final layers, LoRA, no MNLI rehearsal, and no class weights, next to the full method. The data
split, seed, epochs and decision rules are the same. It downloads `ablation_results.json`, which goes in
`model-training/answer-scoring/results/`. It does not change the app's model.

# Filler model (hesitation sounds from audio)

`model-training/fillers/finetune_fillers_wavlm.ipynb` trains the audio model that detects "uh" and
"um" with their times (method and data in docs/MODELS.md, "Filler model").

Run it on Colab with a T4 GPU. It downloads into Colab, not onto your computer:
- the PodcastFillers audio (8.4 GB);
- the annotations (22 MB);
- WavLM-base-plus (380 MB) and Whisper small.en (460 MB).

Decoding takes about 10–20 minutes. On a T4, training took 54 minutes for WavLM and 7 minutes for the
CRNN baseline, and Whisper on the test audio about 15 minutes. The best epoch is saved to Google
Drive, and a finished model is skipped when you run it again. A WavLM run from before the
layer-weights fix (see docs/MODELS.md) is moved to `wavlm_run1_one_layer` and trained again. The last cell downloads `fillers-wavlm.zip` (about 200 MB).

```powershell
mkdir model-training\fillers\downloads   # put fillers-wavlm.zip here
backend\.venv\Scripts\python model-training\fillers\install_filler_model.py
```

The script installs the model to `models/checkpoints/filler-wavlm`. It checks that the app's
detector reproduces the Colab frame probabilities on a 60-second test excerpt, measures CPU speed,
and prints the test results. The backend uses the model as soon as that folder exists. Without it,
fillers are counted from the transcript as before.
