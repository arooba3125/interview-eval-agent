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
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soxr

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "models"))
from ie_models.vocal_analysis.pitch import F0_MAX, F0_MIN, SAMPLE_RATE, track_pitch  # noqa: E402

SOURCE_RATE = 20_000


def load(stem: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(16 kHz audio, reference times, reference pitch with NaN at breaks)."""
    audio = np.fromfile(stem.with_suffix(".sig"), dtype=">i2").astype(np.float32) / 32768
    body = stem.with_suffix(".fx").read_bytes().split(b"\x0c", 1)[1].decode("ascii")
    points = [(np.nan, np.nan) if "=" in line else tuple(map(float, line.split())) for line in body.split("\n") if line.strip()]
    times, hz = np.array(points).T
    return soxr.resample(audio, SOURCE_RATE, SAMPLE_RATE), times / 1000, hz


def reference_at(times: np.ndarray, ref_t: np.ndarray, ref_hz: np.ndarray) -> np.ndarray:
    """Larynx pitch at the given times: interpolated inside a contour, NaN in its breaks."""
    out = np.full(len(times), np.nan)
    breaks = np.flatnonzero(np.isnan(ref_t))
    for seg in np.split(np.arange(len(ref_t)), breaks):
        seg = seg[~np.isnan(ref_t[seg])]
        if len(seg) >= 2:
            inside = (times >= ref_t[seg[0]]) & (times <= ref_t[seg[-1]])
            out[inside] = np.interp(times[inside], ref_t[seg], ref_hz[seg])
    return out


def praat(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import parselmouth

    pitch = parselmouth.Sound(audio.astype(np.float64), SAMPLE_RATE).to_pitch_ac(0.01, F0_MIN, pitch_ceiling=F0_MAX)
    hz = pitch.selected_array["frequency"]
    return pitch.xs(), np.where(hz > 0, hz, np.nan)


def pyin(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import librosa

    hz, _, _ = librosa.pyin(audio, fmin=F0_MIN, fmax=F0_MAX, sr=SAMPLE_RATE, hop_length=160, frame_length=1024)
    return librosa.times_like(hz, sr=SAMPLE_RATE, hop_length=160), hz


def spread(hz: np.ndarray) -> float:
    st = 12 * np.log2(hz[~np.isnan(hz)])
    return float(np.subtract(*np.percentile(st, [90, 10]))) if len(st) >= 20 else np.nan


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data", type=Path)
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    results = {}
    for name, tracker in {"ours": track_pitch, "praat": praat, "pyin": pyin}.items():
        results[name] = {}
        for speaker, label in (("rl", "male"), ("sb", "female")):
            gross = both = missed = voiced = extra = unvoiced = 0
            cents, spreads = [], []
            try:
                for sig in sorted((args.data / speaker).glob("*.sig")):
                    if int(sig.stem[2:]) % 2:
                        continue  # used for tuning
                    audio, ref_t, ref_hz = load(sig.with_suffix(""))
                    t, hz = tracker(audio)
                    ref = reference_at(t, ref_t, ref_hz)
                    r, h = ~np.isnan(ref), ~np.isnan(hz)
                    ratio = np.abs(hz[r & h] / ref[r & h] - 1)
                    gross, both = gross + int((ratio > 0.2).sum()), both + int((r & h).sum())
                    missed, voiced = missed + int((r & ~h).sum()), voiced + int(r.sum())
                    extra, unvoiced = extra + int((~r & h).sum()), unvoiced + int((~r).sum())
                    fine = ratio <= 0.2
                    cents.append(np.abs(1200 * np.log2(hz[r & h][fine] / ref[r & h][fine])))
                    spreads.append(abs(spread(hz) - spread(ref)))
            except ImportError as exc:
                print(f"{name}: skipped ({exc})")
                break
            results[name][label] = {
                "gross_error_pct": round(100 * gross / both, 2), "median_error_cents": round(float(np.median(np.concatenate(cents))), 1),
                "missed_pct": round(100 * missed / voiced, 1), "extra_pct": round(100 * extra / unvoiced, 1),
                "spread_error_semitones_median": round(float(np.nanmedian(spreads)), 2),
                "spread_error_semitones_p90": round(float(np.nanpercentile(spreads, 90)), 2),
            }
            print(name, label, results[name][label])
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
