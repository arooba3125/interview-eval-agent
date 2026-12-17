import numpy as np  # load NumPy, for fast maths on lists of numbers
import pytest  # load pytest, the testing tool

from ie_models.common.types import Transcript  # load Transcript from our own "types" file
from ie_models.vocal_analysis import count_fillers, measure_delivery  # load count_fillers, measure_delivery from our own "vocal_analysis" file
from ie_models.vocal_analysis.delivery import measure_pitch  # load measure_pitch from our own "delivery" file
from ie_models.vocal_analysis.pitch import track_pitch  # load track_pitch from our own "pitch" file

SR = 16_000  # 16,000 sound samples per second


def words_at(n: int, start: float = 0.0, step: float = 0.4, length: float = 0.3, gap_after: dict | None = None):  # make a list of words with times
    """n words of `length` s every `step` s; gap_after={index: extra_seconds} inserts pauses."""
    out, t = [], start  # the list and the current time
    for i in range(n):  # for each word
        out.append((f"word{i}", round(t, 2), round(t + length, 2)))  # add it with start and end
        t += step + (gap_after or {}).get(i, 0.0)  # go to the next word, with a pause if wanted
    return out  # give back the result


def tone(seconds: float, amplitudes: list[float]) -> np.ndarray:  # make a simple test sound
    """A 220 Hz tone whose amplitude steps through `amplitudes` in equal parts."""
    n = int(seconds * SR)  # number of samples
    t = np.arange(n) / SR  # the time of each sample
    env = np.repeat(amplitudes, int(np.ceil(n / len(amplitudes))))[:n]  # the volume of each sample
    return (np.sin(2 * np.pi * 220 * t) * env).astype(np.float32)  # a tone with this volume


def by_signal(report):  # find measurements by name
    return {m.signal: m for m in report.metrics}  # name to measurement


def test_pace_pauses_and_steady_volume() -> None:  # test: pace pauses and steady volume
    words = words_at(50, gap_after={20: 4.0})  # one 4 s pause after word 20
    speaking = words[-1][2] - words[0][1]  # the speaking time
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.95] * 50)  # the text of these words
    m = by_signal(measure_delivery(tone(speaking + 1, [0.3]), t))  # measure with an even volume

    assert m["speaking_pace"].status == "measured"  # check that m["speaking_pace"].status equals "measured"
    assert m["speaking_pace"].value == round(50 / (speaking / 60))  # check that m["speaking_pace"].value equals round(50 / (speaking / 60))
    assert m["long_pauses"].value == 1  # check that m["long_pauses"].value equals 1
    assert m["long_pauses"].details["longest_s"] == pytest.approx(4.1, abs=0.05)  # check that m["long_pauses"].details["longest_s"] equals pytest.approx(4.1
    assert m["volume"].value == "steady"  # check that m["volume"].value equals "steady"


def test_volume_drop_detected() -> None:  # test: volume drop detected
    words = words_at(40)  # 40 words
    speaking = words[-1][2]  # the speaking time
    audio = tone(speaking + 0.5, [0.4, 0.4, 0.05])  # last third ~18 dB quieter
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.9] * 40)  # the text of these words
    vol = by_signal(measure_delivery(audio, t))["volume"]  # measure the volume
    assert vol.value == "lower"  # check that vol.value equals "lower"
    assert vol.details["change_db"] < -6  # check that vol.details["change_db"] < -6


def test_fillers_use_documented_list_only() -> None:  # test: fillers use documented list only
    text = "Um, so I think, like, we should uh basically ship it. You know, I mean the plan is fine. Hmm."  # a text with real fillers and normal words
    counts = count_fillers(text)  # count them
    assert counts == {"um": 1, "uh": 1, "hmm": 1, "you know": 1, "i mean": 1}  # check that counts equals {"um": 1
    assert "like" not in counts and "so" not in counts and "basically" not in counts  # check that the result is as expected


def test_no_speech_means_could_not_calculate() -> None:  # test: no speech means could not calculate
    report = measure_delivery(np.zeros(SR * 5, np.float32), Transcript(text=""))  # measure five seconds of silence
    assert all(m.status == "not_available" and m.value is None for m in report.metrics)  # check that the result is as expected
    assert all(m.note.startswith("Could not calculate") for m in report.metrics)  # check that all(m.note.startswith("Could not calculate") for m in report.metrics)


def test_too_short_answer_is_not_estimated() -> None:  # test: too short answer is not estimated
    words = words_at(6)  # only six words
    t = Transcript(text="a b c d e f", words=words, word_probabilities=[0.9] * 6)  # the text of these words
    m = by_signal(measure_delivery(tone(3, [0.3]), t))  # measure
    assert m["speaking_pace"].status == "not_available"  # check that m["speaking_pace"].status equals "not_available"
    assert m["filler_words"].status == "not_available"  # check that m["filler_words"].status equals "not_available"
    assert m["volume"].status == "not_available"  # check that m["volume"].status equals "not_available"


def test_unreliable_transcript_withholds_text_measurements() -> None:  # test: unreliable transcript withholds text measurements
    words = words_at(40)  # 40 words
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.2] * 40)  # a text Whisper is unsure about
    m = by_signal(measure_delivery(tone(words[-1][2] + 0.5, [0.3]), t))  # measure
    for s in ("speaking_pace", "long_pauses", "filler_words"):  # the three that depend on words
        assert m[s].status == "not_available"  # check that m[s].status equals "not_available"
        assert "unsure" in m[s].note  # check that "unsure" in m[s].note
    assert m["volume"].status == "measured"  # the audio signal itself is still usable


def test_silent_audio_volume_not_available() -> None:  # test: silent audio volume not available
    words = words_at(40)  # 40 words
    t = Transcript(text=" ".join(w for w, _, _ in words), words=words, word_probabilities=[0.9] * 40)  # the text of these words
    vol = by_signal(measure_delivery(np.zeros(int((words[-1][2] + 1) * SR), np.float32), t))["volume"]  # measure silence
    assert vol.status == "not_available"  # check that vol.status equals "not_available"


# ---- pitch ----------------------------------------------------------------------------------
def voice(hz: np.ndarray) -> np.ndarray:  # make a sound like a voice
    """A buzzy, voice-like sound (12 harmonics) that follows a pitch curve given per sample."""
    phase = 2 * np.pi * np.cumsum(hz) / SR  # the position in the wave
    return (0.2 * sum(np.sin(k * phase) / k for k in range(1, 13))).astype(np.float32)  # add 12 tones together


def swing(seconds: float, centre: float, semitones: float, rate: float = 0.3) -> np.ndarray:  # make a pitch that goes up and down
    """A pitch curve going up and down by +-semitones around `centre`."""
    t = np.arange(int(seconds * SR)) / SR  # the time of each sample
    return centre * 2 ** (semitones * np.sin(2 * np.pi * rate * t) / 12)  # move around the middle pitch


@pytest.mark.parametrize("hz", [75, 110, 210, 380])  # repeat the test with each of these inputs
def test_tracker_finds_the_pitch_without_octave_errors(hz) -> None:  # test: tracker finds the pitch without octave errors
    _, f0 = track_pitch(voice(np.full(SR * 2, float(hz))))  # track a constant pitch
    assert np.mean(~np.isnan(f0)) > 0.95  # check that np.mean(~np.isnan(f0)) > 0.95
    assert np.nanmax(np.abs(12 * np.log2(f0 / hz))) < 0.2  # check that np.nanmax(np.abs(12 * np.log2(f0 / hz))) < 0.2


def test_noise_and_silence_have_no_pitch() -> None:  # test: noise and silence have no pitch
    noise = np.random.default_rng(0).normal(0, 0.1, SR * 5)  # random noise
    assert np.mean(~np.isnan(track_pitch(noise)[1])) < 0.05  # check that np.mean(~np.isnan(track_pitch(noise)[1])) < 0.05
    assert np.isnan(track_pitch(np.zeros(SR))[1]).all()  # check that np.isnan(track_pitch(np.zeros(SR))[1]).all()
    assert len(track_pitch(np.zeros(100))[1]) == 0  # check that len(track_pitch(np.zeros(100))[1]) equals 0


@pytest.mark.parametrize("centre", [100, 220])  # repeat the test with each of these inputs
def test_pitch_range_is_the_same_for_low_and_high_voices(centre) -> None:  # test: pitch range is the same for low and high voices
    words = [("word", i * 0.5, i * 0.5 + 0.5) for i in range(40)]  # 40 words
    values = {}  # collects the results
    for move in (0.5, 3.0, 6.0):  # small, middle and large movement
        m = measure_pitch(voice(swing(20, centre, move)), words)  # measure it
        values[m.value] = m.details["range_st"]  # save the range
        assert m.details["range_st"] == pytest.approx(2 * move * 0.951, abs=0.4)  # 10th-90th percentile of a sine
    assert list(values) == ["narrow", "typical", "wide"]  # check that list(values) equals ["narrow"


def test_rising_phrase_endings_are_counted() -> None:  # test: rising phrase endings are counted
    flat = np.full(int(1.6 * SR), 150.0)  # a constant pitch
    up = np.concatenate([flat, 150 * 2 ** (np.linspace(0, 5, int(0.4 * SR)) / 12)])  # one that rises at the end
    down = np.concatenate([flat, 150 * 2 ** (np.linspace(0, -5, int(0.4 * SR)) / 12)])  # one that falls at the end
    gap, parts, words, t = np.zeros(SR // 2, np.float32), [], [], 0.0  # a gap, and empty lists
    for curve in (up, down, down, up, down):  # five phrases, two of them rising
        parts += [voice(curve), gap]  # add the sound and a gap
        words.append(("word", t, t + 2.0))  # add the word
        t += 2.5  # go to the next phrase
    m = measure_pitch(np.concatenate(parts), words)  # measure all together
    assert (m.details["rising_endings"], m.details["phrases"]) == (2, 5)  # check that (m.details["rising_endings"]
    assert "2 of 5 phrases ended on a rising pitch" in m.note  # check that "2 of 5 phrases ended on a rising pitch" in m.note
    assert len(m.details["contour"]["semitones"]) == 120 and None in m.details["contour"]["semitones"]  # check that the result is as expected


def test_pitch_needs_enough_voice() -> None:  # test: pitch needs enough voice
    words = words_at(40)  # 40 words
    noise = np.random.default_rng(0).normal(0, 0.05, int(17 * SR)).astype(np.float32)  # only noise
    assert measure_pitch(noise, words).status == "not_available"  # check that measure_pitch(noise
    assert measure_pitch(voice(np.full(SR * 2, 150.0)), words_at(4)).status == "not_available"  # check that measure_pitch(voice(np.full(SR * 2
