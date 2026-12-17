# Architecture

```
interview-eval-agent/
├── frontend/         React + TypeScript (MVVM)
├── backend/          FastAPI (layered MVC)
├── models/           Analysis pipelines, packaged as ie_models
├── model-training/   Training notebooks, benchmarks and evaluation scripts (not imported by the app):
│                     text/, speech/, vision/, answer-scoring/
└── docs/             Architecture, models, training
```

## Data flow

```
Browser (frontend)                      Backend (FastAPI)                       ie_models
──────────────────                      ─────────────────                       ─────────
record answer (webm)   ── POST /analysis/transcribe ──►  speech_to_text   → transcript, word timings
                                                          vocal_analysis   → pace, pauses, fillers, volume
camera frames (opt-in) ── POST /analysis/gaze       ──►  visual_analysis  → approximate gaze direction
submitted transcript   ── POST /analysis/answer-score ─► answer_scoring   → relevance, key points, conflicts, suggestions
submitted transcript   ── POST /analysis/text-emotion ─► text_emotion     → emotions in the wording (experimental)
record answer (webm)   ── POST /analysis/answers    ──►  background queue: transcribe → score → text emotion
                       ◄─ GET /analysis/answers/{id} ──  (polled every 1.5 s; results shown in the final report)
CV / job description   ── POST /analysis/question-match ► answer_scoring.question_matcher → questions ranked by fit
CV file (PDF/.docx)    ── POST /profile/extract ► pypdf / docx XML → plain text (not stored)
Role + CV (optional)   ── POST /questions/generate ► Google Gemini API → new questions with key points
analysed answer        ── POST /questions/follow-up ► follow-up from the answer's score (local), or from its
                                                      transcript by Gemini if the candidate turned that on
```

Sessions, questions and history run in the browser by default (`frontend/src/services/local/`, stored in `localStorage`). Recordings and camera frames are processed in memory and never stored.

## Design principles

- Results describe what was said and measured in the recording. Delivery and camera analysis are observable signals, not proof of confidence, anxiety or passion, and are never presented as such.
- When a measurement is unreliable, the app shows that it could not be calculated instead of a value.
- Camera analysis runs only when the candidate opts in.
- Text emotion is experimental; gaze is an approximate visual observation.

## Frontend (MVVM)

| Layer | Folder | Contents |
|---|---|---|
| Model | `src/domain/` | Types mirroring the backend schemas, display rules (`emotionFeedback.ts`), progress (`progress.ts`) and the rules behind "Practise this next" (`recommendations.ts`) |
| Services | `src/services/` | API clients, media access, local session store. No React |
| ViewModel | `src/viewmodels/` | Hooks that own state and actions (`useInterviewSession`, `useMediaRecorder`, `useTranscription`, …) |
| View | `src/views/` | Pages, components and layout. No fetch or media code |

Routes: `/` → `/setup` → `/setup/devices` → `/interview/:id` → `/interview/:id/summary`; history at `/history`.

`VITE_USE_MOCK_API=false` switches sessions and questions to the backend endpoints (historical name; the default keeps them in the browser).

## Backend (layered MVC)

| Layer | Folder | Role |
|---|---|---|
| Routes | `app/api/v1/routes/` | Parse requests, call a service, return a schema |
| Schemas | `app/schemas/` | Pydantic request and response shapes |
| Services | `app/services/` | Interview flow; `analysis_service.py` is the only adapter to `ie_models` |
| Repositories | `app/repositories/` | Data access |
| DB / Core | `app/db/`, `app/core/` | ORM, settings |

### Analysis endpoints

| Endpoint | Input | Output | Errors |
|---|---|---|---|
| `POST /api/v1/analysis/transcribe` | multipart `audio` (webm, mp4, ogg, wav) | `transcript`, word timings, `delivery` metrics (each `measured` or `not_available` with a reason) | 422 empty or undecodable, 413 too large, 503 model missing |
| `POST /api/v1/analysis/gaze` | 1–5 multipart `frames` (JPEG/PNG) | `direction` (`toward_screen`, `left`, `right`, `up`, `down` or `null`), heuristic `confidence`, per-frame results | 422 invalid, 413 too large, 503 model missing |
| `POST /api/v1/analysis/explain-point` | `{"passage": "...", "point": "...", "conflict": false}` | `decision`, `probability`, and each word of the passage with its weight (integrated gradients, about 3 s) | 422 empty, 503 model missing |
| `POST /api/v1/analysis/answer-score` | `{"question": "...", "transcript": "..."}` | `relevance`, `on_topic`, `completeness`, `depth`, `correctness`, `knowledge_level`, per-key-point results with evidence, STAR parts (behavioural), `suggestions` | 422 empty, 503 models missing |
| `POST /api/v1/analysis/text-emotion` | `{"transcript": "..."}` | `detected_labels`, `scores` for 28 labels, per-label `thresholds` | 422 empty, 503 model missing |
| `POST /api/v1/analysis/answers` | multipart `audio` and `question` | 202 with `job_id`, `status` (`queued`), `answers_ahead`. One worker analyses answers in order; the recording is dropped after transcription | 422 empty, 413 too large |
| `GET /api/v1/analysis/answers/{job_id}` | | `status` (`queued`, `processing`, `done`, `error`), current `step`, then `transcription`, `answer_score`, `text_emotion` and per-step `errors`. Kept in memory for 6 h | 404 unknown or forgotten after a restart |
| `POST /api/v1/analysis/question-match` | `{"profile": "CV or job description", "questions": [{"id", "text", "topic"}]}` | `matches` sorted by `similarity`, each with the best-matching profile line as `evidence` (empty when no line matches clearly). The profile is not stored or logged | 422 too short or no usable text, 503 model missing |
| `POST /api/v1/profile/extract` | multipart `file` (PDF, .docx, .txt, .md; up to 10 MB) | `text`, `truncated`, `words`. Read in memory, not stored | 413 too large, 422 .doc, scanned PDF or unreadable file |
| `GET /api/v1/questions/generator` | — | `available` (whether `GEMINI_API_KEY` is set), `model`, privacy `notice` | — |
| `POST /api/v1/questions/generate` | `{"job_role", "experience_level", "kinds": ["technical"\|"behavioural"], "profile", "asked", "interviewer"}` | `questions`, each with `text`, `topic`, `kind`, `reason` (the CV detail) and `key_points` (sent back with the answer to `/analysis/answers` for scoring). Role, level and profile are sent to Google | 503 no API key, 502 Gemini error |
| `POST /api/v1/questions/follow-up` | `{"job_id", "job_role", "experience_level", "kind", "asked", "use_gemini", "interviewer"}` | `question` (`text`, `topic`, `source` `local` or `gemini`, `key_points`), or `null` when there is nothing useful to ask. Made locally from the missing key points or STAR parts. With `use_gemini` (off by default, chosen at setup) the answer's transcript is sent to Google; if Gemini fails, the local follow-up is used | 404 unknown answer, 409 still being analysed |

`interviewer` is `balanced` (default), `friendly`, `strict` or `expert`. It changes the wording of questions and follow-ups, and in the browser the spoken lines and voice speed (`frontend/src/domain/interviewers.ts`). It does not change the key points asked for by local follow-ups or any scoring.

Every analysis response states that it was processed locally. Gaze responses also confirm that frames were not stored and include the dataset licence notice.

### Settings (`backend/.env`)

| Variable | Default |
|---|---|
| `SPEECH_MODEL_DIR` | `models/checkpoints/faster-whisper-small.en` |
| `TEXT_EMOTION_MODEL_DIR` | first of `model-training/text/outputs/text-emotion-ensemble`, `…/text-emotion-bert-calibrated`, `…/bert-goemotions-full/model` |
| `GAZE_MODEL_DIR`, `GAZE_ETH_MODEL_DIR` | `models/checkpoints/gaze-mpiifacegaze-resnet-simple`, `…/gaze-eth-xgaze-resnet18` (skipped if absent) |
| `ANSWER_ENCODER_DIR`, `ANSWER_NLI_DIR` | `models/checkpoints/bge-base-en-v1.5`; `…/nli-deberta-v3-base-scientsbank` if installed, else `…/nli-deberta-v3-base` |
| `FILLER_MODEL_DIR` | `models/checkpoints/filler-wavlm` (optional: without it, fillers are counted from the transcript) |
| `FACE_LANDMARKER_PATH` | `models/checkpoints/mediapipe/face_landmarker.task` |
| `MAX_AUDIO_UPLOAD_MB`, `MAX_FRAME_UPLOAD_KB` | 50, 1000 |
| `WARM_UP_MODELS` | `true`: load the speech, scoring and text emotion models at start-up so the first answer is not slow |
