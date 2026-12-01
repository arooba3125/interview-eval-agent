"""Benchmark faster-whisper models: word error rate (WER) and speed on LibriSpeech test-clean.

No training. Uses the app's decoding settings (beam 5, VAD filter, word timestamps, no temperature
fallback, no conditioning on previous text) so the numbers match what the app would get.

Subset: N utterances per speaker from all 40 test-clean speakers (speaker-balanced). Texts are
normalised the same way on both sides (Whisper's English normaliser: case, punctuation, numbers)
before WER is computed. Speed is the real-time factor (RTF): processing seconds / audio seconds,
on this machine's CPU, int8, after a warm-up.

    python benchmark_whisper.py <LibriSpeech/test-clean dir> --per-speaker 5 \
        --models faster-whisper-base.en faster-whisper-small.en faster-distil-whisper-large-v3 faster-whisper-large-v3-turbo
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
CKPT = REPO / "models" / "checkpoints"


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1]


def load_subset(root: Path, per_speaker: int) -> list[tuple[Path, str]]:
    items = []
    for speaker in sorted(p for p in root.iterdir() if p.is_dir()):
        utts = []
        for chapter in sorted(p for p in speaker.iterdir() if p.is_dir()):
            for line in (chapter / f"{speaker.name}-{chapter.name}.trans.txt").read_text().splitlines():
                uid, text = line.split(" ", 1)
                utts.append((chapter / f"{uid}.flac", text))
        step = max(1, len(utts) // per_speaker)
        items += utts[::step][:per_speaker]
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--per-speaker", type=int, default=5)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "results")
    args = ap.parse_args()

    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    from transformers.models.whisper.english_normalizer import EnglishTextNormalizer

    norm = EnglishTextNormalizer({})
    subset = load_subset(args.root, args.per_speaker)
    audio = [(decode_audio(str(p), sampling_rate=16000), ref) for p, ref in subset]
    total_audio_s = sum(len(a) for a, _ in audio) / 16000
    print(f"{len(audio)} utterances, {total_audio_s / 60:.1f} min of audio", flush=True)

    results = {}
    for name in args.models:
        model_dir = CKPT / name
        model = WhisperModel(str(model_dir), device="cpu", compute_type="int8")
        english_only = name.endswith(".en")
        kw = dict(language="en", beam_size=5, vad_filter=True, word_timestamps=True,
                  condition_on_previous_text=False, temperature=0.0)
        list(model.transcribe(audio[0][0], **kw)[0])  # warm-up
        errors = words = 0
        t0 = time.perf_counter()
        for samples, ref in audio:
            segs, _ = model.transcribe(samples, **kw)
            hyp = " ".join(s.text.strip() for s in segs)
            r, h = norm(ref).split(), norm(hyp).split()
            errors += edit_distance(r, h)
            words += len(r)
        seconds = time.perf_counter() - t0
        size_mb = sum(f.stat().st_size for f in model_dir.iterdir() if f.is_file()) / 1e6
        results[name] = {"wer_pct": round(100 * errors / words, 2), "rtf": round(seconds / total_audio_s, 3),
                         "seconds": round(seconds, 1), "size_mb": round(size_mb), "english_only": english_only}
        print(name, results[name], flush=True)
        del model

    args.out.mkdir(parents=True, exist_ok=True)
    report = {"dataset": f"LibriSpeech test-clean, {args.per_speaker} utterances x 40 speakers",
              "utterances": len(audio), "audio_minutes": round(total_audio_s / 60, 1),
              "decoding": "beam 5, VAD, word timestamps, temperature 0, int8 CPU", "results": results}
    (args.out / "whisper_benchmark.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
