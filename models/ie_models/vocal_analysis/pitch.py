"""Fundamental frequency (pitch) of speech, with numpy only.

YIN (de Cheveigne and Kawahara, 2002): the cumulative-mean-normalised difference of each frame has a dip
at the pitch period. Several dips are kept per frame and a Viterbi search picks the smoothest path through
them, which avoids most of the octave jumps that YIN makes when frames are treated one by one.

Checked against larynx-sensor recordings and other trackers in model-training/speech/evaluate_pitch.py;
results in docs/MODELS.md.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import numpy as np  # load NumPy, for fast maths on lists of numbers

SAMPLE_RATE = 16_000  # 16,000 sound samples per second
HOP_S = 0.010  # one value every 10 milliseconds
WINDOW_S = 0.025  # look at 25 milliseconds each time
F0_MIN, F0_MAX = 60.0, 420.0  # adult speech, low male voices to high female voices

CANDIDATES = 5  # keep the 5 best guesses
VOICED_MAX = 0.45  # normalised difference: 0 = perfectly periodic, about 1 = noise; tuned with WINDOW_S (see above)
JUMP_COST = 0.5  # per octave between neighbouring frames
LONG_PERIOD_COST = 0.03  # per octave: prefers the shorter of two equally good periods
SILENCE_DB = 35.0  # frames this far below the loud parts of the recording are not voiced
MIN_RUN = 4  # frames: shorter voiced stretches are usually noise
BATCH = 2000  # work on 2,000 frames at once


def _normalised_difference(frames: np.ndarray, window: int, lag_max: int) -> np.ndarray:  # how well the sound repeats after each delay
    """YIN's d'(lag) for lags 0..lag_max, one row per frame of window + lag_max samples."""
    size = 1 << int(np.ceil(np.log2(frames.shape[1] + window)))  # a size that is fast to calculate
    spectrum = np.fft.rfft(frames, size)  # turn the sound into frequencies
    head = np.fft.rfft(frames[:, :window], size)  # the same for the first part
    corr = np.fft.irfft(spectrum * np.conj(head), size)[:, : lag_max + 1]  # how similar the sound is to its delayed copy
    energy = np.concatenate([np.zeros((len(frames), 1)), np.cumsum(frames**2, axis=1)], axis=1)  # the sum of the strength so far
    shifted = energy[:, window : window + lag_max + 1] - energy[:, : lag_max + 1]  # the strength of the delayed copy
    diff = np.maximum(shifted[:, :1] + shifted - 2 * corr, 0.0)  # the difference between both
    lags = np.arange(1, lag_max + 1)  # all delays
    out = np.ones_like(diff)  # starts with 1 everywhere
    out[:, 1:] = diff[:, 1:] * lags / np.maximum(np.cumsum(diff[:, 1:], axis=1), 1e-12)  # divide by the average difference so far
    return out  # give back the result


def _candidates(d: np.ndarray, lag_min: int) -> tuple[np.ndarray, np.ndarray]:  # find the best delays of each frame
    """(period in samples, d') of the deepest dips of each frame, with the dip refined by a parabola."""
    mid, left, right = d[:, lag_min:-1], d[:, lag_min - 1 : -2], d[:, lag_min + 1 :]  # each value with its left and right neighbour
    dips = np.where((mid < left) & (mid <= right), mid, np.inf)  # keep only the low points
    idx = np.argsort(dips, axis=1)[:, :CANDIDATES]  # the deepest ones
    row = np.arange(len(d))[:, None]  # the row numbers
    depth, a, c = dips[row, idx], left[row, idx], right[row, idx]  # the low points with their neighbours
    with np.errstate(invalid="ignore", divide="ignore"):  # ignore division warnings
        shift = np.where(np.isfinite(depth), 0.5 * (a - c) / (a - 2 * depth + c), 0.0)  # find the exact low point between samples
    return idx + lag_min + np.clip(np.nan_to_num(shift), -0.5, 0.5), depth  # give back the delays and their depth


def _smoothest_path(octaves: np.ndarray, cost: np.ndarray) -> np.ndarray:  # choose one guess per frame so that the line is smooth
    """Viterbi: one candidate per frame, trading dip depth against jumps in pitch."""
    cost = np.where(np.isfinite(cost), cost, 10.0)  # replace missing guesses with a high cost
    total, back = cost[0], np.zeros(cost.shape, dtype=int)  # the cost so far and the way back
    for t in range(1, len(cost)):  # go through the frames
        step = total[None, :] + JUMP_COST * np.abs(octaves[t][:, None] - octaves[t - 1][None, :])  # add a cost for jumps
        back[t] = step.argmin(axis=1)  # remember the best frame before
        total = cost[t] + step[np.arange(step.shape[0]), back[t]]  # the new total cost
    path = np.empty(len(cost), dtype=int)  # the chosen guesses
    path[-1] = int(total.argmin())  # the best one at the end
    for t in range(len(cost) - 1, 0, -1):  # go backwards
        path[t - 1] = back[t, path[t]]  # follow the way back
    return path  # give back the choice


def track_pitch(audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:  # find the pitch of a recording
    """(times in s, pitch in Hz) every 10 ms for 16 kHz mono audio; NaN where the voice has no pitch."""
    audio = np.asarray(audio, dtype=np.float64)  # as exact numbers
    hop, window = int(HOP_S * SAMPLE_RATE), int(WINDOW_S * SAMPLE_RATE)  # step and window in samples
    lag_min, lag_max = int(SAMPLE_RATE / F0_MAX), int(np.ceil(SAMPLE_RATE / F0_MIN)) + 1  # the shortest and longest delay
    length = window + lag_max  # the samples needed for one frame
    if len(audio) < length:  # is the recording too short?
        return np.empty(0), np.empty(0)  # give back nothing
    starts = np.arange(0, len(audio) - length + 1, hop)  # where each frame starts
    periods, depths, power = [], [], []  # collects the results
    for i in range(0, len(starts), BATCH):  # go through the frames in groups
        frames = audio[starts[i : i + BATCH, None] + np.arange(length)]  # cut out the frames
        frames = frames - frames.mean(axis=1, keepdims=True)  # remove the constant part
        p, d = _candidates(_normalised_difference(frames, window, lag_max), lag_min)  # find the best delays
        periods.append(p), depths.append(d), power.append(np.mean(frames**2, axis=1))  # keep them and the strength
    period, depth = np.concatenate(periods), np.concatenate(depths)  # join all groups
    level = 10 * np.log10(np.concatenate(power) + 1e-12)  # the volume in decibels

    octaves = np.log2(period)  # pitch in octaves
    path = _smoothest_path(octaves, depth + LONG_PERIOD_COST * (octaves - np.log2(lag_min)))  # the smoothest line; shorter delays are slightly better
    row = np.arange(len(path))  # the row numbers
    voiced = (depth[row, path] < VOICED_MAX) & (level > np.percentile(level, 95) - SILENCE_DB)  # is it voice? clear repetition and loud enough
    f0 = np.where(voiced, SAMPLE_RATE / period[row, path], np.nan)  # the pitch in hertz, or empty

    edges = np.flatnonzero(np.diff(np.concatenate([[0], voiced.astype(int), [0]])))  # where the voiced parts start and end
    for a, b in zip(edges[::2], edges[1::2]):  # go through them
        if b - a < MIN_RUN:  # is it too short?
            f0[a:b] = np.nan  # remove it
    return (starts + length / 2) / SAMPLE_RATE, f0  # give back times and pitch
