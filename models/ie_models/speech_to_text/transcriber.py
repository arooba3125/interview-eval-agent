"""Speech-to-text with a pretrained Whisper model (faster-whisper, CTranslate2 int8 on CPU).

Loads a model folder already on disk (default: models/checkpoints/faster-whisper-small.en) and
never downloads anything at run time, so audio is processed entirely on this machine.

Accepts the browser recording as-is (webm/opus, mp4/aac, ogg, wav...): PyAV, installed with
faster-whisper, decodes it, so no system ffmpeg is needed. Video containers work too; only the
audio track is read.

The transcript is a machine transcription of what was said. It is not an assessment of the
candidate's knowledge, correctness, confidence, anxiety, passion or job suitability.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import io  # load tools to treat memory like a file
import threading  # load tools to run work at the same time
from functools import lru_cache  # load lru_cache from function helper tools
from pathlib import Path  # load Path from file path tools

from ie_models.common.types import Transcript  # load Transcript from our own "types" file


class SpeechToTextError(Exception):  # our own error type: speech to text error
    """Base class for speech-to-text errors."""


class EmptyAudioError(SpeechToTextError, ValueError):  # our own error type: empty audio
    """No audio bytes were given, or the audio decodes to nothing."""


class AudioDecodeError(SpeechToTextError, ValueError):  # our own error type: audio decode
    """The bytes are not an audio/video format that can be decoded."""


class ModelLoadError(SpeechToTextError, RuntimeError):  # our own error type: model load
    """The speech model folder is missing or could not be loaded."""


SAMPLE_RATE = 16_000  # Whisper expects 16 kHz mono
# Whisper sometimes invents a closing phrase over trailing noise or silence ("I'll see you in the
# next one."). Such segments have a low average log-probability together with a raised no-speech
# probability, or words with no duration; they are dropped. Real speech scored around -0.15 / 0.0.
HALLUCINATION_LOGPROB = -1.0  # very unsure words
HALLUCINATION_NO_SPEECH = 0.3  # chance that a part is not speech
# Beeps and similar sounds can pass the voice filter and become "Thanks for watching!" with a less
# extreme log-probability (-0.80 to -0.94) but a no-speech probability of 0.80 to 0.90. Real speech, even
# very quiet or noisy, stayed at 0.21 or below, so a clearly raised value needs less doubt about the words.
NON_SPEECH_LOGPROB = -0.5  # a weaker limit for being unsure
NON_SPEECH_PROB = 0.6  # a stronger limit for "not speech"


def _is_hallucination(seg) -> bool:  # did Whisper make this text up?
    if seg.no_speech_prob > NON_SPEECH_PROB and seg.avg_logprob < NON_SPEECH_LOGPROB:  # clearly not speech, and unsure about the words?
        return True  # yes, made up
    if seg.avg_logprob >= HALLUCINATION_LOGPROB:  # is the model sure enough?
        return False  # no, it is real
    words = seg.words or []  # the words of this part
    zero_length = sum(1 for w in words if w.end - w.start < 0.01)  # count the words that have no length
    return seg.no_speech_prob > HALLUCINATION_NO_SPEECH or (words and zero_length >= len(words) / 2)  # made up if it is probably not speech or half the words have no length


class SpeechTranscriber:  # turns speech into text
    """Loads the Whisper model once; call transcribe() for each recording."""

    def __init__(self, model_dir: str | Path, device: str = "cpu", compute_type: str = "int8") -> None:  # use the processor and small 8-bit numbers for speed
        self.model_dir = Path(model_dir)  # remember the model dir
        if not (self.model_dir / "model.bin").is_file():  # is the model file missing?
            raise ModelLoadError(  # stop with this error: model load
                f"Speech model not found in {self.model_dir} (expected model.bin). "  # the message with the folder name
                "See README.md (Models) for how to download faster-whisper-small.en."  # and where to find help
            )  # end of this error
        try:  # try the steps below and catch any error
            from faster_whisper import WhisperModel  # load WhisperModel from faster_whisper
        except ImportError as exc:  # if this error happens: import
            raise ModelLoadError('Speech-to-text needs faster-whisper: pip install -e "../models[speech]"') from exc  # stop with this error: model load
        try:  # try the steps below and catch any error
            # A local folder path: faster-whisper loads it directly and makes no network calls.
            self.model = WhisperModel(str(self.model_dir), device=device, compute_type=compute_type)  # load the Whisper model
        except Exception as exc:  # noqa: BLE001 - report any loading failure as one clear error
            raise ModelLoadError(f"Could not load the speech model from {self.model_dir}: {exc}") from exc  # stop with this error: model load
        self.model_name = f"Whisper {self.model_dir.name.removeprefix('faster-whisper-')} (faster-whisper)"  # the name shown to the user
        self.english_only = self.model_dir.name.endswith(".en")  # does the model know only English?

    def transcribe(self, audio_bytes: bytes) -> Transcript:  # turn a recording into text
        return self.transcribe_samples(decode(audio_bytes))  # decode the sound first

    def transcribe_samples(self, audio) -> Transcript:  # turn decoded sound into text
        """Transcribe already-decoded 16 kHz mono float32 samples."""
        duration = len(audio) / SAMPLE_RATE  # the length in seconds
        segments, info = self.model.transcribe(  # run Whisper
            audio,  # on this sound
            language="en" if self.english_only else None,  # English, or let Whisper find the language
            beam_size=5,  # compare 5 possible texts and take the best
            vad_filter=True,  # skip long silences; uses the Silero VAD bundled with faster-whisper
            word_timestamps=True,  # also give the time of every word
            condition_on_previous_text=False,  # fewer repeated phrases on long answers
            # No temperature fallback: on a 23 s answer the retries only re-decoded trailing noise
            # (later dropped as a hallucination) and made transcription about 3x slower.
            temperature=0.0,  # copy the 0
        )  # end of this part
        parts: list[str] = []  # collects the text parts
        words: list[tuple[str, float, float]] = []  # collects the words with their times
        probs: list[float] = []  # collects how sure each word is
        for seg in segments:  # a generator: decoding happens here
            if _is_hallucination(seg):  # was this part made up?
                continue  # skip to the next one
            parts.append(seg.text.strip())  # keep the text
            for w in seg.words or []:  # go through its words
                words.append((w.word.strip(), round(float(w.start), 2), round(float(w.end), 2)))  # keep the word with its start and end
                probs.append(round(float(w.probability), 3))  # keep how sure it is
        return Transcript(  # give back the result
            text=" ".join(p for p in parts if p),  # join all parts
            words=words,  # the words with times
            word_probabilities=probs,  # how sure each word is
            duration_s=round(duration, 2),  # the rounded length
            language=info.language,  # copy the language
            model=self.model_name,  # copy the model name
        )  # end of the returned result


def decode(audio_bytes: bytes):  # read the sound out of a recording
    """Decode any container PyAV understands into 16 kHz mono float32 samples."""
    if not audio_bytes:  # is it empty?
        raise EmptyAudioError("The recording is empty: no audio was received.")  # stop with this error: empty audio
    from faster_whisper.audio import decode_audio  # load decode_audio from faster_whisper.audio

    try:  # try the steps below and catch any error
        audio = decode_audio(io.BytesIO(audio_bytes), sampling_rate=SAMPLE_RATE)  # change it to 16,000 samples per second, one channel
    except Exception as exc:  # noqa: BLE001 - PyAV raises several error types for bad input
        raise AudioDecodeError(f"The recording could not be decoded as audio: {exc}") from exc  # stop with this error: audio decode
    if audio.size == 0:  # is there no sound in it?
        raise EmptyAudioError("The recording contains no audio samples.")  # stop with this error: empty audio
    return audio  # give back the sound


@lru_cache(maxsize=2)  # keep the loaded model for the next time
def _cached_transcriber(model_dir: str) -> SpeechTranscriber:  # get the model
    # Failed loads raise and are not cached, so a fixed model folder works on the next call.
    return SpeechTranscriber(model_dir)  # load it


_load_lock = threading.Lock()  # a lock, so the model is not loaded twice


def load_transcriber(model_dir: str | Path) -> SpeechTranscriber:  # get the loaded model
    # Serialise the first load: concurrent requests must not load the model twice at once.
    with _load_lock:  # one thread at a time
        return _cached_transcriber(str(Path(model_dir).resolve()))  # load it, or use the loaded one


def transcribe_with_audio(audio_bytes: bytes, model_dir: str | Path):  # give back the text and the sound
    """Like transcribe(), but also returns the decoded 16 kHz samples (for delivery measurements)."""
    if not audio_bytes:  # is it empty?
        raise EmptyAudioError("The recording is empty: no audio was received.")  # stop with this error: empty audio
    transcriber = load_transcriber(model_dir)  # get the model
    audio = decode(audio_bytes)  # decode the sound
    return transcriber.transcribe_samples(audio), audio  # give back text and sound


def transcribe(audio_bytes: bytes, model_dir: str | Path) -> Transcript:  # give back only the text
    """Entry point: reject empty input, load the model once, return the transcript."""
    if not audio_bytes:  # is it empty?
        raise EmptyAudioError("The recording is empty: no audio was received.")  # stop with this error: empty audio
    return load_transcriber(model_dir).transcribe(audio_bytes)  # run the model
