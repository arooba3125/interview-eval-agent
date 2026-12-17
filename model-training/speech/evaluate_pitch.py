"""Accuracy of the pitch tracker (ie_models.vocal_analysis.pitch) against a larynx sensor.

Data: the FDA evaluation database (P. Bagshaw, Centre for Speech Technology Research, Edinburgh): 50
sentences read by a man and the same 50 by a woman, with the pitch measured at the larynx.
  http://www.cstr.ed.ac.uk/research/projects/fda/fda_eval.tar.gz   (17 MB)

Praat and librosa's pYIN are compared when installed (needed only here, not by the app):
  pip install soxr praat-parselmouth librosa
  python model-training/speech/evaluate_pitch.py <extracted folder> [--json results.json]

WINDOW_S and VOICED_MAX were chosen on the odd-numbered sentences, so only the even-numbered ones are
scored here (25 per speaker).

Measures, over frames every 10 ms:
  gross error   pitch off by more than 20%, among frames where both the sensor and the tracker have pitch
  median error  of the remaining frames, in cents (100 = one semitone)
  missed        frames with pitch at the larynx that the tracker left out
  spread error  difference in the pitch spread (the semitone value shown to the candidate), per sentence
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import argparse  # load tools to read command-line options
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import sys  # load Python system tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import soxr  # load soxr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "models"))  # let Python find our own model package
from ie_models.vocal_analysis.pitch import F0_MAX, F0_MIN, SAMPLE_RATE, track_pitch  # noqa: E402

SOURCE_RATE = 20_000  # the recordings have 20,000 samples per second


def load(stem: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:  # read one recording and its true pitch
    """(16 kHz audio, reference times, reference pitch with NaN at breaks)."""
    audio = np.fromfile(stem.with_suffix(".sig"), dtype=">i2").astype(np.float32) / 32768  # read the sound
    body = stem.with_suffix(".fx").read_bytes().split(b"\x0c", 1)[1].decode("ascii")  # read the pitch file after its heading
    points = [(np.nan, np.nan) if "=" in line else tuple(map(float, line.split())) for line in body.split("\n") if line.strip()]  # read time and pitch from each line
    times, hz = np.array(points).T  # split into two lists
    return soxr.resample(audio, SOURCE_RATE, SAMPLE_RATE), times / 1000, hz  # change the sound to 16,000 samples per second


def reference_at(times: np.ndarray, ref_t: np.ndarray, ref_hz: np.ndarray) -> np.ndarray:  # the true pitch at given times
    """Larynx pitch at the given times: interpolated inside a contour, NaN in its breaks."""
    out = np.full(len(times), np.nan)  # starts empty
    breaks = np.flatnonzero(np.isnan(ref_t))  # where the voice stops
    for seg in np.split(np.arange(len(ref_t)), breaks):  # go through the voiced parts
        seg = seg[~np.isnan(ref_t[seg])]  # remove empty values
        if len(seg) >= 2:  # are there at least two points?
            inside = (times >= ref_t[seg[0]]) & (times <= ref_t[seg[-1]])  # the times inside this part
            out[inside] = np.interp(times[inside], ref_t[seg], ref_hz[seg])  # fill in the values between the points
    return out  # give back the result


def praat(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:  # the Praat program, for comparison
    import parselmouth  # load parselmouth

    pitch = parselmouth.Sound(audio.astype(np.float64), SAMPLE_RATE).to_pitch_ac(0.01, F0_MIN, pitch_ceiling=F0_MAX)  # its pitch result
    hz = pitch.selected_array["frequency"]  # the pitch values
    return pitch.xs(), np.where(hz > 0, hz, np.nan)  # times and pitch; empty where there is no voice


def pyin(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:  # the pYIN method, for comparison
    import librosa  # load librosa

    hz, _, _ = librosa.pyin(audio, fmin=F0_MIN, fmax=F0_MAX, sr=SAMPLE_RATE, hop_length=160, frame_length=1024)  # its pitch result
    return librosa.times_like(hz, sr=SAMPLE_RATE, hop_length=160), hz  # times and pitch


def spread(hz: np.ndarray) -> float:  # the pitch range
    st = 12 * np.log2(hz[~np.isnan(hz)])  # change to semitones
    return float(np.subtract(*np.percentile(st, [90, 10]))) if len(st) >= 20 else np.nan  # the range without extremes


def main() -> None:  # the main steps of this script
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)  # set up the options this script accepts
    ap.add_argument("data", type=Path)  # option: the data folder
    ap.add_argument("--json", type=Path)  # option: where to save
    args = ap.parse_args()  # read the options that were typed
    results = {}  # collects the results
    for name, tracker in {"ours": track_pitch, "praat": praat, "pyin": pyin}.items():  # our method and two others
        results[name] = {}  # its results
        for speaker, label in (("rl", "male"), ("sb", "female")):  # a man and a woman
            gross = both = missed = voiced = extra = unvoiced = 0  # the counts start at zero
            cents, spreads = [], []  # collects errors and ranges
            try:  # try the steps below and catch any error
                for sig in sorted((args.data / speaker).glob("*.sig")):  # go through the recordings
                    if int(sig.stem[2:]) % 2:  # is it an odd-numbered sentence?
                        continue  # used for tuning
                    audio, ref_t, ref_hz = load(sig.with_suffix(""))  # read it
                    t, hz = tracker(audio)  # find the pitch
                    ref = reference_at(t, ref_t, ref_hz)  # the true pitch at the same times
                    r, h = ~np.isnan(ref), ~np.isnan(hz)  # where each of them has a pitch
                    ratio = np.abs(hz[r & h] / ref[r & h] - 1)  # the relative error
                    gross, both = gross + int((ratio > 0.2).sum()), both + int((r & h).sum())  # count errors above 20%
                    missed, voiced = missed + int((r & ~h).sum()), voiced + int(r.sum())  # count missed voice
                    extra, unvoiced = extra + int((~r & h).sum()), unvoiced + int((~r).sum())  # count pitch where there is no voice
                    fine = ratio <= 0.2  # the small errors
                    cents.append(np.abs(1200 * np.log2(hz[r & h][fine] / ref[r & h][fine])))  # in cents (100 cents are one semitone)
                    spreads.append(abs(spread(hz) - spread(ref)))  # the difference in range
            except ImportError as exc:  # if this error happens: import
                print(f"{name}: skipped ({exc})")  # tell that this method is not installed
                break  # stop the loop
            results[name][label] = {  # the results
                "gross_error_pct": round(100 * gross / both, 2), "median_error_cents": round(float(np.median(np.concatenate(cents))), 1),  # large and usual errors
                "missed_pct": round(100 * missed / voiced, 1), "extra_pct": round(100 * extra / unvoiced, 1),  # missed and extra parts
                "spread_error_semitones_median": round(float(np.nanmedian(spreads)), 2),  # usual difference in range
                "spread_error_semitones_p90": round(float(np.nanpercentile(spreads, 90)), 2),  # large differences in range
            }  # end of results[name][label]
            print(name, label, results[name][label])  # print them
    if args.json:  # should it be saved?
        args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")  # save it


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
