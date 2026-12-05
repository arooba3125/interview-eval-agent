"""Hesitation-sound detection ("uh", "um") from the audio with a fine-tuned WavLM model.

Whisper is trained to write clean text, so it often leaves out "uh" and "um", and a filler count
taken from the transcript is too low. This module listens to the audio itself.

Model: WavLM-base-plus (a self-supervised speech Transformer, 95M parameters) with a frame
classifier, fine-tuned on PodcastFillers (model-training/fillers/finetune_fillers_wavlm.ipynb).
For every 20 ms frame it outputs P(none), P(uh), P(um). The post-processing below turns those
frame probabilities into events: median smoothing, a threshold on P(uh) + P(um), merging
of short gaps and removal of very short events. All of its settings are tuned on validation
episodes and stored in the model folder (filler_config.json).

Inference only, on the CPU. The model is never downloaded at run time.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
LABELS = ("none", "uh", "um")
FRAME_S = 0.02  # WavLM outputs one frame every 320 samples
FRAME_OFFSET_S = 0.0125  # centre of the first frame's 400-sample receptive field
CONFIG_NAME = "filler_config.json"
DEFAULT_POSTPROCESS = {"threshold": 0.5, "median_frames": 5, "min_duration_s": 0.06, "merge_gap_s": 0.1}


class FillerModelError(RuntimeError):
    """The filler model folder is missing or could not be loaded."""


@dataclass
class FillerEvent:
    kind: str  # "uh" | "um"
    start_s: float
    end_s: float
    probability: float  # highest smoothed P(uh) + P(um) inside the event


def frame_times(n_frames: int) -> np.ndarray:
    return FRAME_OFFSET_S + FRAME_S * np.arange(n_frames)


def median_smooth(x: np.ndarray, k: int) -> np.ndarray:
    """Running median over k frames (k odd); the ends use the nearest values."""
    if k <= 1 or len(x) == 0:
        return x.astype(np.float32)
    pad = k // 2
    padded = np.pad(x, pad, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, k), axis=1).astype(np.float32)


def frames_to_events(probs: np.ndarray, threshold: float = 0.5, median_frames: int = 5,
                     min_duration_s: float = 0.06, merge_gap_s: float = 0.1) -> list[FillerEvent]:
    """probs: (frames, 3) with columns (none, uh, um). Returns filler events in time order."""
    if len(probs) == 0:
        return []
    filler = median_smooth(probs[:, 1] + probs[:, 2], median_frames)
    active = filler >= threshold
    # contiguous runs of active frames
    edges = np.flatnonzero(np.diff(np.concatenate(([0], active.astype(np.int8), [0]))))
    runs = [[int(a), int(b)] for a, b in zip(edges[::2], edges[1::2])]  # [start, end) frame indices
    merged: list[list[int]] = []
    for a, b in runs:
        if merged and (a - merged[-1][1]) * FRAME_S < merge_gap_s:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    times = frame_times(len(probs))
    events = []
    for a, b in merged:
        start, end = times[a] - FRAME_S / 2, times[b - 1] + FRAME_S / 2
        if end - start < min_duration_s:
            continue
        kind = "uh" if probs[a:b, 1].mean() >= probs[a:b, 2].mean() else "um"
        events.append(FillerEvent(kind, round(float(start), 2), round(float(end), 2), round(float(filler[a:b].max()), 3)))
    return events


class FillerDetector:
    def __init__(self, model_dir: str | Path, chunk_s: float = 20.0, context_s: float = 2.0):
        import torch
        from transformers import AutoFeatureExtractor, WavLMForAudioFrameClassification

        self.model_dir = Path(model_dir)
        if not (self.model_dir / "model.safetensors").is_file():
            raise FillerModelError(f"Filler model not found in {self.model_dir}. See docs/TRAINING.md (filler model).")
        try:
            self.model = WavLMForAudioFrameClassification.from_pretrained(
                self.model_dir, local_files_only=True, dtype=torch.float32).eval()
            self.extractor = AutoFeatureExtractor.from_pretrained(self.model_dir, local_files_only=True)
        except Exception as exc:  # noqa: BLE001
            raise FillerModelError(f"Could not load the filler model from {self.model_dir}: {exc}") from exc
        bad = [n for n, p in self.model.named_parameters() if not torch.isfinite(p).all()]
        if bad:  # e.g. a checkpoint whose weights overflowed in float16: it would output NaN and report no fillers
            raise FillerModelError(f"The filler model in {self.model_dir} has non-finite weights ({', '.join(bad[:3])}).")
        cfg_path = self.model_dir / CONFIG_NAME
        cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
        self.postprocess = {**DEFAULT_POSTPROCESS, **cfg.get("postprocess", {})}
        self.chunk_s, self.context_s = chunk_s, context_s
        self._torch = torch
        self._lock = threading.Lock()  # one inference at a time: the CPU is shared with Whisper

    def _normalise(self, x: np.ndarray) -> np.ndarray:
        if getattr(self.extractor, "do_normalize", False):
            return (x - x.mean()) / np.sqrt(x.var() + 1e-7)
        return x

    def frame_probs(self, audio: np.ndarray) -> np.ndarray:
        """(frames, 3) probabilities at 50 frames per second for 16 kHz mono float32 audio.
        Long audio is processed in chunks with context on both sides; only each chunk's centre is kept."""
        torch = self._torch
        n_frames = (len(audio) - 400) // 320 + 1 if len(audio) >= 400 else 0  # WavLM's frame count
        out = np.zeros((n_frames, 3), dtype=np.float32)
        out[:, 0] = 1.0
        if n_frames == 0:
            return out
        dur = len(audio) / SAMPLE_RATE
        with self._lock, torch.inference_mode():
            start = 0.0
            while start < dur:
                a = max(0.0, start - self.context_s)
                b = min(dur, start + self.chunk_s + self.context_s)
                x = audio[int(a * SAMPLE_RATE): int(b * SAMPLE_RATE)].astype(np.float32)
                if len(x) >= 400:
                    logits = self.model(torch.from_numpy(self._normalise(x))[None]).logits[0]
                    p = logits.float().softmax(-1).numpy()
                    t = a + frame_times(len(p))
                    keep = (t >= start) & (t < start + self.chunk_s)
                    idx = np.round((t[keep] - FRAME_OFFSET_S) / FRAME_S).astype(int)
                    ok = (idx >= 0) & (idx < n_frames)
                    out[idx[ok]] = p[keep][ok]
                start += self.chunk_s
        return out

    def detect(self, audio: np.ndarray) -> list[FillerEvent]:
        return frames_to_events(self.frame_probs(audio), **self.postprocess)


_load_lock = threading.Lock()


@lru_cache(maxsize=2)
def _detector(path: str) -> FillerDetector:
    return FillerDetector(path)


def load_detector(model_dir: str | Path) -> FillerDetector:
    with _load_lock:
        return _detector(str(Path(model_dir).resolve()))


def detect_fillers(audio: np.ndarray, model_dir: str | Path) -> list[FillerEvent]:
    return load_detector(model_dir).detect(audio)
