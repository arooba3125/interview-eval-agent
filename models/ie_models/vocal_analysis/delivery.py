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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import re  # load regular expressions, to search for text patterns

import numpy as np  # load NumPy, for fast maths on lists of numbers

from ie_models.common.types import DeliveryMetric, DeliveryReport, Transcript  # load DeliveryMetric, DeliveryReport, Transcript from our own "types" file

from .pitch import HOP_S, track_pitch  # load HOP_S, track_pitch from our own "pitch" file

SAMPLE_RATE = 16_000  # 16,000 sound samples per second

MIN_WORDS = 10  # at least 10 words are needed
MIN_SPEAKING_S = 5.0  # at least 5 seconds of speech
MIN_MEAN_WORD_PROB = 0.5  # Whisper must be at least 50% sure
LONG_PAUSE_S = 3.0  # a long pause is 3 seconds or more
PACE_BAND_WPM = (120, 160)  # the comfortable speed in words per minute

# Hesitation sounds that carry no content. Words such as "like", "so", "well", "basically",
# "actually" and "right" are NOT counted: they are often meaningful, and counting them would
# overstate fillers. Whisper also tends to omit hesitations, so this count is a lower bound.
FILLER_WORDS = frozenset({"um", "umm", "uh", "uhh", "uhm", "er", "erm", "ah", "hmm", "hm", "mm", "mhm"})  # words counted as fillers
FILLER_PHRASES = (("you", "know"), ("i", "mean"))  # phrases counted as fillers

VOLUME_WINDOW_S = 0.25  # measure the volume in pieces of 0.25 seconds
VOLUME_CHANGE_DB = 6.0  # a change of 6 decibels counts
MIN_VOLUME_SPEECH_S = 6.0  # at least 6 seconds for the volume
SILENCE_DBFS = -60.0  # speech quieter than this is treated as no usable signal

MIN_VOICED_S = 4.0  # at least 4 seconds of voice for the pitch
PITCH_TRIM_ST = 10.0  # ignore values this far from the middle
PITCH_NARROW_ST = 3.0  # below this the pitch range is narrow
PITCH_WIDE_ST = 9.0  # above this the pitch range is wide
PHRASE_GAP_S = 0.3  # a gap this long ends a phrase
PHRASE_MIN_S = 1.0  # shortest phrase in seconds
ENDING_S = 0.3  # look at the last 0.3 seconds of a phrase
RISE_ST = 1.5  # a rise this large counts
MIN_PHRASES = 3  # at least 3 phrases are needed
CONTOUR_POINTS = 120  # number of points in the pitch chart

SIGNALS = ("speaking_pace", "long_pauses", "filler_words", "volume", "pitch")  # the names of the five measurements

_WORD_RE = re.compile(r"[a-z']+")  # finds the words in a text


def _not_available(signal: str, reason: str) -> DeliveryMetric:  # make a "not measured" result
    return DeliveryMetric(signal=signal, status="not_available", note=f"Could not calculate: {reason}")  # with the reason


def _tokens(text: str) -> list[str]:  # split a text into words
    return _WORD_RE.findall(text.lower())  # in small letters


def measure_pace(words: list[tuple[str, float, float]], speaking_s: float) -> DeliveryMetric:  # measure the speaking speed
    content = [w for w in words if _tokens(w[0]) and _tokens(w[0])[0] not in FILLER_WORDS]  # the words without fillers
    if len(content) < MIN_WORDS or speaking_s < MIN_SPEAKING_S:  # is there too little speech?
        return _not_available(  # say that it could not be measured
            "speaking_pace",  # the speaking speed
            f"needs at least {MIN_WORDS} recognised words over {MIN_SPEAKING_S:.0f} seconds of speech "  # what is needed
            f"(got {len(content)} words over {speaking_s:.1f} s).",  # what was found
        )  # end of the returned result
    wpm = round(len(content) / (speaking_s / 60))  # words divided by minutes
    lo, hi = PACE_BAND_WPM  # the comfortable range
    where = "within" if lo <= wpm <= hi else ("faster than" if wpm > hi else "slower than")  # inside it, faster or slower
    return DeliveryMetric(  # give back the result
        signal="speaking_pace",  # the speaking speed
        status="measured",  # it was measured
        value=wpm,  # the value
        unit="words/min",  # the unit
        note=f"About {wpm} words per minute ({len(content)} words over {speaking_s:.0f} s of speaking time), "  # the sentence for the user
        f"{where} the {lo} to {hi} range many listeners find easy to follow.",  # compared with the comfortable range
        details={"words": len(content), "speaking_s": round(speaking_s, 1)},  # the numbers behind it
    )  # end of the returned result


def measure_pauses(words: list[tuple[str, float, float]], speaking_s: float) -> DeliveryMetric:  # find long pauses
    if len(words) < 2 or speaking_s < MIN_SPEAKING_S:  # is there too little speech?
        return _not_available("long_pauses", "too little recognised speech to measure gaps between words.")  # say that it could not be measured
    gaps = [(a[2], b[1]) for a, b in zip(words, words[1:]) if b[1] - a[2] >= LONG_PAUSE_S]  # the gaps of 3 seconds or more
    longest = max((b[1] - a[2] for a, b in zip(words, words[1:])), default=0.0)  # the longest gap
    n = len(gaps)  # how many there are
    note = (  # the sentence for the user
        f"No gaps of {LONG_PAUSE_S:.0f} seconds or longer between words. Longest gap {longest:.1f} s."  # no long gaps
        if n == 0  # if there were none
        else f"{n} gap{'s' if n > 1 else ''} of {LONG_PAUSE_S:.0f} seconds or longer between words "  # the number of gaps
        f"(longest {longest:.1f} s). Pausing to think is normal."  # the longest one
    )  # end of note
    return DeliveryMetric(  # give back the result
        signal="long_pauses",  # the long pauses
        status="measured",  # it was measured
        value=n,  # the number
        unit=f"pauses of {LONG_PAUSE_S:.0f} s or more",  # the unit
        note=note,  # the sentence
        details={  # the numbers behind it
            "threshold_s": LONG_PAUSE_S,  # the limit
            "longest_s": round(longest, 1),  # the longest gap
            "pauses": [{"start_s": round(s, 1), "end_s": round(e, 1)} for s, e in gaps],  # the start and end of each pause
        },  # end of details
    )  # end of the returned result


def count_fillers(text: str) -> dict[str, int]:  # count fillers in a text
    tokens = _tokens(text)  # the words
    counts: dict[str, int] = {}  # the counts
    for t in tokens:  # go through the words
        if t in FILLER_WORDS:  # is it a filler?
            counts[t] = counts.get(t, 0) + 1  # count it
    for phrase in FILLER_PHRASES:  # go through the filler phrases
        n = sum(1 for i in range(len(tokens) - len(phrase) + 1) if tuple(tokens[i : i + len(phrase)]) == phrase)  # how often it appears
        if n:  # was it found?
            counts[" ".join(phrase)] = n  # save the number
    return counts  # give back the counts


def measure_fillers(transcript: Transcript, speaking_s: float, events: list | None = None) -> DeliveryMetric:  # measure the fillers
    """events: hesitation sounds detected in the audio (ie_models.vocal_analysis.fillers), or None
    to count them from the transcript only (Whisper often leaves them out, so that count is a lower bound)."""
    if len(transcript.words) < MIN_WORDS:  # is there too little speech?
        return _not_available("filler_words", f"needs at least {MIN_WORDS} recognised words.")  # say that it could not be measured
    if events is not None:  # did the filler model listen to the sound?
        return _fillers_from_audio(transcript, speaking_s, events)  # use its result
    counts = count_fillers(transcript.text)  # otherwise count them in the text
    total = sum(counts.values())  # the total
    per_min = round(total / (speaking_s / 60), 1) if speaking_s > 0 else None  # fillers per minute
    listed = ", ".join(f'"{k}" x{v}' for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))  # a list such as "um" x3
    note = (  # the sentence for the user
        "No listed filler words were recognised."  # none found
        if total == 0  # if the total is zero
        else f"{total} filler word{'s' if total > 1 else ''} recognised ({listed})"  # the number and the list
        + (f", about {per_min} per minute." if per_min is not None else ".")  # and how many per minute
    )  # end of note
    return DeliveryMetric(  # give back the result
        signal="filler_words",  # the filler words
        status="measured",  # it was measured
        value=total,  # the total
        unit="count",  # the unit
        note=note + " Counts only um, uh, er, ah, hmm, mm and similar, plus \"you know\" and \"I mean\".",  # say which words are counted
        details={"by_word": counts, "per_minute": per_min, "source": "transcript"},  # the numbers behind it
    )  # end of the returned result


def _fillers_from_audio(transcript: Transcript, speaking_s: float, events: list) -> DeliveryMetric:  # use the sounds found by the model
    """'uh' / 'um' from the audio model (with times); 'you know' / 'I mean' from the transcript."""
    counts: dict[str, int] = {}  # the counts
    for ev in events:  # go through the sounds
        counts[ev.kind] = counts.get(ev.kind, 0) + 1  # count "uh" and "um"
    phrases = {k: v for k, v in count_fillers(transcript.text).items() if " " in k}  # the filler phrases from the text
    counts.update(phrases)  # add them
    total = sum(counts.values())  # the total
    per_min = round(total / (speaking_s / 60), 1) if speaking_s > 0 else None  # fillers per minute
    listed = ", ".join(f'"{k}" x{v}' for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))  # a list such as "um" x3
    note = (  # the sentence for the user
        "No hesitation sounds or listed filler phrases detected."  # none found
        if total == 0  # if the total is zero
        else f"{total} filler{'s' if total > 1 else ''} detected ({listed})"  # the number and the list
        + (f", about {per_min} per minute." if per_min is not None else ".")  # and how many per minute
    )  # end of note
    return DeliveryMetric(  # give back the result
        signal="filler_words",  # the filler words
        status="measured",  # it was measured
        value=total,  # the total
        unit="count",  # the unit
        note=note + " \"Uh\" and \"um\" are detected from the audio; \"you know\" and \"I mean\" from the transcript.",  # say where each count comes from
        details={  # the numbers behind it
            "by_word": counts,  # the count of each filler
            "per_minute": per_min,  # fillers per minute
            "source": "audio_model",  # counted from the sound
            "events": [{"kind": e.kind, "start_s": e.start_s, "end_s": e.end_s} for e in events],  # the time of every filler
        },  # end of details
    )  # end of the returned result


def _window_db(audio: np.ndarray, words: list[tuple[str, float, float]]) -> list[tuple[float, float]]:  # the volume of small pieces
    """(time, dBFS) for each 250 ms window that lies inside a recognised word."""
    win = int(VOLUME_WINDOW_S * SAMPLE_RATE)  # samples in one piece
    out: list[tuple[float, float]] = []  # collects the results
    for _, start, end in words:  # go through the words
        a, b = int(start * SAMPLE_RATE), int(end * SAMPLE_RATE)  # start and end in samples
        for i in range(a, max(a, b - win) + 1, win):  # go through the pieces of the word
            chunk = audio[i : i + win]  # the sound of this piece
            if len(chunk) < win // 2:  # is it too short?
                continue  # skip to the next one
            rms = float(np.sqrt(np.mean(np.square(chunk, dtype=np.float64))))  # the average strength
            out.append((i / SAMPLE_RATE, 20 * np.log10(max(rms, 1e-9))))  # the time and the volume in decibels
    return out  # give back the result


def measure_volume(audio: np.ndarray, words: list[tuple[str, float, float]], speaking_s: float) -> DeliveryMetric:  # measure the change in volume
    if speaking_s < MIN_VOLUME_SPEECH_S or not words:  # is there too little speech?
        return _not_available(  # say that it could not be measured
            "volume", f"needs at least {MIN_VOLUME_SPEECH_S:.0f} seconds of recognised speech."  # what is needed
        )  # end of the returned result
    windows = _window_db(audio, words)  # the volume of all pieces
    if len(windows) < 9:  # are there too few?
        return _not_available("volume", "too few speech segments to compare.")  # say that it could not be measured
    levels = np.array([db for _, db in windows])  # only the volumes
    if float(np.median(levels)) < SILENCE_DBFS:  # is it too quiet?
        return _not_available("volume", "the speech signal is too quiet to measure reliably.")  # say that it could not be measured
    t0, t1 = words[0][1], words[-1][2]  # start and end of the speech
    third = (t1 - t0) / 3  # one third of the time
    first = [db for t, db in windows if t < t0 + third]  # the volumes in the first third
    last = [db for t, db in windows if t >= t1 - third]  # the volumes in the last third
    if len(first) < 3 or len(last) < 3:  # are there too few?
        return _not_available("volume", "not enough speech at the start and end of the answer to compare.")  # say that it could not be measured
    change = round(float(np.median(last) - np.median(first)), 1)  # the difference between end and start
    spread = round(float(np.percentile(levels, 90) - np.percentile(levels, 10)), 1)  # the general spread of the volume
    if change <= -VOLUME_CHANGE_DB:  # is it clearly quieter?
        value, note = "lower", f"Volume in the last third was about {abs(change):.0f} dB lower than in the first third."  # say so
    elif change >= VOLUME_CHANGE_DB:  # is it clearly louder?
        value, note = "higher", f"Volume in the last third was about {change:.0f} dB higher than in the first third."  # say so
    else:  # otherwise
        value, note = "steady", f"Volume stayed within {VOLUME_CHANGE_DB:.0f} dB from start to end (change {change:+.1f} dB)."  # it stayed about the same
    return DeliveryMetric(  # give back the result
        signal="volume",  # the volume
        status="measured",  # it was measured
        value=value,  # lower, higher or steady
        note=note + " Relative to your own start, not an absolute loudness.",  # the sentence for the user
        details={"change_db": change, "spread_db": spread, "threshold_db": VOLUME_CHANGE_DB},  # the numbers behind it
    )  # end of the returned result


def _phrases(words: list[tuple[str, float, float]]) -> list[tuple[float, float]]:  # split the speech into phrases
    """(start, end) of stretches of words without a gap of PHRASE_GAP_S."""
    out = [[words[0][1], words[0][2]]]  # start with the first word
    for _, start, end in words[1:]:  # go through the other words
        if start - out[-1][1] >= PHRASE_GAP_S:  # is there a gap before this word?
            out.append([start, end])  # start a new phrase
        else:  # otherwise
            out[-1][1] = max(out[-1][1], end)  # make the current phrase longer
    return [(a, b) for a, b in out if b - a >= PHRASE_MIN_S]  # keep only phrases that are long enough


def _ending_change(times: np.ndarray, semitones: np.ndarray) -> float | None:  # did the voice go up or down at the end?
    """Pitch change in semitones over the last ENDING_S of voice, or None when too little was voiced."""
    voiced = ~np.isnan(semitones)  # the moments with a pitch
    if not voiced.any():  # were there none?
        return None  # give back nothing
    tail = semitones[voiced & (times > times[voiced][-1] - ENDING_S)]  # the pitch in the last 0.3 seconds
    if len(tail) < 10:  # are there too few values?
        return None  # give back nothing
    n = max(3, len(tail) // 4)  # compare about a quarter at each end
    return float(np.median(tail[-n:]) - np.median(tail[:n]))  # the end minus the beginning


def measure_pitch(audio: np.ndarray, words: list[tuple[str, float, float]]) -> DeliveryMetric:  # measure how the voice goes up and down
    """How much the pitch moved and how phrases ended. Relative to the speaker's own voice only: the
    pitch itself (high or low) is not reported."""
    times, hz = track_pitch(audio)  # the pitch every 10 milliseconds
    spoken = np.zeros(len(times), dtype=bool)  # marks the moments inside words
    for _, start, end in words:  # go through the words
        spoken |= (times >= start) & (times <= end)  # mark their time
    hz = np.where(spoken, hz, np.nan)  # ignore the pitch outside words
    if np.count_nonzero(~np.isnan(hz)) * HOP_S < MIN_VOICED_S:  # is there too little clear voice?
        return _not_available("pitch", f"needs at least {MIN_VOICED_S:.0f} seconds of clear voice (usually about 10 seconds of talking).")  # say that it could not be measured
    semitones = 12 * np.log2(hz)  # change to semitones, the steps used in music
    semitones -= np.nanmedian(semitones)  # compare with the person's own middle pitch
    semitones[np.abs(semitones) > PITCH_TRIM_ST] = np.nan  # remove values that are too far away
    low, high = np.nanpercentile(semitones, [10, 90])  # the low and high end without extremes
    spread = round(float(high - low), 1)  # the range between them

    value = "narrow" if spread < PITCH_NARROW_ST else "wide" if spread >= PITCH_WIDE_ST else "typical"  # narrow, wide or typical
    compared = {  # the sentence part for each result
        "narrow": "less movement than most people have when they speak freely",  # for a narrow range
        "typical": "a typical amount of movement for someone speaking freely",  # for a typical range
        "wide": "more movement than most people have when they speak freely",  # for a wide range
    }[value]  # take the fitting one
    note = f"Your pitch moved over about {spread} semitones, {compared}."  # the sentence for the user

    changes = [c for a, b in _phrases(words)  # the change at the end of every phrase
               if (c := _ending_change(times[(times >= a) & (times <= b)], semitones[(times >= a) & (times <= b)])) is not None]  # only where it could be measured
    details: dict = {"range_st": spread, "narrow_below_st": PITCH_NARROW_ST, "wide_from_st": PITCH_WIDE_ST}  # the numbers behind it
    if len(changes) >= MIN_PHRASES:  # are there enough phrases?
        rising = sum(c >= RISE_ST for c in changes)  # count those that go up
        details |= {"phrases": len(changes), "rising_endings": rising}  # save both numbers
        note += f" {rising or 'None'} of {len(changes)} phrases ended on a rising pitch."  # add it to the sentence

    start, end = words[0][1], words[-1][2]  # start and end of the speech
    contour: list[float | None] = []  # the points of the pitch chart
    edges = np.linspace(start, end, CONTOUR_POINTS + 1)  # split the time into 120 parts
    for a, b in zip(edges, edges[1:]):  # go through the parts
        part = semitones[(times >= a) & (times < b)]  # the pitch in this part
        part = part[~np.isnan(part)]  # without empty values
        contour.append(round(float(np.median(part)), 1) if len(part) else None)  # the middle value, or nothing
    details["contour"] = {"start_s": round(start, 1), "end_s": round(end, 1), "semitones": contour}  # save the chart
    return DeliveryMetric(signal="pitch", status="measured", value=value, note=note, details=details)  # give back the result


def measure_delivery(audio: np.ndarray, transcript: Transcript, filler_events: list | None = None) -> DeliveryReport:  # do all five measurements
    """All five measurements; each is either measured or "not_available" with a reason.
    filler_events: from the audio filler model when it is installed (else fillers come from the transcript)."""
    words = [w for w in transcript.words if w[0].strip()]  # the words without empty ones
    if not words:  # was nothing said?
        reason = "no speech was recognised in the recording."  # the reason for the user
        return DeliveryReport(  # a report without values
            metrics=[_not_available(s, reason) for s in SIGNALS],  # for all five measurements
            speaking_s=0.0,  # copy the 0
        )  # end of the returned result
    speaking_s = max(0.0, words[-1][2] - words[0][1])  # the time from the first to the last word
    probs = transcript.word_probabilities  # how sure Whisper was about each word
    mean_prob = float(np.mean(probs)) if probs else 1.0  # the average
    if mean_prob < MIN_MEAN_WORD_PROB:  # was it too unsure?
        reason = f"the speech recogniser was unsure of the words (mean word confidence {mean_prob:.0%})."  # the reason for the user
        text_metrics = [_not_available(s, reason) for s in ("speaking_pace", "long_pauses", "filler_words")]  # do not measure what depends on the words
    else:  # otherwise
        text_metrics = [  # measure what depends on the words
            measure_pace(words, speaking_s),  # the speaking speed
            measure_pauses(words, speaking_s),  # the long pauses
            measure_fillers(transcript, speaking_s, filler_events),  # the fillers
        ]  # end of text_metrics
    return DeliveryReport(  # give back the report
        metrics=[*text_metrics, measure_volume(audio, words, speaking_s), measure_pitch(audio, words)],  # add volume and pitch, which use the sound
        speaking_s=round(speaking_s, 1),  # the rounded speaking time
        mean_word_confidence=round(mean_prob, 3),  # how sure Whisper was
    )  # end of the returned result
