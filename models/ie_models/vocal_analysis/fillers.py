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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import threading  # load tools to run work at the same time
from dataclasses import dataclass  # load dataclass from tools to make simple data classes
from functools import lru_cache  # load lru_cache from function helper tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

SAMPLE_RATE = 16_000  # 16,000 sound samples per second
LABELS = ("none", "uh", "um")  # the three possible answers for each moment
FRAME_S = 0.02  # WavLM outputs one frame every 320 samples
FRAME_OFFSET_S = 0.0125  # centre of the first frame's 400-sample receptive field
CONFIG_NAME = "filler_config.json"  # the settings file in the model folder
DEFAULT_POSTPROCESS = {"threshold": 0.5, "median_frames": 5, "min_duration_s": 0.06, "merge_gap_s": 0.1}  # settings used when the file has none


class FillerModelError(RuntimeError):  # our own error type: filler model error
    """The filler model folder is missing or could not be loaded."""


@dataclass  # make a simple class that only holds data
class FillerEvent:  # one "uh" or "um" that was found
    kind: str  # "uh" | "um"
    start_s: float  # when it starts
    end_s: float  # when it ends
    probability: float  # highest smoothed P(uh) + P(um) inside the event


def frame_times(n_frames: int) -> np.ndarray:  # the time of every frame
    return FRAME_OFFSET_S + FRAME_S * np.arange(n_frames)  # one frame every 0.02 seconds


def median_smooth(x: np.ndarray, k: int) -> np.ndarray:  # remove short jumps in the values
    """Running median over k frames (k odd); the ends use the nearest values."""
    if k <= 1 or len(x) == 0:  # is there nothing to smooth?
        return x.astype(np.float32)  # leave it as it is
    pad = k // 2  # half of the window
    padded = np.pad(x, pad, mode="edge")  # repeat the values at both ends
    return np.median(np.lib.stride_tricks.sliding_window_view(padded, k), axis=1).astype(np.float32)  # the middle value of each window


def frames_to_events(probs: np.ndarray, threshold: float = 0.5, median_frames: int = 5,  # turn the chances into found sounds
                     min_duration_s: float = 0.06, merge_gap_s: float = 0.1) -> list[FillerEvent]:  # ignore very short ones and join close ones
    """probs: (frames, 3) with columns (none, uh, um). Returns filler events in time order."""
    if len(probs) == 0:  # is there nothing?
        return []  # give back an empty list
    filler = median_smooth(probs[:, 1] + probs[:, 2], median_frames)  # chance for "uh" or "um" together, smoothed
    active = filler >= threshold  # which frames reach the cut-off?
    # contiguous runs of active frames
    edges = np.flatnonzero(np.diff(np.concatenate(([0], active.astype(np.int8), [0]))))  # where the marked parts start and end
    runs = [[int(a), int(b)] for a, b in zip(edges[::2], edges[1::2])]  # [start, end) frame indices
    merged: list[list[int]] = []  # collects the joined parts
    for a, b in runs:  # go through the parts
        if merged and (a - merged[-1][1]) * FRAME_S < merge_gap_s:  # is it very close to the part before?
            merged[-1][1] = b  # join both
        else:  # otherwise
            merged.append([a, b])  # start a new part
    times = frame_times(len(probs))  # the time of every frame
    events = []  # collects the found sounds
    for a, b in merged:  # go through the parts
        start, end = times[a] - FRAME_S / 2, times[b - 1] + FRAME_S / 2  # start and end in seconds
        if end - start < min_duration_s:  # is it too short?
            continue  # skip to the next one
        kind = "uh" if probs[a:b, 1].mean() >= probs[a:b, 2].mean() else "um"  # choose the more likely one
        events.append(FillerEvent(kind, round(float(start), 2), round(float(end), 2), round(float(filler[a:b].max()), 3)))  # keep it with its times and chance
    return events  # give back all


class FillerDetector:  # finds "uh" and "um" in sound
    def __init__(self, model_dir: str | Path, chunk_s: float = 20.0, context_s: float = 2.0):  # load the model; work in pieces of 20 seconds
        import torch  # load PyTorch, the deep learning library
        from transformers import AutoFeatureExtractor, WavLMForAudioFrameClassification  # load AutoFeatureExtractor, WavLMForAudioFrameClassification from Hugging Face Transformers, the library of language and speech models

        self.model_dir = Path(model_dir)  # remember the model dir
        if not (self.model_dir / "model.safetensors").is_file():  # is the model file missing?
            raise FillerModelError(f"Filler model not found in {self.model_dir}. See docs/TRAINING.md (filler model).")  # stop with this error: filler model
        try:  # try the steps below and catch any error
            self.model = WavLMForAudioFrameClassification.from_pretrained(  # load our fine-tuned WavLM model
                self.model_dir, local_files_only=True, dtype=torch.float32).eval()  # ready for use and not for training
            self.extractor = AutoFeatureExtractor.from_pretrained(self.model_dir, local_files_only=True)  # load the tool that prepares the sound
        except Exception as exc:  # noqa: BLE001
            raise FillerModelError(f"Could not load the filler model from {self.model_dir}: {exc}") from exc  # stop with this error: filler model
        bad = [n for n, p in self.model.named_parameters() if not torch.isfinite(p).all()]  # look for broken numbers in the model
        if bad:  # e.g. a checkpoint whose weights overflowed in float16: it would output NaN and report no fillers
            raise FillerModelError(f"The filler model in {self.model_dir} has non-finite weights ({', '.join(bad[:3])}).")  # stop with this error: filler model
        cfg_path = self.model_dir / CONFIG_NAME  # the settings file
        cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}  # read it if it exists
        self.postprocess = {**DEFAULT_POSTPROCESS, **cfg.get("postprocess", {})}  # our settings replace the standard ones
        self.chunk_s, self.context_s = chunk_s, context_s  # length of a piece and of the extra sound around it
        self._torch = torch  # remember the torch
        self._lock = threading.Lock()  # one inference at a time: the CPU is shared with Whisper

    def _normalise(self, x: np.ndarray) -> np.ndarray:  # bring the sound to a standard volume
        if getattr(self.extractor, "do_normalize", False):  # does this model need it?
            return (x - x.mean()) / np.sqrt(x.var() + 1e-7)  # average 0 and equal spread
        return x  # leave it as it is

    def frame_probs(self, audio: np.ndarray) -> np.ndarray:  # get the chances for every frame
        """(frames, 3) probabilities at 50 frames per second for 16 kHz mono float32 audio.
        Long audio is processed in chunks with context on both sides; only each chunk's centre is kept."""
        torch = self._torch  # shorter name for PyTorch
        n_frames = (len(audio) - 400) // 320 + 1 if len(audio) >= 400 else 0  # WavLM's frame count
        out = np.zeros((n_frames, 3), dtype=np.float32)  # an empty table
        out[:, 0] = 1.0  # "none" everywhere at first
        if n_frames == 0:  # is the sound too short?
            return out  # give back the result
        dur = len(audio) / SAMPLE_RATE  # the length in seconds
        with self._lock, torch.inference_mode():  # one at a time, and no learning now
            start = 0.0  # begin at the start
            while start < dur:  # until the end
                a = max(0.0, start - self.context_s)  # start a little earlier
                b = min(dur, start + self.chunk_s + self.context_s)  # end a little later
                x = audio[int(a * SAMPLE_RATE): int(b * SAMPLE_RATE)].astype(np.float32)  # cut out this piece
                if len(x) >= 400:  # is it long enough?
                    logits = self.model(torch.from_numpy(self._normalise(x))[None]).logits[0]  # run the model
                    p = logits.float().softmax(-1).numpy()  # turn the outputs into chances
                    t = a + frame_times(len(p))  # the time of every frame
                    keep = (t >= start) & (t < start + self.chunk_s)  # keep only the middle of the piece
                    idx = np.round((t[keep] - FRAME_OFFSET_S) / FRAME_S).astype(int)  # the place in the full table
                    ok = (idx >= 0) & (idx < n_frames)  # only valid places
                    out[idx[ok]] = p[keep][ok]  # save the chances
                start += self.chunk_s  # go to the next piece
        return out  # give back the result

    def detect(self, audio: np.ndarray) -> list[FillerEvent]:  # find all sounds
        return frames_to_events(self.frame_probs(audio), **self.postprocess)  # get the chances and turn them into sounds


_load_lock = threading.Lock()  # a lock, so the model is not loaded twice


@lru_cache(maxsize=2)  # keep the loaded model for the next time
def _detector(path: str) -> FillerDetector:  # get the model
    return FillerDetector(path)  # load it


def load_detector(model_dir: str | Path) -> FillerDetector:  # get the loaded model
    with _load_lock:  # one thread at a time
        return _detector(str(Path(model_dir).resolve()))  # load it, or use the loaded one


def detect_fillers(audio: np.ndarray, model_dir: str | Path) -> list[FillerEvent]:  # the function that other files call
    return load_detector(model_dir).detect(audio)  # run the model
