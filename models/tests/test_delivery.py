import numpy as np
import pytest

from ie_models.common.types import Transcript
from ie_models.vocal_analysis import count_fillers, measure_delivery
from ie_models.vocal_analysis.delivery import measure_pitch
from ie_models.vocal_analysis.pitch import track_pitch

SR = 16_000


def words_at(n: int, start: float = 0.0, step: float = 0.4, length: float = 0.3, gap_after: dict | None = None):
    """n words of `length` s every `step` s; gap_after={index: extra_seconds} inserts pauses."""
    out, t = [], start
    for i in range(n):
        out.append((f"word{i}", round(t, 2), round(t + length, 2)))
        t += step + (gap_after or {}).get(i, 0.0)
    return out


def tone(seconds: float, amplitudes: list[float]) -> np.ndarray:
    """A 220 Hz tone whose amplitude steps through `amplitudes` in equal parts."""
    n = int(seconds * SR)
    t = np.arange(n) / SR
    env = np.repeat(amplitudes, int(np.ceil(n / len(amplitudes))))[:n]
    return (np.sin(2 * np.pi * 220 * t) * env).astype(np.float32)


def by_signal(report):
    return {m.signal: m for m in report.metrics}


def test_pace_pauses_and_steady_volume() -> None:
    words = words_at(50, gap_after={20: 4.0})  # one 4 s pause after word 20
    speaking = words[-1][2] - words[0][1]
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.95] * 50)
    m = by_signal(measure_delivery(tone(speaking + 1, [0.3]), t))

    assert m["speaking_pace"].status == "measured"
    assert m["speaking_pace"].value == round(50 / (speaking / 60))
    assert m["long_pauses"].value == 1
    assert m["long_pauses"].details["longest_s"] == pytest.approx(4.1, abs=0.05)
    assert m["volume"].value == "steady"


def test_volume_drop_detected() -> None:
    words = words_at(40)
    speaking = words[-1][2]
    audio = tone(speaking + 0.5, [0.4, 0.4, 0.05])  # last third ~18 dB quieter
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.9] * 40)
    vol = by_signal(measure_delivery(audio, t))["volume"]
    assert vol.value == "lower"
    assert vol.details["change_db"] < -6


def test_fillers_use_documented_list_only() -> None:
    text = "Um, so I think, like, we should uh basically ship it. You know, I mean the plan is fine. Hmm."
    counts = count_fillers(text)
    assert counts == {"um": 1, "uh": 1, "hmm": 1, "you know": 1, "i mean": 1}
    assert "like" not in counts and "so" not in counts and "basically" not in counts


def test_no_speech_means_could_not_calculate() -> None:
    report = measure_delivery(np.zeros(SR * 5, np.float32), Transcript(text=""))
    assert all(m.status == "not_available" and m.value is None for m in report.metrics)
    assert all(m.note.startswith("Could not calculate") for m in report.metrics)


def test_too_short_answer_is_not_estimated() -> None:
    words = words_at(6)
    t = Transcript(text="a b c d e f", words=words, word_probabilities=[0.9] * 6)
    m = by_signal(measure_delivery(tone(3, [0.3]), t))
    assert m["speaking_pace"].status == "not_available"
    assert m["filler_words"].status == "not_available"
    assert m["volume"].status == "not_available"


def test_unreliable_transcript_withholds_text_measurements() -> None:
    words = words_at(40)
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.2] * 40)
    m = by_signal(measure_delivery(tone(words[-1][2] + 0.5, [0.3]), t))
    for s in ("speaking_pace", "long_pauses", "filler_words"):
        assert m[s].status == "not_available"
        assert "unsure" in m[s].note
    assert m["volume"].status == "measured"  # the audio signal itself is still usable


def test_silent_audio_volume_not_available() -> None:
    words = words_at(40)
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.9] * 40)
    vol = by_signal(measure_delivery(np.zeros(int((words[-1][2] + 1) * SR), np.float32), t))["volume"]
    assert vol.status == "not_available"


# ---- pitch ----------------------------------------------------------------------------------
def voice(hz: np.ndarray) -> np.ndarray:
    """A buzzy, voice-like sound (12 harmonics) that follows a pitch curve given per sample."""
    phase = 2 * np.pi * np.cumsum(hz) / SR
    return (0.2 * sum(np.sin(k * phase) / k for k in range(1, 13))).astype(np.float32)


def swing(seconds: float, centre: float, semitones: float, rate: float = 0.3) -> np.ndarray:
    """A pitch curve going up and down by +-semitones around `centre`."""
    t = np.arange(int(seconds * SR)) / SR
    return centre * 2 ** (semitones * np.sin(2 * np.pi * rate * t) / 12)


@pytest.mark.parametrize("hz", [75, 110, 210, 380])
def test_tracker_finds_the_pitch_without_octave_errors(hz) -> None:
    _, f0 = track_pitch(voice(np.full(SR * 2, float(hz))))
    assert np.mean(~np.isnan(f0)) > 0.95
    assert np.nanmax(np.abs(12 * np.log2(f0 / hz))) < 0.2


def test_noise_and_silence_have_no_pitch() -> None:
    noise = np.random.default_rng(0).normal(0, 0.1, SR * 5)
    assert np.mean(~np.isnan(track_pitch(noise)[1])) < 0.05
    assert np.isnan(track_pitch(np.zeros(SR))[1]).all()
    assert len(track_pitch(np.zeros(100))[1]) == 0


@pytest.mark.parametrize("centre", [100, 220])
def test_pitch_range_is_the_same_for_low_and_high_voices(centre) -> None:
    words = [("word", i * 0.5, i * 0.5 + 0.5) for i in range(40)]
    values = {}
    for move in (0.5, 3.0, 6.0):
        m = measure_pitch(voice(swing(20, centre, move)), words)
        values[m.value] = m.details["range_st"]
        assert m.details["range_st"] == pytest.approx(2 * move * 0.951, abs=0.4)  # 10th-90th percentile of a sine
    assert list(values) == ["narrow", "typical", "wide"]


def test_rising_phrase_endings_are_counted() -> None:
    flat = np.full(int(1.6 * SR), 150.0)
    up = np.concatenate([flat, 150 * 2 ** (np.linspace(0, 5, int(0.4 * SR)) / 12)])
    down = np.concatenate([flat, 150 * 2 ** (np.linspace(0, -5, int(0.4 * SR)) / 12)])
    gap, parts, words, t = np.zeros(SR // 2, np.float32), [], [], 0.0
    for curve in (up, down, down, up, down):
        parts += [voice(curve), gap]
        words.append(("word", t, t + 2.0))
        t += 2.5
    m = measure_pitch(np.concatenate(parts), words)
    assert (m.details["rising_endings"], m.details["phrases"]) == (2, 5)
    assert "2 of 5 phrases ended on a rising pitch" in m.note
    assert len(m.details["contour"]["semitones"]) == 120 and None in m.details["contour"]["semitones"]


def test_pitch_needs_enough_voice() -> None:
    words = words_at(40)
    noise = np.random.default_rng(0).normal(0, 0.05, int(17 * SR)).astype(np.float32)
    assert measure_pitch(noise, words).status == "not_available"
    assert measure_pitch(voice(np.full(SR * 2, 150.0)), words_at(4)).status == "not_available"
