"""Background analysis of submitted answers.

The candidate moves to the next question as soon as an answer is submitted. Each answer becomes a
job: one worker thread transcribes it, measures delivery, scores it against the question's key
points and runs the experimental text emotion model, in the order the answers were submitted.
The browser polls the job and shows every result in the final report.

Jobs live in memory only: the recording is dropped as soon as it has been transcribed, and
finished jobs are forgotten after `ttl_s` (or when the server restarts).
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import logging  # load tools to write log messages
import threading  # load tools to run work at the same time
import time  # load time tools, to measure how long things take
import uuid  # load tools to make unique ids
from collections import OrderedDict  # load OrderedDict from extra list and counting tools
from dataclasses import dataclass, field  # load dataclass, field from tools to make simple data classes
from typing import Any, Literal  # load Any, Literal from type names

from app.schemas.answer_score import AnswerScoreResponse  # load AnswerScoreResponse from our own "answer_score" file
from app.schemas.text_emotion import TextEmotionResponse  # load TextEmotionResponse from our own "text_emotion" file
from app.schemas.transcription import TranscriptionResponse  # load TranscriptionResponse from our own "transcription" file
from app.services.analysis_service import (  # load these names from our own "analysis_service" file
    AnalysisService,  # the analysis service part
    AnswerScoringUnavailableError,  # the answer scoring unavailable error part
    EmptyTranscriptError,  # the empty transcript error part
    InvalidAudioError,  # the invalid audio error part
    SpeechToTextUnavailableError,  # the speech to text unavailable error part
    TextEmotionUnavailableError,  # the text emotion unavailable error part
)  # end of this part

logger = logging.getLogger(__name__)  # used to write log messages

Status = Literal["queued", "processing", "done", "error"]  # the possible states of a job
Step = Literal["transcription", "answer_score", "text_emotion"]  # the three analysis steps
MAX_EMOTION_CHARS = 20_000  # same limit as TextEmotionRequest


@dataclass  # make a simple class that only holds data
class AnswerJob:  # one answer that waits for analysis or is finished
    id: str  # unique id
    question: str  # the question that was answered
    audio: bytes | None  # the recording, deleted after use
    rubric: dict[str, Any] | None = None  # key points of a generated question
    created: float = field(default_factory=time.time)  # when the job was made
    status: Status = "queued"  # new jobs start as waiting
    step: Step | None = None  # no step is running yet
    transcription: dict[str, Any] | None = None  # the text result, empty at first
    answer_score: dict[str, Any] | None = None  # the score result, empty at first
    text_emotion: dict[str, Any] | None = None  # the emotion result, empty at first
    errors: dict[str, str] = field(default_factory=dict)  # errors of single steps
    finished: float | None = None  # when the job was finished


class AnswerJobQueue:  # the waiting line and its worker
    def __init__(self, service: AnalysisService, ttl_s: float = 6 * 3600, max_jobs: int = 500,  # keep jobs for 6 hours and at most 500
                 start_worker: bool = True) -> None:  # tests can switch the worker off
        self.service = service  # remember the service
        self.start_worker = start_worker  # remember the start worker
        self.ttl_s, self.max_jobs = ttl_s, max_jobs  # keep the time limit and the size limit
        self._jobs: OrderedDict[str, AnswerJob] = OrderedDict()  # all jobs in the order they arrived
        self._lock = threading.Lock()  # a lock, so two threads do not change the list together
        self._wake = threading.Condition(self._lock)  # used to wake the worker when a job arrives
        self._worker: threading.Thread | None = None  # the worker thread, not started yet

    # ---- public ----
    def start(self, warm_up: bool = False) -> None:  # start the worker
        """Start the worker now (at server start-up), optionally loading the models first."""
        with self._lock:  # only one thread may do this at a time
            if self._worker is None or not self._worker.is_alive():  # is no worker running?
                self._worker = threading.Thread(target=self._run, args=(warm_up,), name="answer-analysis", daemon=True)  # create the worker thread; it stops with the server
                self._worker.start()  # start it

    def submit(self, audio: bytes, question: str, rubric: dict[str, Any] | None = None) -> AnswerJob:  # add an answer to the waiting line
        job = AnswerJob(id=uuid.uuid4().hex, question=question.strip(), audio=audio, rubric=rubric)  # create the job with a random id
        with self._lock:  # only one thread may do this at a time
            self._prune()  # remove old jobs first
            self._jobs[job.id] = job  # store the new job
            if self.start_worker and (self._worker is None or not self._worker.is_alive()):  # is a worker needed but not running?
                self._worker = threading.Thread(target=self._run, name="answer-analysis", daemon=True)  # create the worker thread
                self._worker.start()  # start it
            self._wake.notify()  # wake the worker
        return job  # give back the job

    def get(self, job_id: str) -> tuple[AnswerJob, int] | None:  # look up a job
        """The job and how many answers are ahead of it in the queue (0 when it is being processed or done)."""
        with self._lock:  # only one thread may do this at a time
            job = self._jobs.get(job_id)  # find it by its id
            if job is None:  # unknown id?
                return None  # give back nothing
            ahead = 0  # count the answers in front of it
            if job.status == "queued":  # only waiting jobs have others in front
                # Jobs are kept in submission order (timestamps can be equal for answers sent close together).
                for other in self._jobs.values():  # go through all jobs in order
                    if other is job:  # reached our own job
                        break  # stop the loop
                    ahead += other.status in ("queued", "processing")  # add one if that job is not finished
            return job, ahead  # give back the job and the count

    def run_pending(self) -> None:  # do all waiting jobs now
        """Process every queued job in this thread (used by tests)."""
        while (job := self._next()) is not None:  # as long as there is a waiting job
            self._process(job)  # analyse it

    # ---- worker ----
    def _next(self) -> AnswerJob | None:  # take the next waiting job
        with self._lock:  # only one thread may do this at a time
            for job in self._jobs.values():  # go through all jobs in order
                if job.status == "queued":  # is this one waiting?
                    job.status = "processing"  # mark it as running
                    return job  # give it to the worker
        return None  # give back nothing

    def warm_up(self) -> None:  # load all models before the first answer
        """Load every model once with a tiny input. Failures are only logged: the jobs report them later."""
        import io  # load tools to treat memory like a file
        import wave  # load WAV sound file tools

        t0 = time.time()  # remember the start time
        buf = io.BytesIO()  # a sound file in memory
        with wave.open(buf, "wb") as w:  # 1 s of silence
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(bytes(32000))  # one channel, 16-bit, 16,000 samples per second, all silent
        steps = (  # the models to load, each with a tiny example
            ("speech-to-text and filler model", lambda: self.service.transcribe(buf.getvalue())),  # load Whisper and the filler model
            ("answer scoring", lambda: self.service.score_answer(  # load the scoring models
                "Explain database indexing and when an index can hurt performance.", "Indexes make reads faster.")),  # example question and answer
            ("text emotion", lambda: self.service.analyze_text_emotion("Thank you for the question.")),  # load the emotion models
        )  # end of steps
        for name, load in steps:  # do each step
            try:  # try the steps below and catch any error
                load()  # run it once, which loads the model
            except Exception as exc:  # noqa: BLE001
                logger.warning("Warm-up of %s failed: %s", name, exc)  # write a warning to the log
        logger.info("Analysis models loaded in %.0f s", time.time() - t0)  # write how long loading took

    def _run(self, warm_up: bool = False) -> None:  # the endless work of the worker thread
        if warm_up:  # load the models first?
            self.warm_up()  # do it
        while True:  # repeat forever
            job = self._next()  # take the next job
            if job is None:  # nothing to do?
                with self._lock:  # use the lock safely
                    if not any(j.status == "queued" for j in self._jobs.values()):  # check again that nothing is waiting
                        self._wake.wait(timeout=30)  # sleep until a job arrives, at most 30 seconds
                continue  # skip to the next one
            try:  # try the steps below and catch any error
                self._process(job)  # analyse the answer
            except Exception:  # noqa: BLE001  never let one answer stop the worker
                logger.exception("Answer analysis failed")  # write the error details to the log
                job.errors.setdefault("transcription", "The answer could not be analysed.")  # save a simple error message
                self._finish(job, "error")  # mark the job as failed

    def _process(self, job: AnswerJob) -> None:  # all analysis steps for one answer
        job.step = "transcription"  # step 1: sound to text
        try:  # try the steps below and catch any error
            transcript, delivery = self.service.transcribe(job.audio or b"")  # get the text and the speaking measurements
        except (InvalidAudioError, SpeechToTextUnavailableError) as exc:  # if one of these errors happens
            job.errors["transcription"] = str(exc)  # save the error message
            self._finish(job, "error")  # without text nothing else can run
            return  # stop here
        finally:  # always do this at the end
            job.audio = None  # the recording is not kept once it has been transcribed
        job.transcription = TranscriptionResponse.from_result(transcript, delivery).model_dump()  # store the text result
        text = transcript.text.strip()  # the text without spaces at the ends
        if not text:  # was nothing said?
            job.errors["answer_score"] = job.errors["text_emotion"] = "No speech was recognised in the recording."  # explain why the other steps did not run
            self._finish(job, "done")  # finish the job
            return  # stop here

        job.step = "answer_score"  # step 2: score the answer
        try:  # try the steps below and catch any error
            job.answer_score = AnswerScoreResponse.from_result(self.service.score_answer(job.question, text, job.rubric)).model_dump()  # compare the text with the key points and store the result
        except (EmptyTranscriptError, AnswerScoringUnavailableError) as exc:  # if one of these errors happens
            job.errors["answer_score"] = str(exc)  # save the error message
        except Exception as exc:  # noqa: BLE001
            logger.exception("Answer scoring failed")  # write the error details to the log
            job.errors["answer_score"] = f"Answer scoring failed: {exc}"  # save the error message

        job.step = "text_emotion"  # step 3: find emotions in the text
        try:  # try the steps below and catch any error
            result = self.service.analyze_text_emotion(text[:MAX_EMOTION_CHARS])  # run the emotion models on the text
            job.text_emotion = TextEmotionResponse.from_result(result).model_dump()  # store the emotion result
        except (EmptyTranscriptError, TextEmotionUnavailableError) as exc:  # if one of these errors happens
            job.errors["text_emotion"] = str(exc)  # save the error message
        except Exception as exc:  # noqa: BLE001
            logger.exception("Text emotion failed")  # write the error details to the log
            job.errors["text_emotion"] = f"Text emotion analysis failed: {exc}"  # save the error message
        self._finish(job, "done")  # all steps are done

    def _finish(self, job: AnswerJob, status: Status) -> None:  # close a job
        job.status, job.step, job.finished = status, None, time.time()  # set the final state and the finish time

    def _prune(self) -> None:  # remove old jobs
        now = time.time()  # the time now
        for jid in [j.id for j in self._jobs.values() if j.finished and now - j.finished > self.ttl_s]:  # find finished jobs older than the limit
            del self._jobs[jid]  # delete them
        while len(self._jobs) >= self.max_jobs:  # is the list still too long?
            oldest = next((j for j in self._jobs.values() if j.finished), None)  # find the oldest finished job
            if oldest is None:  # nothing can be deleted?
                break  # stop the loop
            del self._jobs[oldest.id]  # delete the oldest one
