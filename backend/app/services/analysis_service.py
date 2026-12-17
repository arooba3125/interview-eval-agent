"""Adapter between the backend and the deep learning package in ../models (ie_models).

Everything ML-related goes through this file, so models can change without
touching routes or other services.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.config import settings

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ie_models.answer_scoring import Explanation
    from ie_models.common.types import AnswerScore, DeliveryReport, GazeResult, TextEmotionResult, Transcript


class EmptyTranscriptError(ValueError):
    """The transcript has no text to analyse."""


class TextEmotionUnavailableError(RuntimeError):
    """The text emotion model could not be loaded."""


class AnswerScoringUnavailableError(RuntimeError):
    """The answer-scoring models could not be loaded."""


class EmptyProfileError(ValueError):
    pass


class InvalidAudioError(ValueError):
    """The recording is empty or cannot be decoded as audio."""


class SpeechToTextUnavailableError(RuntimeError):
    """The speech-to-text model could not be loaded."""


class InvalidFrameError(ValueError):
    """A camera frame is missing, too many were sent, or one is not a decodable image."""


class GazeUnavailableError(RuntimeError):
    """The gaze model or face landmarker could not be loaded."""


class AnalysisService:
    def __init__(
        self,
        text_emotion_model_dir: str | Path | None = None,
        speech_model_dir: str | Path | None = None,
        gaze_model_dir: str | Path | None = None,
        face_landmarker_path: str | Path | None = None,
        gaze_eth_model_dir: str | Path | None = None,
        answer_encoder_dir: str | Path | None = None,
        answer_nli_dir: str | Path | None = None,
        filler_model_dir: str | Path | None = None,
    ) -> None:
        self.text_emotion_model_dir = Path(text_emotion_model_dir or settings.text_emotion_model_dir)
        self.speech_model_dir = Path(speech_model_dir or settings.speech_model_dir)
        self.gaze_model_dir = Path(gaze_model_dir or settings.gaze_model_dir)
        self.face_landmarker_path = Path(face_landmarker_path or settings.face_landmarker_path)
        self.gaze_eth_model_dir = Path(gaze_eth_model_dir or settings.gaze_eth_model_dir)
        self.answer_encoder_dir = Path(answer_encoder_dir or settings.answer_encoder_dir)
        self.answer_nli_dir = Path(answer_nli_dir or settings.answer_nli_dir)
        self.filler_model_dir = Path(filler_model_dir or settings.filler_model_dir)

    def estimate_gaze(self, frames: list[bytes]) -> GazeResult:
        """Approximate gaze direction from 1-5 camera frames, processed in memory on this machine."""
        try:
            from ie_models import visual_analysis
        except ImportError as exc:
            raise GazeUnavailableError(f'Gaze estimation dependencies are missing ({exc}): pip install -e "../models[visual]"') from exc
        try:
            # The ETH-XGaze model joins the ensemble when its weights are present.
            dirs = [self.gaze_model_dir]
            if (self.gaze_eth_model_dir / "model.safetensors").is_file():
                dirs.append(self.gaze_eth_model_dir)
            return visual_analysis.estimate_gaze(frames, dirs, self.face_landmarker_path)
        except visual_analysis.InvalidFrameError as exc:
            raise InvalidFrameError(str(exc)) from exc
        except visual_analysis.ModelLoadError as exc:
            raise GazeUnavailableError(str(exc)) from exc

    def transcribe(self, audio_bytes: bytes) -> tuple[Transcript, DeliveryReport]:
        """Speech-to-text of a recorded answer (local Whisper), plus delivery measurements
        (pace, long pauses, filler words, volume change) from the same decoded audio."""
        try:
            from ie_models import speech_to_text, vocal_analysis
            from ie_models.common.types import DeliveryMetric, DeliveryReport
        except ImportError as exc:
            raise SpeechToTextUnavailableError(
                'ie_models is not installed: run pip install -e "../models[speech]"'
            ) from exc
        try:
            transcript, audio = speech_to_text.transcribe_with_audio(audio_bytes, self.speech_model_dir)
        except (speech_to_text.EmptyAudioError, speech_to_text.AudioDecodeError) as exc:
            raise InvalidAudioError(str(exc)) from exc
        except speech_to_text.ModelLoadError as exc:
            raise SpeechToTextUnavailableError(str(exc)) from exc
        try:
            delivery = vocal_analysis.measure_delivery(audio, transcript, self._filler_events(audio))
        except Exception:  # noqa: BLE001 - never invent values: report "could not calculate"
            logger.exception("Delivery measurement failed")
            note = "Could not calculate: the measurement failed for this recording."
            delivery = DeliveryReport(
                metrics=[DeliveryMetric(s, "not_available", note=note)
                         for s in vocal_analysis.SIGNALS]
            )
        return transcript, delivery

    def _filler_events(self, audio) -> list | None:
        """'uh' / 'um' detected in the audio when the filler model is installed; None otherwise (the
        delivery measurement then counts them from the transcript)."""
        if not (self.filler_model_dir / "model.safetensors").is_file():
            return None
        try:
            from ie_models.vocal_analysis import fillers

            return fillers.detect_fillers(audio, self.filler_model_dir)
        except Exception:  # noqa: BLE001 - fall back to the transcript count rather than fail the answer
            logger.exception("Filler detection failed; counting fillers from the transcript instead")
            return None

    def score_answer(self, question: str, transcript: str, rubric: dict | None = None) -> AnswerScore:
        """Relevance, key-point coverage, possible conflicts and suggestions for one answer. `rubric`
        gives the key points of a question that is not in the built-in bank (a generated question)."""
        try:
            from ie_models import answer_scoring
        except ImportError as exc:
            raise AnswerScoringUnavailableError(f'ie_models is not installed ({exc}): pip install -e "../models[text]"') from exc
        try:
            return answer_scoring.score_answer(question, transcript, self.answer_encoder_dir, self.answer_nli_dir, rubric)
        except answer_scoring.EmptyAnswerError as exc:
            raise EmptyTranscriptError(str(exc)) from exc
        except answer_scoring.ScoringModelError as exc:
            raise AnswerScoringUnavailableError(str(exc)) from exc

    def explain_point(self, passage: str, point: str, conflict: bool) -> Explanation:
        """Which words of the quoted passage made the model decide about a key point."""
        try:
            from ie_models import answer_scoring
        except ImportError as exc:
            raise AnswerScoringUnavailableError(f'ie_models is not installed ({exc}): pip install -e "../models[text]"') from exc
        if not passage.strip() or not point.strip():
            raise EmptyTranscriptError("A passage and a key point are needed.")
        try:
            return answer_scoring.explain_decision(passage, point, conflict, self.answer_nli_dir)
        except answer_scoring.ScoringModelError as exc:
            raise AnswerScoringUnavailableError(str(exc)) from exc

    def match_questions(self, profile: str, questions: list[tuple[str, str, str]]) -> list:
        """Rank practice questions (id, text, topic) by how well they fit a CV or job description.
        The text is used in memory only and never stored or logged."""
        try:
            from ie_models import answer_scoring
        except ImportError as exc:
            raise AnswerScoringUnavailableError(f'ie_models is not installed ({exc}): pip install -e "../models[text]"') from exc
        cands = [answer_scoring.CandidateQuestion(i, t, topic) for i, t, topic in questions]
        try:
            return answer_scoring.match_questions(profile, cands, self.answer_encoder_dir, self.answer_nli_dir)
        except answer_scoring.EmptyProfileError as exc:
            raise EmptyProfileError(str(exc)) from exc
        except answer_scoring.ScoringModelError as exc:
            raise AnswerScoringUnavailableError(str(exc)) from exc

    def analyze_voice(self, audio_bytes: bytes) -> dict:
        # TODO: from ie_models.vocal_analysis import analyze
        return {}

    def analyze_video(self, video_bytes: bytes) -> dict:
        # TODO: whole-video analysis (facial/hand movement), only with consent. Gaze: estimate_gaze().
        return {}

    def analyze_text_emotion(self, transcript: str) -> TextEmotionResult:
        """Experimental: emotions expressed in the transcript's wording (BERT on GoEmotions)."""
        try:
            from ie_models import text_emotion
        except ImportError as exc:
            raise TextEmotionUnavailableError(
                'ie_models is not installed: run pip install -e "../models[text]"'
            ) from exc
        try:
            return text_emotion.analyze_text_emotion(transcript, self.text_emotion_model_dir)
        except text_emotion.EmptyTranscriptError as exc:
            raise EmptyTranscriptError(str(exc)) from exc
        except text_emotion.ModelLoadError as exc:
            raise TextEmotionUnavailableError(str(exc)) from exc
