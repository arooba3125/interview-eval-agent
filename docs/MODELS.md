# Models

The analysis pipelines live in `models/ie_models/` and are installed into the backend with
`pip install -e "../models[speech,text,visual]"`. Each folder exposes one entry function, so a
model can be tested or replaced on its own. Download commands are in the main README.

```
models/ie_models/
  speech_to_text/    audio -> transcript and word timings        Whisper small.en (faster-whisper, int8, CPU)
  vocal_analysis/    audio + transcript -> pace, pauses, fillers, volume, pitch
  visual_analysis/   camera frames -> approximate gaze direction  MPIIFaceGaze ResNet + ETH-XGaze ResNet-18
  text_emotion/      transcript -> emotions in the wording         RoBERTa-large + BERT ensemble (experimental)
  answer_scoring/    question + transcript -> relevance, key points, conflicts  BGE bi-encoder + DeBERTa-v3 NLI cross-encoder
  feedback/          suggestions from the results above
  common/            shared types
models/checkpoints/  downloaded weights (git-ignored)
models/data/         evaluation datasets (git-ignored)
```

## Speech-to-text

`pip install -e "../models[speech]"` installs faster-whisper (with CTranslate2, PyAV for decoding
webm/opus/mp4 without a system ffmpeg, and onnxruntime for the bundled voice-activity filter).
The pretrained weights (about 490 MB) are downloaded once into `checkpoints/`.

After that, transcription runs entirely on this machine (int8 on CPU) and makes no network calls.

Why small.en: `model-training/speech/benchmark_whisper.py` compared four models on 200 LibriSpeech
test-clean utterances (26.5 min of audio, the app's decoding settings, this machine's CPU):

| Model | Word error rate | Processing time / audio length | Size |
|---|---|---|---|
| base.en (previous default) | 5.95% | 0.27 | 148 MB |
| **small.en (default)** | **2.85%** | **0.63** | 486 MB |
| distil-large-v3 | 2.38% | 2.28 | 1.5 GB |
| large-v3-turbo | 2.14% | 21.9 | 1.6 GB |

small.en halves the errors of base.en and still finishes faster than the recording lasts; the large
models are slightly more accurate but take longer than the answer itself on a CPU. Read-aloud
audiobook speech is easier than interview answers, so real error rates will be higher for every model.
To use another model, download it into `checkpoints/` and set `SPEECH_MODEL_DIR`. The transcript records what was said;
it does not assess knowledge, correctness, confidence, anxiety, passion or job suitability.

## Delivery measurements (vocal_analysis)

`vocal_analysis.measure_delivery(audio, transcript)` measures how an answer was delivered, from
the decoded recording (16 kHz mono) and the Whisper word timestamps. Each metric is either
`measured` or `not_available` with a reason; nothing is estimated or filled in.

| Metric | How | Threshold / rule |
|---|---|---|
| Speaking pace | non-filler words ÷ speaking time (first word start → last word end) | needs ≥ 10 words over ≥ 5 s; 120–160 wpm shown as a common comfortable range, not a rule |
| Long pauses | gaps between consecutive recognised words | gap ≥ 3.0 s; word timings are accurate to roughly ±0.25 s |
| Filler words | "uh"/"um" from the audio filler model when installed (see below); otherwise token match on the transcript. "You know" and "I mean" always from the transcript | Transcript fallback: `um umm uh uhh uhm er erm ah hmm hm mm mhm`. "like", "so", "basically", "actually", "well", "right" are **not** counted (often meaningful). Whisper often drops hesitations, so the transcript count undercounts |
| Relative volume | RMS dBFS of 250 ms windows inside recognised words; median of last third vs first third of speaking time | ≥ 6 dB change (≈ half/double amplitude) → "lower"/"higher", else "steady"; needs ≥ 6 s of speech; not calculated if speech median < −60 dBFS |
| Pitch variation | semitones between the 10th and 90th percentile of the pitch inside recognised words, around the speaker's own median (see below) | < 3 → "narrow", ≥ 9 → "wide", else "typical"; needs ≥ 4 s of voiced sound |
| Phrase endings | phrases split at gaps ≥ 0.3 s; pitch change over the last 0.3 s of voice | ≥ 1.5 semitones up counts as rising; shown as a count for ≥ 3 phrases, never as good or bad |

Pace, pauses and fillers are withheld when the mean word confidence is below 50%. Volume is
relative to the speaker's own start (the browser records with automatic gain control off so
real changes are kept). None of these indicates confidence, anxiety, honesty, passion or job
suitability.

### Pitch tracker (vocal_analysis/pitch.py)

YIN with several candidates per 10 ms frame and a Viterbi search for the smoothest path (numpy only, about
0.4 s for 90 s of audio). Checked with `model-training/speech/evaluate_pitch.py` on the FDA database
(one man, one woman, pitch measured by a larynx sensor). Two settings were tuned on the odd-numbered
sentences; these are the 50 even-numbered ones:

| Tracker | Gross errors (> 20%), man / woman | Voiced frames missed, man / woman | Pitch-range error (median, semitones), man / woman |
|---|---|---|---|
| **This one** | 0.33% / 1.67% | 16.3% / 5.6% | 0.27 / 0.30 |
| Praat (autocorrelation) | 0.37% / 0.99% | 9.6% / 5.1% | 0.46 / 0.19 |
| librosa pYIN | 1.01% / 1.47% | 15.6% / 5.0% | 5.60 / 0.34 |

- **Why 3 and 9 semitones**: measured on 16 people speaking freely in meetings (AMI corpus, headset
  microphones, Whisper word times), cut to answer length. Short answers vary more, so the limits sit
  outside the typical range of 3.5 to 7. It is a small sample, so the labels are a guide.

  | Length | Samples | 10th / 50th / 90th percentile | Called narrow | Called wide |
  |---|---|---|---|---|
  | about 15 s | 60 | 3.6 / 4.6 / 6.4 | 5% | 2% |
  | about 30 s | 32 | 4.0 / 4.8 / 6.9 | 0% | 0% |
- **Trimming**: frames more than 10 semitones from the median are dropped. Without this, background
  voices and octave errors pushed some of those speakers above 12 semitones.
- **High and low voices**: on 38 LibriSpeech readers the range did not depend on median pitch (r = 0.04).
  The pitch itself is not reported.
- **Rising endings**: on the FDA sentences 7 of 8 detected rises matched the sensor and 7 of 9 real rises
  were found. Clean read speech only; expect more errors in spontaneous speech.

### Filler model (vocal_analysis/fillers.py)

WavLM-base-plus (self-supervised speech Transformer, 95M parameters) with a frame classifier
(none / uh / um every 20 ms, learned weighted sum of all layers). It is fine-tuned on PodcastFillers in
`model-training/fillers/finetune_fillers_wavlm.ipynb` (Colab). Long answers are processed in 20 s
chunks with 2 s of context on each side. Frame probabilities become events through median
smoothing, a threshold on P(uh) + P(um), merging of gaps under 0.1 s and a minimum duration.
These settings are tuned on the validation episodes and stored in the model's `filler_config.json`.
The delivery panel shows the count, the rate per minute and when each one was heard.

- **Training data**: PodcastFillers. Audio comes from the `ylacombe/podcast_fillers` copy (CC
  licences); annotations come from the official `PodcastFillers.csv`. The official episode split is
  173 train / 6 validation / 20 test.
- **Training methods**: crops sampled around events, loss masking for the incomplete labels
  (unlabelled audio weight 0.3, ambiguous labels 0), class-weighted cross-entropy, SpecAugment-style
  masking, gain and noise augmentation, a frozen CNN encoder and differential learning rates.
- **Baselines**: a CRNN trained from scratch on log-mel spectrograms, and the app's Whisper
  transcript on the same test audio.
- **Labels are incomplete**: only candidate regions were labelled (sound with no ASR word). Recall
  is measured against those labels. Precision is reported over all predictions (pessimistic) and
  inside labelled regions.
- **Results** (20 test episodes, 16.7 h, 5,044 labelled fillers; a detection is correct if its centre
  is within ±0.1 s of a labelled filler; post-processing tuned on validation only):

  | Model | F1 | Precision (all / in labelled regions) | Recall | uh F1 | um F1 | Paper-style F1 (200 ms collar) |
  |---|---|---|---|---|---|---|
  | **WavLM fine-tuned (used by the app)** | **0.889** | 0.884 / 0.970 | **0.895** | **0.798** | **0.910** | **0.843** |
  | CRNN from scratch (log-mel) | 0.832 | 0.843 / 0.977 | 0.821 | 0.716 | 0.876 | 0.781 |
  | WavLM run 1 (one layer only, see below) | 0.794 | 0.868 / 0.984 | 0.732 | 0.659 | 0.853 | – |

  Same audio, first 15 minutes of each test episode (10.1 labelled fillers per 2 minutes):

  | | F1 | Recall | Precision | Count error per 2 min | Count correlation |
  |---|---|---|---|---|---|
  | Whisper transcript (the app before) | 0.069 | 0.036 | 0.696 | 9.56 | 0.11 |
  | CRNN | 0.838 | 0.817 | 0.861 | 1.60 | 0.93 |
  | **WavLM** | **0.896** | **0.893** | **0.899** | **1.11** | **0.97** |

  Whisper writes almost none of the hesitations (it finds 79 of 1,514), so the transcript count
  was far too low. Tuned post-processing: threshold 0.8, no median smoothing, minimum 0.06 s.
  The PodcastFillers paper reports event F1 0.928 for AVC-FillerNet, but it classifies
  pre-selected candidate regions, so it is context rather than a like-for-like comparison.
  Learned layer weights are close to equal, with the upper layers (8–12) weighted slightly more.
  CPU speed: about 17 s per minute of audio. `install_filler_model.py` confirmed that the app
  reproduces the Colab output (maximum probability difference 0.0000 on a 60 s test excerpt).
  Files: `model-training/fillers/results/fillers_results.json` and `fillers_check.json`.
- **Run 1 bug**: transformers 5 does not initialise `layer_weights` when the frame-classification
  head is loaded from the base checkpoint, so they held leftover memory (values such as 1e30). The
  softmax then put all the weight on a single early layer, and the float16 export turned the large
  values into infinity (the model output NaN). The notebook now sets equal weights after loading
  and checks the exported weights. Using all layers raised test F1 from 0.794 to 0.889. The app
  refuses a model with non-finite weights and falls back to the transcript. Run 1 is kept in
  `model-training/fillers/downloads/fillers-wavlm-run1-one-layer` and
  `results/fillers_results_run1_one_layer.json`.

Transcription settings that matter here: segments with average log-probability < −1.0 and
no-speech probability > 0.3 (or mostly zero-length words) are dropped as hallucinations. So are segments
with no-speech probability > 0.6 and average log-probability < −0.5, which is how text invented over beeps
and other non-speech sounds looks (real speech, even quiet or noisy, stayed at 0.21 or below). The
temperature fallback is off (it only re-decoded trailing noise and tripled the run time).

## Gaze direction (visual_analysis)

`visual_analysis.estimate_gaze(frames, model_dirs, landmarker_path)` takes 1 to 5 JPEG/PNG
frames and returns an **approximate** gaze direction (`toward_screen`, `left`, `right`, `up`,
`down`, or `None` when no face is found) with a confidence value. Pipeline: MediaPipe Face
Landmarker → head pose with OpenCV `solvePnP` and a 3D face template → frame-quality gates →
per-model normalisation to a 224×224 face → two pretrained gaze models (pitch, yaw), each with
flip test-time augmentation → unit gaze vectors averaged (equal weights) → direction band.
Both models are used as-is (no fine-tuning; the text model covers fine-tuning).

- **Ensemble**: MPIIFaceGaze ResNet (`resnet_simple`) + ETH-XGaze ResNet-18. They were trained on
  different data (ETH-XGaze covers far larger head-pose and gaze ranges), so their errors are
  partly independent. Equal weights are fixed in advance, not tuned on evaluation data.
- **Flip TTA**: each normalised face is also predicted mirrored (yaw negated back) and averaged;
  this removes left/right bias.
- **Quality gates** (no estimate, with a reason, instead of a guess): outer-eye distance < 25 px,
  head yaw > 45° or pitch > 35° relative to the camera ray, sharpness (variance of Laplacian of
  the normalised face) < 8.
- **Sequence smoothing**: the frames of one request are combined by averaging their gaze vectors
  before classifying; model disagreement (≥ 12°) halves a frame's confidence.
- Evaluation on MPIIFaceGaze: `model-training/vision/evaluate_gaze_mpiifacegaze.py`.

- **Confidence** is a heuristic: the share of frames that agree on the direction × how far the
  estimates sit from the band edges. It is not a calibrated probability.
- **Accuracy** (`evaluate_gaze_mpiifacegaze.py`, 1,500 MPIIFaceGaze frames, 100 per participant,
  full app pipeline from the raw frame; mean angular error, lower is better):

  | Configuration | Mean error | Direction label matches truth | Frames rejected by gates |
  |---|---|---|---|
  | MPIIFaceGaze model | 1.82° * | 93.6% * | 5.8% |
  | MPIIFaceGaze model + flip | 1.71° * | 93.5% * | 5.8% |
  | ETH-XGaze model (never saw this data) | 8.33° | 80.1% | 5.6% |
  | ETH-XGaze model + flip | 8.15° | 80.5% | 5.6% |
  | Ensemble | 4.48° * | 90.3% * | 5.8% |
  | **Ensemble + flip (app)** | **4.39°** * | **90.7%** * | 5.8% |
  | Ensemble + flip, app's default intrinsics | 4.68° * | 89.9% * | 5.7% |

  \* Optimistic: the MPIIFaceGaze model was trained on all 15 of these participants (its error is
  equally low for every one of them, including p00, so none was held out). Only the ETH-XGaze rows
  are a fair test. The author's leave-one-person-out result for the MPIIFaceGaze model is about
  4.8°, so on new people the ensemble's real error is likely higher than the 4.4° shown here;
  this dataset cannot measure it fairly. Flip TTA lowers the error for every model; the unknown webcam intrinsics cost about
  0.3°. Expect more error on real webcams: lighting, glasses and camera position all matter.
- **Privacy**: frames are decoded and processed in memory and never written anywhere.
- **What it is not**: an approximate visual observation only. It never measures or implies
  confidence, anxiety, passion, honesty, knowledge or job suitability.

The two gaze models take about 60 MB (download commands in the main README). No training is done. The MPIIFaceGaze dataset is only needed to re-run the evaluation above
(download it from the MPI page into `models/data/mpiifacegaze/`, git-ignored).

## Answer scoring (answer_scoring)

Compares what was said with reference key points for the question, using two Transformers on
the CPU: a pretrained sentence encoder and an NLI cross-encoder fine-tuned on SciEntsBank:

| Model | Role |
|---|---|
| `BAAI/bge-base-en-v1.5` (bi-encoder, 110M parameters) | Question-answer relevance (cosine similarity of [CLS] embeddings) and retrieval of the answer passages most related to each key point |
| `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` fine-tuned on SciEntsBank (NLI cross-encoder, 184M; folder `nli-deberta-v3-base-scientsbank`) | For each key point and its three best passages: P(entailment), P(neutral), P(contradiction) |

Pipeline: the transcript is split into sentences and two-sentence passages; each key point
(`answer_scoring/rubrics.json`, 68 questions, core and deeper points, plus STAR parts for
behavioural questions) is matched to its most similar passages, then checked with NLI.

- **Covered**: P(entailment) >= 0.6 with the fine-tuned model (0.45 with the zero-shot one). **Possible conflict**: not covered and P(contradiction) >= 0.55
  in both directions (passage -> point and point -> passage).
- **Relevance**: cosine(question, answer) >= 0.55, or at least half of the core points covered.
- **Completeness** = core points covered; **depth** = deeper points covered; **knowledge level**
  (technical questions): advanced = completeness >= 0.75 and depth >= 0.5, intermediate =
  completeness >= 0.5, basic = completeness >= 0.25, otherwise limited.
- **STAR structure** (behavioural questions): zero-shot classification with the same NLI model.
  Every sentence is tested against four descriptions (situation, task, action, outcome); parts and
  sentences are matched one-to-one (the assignment covering the most parts with the highest total
  P(entailment), each pair >= 0.5), so one sentence
  cannot count for several parts. On 8 hand-labelled short answers used to choose the wording,
  30 of 32 part decisions were right with no part credited that was absent (a design check, not
  a measured accuracy).
- **Suggestions**: possible conflicts quoted from the answer, missing STAR parts, up to two missing
  core points, and one deeper point when the core is covered.
- About 6–9 s per answer on a 4-thread laptop CPU once loaded (models load in about 20–70 s).

### Evaluation on SciEntsBank

`model-training/answer-scoring/evaluate_scientsbank.py` uses SciEntsBank (SemEval-2013 Task 7,
CC BY 4.0): student answers graded against a reference answer. Thresholds are fitted on the train
split (4,969 answers); each test split is used once. Task: correct / contradictory / incorrect.

| Test split | Answers | Macro F1 (app thresholds) | Macro F1 (best-F1 thresholds) | Accuracy, correct vs not | Majority-class macro F1 |
|---|---|---|---|---|---|
| Unseen answers | 540 | 0.501 | 0.517 | 65.0% | 0.210 |
| Unseen questions | 733 | 0.548 | 0.572 | 72.3% | 0.223 |
| Unseen domains | 4,562 | 0.583 | 0.602 | 68.9% | 0.219 |

- The app uses a stricter entailment threshold (0.45 instead of 0.15) so that a point marked as
  covered is usually right: precision for "correct" is 0.75–0.84 instead of 0.64–0.72, for about
  0.02 lower macro F1.
- These are **zero-shot** results: neither model was trained on this task. The app now uses the
  fine-tuned NLI model below; the zero-shot model is the fallback when it is not installed.
- Dynamic int8 quantisation of the NLI model was tested and rejected: macro F1 fell from 0.52 to
  0.23 for only about 20% less time.
- Relevance: SciEntsBank's "irrelevant" answers are on the question's topic but miss the point
  (AUC only 0.54–0.61), so the off-topic threshold is set from the interview rubrics instead: at
  0.55 every reference answer is on topic for its own question and 97.5% are off topic for the
  other 27 questions.

### Fine-tuned NLI model

`model-training/answer-scoring/finetune_nli_scientsbank.ipynb` (Colab, T4) fine-tunes the NLI
cross-encoder on SciEntsBank (method in docs/TRAINING.md). Validation is all answers to 20 of the
135 training questions, held out. Three seeds were trained and seed 42 was kept (best on
validation); the spread across seeds is ±0.003–0.009 macro F1. The zero-shot model was re-scored in
the same run, with thresholds fitted on the same validation split. Results are from the run of
13 December 2026.

| Test split | Majority class | Zero-shot | Fine-tuned (validation threshold 0.45) | **Fine-tuned, app threshold 0.6** |
|---|---|---|---|---|
| Unseen answers, macro F1 | 0.210 | 0.483 | 0.745 | **0.733** |
| Unseen questions, macro F1 | 0.223 | 0.568 | 0.694 | **0.705** |
| Unseen domains, macro F1 | 0.219 | 0.592 | 0.694 | **0.682** |
| Accuracy, correct vs not | — | 65.0–72.6% | 76.5–80.7% | **75.6–79.3%** |
| Precision for "correct" | — | — | 0.73–0.81 | **0.76–0.84** |

- **General NLI kept**: MNLI accuracy on 2,000 validation pairs is 89.4%, against 90.0% before.
- **Contradiction precision** rose to 0.68–0.85 (zero-shot in the same run: 0.53–0.67).
- **Interview threshold**: the model was trained on school science and is more lenient on short
  interview key points. `check_finetuned.py` measures false credit: each rubric point is checked
  against the question's other points, which are on topic but don't state it (459 points). The app
  uses the lowest threshold at which the fine-tuned model gives no more false credit than the
  zero-shot model did: 0.6 (12.0% against 13.1%). This threshold is stored in the model's
  `answer_calibration.json`. The test splits were looked at while this rule was developed, so the
  0.6 column is slightly optimistic.
- **Reproduction**: a CPU run gives almost the same unseen-answers macro F1 as Colab (0.744 against 0.745);
  P(entailment) differs by at most 0.0022.
- **Speed**: about 6 s per answer once loaded, the same as before.

### Check on computer science answers (Mohler dataset)

`model-training/answer-scoring/evaluate_mohler.py` tests the models on data none of them was trained or tuned on:
2,273 student answers to 81 questions from a university data structures course, marked 0-5 by two graders.
The thresholds are the app's own. Main measure: Pearson correlation with the average mark (95% interval from
a bootstrap over questions).

| Method | Pearson | 95% interval | RMSE (marks, cross-validated) |
|---|---|---|---|
| Word overlap | 0.485 | 0.433-0.539 | 0.956 |
| Zero-shot NLI | 0.466 | 0.415-0.515 | 0.961 |
| BGE cosine similarity | 0.549 | 0.498-0.600 | 0.913 |
| **Fine-tuned NLI** | **0.583** | 0.539-0.625 | **0.879** |
| Fine-tuned NLI, app pipeline | 0.580 | 0.534-0.629 | 0.885 |
| Grader 1 against grader 2 | 0.597 | 0.541-0.653 | - |

- Fine-tuning on school science carried over to computer science: +0.117 over the zero-shot model (95% interval 0.086-0.151).
- The lead over BGE cosine similarity is small and not certain: +0.034 (95% interval -0.020 to 0.089).
- **Strict, not lenient**: counting an average mark of 4 or more as correct, the app pipeline is right 92.5% of the time
  when it gives credit (72.1% of all answers are correct), but it credits only 64.0% of the correct answers.
  Accuracy is 70.3%, below the 72.1% of always saying "correct"; balanced accuracy is 0.753 against 0.5.
- Typical misses are correct answers in other words, such as "Left Child -> Parent -> Right Child" for an inorder traversal.
- The grader row compares two single graders, while the models are compared with the average of both, which is less
  noisy. Against each grader alone the fine-tuned model reaches 0.494 and 0.549, below the 0.597 between the graders.

### Why this score? (explain.py)

The "Why?" button on a covered or conflicting key point marks the words of the quoted passage that drove the
NLI model's decision. Method: integrated gradients on the word embeddings, from a [MASK] baseline, 48 steps, explaining
the log-odds of entailment (covered) or contradiction (conflict). It runs on demand, about 3 to 6 s on a laptop CPU.

Checked with `model-training/answer-scoring/evaluate_explanations.py` on 200 Mohler answers that the model counted as
stating the reference (mean probability 0.849), by masking 20% of the words:

| Words masked | Drop in P(entailment) | Decision lost (below 0.6) |
|---|---|---|
| **Highest scores** | **0.484** | **80.5%** |
| Random | 0.122 | - |
| Lowest scores | 0.020 | 9.5% |

The highest-scoring words matter more than random ones (difference in the drop 0.363, 95% interval 0.331-0.393). This shows
what the model reacted to, not that its decision is right. Contradictions were not part of this check.

Limits: key points are one reference view of a good answer, so correct points phrased very
differently, or a valid different approach, can be missed. Conflict detection is the least
reliable part (contradiction precision 0.68–0.85 on SciEntsBank with the fine-tuned model), so the app says "double-check"
rather than "wrong".

### Choosing questions from a CV or job description (question_matcher.py)

The candidate can paste a CV or job advert on the setup page. The same BGE encoder ranks the
practice questions by how well they fit it (semantic retrieval, no extra model):

1. The text is split into lines (long lines into sentences). Lines of fewer than three words, such
   as one skill per line, are joined into a single piece.
2. Each question becomes a document: topic + question + its rubric key points. The key points name
   the concepts of a good answer, so "Added Redis caching to slow endpoints" matches the caching
   question even though the question does not say "Redis".
3. Similarity of a question = mean cosine similarity of its two best-matching pieces (pieces as
   queries, documents as passages). The best piece is shown with the question when its similarity
   is at least 0.58, chosen on example CVs: true matches scored 0.60–0.70, unrelated lines up to 0.53.
4. The browser picks the top questions of each kind, one per topic where possible, and lowers a
   question by 0.04 for every earlier session it was asked in, so practising again gives new
   questions. Without a CV the order is random, with questions not asked before first.

With a custom role and a CV, all 60 technical questions are candidates. The bank has 10 technical
questions per role and 8 behavioural ones, all with key points in rubrics.json. The CV text is used
in memory only. The browser keeps only the chosen questions and the matched line for each.

## Text emotion (text_emotion, experimental)

An ensemble of RoBERTa-large (weight 0.75) and BERT-base (0.25), both fine-tuned on GoEmotions,
with temperature calibration and per-label thresholds (validation precision of at least 0.5).
Test split: micro F1 0.627, macro F1 0.512, macro ROC-AUC 0.939. Training, ensembling and all
results are in [TRAINING.md](TRAINING.md). Trained on Reddit comments, so results on spoken
interview answers may differ.

## Third-party models, data and licences

| Component | Source | Licence |
|---|---|---|
| Gaze model weights `model.safetensors` (11 MB) | [hysts/ptgaze-mpiifacegaze-resnet-simple](https://huggingface.co/hysts/ptgaze-mpiifacegaze-resnet-simple) | MIT for the weights' author rights; **trained on MPIIFaceGaze, CC BY-NC-SA 4.0** |
| Second gaze model `model.safetensors` (45 MB) | [hysts/ptgaze-eth-xgaze-resnet18](https://huggingface.co/hysts/ptgaze-eth-xgaze-resnet18) | MIT for the weights' author rights; **trained on ETH-XGaze, CC BY-NC-SA 4.0 with additional terms** |
| Network definition, normalisation steps, 3D face template (`visual_analysis/gaze.py`, `face_model.py`) | Adapted from [ptgaze](https://github.com/hysts/pytorch_mpiigaze_demo) | MIT, © hysts |
| Face landmarker `face_landmarker.task` (3.6 MB) | Google MediaPipe | Apache 2.0 |
| Sentence encoder `bge-base-en-v1.5` (439 MB) | [BAAI](https://huggingface.co/BAAI/bge-base-en-v1.5) | MIT |
| NLI cross-encoder (380 MB) | [MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli](https://huggingface.co/MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli) | MIT |
| PodcastFillers annotations (`PodcastFillers.csv`) | [Zenodo 7121457](https://zenodo.org/records/7121457), Zhu, Caceres and Salamon, Interspeech 2022 | Adobe Research licence: **non-commercial research only** |
| PodcastFillers audio | [ylacombe/podcast_fillers](https://huggingface.co/datasets/ylacombe/podcast_fillers) (from SoundCloud) | CC BY 3.0 / CC BY-SA 3.0 / CC BY-ND 3.0 per episode |
| WavLM-base-plus | [microsoft/wavlm-base-plus](https://huggingface.co/microsoft/wavlm-base-plus) | MIT |
| SciEntsBank (fine-tuning and evaluation) | [nkazi/SciEntsBank](https://huggingface.co/datasets/nkazi/SciEntsBank), SemEval-2013 Task 7 | CC BY 4.0 (attribution) |
| Mohler ASAG (evaluation only) | [nkazi/MohlerASAG](https://huggingface.co/datasets/nkazi/MohlerASAG), Mohler, Bunescu and Mihalcea, ACL 2011 | CC BY 4.0 (attribution) |
| MNLI (4,000 training pairs mixed into fine-tuning) | [nyu-mll/multi_nli](https://huggingface.co/datasets/nyu-mll/multi_nli) | Mostly OANC / CC BY-SA 3.0; see the dataset card |
| Speech model (Whisper small.en) | OpenAI Whisper via Systran/faster-whisper | MIT |

**Non-commercial restriction.** MPIIGaze and MPIIFaceGaze are distributed by the Max Planck
Institute for Informatics under the Creative Commons Attribution-NonCommercial-ShareAlike 4.0
International licence, for non-commercial scientific purposes only. The gaze model is trained on
that data, so this project treats the gaze feature as **non-commercial research use only**: do not
use it in a commercial product without checking the licensing yourself.

**Required attribution** (cite when using the gaze feature):

- X. Zhang, Y. Sugano, M. Fritz and A. Bulling. *Appearance-based Gaze Estimation in the Wild.*
  Proc. IEEE Conference on Computer Vision and Pattern Recognition (CVPR), 2015, pp. 4511–4520.
- X. Zhang, Y. Sugano, M. Fritz and A. Bulling. *It's Written All Over Your Face: Full-Face
  Appearance-Based Gaze Estimation.* Proc. IEEE CVPR Workshops (CVPRW), 2017. arXiv:1611.08860.
- X. Zhang, S. Park, T. Beeler, D. Bradley, S. Tang and O. Hilliges. *ETH-XGaze: A Large Scale
  Dataset for Gaze Estimation under Extreme Head Pose and Gaze Variation.* ECCV 2020.

## Design rule for delivery signals

`vocal_analysis` and `visual_analysis` return **measurements** (e.g. "speaking pace 185 wpm",
"looked away from the screen 40% of the answer"), not labels such as "anxious" or
"not confident". Expressions, eye movement and gestures alone can't reliably show
confidence, anxiety or passion, and they vary across people and cultures. `feedback/`
turns measurements into neutral observations and practical suggestions.

Knowledge level and possible conflicts come from `answer_scoring`, which compares what the candidate said with reference key points.
