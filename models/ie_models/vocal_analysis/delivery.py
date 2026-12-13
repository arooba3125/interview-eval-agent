"""Delivery measurements from one recorded answer: pace, long pauses, filler words, volume change, pitch.

Inputs are the decoded audio (16 kHz mono float32) and the Whisper transcript with word
timestamps from speech_to_text. Every value is an observable measurement of how the answer was
delivered. None of them indicates confidence, anxiety, honesty, passion or job suitability.

When the input is too short or the recogniser was unsure, a measurement is returned with
status "not_available" and a reason, never an estimated or made-up value.

Thresholds (also documented in docs/MODELS.md):
  - Speaking time = first word start to last word end (leading/trailing silence excluded).
  - Pace needs >= MIN_WORDS words over >= MIN_SPEAKING_S seconds; reference band 120-160 wpm,
    a range commonly cited as comfortable for listeners (not a rule: styles vary).
  - A long pause is a gap of >= LONG_PAUSE_S seconds between two recognised words.
  - Fillers: "uh" / "um" from the audio filler model (fillers.py) when installed, else from the
    transcript (FILLER_WORDS); "you know" / "I mean" always from the transcript (FILLER_PHRASES).
  - Volume: loudness (RMS, dBFS) of 250 ms windows inside recognised words; the median of the
    last third of speaking time is compared with the first third. A change of >= VOLUME_CHANGE_DB
    (about half / double the amplitude) is reported as "lower" / "higher", otherwise "steady".
  - Pitch: semitones between the 10th and 90th percentile of the pitch inside recognised words, so high
    and low voices compare fairly. Frames more than PITCH_TRIM_ST from the median are left out: they are
    mostly tracking errors or other voices. Answer-length samples of 16 people speaking freely in
    meetings (AMI corpus) were mostly 3.5 to 7 semitones; below PITCH_NARROW_ST is called "narrow", from
    PITCH_WIDE_ST "wide". The limits sit outside that range because single answers vary.
  - Phrase endings: a phrase ends at a gap of >= PHRASE_GAP_S between words; it ends "rising" when the
    pitch climbs by >= RISE_ST over its last 0.3 s. An observation only: many accents and lists rise.
  - Transcript-based measurements are withheld when the mean word confidence is below
    MIN_MEAN_WORD_PROB (the recogniser was unsure, e.g. noise or mumbling).
"""
from __future__ import annotations

import re

import numpy as np

from ie_models.common.types import DeliveryMetric, DeliveryReport, Transcript

from .pitch import HOP_S, track_pitch

SAMPLE_RATE = 16_000

MIN_WORDS = 10
MIN_SPEAKING_S = 5.0
MIN_MEAN_WORD_PROB = 0.5
LONG_PAUSE_S = 3.0
PACE_BAND_WPM = (120, 160)

# Hesitation sounds that carry no content. Words such as "like", "so", "well", "basically",
# "actually" and "right" are NOT counted: they are often meaningful, and counting them would
# overstate fillers. Whisper also tends to omit hesitations, so this count is a lower bound.
FILLER_WORDS = frozenset({"um", "umm", "uh", "uhh", "uhm", "er", "erm", "ah", "hmm", "hm", "mm", "mhm"})
FILLER_PHRASES = (("you", "know"), ("i", "mean"))

VOLUME_WINDOW_S = 0.25
VOLUME_CHANGE_DB = 6.0
MIN_VOLUME_SPEECH_S = 6.0
SILENCE_DBFS = -60.0  # speech quieter than this is treated as no usable signal

MIN_VOICED_S = 4.0
PITCH_TRIM_ST = 10.0
PITCH_NARROW_ST = 3.0
PITCH_WIDE_ST = 9.0
PHRASE_GAP_S = 0.3
PHRASE_MIN_S = 1.0
ENDING_S = 0.3
RISE_ST = 1.5
MIN_PHRASES = 3
CONTOUR_POINTS = 120

SIGNALS = ("speaking_pace", "long_pauses", "filler_words", "volume", "pitch")

_WORD_RE = re.compile(r"[a-z']+")


def _not_available(signal: str, reason: str) -> DeliveryMetric:
    return DeliveryMetric(signal=signal, status="not_available", note=f"Could not calculate: {reason}")


def _tokens(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def measure_pace(words: list[tuple[str, float, float]], speaking_s: float) -> DeliveryMetric:
    content = [w for w in words if _tokens(w[0]) and _tokens(w[0])[0] not in FILLER_WORDS]
    if len(content) < MIN_WORDS or speaking_s < MIN_SPEAKING_S:
        return _not_available(
            "speaking_pace",
            f"needs at least {MIN_WORDS} recognised words over {MIN_SPEAKING_S:.0f} seconds of speech "
            f"(got {len(content)} words over {speaking_s:.1f} s).",
        )
    wpm = round(len(content) / (speaking_s / 60))
    lo, hi = PACE_BAND_WPM
    where = "within" if lo <= wpm <= hi else ("faster than" if wpm > hi else "slower than")
    return DeliveryMetric(
        signal="speaking_pace",
        status="measured",
        value=wpm,
        unit="words/min",
        note=f"About {wpm} words per minute ({len(content)} words over {speaking_s:.0f} s of speaking time), "
        f"{where} the {lo} to {hi} range many listeners find easy to follow.",
        details={"words": len(content), "speaking_s": round(speaking_s, 1)},
    )


def measure_pauses(words: list[tuple[str, float, float]], speaking_s: float) -> DeliveryMetric:
    if len(words) < 2 or speaking_s < MIN_SPEAKING_S:
        return _not_available("long_pauses", "too little recognised speech to measure gaps between words.")
    gaps = [(a[2], b[1]) for a, b in zip(words, words[1:]) if b[1] - a[2] >= LONG_PAUSE_S]
    longest = max((b[1] - a[2] for a, b in zip(words, words[1:])), default=0.0)
    n = len(gaps)
    note = (
        f"No gaps of {LONG_PAUSE_S:.0f} seconds or longer between words. Longest gap {longest:.1f} s."
        if n == 0
        else f"{n} gap{'s' if n > 1 else ''} of {LONG_PAUSE_S:.0f} seconds or longer between words "
        f"(longest {longest:.1f} s). Pausing to think is normal."
    )
    return DeliveryMetric(
        signal="long_pauses",
        status="measured",
        value=n,
        unit=f"pauses of {LONG_PAUSE_S:.0f} s or more",
        note=note,
        details={
            "threshold_s": LONG_PAUSE_S,
            "longest_s": round(longest, 1),
            "pauses": [{"start_s": round(s, 1), "end_s": round(e, 1)} for s, e in gaps],
        },
    )


def count_fillers(text: str) -> dict[str, int]:
    tokens = _tokens(text)
    counts: dict[str, int] = {}
    for t in tokens:
        if t in FILLER_WORDS:
            counts[t] = counts.get(t, 0) + 1
    for phrase in FILLER_PHRASES:
        n = sum(1 for i in range(len(tokens) - len(phrase) + 1) if tuple(tokens[i : i + len(phrase)]) == phrase)
        if n:
            counts[" ".join(phrase)] = n
    return counts


def measure_fillers(transcript: Transcript, speaking_s: float, events: list | None = None) -> DeliveryMetric:
    """events: hesitation sounds detected in the audio (ie_models.vocal_analysis.fillers), or None
    to count them from the transcript only (Whisper often leaves them out, so that count is a lower bound)."""
    if len(transcript.words) < MIN_WORDS:
        return _not_available("filler_words", f"needs at least {MIN_WORDS} recognised words.")
    if events is not None:
        return _fillers_from_audio(transcript, speaking_s, events)
    counts = count_fillers(transcript.text)
    total = sum(counts.values())
    per_min = round(total / (speaking_s / 60), 1) if speaking_s > 0 else None
    listed = ", ".join(f'"{k}" x{v}' for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
    note = (
        "No listed filler words were recognised."
        if total == 0
        else f"{total} filler word{'s' if total > 1 else ''} recognised ({listed})"
        + (f", about {per_min} per minute." if per_min is not None else ".")
    )
    return DeliveryMetric(
        signal="filler_words",
        status="measured",
        value=total,
        unit="count",
        note=note + " Counts only um, uh, er, ah, hmm, mm and similar, plus \"you know\" and \"I mean\".",
        details={"by_word": counts, "per_minute": per_min, "source": "transcript"},
    )


def _fillers_from_audio(transcript: Transcript, speaking_s: float, events: list) -> DeliveryMetric:
    """'uh' / 'um' from the audio model (with times); 'you know' / 'I mean' from the transcript."""
    counts: dict[str, int] = {}
    for ev in events:
        counts[ev.kind] = counts.get(ev.kind, 0) + 1
    phrases = {k: v for k, v in count_fillers(transcript.text).items() if " " in k}
    counts.update(phrases)
    total = sum(counts.values())
    per_min = round(total / (speaking_s / 60), 1) if speaking_s > 0 else None
    listed = ", ".join(f'"{k}" x{v}' for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
    note = (
        "No hesitation sounds or listed filler phrases detected."
        if total == 0
        else f"{total} filler{'s' if total > 1 else ''} detected ({listed})"
        + (f", about {per_min} per minute." if per_min is not None else ".")
    )
    return DeliveryMetric(
        signal="filler_words",
        status="measured",
        value=total,
        unit="count",
        note=note + " \"Uh\" and \"um\" are detected from the audio; \"you know\" and \"I mean\" from the transcript.",
        details={
            "by_word": counts,
            "per_minute": per_min,
            "source": "audio_model",
            "events": [{"kind": e.kind, "start_s": e.start_s, "end_s": e.end_s} for e in events],
        },
    )


def _window_db(audio: np.ndarray, words: list[tuple[str, float, float]]) -> list[tuple[float, float]]:
    """(time, dBFS) for each 250 ms window that lies inside a recognised word."""
    win = int(VOLUME_WINDOW_S * SAMPLE_RATE)
    out: list[tuple[float, float]] = []
    for _, start, end in words:
        a, b = int(start * SAMPLE_RATE), int(end * SAMPLE_RATE)
        for i in range(a, max(a, b - win) + 1, win):
            chunk = audio[i : i + win]
            if len(chunk) < win // 2:
                continue
            rms = float(np.sqrt(np.mean(np.square(chunk, dtype=np.float64))))
            out.append((i / SAMPLE_RATE, 20 * np.log10(max(rms, 1e-9))))
    return out


def measure_volume(audio: np.ndarray, words: list[tuple[str, float, float]], speaking_s: float) -> DeliveryMetric:
    if speaking_s < MIN_VOLUME_SPEECH_S or not words:
        return _not_available(
            "volume", f"needs at least {MIN_VOLUME_SPEECH_S:.0f} seconds of recognised speech."
        )
    windows = _window_db(audio, words)
    if len(windows) < 9:
        return _not_available("volume", "too few speech segments to compare.")
    levels = np.array([db for _, db in windows])
    if float(np.median(levels)) < SILENCE_DBFS:
        return _not_available("volume", "the speech signal is too quiet to measure reliably.")
    t0, t1 = words[0][1], words[-1][2]
    third = (t1 - t0) / 3
    first = [db for t, db in windows if t < t0 + third]
    last = [db for t, db in windows if t >= t1 - third]
    if len(first) < 3 or len(last) < 3:
        return _not_available("volume", "not enough speech at the start and end of the answer to compare.")
    change = round(float(np.median(last) - np.median(first)), 1)
    spread = round(float(np.percentile(levels, 90) - np.percentile(levels, 10)), 1)
    if change <= -VOLUME_CHANGE_DB:
        value, note = "lower", f"Volume in the last third was about {abs(change):.0f} dB lower than in the first third."
    elif change >= VOLUME_CHANGE_DB:
        value, note = "higher", f"Volume in the last third was about {change:.0f} dB higher than in the first third."
    else:
        value, note = "steady", f"Volume stayed within {VOLUME_CHANGE_DB:.0f} dB from start to end (change {change:+.1f} dB)."
    return DeliveryMetric(
        signal="volume",
        status="measured",
        value=value,
        note=note + " Relative to your own start, not an absolute loudness.",
        details={"change_db": change, "spread_db": spread, "threshold_db": VOLUME_CHANGE_DB},
    )


def _phrases(words: list[tuple[str, float, float]]) -> list[tuple[float, float]]:
    """(start, end) of stretches of words without a gap of PHRASE_GAP_S."""
    out = [[words[0][1], words[0][2]]]
    for _, start, end in words[1:]:
        if start - out[-1][1] >= PHRASE_GAP_S:
            out.append([start, end])
        else:
            out[-1][1] = max(out[-1][1], end)
    return [(a, b) for a, b in out if b - a >= PHRASE_MIN_S]


def _ending_change(times: np.ndarray, semitones: np.ndarray) -> float | None:
    """Pitch change in semitones over the last ENDING_S of voice, or None when too little was voiced."""
    voiced = ~np.isnan(semitones)
    if not voiced.any():
        return None
    tail = semitones[voiced & (times > times[voiced][-1] - ENDING_S)]
    if len(tail) < 10:
        return None
    n = max(3, len(tail) // 4)
    return float(np.median(tail[-n:]) - np.median(tail[:n]))


def measure_pitch(audio: np.ndarray, words: list[tuple[str, float, float]]) -> DeliveryMetric:
    """How much the pitch moved and how phrases ended. Relative to the speaker's own voice only: the
    pitch itself (high or low) is not reported."""
    times, hz = track_pitch(audio)
    spoken = np.zeros(len(times), dtype=bool)
    for _, start, end in words:
        spoken |= (times >= start) & (times <= end)
    hz = np.where(spoken, hz, np.nan)
    if np.count_nonzero(~np.isnan(hz)) * HOP_S < MIN_VOICED_S:
        return _not_available("pitch", f"needs at least {MIN_VOICED_S:.0f} seconds of clear voice (usually about 10 seconds of talking).")
    semitones = 12 * np.log2(hz)
    semitones -= np.nanmedian(semitones)
    semitones[np.abs(semitones) > PITCH_TRIM_ST] = np.nan
    low, high = np.nanpercentile(semitones, [10, 90])
    spread = round(float(high - low), 1)

    value = "narrow" if spread < PITCH_NARROW_ST else "wide" if spread >= PITCH_WIDE_ST else "typical"
    compared = {
        "narrow": "less movement than most people have when they speak freely",
        "typical": "a typical amount of movement for someone speaking freely",
        "wide": "more movement than most people have when they speak freely",
    }[value]
    note = f"Your pitch moved over about {spread} semitones, {compared}."

    changes = [c for a, b in _phrases(words)
               if (c := _ending_change(times[(times >= a) & (times <= b)], semitones[(times >= a) & (times <= b)])) is not None]
    details: dict = {"range_st": spread, "narrow_below_st": PITCH_NARROW_ST, "wide_from_st": PITCH_WIDE_ST}
    if len(changes) >= MIN_PHRASES:
        rising = sum(c >= RISE_ST for c in changes)
        details |= {"phrases": len(changes), "rising_endings": rising}
        note += f" {rising or 'None'} of {len(changes)} phrases ended on a rising pitch."

    start, end = words[0][1], words[-1][2]
    contour: list[float | None] = []
    edges = np.linspace(start, end, CONTOUR_POINTS + 1)
    for a, b in zip(edges, edges[1:]):
        part = semitones[(times >= a) & (times < b)]
        part = part[~np.isnan(part)]
        contour.append(round(float(np.median(part)), 1) if len(part) else None)
    details["contour"] = {"start_s": round(start, 1), "end_s": round(end, 1), "semitones": contour}
    return DeliveryMetric(signal="pitch", status="measured", value=value, note=note, details=details)


def measure_delivery(audio: np.ndarray, transcript: Transcript, filler_events: list | None = None) -> DeliveryReport:
    """All five measurements; each is either measured or "not_available" with a reason.
    filler_events: from the audio filler model when it is installed (else fillers come from the transcript)."""
    words = [w for w in transcript.words if w[0].strip()]
    if not words:
        reason = "no speech was recognised in the recording."
        return DeliveryReport(
            metrics=[_not_available(s, reason) for s in SIGNALS],
            speaking_s=0.0,
        )
    speaking_s = max(0.0, words[-1][2] - words[0][1])
    probs = transcript.word_probabilities
    mean_prob = float(np.mean(probs)) if probs else 1.0
    if mean_prob < MIN_MEAN_WORD_PROB:
        reason = f"the speech recogniser was unsure of the words (mean word confidence {mean_prob:.0%})."
        text_metrics = [_not_available(s, reason) for s in ("speaking_pace", "long_pauses", "filler_words")]
    else:
        text_metrics = [
            measure_pace(words, speaking_s),
            measure_pauses(words, speaking_s),
            measure_fillers(transcript, speaking_s, filler_events),
        ]
    return DeliveryReport(
        metrics=[*text_metrics, measure_volume(audio, words, speaking_s), measure_pitch(audio, words)],
        speaking_s=round(speaking_s, 1),
        mean_word_confidence=round(mean_prob, 3),
    )
