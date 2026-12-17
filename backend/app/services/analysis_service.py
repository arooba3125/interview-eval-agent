"""Adapter between the backend and the deep learning package in ../models (ie_models).

Everything ML-related goes through this file, so models can change without
touching routes or other services.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import logging  # load tools to write log messages
from pathlib import Path  # load Path from file path tools
from typing import TYPE_CHECKING  # load TYPE_CHECKING from type names

from app.core.config import settings  # load settings from our own "config" file

logger = logging.getLogger(__name__)  # used to write log messages

if TYPE_CHECKING:  # only for type checking, not when running
    from ie_models.answer_scoring import Explanation  # load Explanation from our own "answer_scoring" file
    from ie_models.common.types import AnswerScore, DeliveryReport, GazeResult, TextEmotionResult, Transcript  # load these names from our own "types" file


class EmptyTranscriptError(ValueError):  # our own error type: empty transcript error
    """The transcript has no text to analyse."""


class TextEmotionUnavailableError(RuntimeError):  # our own error type: text emotion unavailable error
    """The text emotion model could not be loaded."""


class AnswerScoringUnavailableError(RuntimeError):  # our own error type: answer scoring unavailable error
    """The answer-scoring models could not be loaded."""


class EmptyProfileError(ValueError):  # our own error type: empty profile error
    pass  # nothing to do here


class InvalidAudioError(ValueError):  # our own error type: invalid audio error
    """The recording is empty or cannot be decoded as audio."""


class SpeechToTextUnavailableError(RuntimeError):  # our own error type: speech to text unavailable error
    """The speech-to-text model could not be loaded."""


class InvalidFrameError(ValueError):  # our own error type: invalid frame error
    """A camera frame is missing, too many were sent, or one is not a decodable image."""


class GazeUnavailableError(RuntimeError):  # our own error type: gaze unavailable error
    """The gaze model or face landmarker could not be loaded."""


class AnalysisService:  # connects the server with the AI (Artificial Intelligence) models
    def __init__(  # set up the object
        self,  # the object itself
        text_emotion_model_dir: str | Path | None = None,  # folder of the emotion model
        speech_model_dir: str | Path | None = None,  # folder of the Whisper model
        gaze_model_dir: str | Path | None = None,  # folder of the first gaze model
        face_landmarker_path: str | Path | None = None,  # file of the face finder
        gaze_eth_model_dir: str | Path | None = None,  # folder of the second gaze model
        answer_encoder_dir: str | Path | None = None,  # folder of the sentence meaning model
        answer_nli_dir: str | Path | None = None,  # folder of the answer scoring model
        filler_model_dir: str | Path | None = None,  # folder of the "uh"/"um" model
    ) -> None:  # end of the inputs; it gives back None
        self.text_emotion_model_dir = Path(text_emotion_model_dir or settings.text_emotion_model_dir)  # use the given folder or the one from the settings
        self.speech_model_dir = Path(speech_model_dir or settings.speech_model_dir)  # the same for the Whisper model
        self.gaze_model_dir = Path(gaze_model_dir or settings.gaze_model_dir)  # the same for the first gaze model
        self.face_landmarker_path = Path(face_landmarker_path or settings.face_landmarker_path)  # the same for the face finder
        self.gaze_eth_model_dir = Path(gaze_eth_model_dir or settings.gaze_eth_model_dir)  # the same for the second gaze model
        self.answer_encoder_dir = Path(answer_encoder_dir or settings.answer_encoder_dir)  # the same for the sentence meaning model
        self.answer_nli_dir = Path(answer_nli_dir or settings.answer_nli_dir)  # the same for the answer scoring model
        self.filler_model_dir = Path(filler_model_dir or settings.filler_model_dir)  # the same for the filler model

    def estimate_gaze(self, frames: list[bytes]) -> GazeResult:  # find the looking direction
        """Approximate gaze direction from 1-5 camera frames, processed in memory on this machine."""
        try:  # try the steps below and catch any error
            from ie_models import visual_analysis  # load visual_analysis from our own "ie_models" file
        except ImportError as exc:  # if this error happens: import
            raise GazeUnavailableError(f'Gaze estimation dependencies are missing ({exc}): pip install -e "../models[visual]"') from exc  # stop with this error: gaze unavailable
        try:  # try the steps below and catch any error
            # The ETH-XGaze model joins the ensemble when its weights are present.
            dirs = [self.gaze_model_dir]  # start with the first gaze model
            if (self.gaze_eth_model_dir / "model.safetensors").is_file():  # is the second gaze model installed?
                dirs.append(self.gaze_eth_model_dir)  # then use it as well
            return visual_analysis.estimate_gaze(frames, dirs, self.face_landmarker_path)  # run the models on the pictures
        except visual_analysis.InvalidFrameError as exc:  # if this error happens: invalid frame error as exc
            raise InvalidFrameError(str(exc)) from exc  # stop with this error: invalid frame
        except visual_analysis.ModelLoadError as exc:  # if this error happens: model load error as exc
            raise GazeUnavailableError(str(exc)) from exc  # stop with this error: gaze unavailable

    def transcribe(self, audio_bytes: bytes) -> tuple[Transcript, DeliveryReport]:  # turn sound into text and measure the speaking
        """Speech-to-text of a recorded answer (local Whisper), plus delivery measurements
        (pace, long pauses, filler words, volume change) from the same decoded audio."""
        try:  # try the steps below and catch any error
            from ie_models import speech_to_text, vocal_analysis  # load speech_to_text, vocal_analysis from our own "ie_models" file
            from ie_models.common.types import DeliveryMetric, DeliveryReport  # load DeliveryMetric, DeliveryReport from our own "types" file
        except ImportError as exc:  # if this error happens: import
            raise SpeechToTextUnavailableError(  # stop with this error: speech to text unavailable
                'ie_models is not installed: run pip install -e "../models[speech]"'  # tells how to install the missing package
            ) from exc  # keep the original error for debugging
        try:  # try the steps below and catch any error
            transcript, audio = speech_to_text.transcribe_with_audio(audio_bytes, self.speech_model_dir)  # get the text and the decoded sound
        except (speech_to_text.EmptyAudioError, speech_to_text.AudioDecodeError) as exc:  # if one of these errors happens
            raise InvalidAudioError(str(exc)) from exc  # stop with this error: invalid audio
        except speech_to_text.ModelLoadError as exc:  # if this error happens: model load error as exc
            raise SpeechToTextUnavailableError(str(exc)) from exc  # stop with this error: speech to text unavailable
        try:  # try the steps below and catch any error
            delivery = vocal_analysis.measure_delivery(audio, transcript, self._filler_events(audio))  # measure pace, pauses, fillers, volume and pitch
        except Exception:  # noqa: BLE001 - never invent values: report "could not calculate"
            logger.exception("Delivery measurement failed")  # write the error details to the log
            note = "Could not calculate: the measurement failed for this recording."  # the message shown instead of made-up numbers
            delivery = DeliveryReport(  # build a report without values
                metrics=[DeliveryMetric(s, "not_available", note=note)  # mark the measurement as not available
                         for s in vocal_analysis.SIGNALS]  # do this for each measurement
            )  # end of delivery
        return transcript, delivery  # give back the text and the measurements

    def _filler_events(self, audio) -> list | None:  # find "uh" and "um" in the sound
        """'uh' / 'um' detected in the audio when the filler model is installed; None otherwise (the
        delivery measurement then counts them from the transcript)."""
        if not (self.filler_model_dir / "model.safetensors").is_file():  # is the filler model missing?
            return None  # give back nothing
        try:  # try the steps below and catch any error
            from ie_models.vocal_analysis import fillers  # load fillers from our own "vocal_analysis" file

            return fillers.detect_fillers(audio, self.filler_model_dir)  # run the filler model
        except Exception:  # noqa: BLE001 - fall back to the transcript count rather than fail the answer
            logger.exception("Filler detection failed; counting fillers from the transcript instead")  # write the error details to the log
            return None  # give back nothing

    def score_answer(self, question: str, transcript: str, rubric: dict | None = None) -> AnswerScore:  # compare an answer with the key points
        """Relevance, key-point coverage, possible conflicts and suggestions for one answer. `rubric`
        gives the key points of a question that is not in the built-in bank (a generated question)."""
        try:  # try the steps below and catch any error
            from ie_models import answer_scoring  # load answer_scoring from our own "ie_models" file
        except ImportError as exc:  # if this error happens: import
            raise AnswerScoringUnavailableError(f'ie_models is not installed ({exc}): pip install -e "../models[text]"') from exc  # stop with this error: answer scoring unavailable
        try:  # try the steps below and catch any error
            return answer_scoring.score_answer(question, transcript, self.answer_encoder_dir, self.answer_nli_dir, rubric)  # run the scoring models
        except answer_scoring.EmptyAnswerError as exc:  # if this error happens: empty answer error as exc
            raise EmptyTranscriptError(str(exc)) from exc  # stop with this error: empty transcript
        except answer_scoring.ScoringModelError as exc:  # if this error happens: scoring model error as exc
            raise AnswerScoringUnavailableError(str(exc)) from exc  # stop with this error: answer scoring unavailable

    def explain_point(self, passage: str, point: str, conflict: bool) -> Explanation:  # explain one key-point decision
        """Which words of the quoted passage made the model decide about a key point."""
        try:  # try the steps below and catch any error
            from ie_models import answer_scoring  # load answer_scoring from our own "ie_models" file
        except ImportError as exc:  # if this error happens: import
            raise AnswerScoringUnavailableError(f'ie_models is not installed ({exc}): pip install -e "../models[text]"') from exc  # stop with this error: answer scoring unavailable
        if not passage.strip() or not point.strip():  # is one of the two texts empty?
            raise EmptyTranscriptError("A passage and a key point are needed.")  # stop with this error: empty transcript
        try:  # try the steps below and catch any error
            return answer_scoring.explain_decision(passage, point, conflict, self.answer_nli_dir)  # measure how much each word mattered
        except answer_scoring.ScoringModelError as exc:  # if this error happens: scoring model error as exc
            raise AnswerScoringUnavailableError(str(exc)) from exc  # stop with this error: answer scoring unavailable

    def match_questions(self, profile: str, questions: list[tuple[str, str, str]]) -> list:  # rank questions for a CV
        """Rank practice questions (id, text, topic) by how well they fit a CV or job description.
        The text is used in memory only and never stored or logged."""
        try:  # try the steps below and catch any error
            from ie_models import answer_scoring  # load answer_scoring from our own "ie_models" file
        except ImportError as exc:  # if this error happens: import
            raise AnswerScoringUnavailableError(f'ie_models is not installed ({exc}): pip install -e "../models[text]"') from exc  # stop with this error: answer scoring unavailable
        cands = [answer_scoring.CandidateQuestion(i, t, topic) for i, t, topic in questions]  # put each question in the form the matcher needs
        try:  # try the steps below and catch any error
            return answer_scoring.match_questions(profile, cands, self.answer_encoder_dir, self.answer_nli_dir)  # run the matching models
        except answer_scoring.EmptyProfileError as exc:  # if this error happens: empty profile error as exc
            raise EmptyProfileError(str(exc)) from exc  # stop with this error: empty profile
        except answer_scoring.ScoringModelError as exc:  # if this error happens: scoring model error as exc
            raise AnswerScoringUnavailableError(str(exc)) from exc  # stop with this error: answer scoring unavailable

    def analyze_voice(self, audio_bytes: bytes) -> dict:  # early placeholder for voice analysis
        # TODO: from ie_models.vocal_analysis import analyze
        return {}  # empty for now

    def analyze_video(self, video_bytes: bytes) -> dict:  # early placeholder for video analysis
        # TODO: whole-video analysis (facial/hand movement), only with consent. Gaze: estimate_gaze().
        return {}  # empty for now

    def analyze_text_emotion(self, transcript: str) -> TextEmotionResult:  # find emotions in the wording
        """Experimental: emotions expressed in the transcript's wording (BERT on GoEmotions)."""
        try:  # try the steps below and catch any error
            from ie_models import text_emotion  # load text_emotion from our own "ie_models" file
        except ImportError as exc:  # if this error happens: import
            raise TextEmotionUnavailableError(  # stop with this error: text emotion unavailable
                'ie_models is not installed: run pip install -e "../models[text]"'  # tells how to install the missing package
            ) from exc  # keep the original error for debugging
        try:  # try the steps below and catch any error
            return text_emotion.analyze_text_emotion(transcript, self.text_emotion_model_dir)  # run the emotion models
        except text_emotion.EmptyTranscriptError as exc:  # if this error happens: empty transcript error as exc
            raise EmptyTranscriptError(str(exc)) from exc  # stop with this error: empty transcript
        except text_emotion.ModelLoadError as exc:  # if this error happens: model load error as exc
            raise TextEmotionUnavailableError(str(exc)) from exc  # stop with this error: text emotion unavailable
