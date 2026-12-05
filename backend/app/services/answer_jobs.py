"""Background analysis of submitted answers.

The candidate moves to the next question as soon as an answer is submitted. Each answer becomes a
job: one worker thread transcribes it, measures delivery, scores it against the question's key
points and runs the experimental text emotion model, in the order the answers were submitted.
The browser polls the job and shows every result in the final report.

Jobs live in memory only: the recording is dropped as soon as it has been transcribed, and
finished jobs are forgotten after `ttl_s` (or when the server restarts).
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Literal

from app.schemas.answer_score import AnswerScoreResponse
from app.schemas.text_emotion import TextEmotionResponse
from app.schemas.transcription import TranscriptionResponse
from app.services.analysis_service import (
    AnalysisService,
    AnswerScoringUnavailableError,
    EmptyTranscriptError,
    InvalidAudioError,
    SpeechToTextUnavailableError,
    TextEmotionUnavailableError,
)

logger = logging.getLogger(__name__)

Status = Literal["queued", "processing", "done", "error"]
Step = Literal["transcription", "answer_score", "text_emotion"]
MAX_EMOTION_CHARS = 20_000  # same limit as TextEmotionRequest


@dataclass
class AnswerJob:
    id: str
    question: str
    audio: bytes | None
    created: float = field(default_factory=time.time)
    status: Status = "queued"
    step: Step | None = None
    transcription: dict[str, Any] | None = None
    answer_score: dict[str, Any] | None = None
    text_emotion: dict[str, Any] | None = None
    errors: dict[str, str] = field(default_factory=dict)
    finished: float | None = None


class AnswerJobQueue:
    def __init__(self, service: AnalysisService, ttl_s: float = 6 * 3600, max_jobs: int = 500,
                 start_worker: bool = True) -> None:
        self.service = service
        self.start_worker = start_worker
        self.ttl_s, self.max_jobs = ttl_s, max_jobs
        self._jobs: OrderedDict[str, AnswerJob] = OrderedDict()
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._worker: threading.Thread | None = None

    # ---- public ----
    def start(self, warm_up: bool = False) -> None:
        """Start the worker now (at server start-up), optionally loading the models first."""
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._run, args=(warm_up,), name="answer-analysis", daemon=True)
                self._worker.start()

    def submit(self, audio: bytes, question: str) -> AnswerJob:
        job = AnswerJob(id=uuid.uuid4().hex, question=question.strip(), audio=audio)
        with self._lock:
            self._prune()
            self._jobs[job.id] = job
            if self.start_worker and (self._worker is None or not self._worker.is_alive()):
                self._worker = threading.Thread(target=self._run, name="answer-analysis", daemon=True)
                self._worker.start()
            self._wake.notify()
        return job

    def get(self, job_id: str) -> tuple[AnswerJob, int] | None:
        """The job and how many answers are ahead of it in the queue (0 when it is being processed or done)."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            ahead = 0
            if job.status == "queued":
                ahead = sum(1 for j in self._jobs.values() if j.status in ("queued", "processing") and j.created < job.created)
            return job, ahead

    def run_pending(self) -> None:
        """Process every queued job in this thread (used by tests)."""
        while (job := self._next()) is not None:
            self._process(job)

    # ---- worker ----
    def _next(self) -> AnswerJob | None:
        with self._lock:
            for job in self._jobs.values():
                if job.status == "queued":
                    job.status = "processing"
                    return job
        return None

    def warm_up(self) -> None:
        """Load every model once with a tiny input. Failures are only logged: the jobs report them later."""
        import io
        import wave

        t0 = time.time()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:  # 1 s of silence
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(bytes(32000))
        steps = (
            ("speech-to-text and filler model", lambda: self.service.transcribe(buf.getvalue())),
            ("answer scoring", lambda: self.service.score_answer(
                "Explain database indexing and when an index can hurt performance.", "Indexes make reads faster.")),
            ("text emotion", lambda: self.service.analyze_text_emotion("Thank you for the question.")),
        )
        for name, load in steps:
            try:
                load()
            except Exception as exc:  # noqa: BLE001
                logger.warning("Warm-up of %s failed: %s", name, exc)
        logger.info("Analysis models loaded in %.0f s", time.time() - t0)

    def _run(self, warm_up: bool = False) -> None:
        if warm_up:
            self.warm_up()
        while True:
            job = self._next()
            if job is None:
                with self._lock:
                    if not any(j.status == "queued" for j in self._jobs.values()):
                        self._wake.wait(timeout=30)
                continue
            try:
                self._process(job)
            except Exception:  # noqa: BLE001  never let one answer stop the worker
                logger.exception("Answer analysis failed")
                job.errors.setdefault("transcription", "The answer could not be analysed.")
                self._finish(job, "error")

    def _process(self, job: AnswerJob) -> None:
        job.step = "transcription"
        try:
            transcript, delivery = self.service.transcribe(job.audio or b"")
        except (InvalidAudioError, SpeechToTextUnavailableError) as exc:
            job.errors["transcription"] = str(exc)
            self._finish(job, "error")
            return
        finally:
            job.audio = None  # the recording is not kept once it has been transcribed
        job.transcription = TranscriptionResponse.from_result(transcript, delivery).model_dump()
        text = transcript.text.strip()
        if not text:
            job.errors["answer_score"] = job.errors["text_emotion"] = "No speech was recognised in the recording."
            self._finish(job, "done")
            return

        job.step = "answer_score"
        try:
            job.answer_score = AnswerScoreResponse.from_result(self.service.score_answer(job.question, text)).model_dump()
        except (EmptyTranscriptError, AnswerScoringUnavailableError) as exc:
            job.errors["answer_score"] = str(exc)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Answer scoring failed")
            job.errors["answer_score"] = f"Answer scoring failed: {exc}"

        job.step = "text_emotion"
        try:
            result = self.service.analyze_text_emotion(text[:MAX_EMOTION_CHARS])
            job.text_emotion = TextEmotionResponse.from_result(result).model_dump()
        except (EmptyTranscriptError, TextEmotionUnavailableError) as exc:
            job.errors["text_emotion"] = str(exc)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Text emotion failed")
            job.errors["text_emotion"] = f"Text emotion analysis failed: {exc}"
        self._finish(job, "done")

    def _finish(self, job: AnswerJob, status: Status) -> None:
        job.status, job.step, job.finished = status, None, time.time()

    def _prune(self) -> None:
        now = time.time()
        for jid in [j.id for j in self._jobs.values() if j.finished and now - j.finished > self.ttl_s]:
            del self._jobs[jid]
        while len(self._jobs) >= self.max_jobs:
            oldest = next((j for j in self._jobs.values() if j.finished), None)
            if oldest is None:
                break
            del self._jobs[oldest.id]
