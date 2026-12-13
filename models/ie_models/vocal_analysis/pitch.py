"""Fundamental frequency (pitch) of speech, with numpy only.

YIN (de Cheveigne and Kawahara, 2002): the cumulative-mean-normalised difference of each frame has a dip
at the pitch period. Several dips are kept per frame and a Viterbi search picks the smoothest path through
them, which avoids most of the octave jumps that YIN makes when frames are treated one by one.

Checked against larynx-sensor recordings and other trackers in model-training/speech/evaluate_pitch.py;
results in docs/MODELS.md.
"""
from __future__ import annotations

import numpy as np

SAMPLE_RATE = 16_000
HOP_S = 0.010
WINDOW_S = 0.025
F0_MIN, F0_MAX = 60.0, 420.0  # adult speech, low male voices to high female voices

CANDIDATES = 5
VOICED_MAX = 0.45  # normalised difference: 0 = perfectly periodic, about 1 = noise; tuned with WINDOW_S (see above)
JUMP_COST = 0.5  # per octave between neighbouring frames
LONG_PERIOD_COST = 0.03  # per octave: prefers the shorter of two equally good periods
SILENCE_DB = 35.0  # frames this far below the loud parts of the recording are not voiced
MIN_RUN = 4  # frames: shorter voiced stretches are usually noise
BATCH = 2000


def _normalised_difference(frames: np.ndarray, window: int, lag_max: int) -> np.ndarray:
    """YIN's d'(lag) for lags 0..lag_max, one row per frame of window + lag_max samples."""
    size = 1 << int(np.ceil(np.log2(frames.shape[1] + window)))
    spectrum = np.fft.rfft(frames, size)
    head = np.fft.rfft(frames[:, :window], size)
    corr = np.fft.irfft(spectrum * np.conj(head), size)[:, : lag_max + 1]
    energy = np.concatenate([np.zeros((len(frames), 1)), np.cumsum(frames**2, axis=1)], axis=1)
    shifted = energy[:, window : window + lag_max + 1] - energy[:, : lag_max + 1]
    diff = np.maximum(shifted[:, :1] + shifted - 2 * corr, 0.0)
    lags = np.arange(1, lag_max + 1)
    out = np.ones_like(diff)
    out[:, 1:] = diff[:, 1:] * lags / np.maximum(np.cumsum(diff[:, 1:], axis=1), 1e-12)
    return out


def _candidates(d: np.ndarray, lag_min: int) -> tuple[np.ndarray, np.ndarray]:
    """(period in samples, d') of the deepest dips of each frame, with the dip refined by a parabola."""
    mid, left, right = d[:, lag_min:-1], d[:, lag_min - 1 : -2], d[:, lag_min + 1 :]
    dips = np.where((mid < left) & (mid <= right), mid, np.inf)
    idx = np.argsort(dips, axis=1)[:, :CANDIDATES]
    row = np.arange(len(d))[:, None]
    depth, a, c = dips[row, idx], left[row, idx], right[row, idx]
    with np.errstate(invalid="ignore", divide="ignore"):
        shift = np.where(np.isfinite(depth), 0.5 * (a - c) / (a - 2 * depth + c), 0.0)
    return idx + lag_min + np.clip(np.nan_to_num(shift), -0.5, 0.5), depth


def _smoothest_path(octaves: np.ndarray, cost: np.ndarray) -> np.ndarray:
    """Viterbi: one candidate per frame, trading dip depth against jumps in pitch."""
    cost = np.where(np.isfinite(cost), cost, 10.0)
    total, back = cost[0], np.zeros(cost.shape, dtype=int)
    for t in range(1, len(cost)):
        step = total[None, :] + JUMP_COST * np.abs(octaves[t][:, None] - octaves[t - 1][None, :])
        back[t] = step.argmin(axis=1)
        total = cost[t] + step[np.arange(step.shape[0]), back[t]]
    path = np.empty(len(cost), dtype=int)
    path[-1] = int(total.argmin())
    for t in range(len(cost) - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    return path


def track_pitch(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(times in s, pitch in Hz) every 10 ms for 16 kHz mono audio; NaN where the voice has no pitch."""
    audio = np.asarray(audio, dtype=np.float64)
    hop, window = int(HOP_S * SAMPLE_RATE), int(WINDOW_S * SAMPLE_RATE)
    lag_min, lag_max = int(SAMPLE_RATE / F0_MAX), int(np.ceil(SAMPLE_RATE / F0_MIN)) + 1
    length = window + lag_max
    if len(audio) < length:
        return np.empty(0), np.empty(0)
    starts = np.arange(0, len(audio) - length + 1, hop)
    periods, depths, power = [], [], []
    for i in range(0, len(starts), BATCH):
        frames = audio[starts[i : i + BATCH, None] + np.arange(length)]
        frames = frames - frames.mean(axis=1, keepdims=True)
        p, d = _candidates(_normalised_difference(frames, window, lag_max), lag_min)
        periods.append(p), depths.append(d), power.append(np.mean(frames**2, axis=1))
    period, depth = np.concatenate(periods), np.concatenate(depths)
    level = 10 * np.log10(np.concatenate(power) + 1e-12)

    octaves = np.log2(period)
    path = _smoothest_path(octaves, depth + LONG_PERIOD_COST * (octaves - np.log2(lag_min)))
    row = np.arange(len(path))
    voiced = (depth[row, path] < VOICED_MAX) & (level > np.percentile(level, 95) - SILENCE_DB)
    f0 = np.where(voiced, SAMPLE_RATE / period[row, path], np.nan)

    edges = np.flatnonzero(np.diff(np.concatenate([[0], voiced.astype(int), [0]])))
    for a, b in zip(edges[::2], edges[1::2]):
        if b - a < MIN_RUN:
            f0[a:b] = np.nan
    return (starts + length / 2) / SAMPLE_RATE, f0
