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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import argparse  # load tools to read command-line options
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import time  # load time tools, to measure how long things take
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

REPO = Path(__file__).resolve().parents[2]  # the main project folder
CKPT = REPO / "models" / "checkpoints"  # the folder with the models


def edit_distance(ref: list[str], hyp: list[str]) -> int:  # count the wrong words
    prev = list(range(len(hyp) + 1))  # costs for an empty text
    for i, r in enumerate(ref, 1):  # go through the correct words
        cur = [i] + [0] * len(hyp)  # a new row
        for j, h in enumerate(hyp, 1):  # go through the recognised words
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))  # cheapest of: missing, extra or changed word
        prev = cur  # go on with the new row
    return prev[-1]  # the total number of changes


def load_subset(root: Path, per_speaker: int) -> list[tuple[Path, str]]:  # choose the test recordings
    items = []  # collects them
    for speaker in sorted(p for p in root.iterdir() if p.is_dir()):  # go through the speakers
        utts = []  # the recordings of this speaker
        for chapter in sorted(p for p in speaker.iterdir() if p.is_dir()):  # go through the chapters
            for line in (chapter / f"{speaker.name}-{chapter.name}.trans.txt").read_text().splitlines():  # read the correct texts
                uid, text = line.split(" ", 1)  # the id and the text
                utts.append((chapter / f"{uid}.flac", text))  # keep the sound file and its text
        step = max(1, len(utts) // per_speaker)  # take them at equal distances
        items += utts[::step][:per_speaker]  # keep a few per speaker
    return items  # give them back


def main() -> None:  # the main steps of this script
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)  # set up the options this script accepts
    ap.add_argument("root", type=Path)  # option: the dataset folder
    ap.add_argument("--per-speaker", type=int, default=5)  # option: recordings per speaker
    ap.add_argument("--models", nargs="+", required=True)  # option: which models to test
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "results")  # option: where to save
    args = ap.parse_args()  # read the options that were typed

    from faster_whisper import WhisperModel  # load WhisperModel from faster_whisper
    from faster_whisper.audio import decode_audio  # load decode_audio from faster_whisper.audio
    from transformers.models.whisper.english_normalizer import EnglishTextNormalizer  # load EnglishTextNormalizer from Hugging Face Transformers, the library of language and speech models

    norm = EnglishTextNormalizer({})  # makes both texts comparable
    subset = load_subset(args.root, args.per_speaker)  # the test recordings
    audio = [(decode_audio(str(p), sampling_rate=16000), ref) for p, ref in subset]  # decode all of them
    total_audio_s = sum(len(a) for a, _ in audio) / 16000  # the total length in seconds
    print(f"{len(audio)} utterances, {total_audio_s / 60:.1f} min of audio", flush=True)  # print it

    results = {}  # collects the results
    for name in args.models:  # go through the models
        model_dir = CKPT / name  # its folder
        model = WhisperModel(str(model_dir), device="cpu", compute_type="int8")  # load it
        english_only = name.endswith(".en")  # does it know only English?
        kw = dict(language="en", beam_size=5, vad_filter=True, word_timestamps=True,  # the same settings as in the app
                  condition_on_previous_text=False, temperature=0.0)  # without using earlier text or random choices
        list(model.transcribe(audio[0][0], **kw)[0])  # warm-up
        errors = words = 0  # the counts start at zero
        t0 = time.perf_counter()  # remember the exact start time
        for samples, ref in audio:  # go through the recordings
            segs, _ = model.transcribe(samples, **kw)  # turn it into text
            hyp = " ".join(s.text.strip() for s in segs)  # join the parts
            r, h = norm(ref).split(), norm(hyp).split()  # both texts as comparable words
            errors += edit_distance(r, h)  # add the wrong words
            words += len(r)  # add the number of words
        seconds = time.perf_counter() - t0  # the time it took
        size_mb = sum(f.stat().st_size for f in model_dir.iterdir() if f.is_file()) / 1e6  # the size of the model
        results[name] = {"wer_pct": round(100 * errors / words, 2), "rtf": round(seconds / total_audio_s, 3),  # wrong words in percent, and speed
                         "seconds": round(seconds, 1), "size_mb": round(size_mb), "english_only": english_only}  # time, size and language
        print(name, results[name], flush=True)  # print the result
        del model  # free the memory

    args.out.mkdir(parents=True, exist_ok=True)  # make the results folder
    report = {"dataset": f"LibriSpeech test-clean, {args.per_speaker} utterances x 40 speakers",  # the report: the dataset
              "utterances": len(audio), "audio_minutes": round(total_audio_s / 60, 1),  # number and length of the recordings
              "decoding": "beam 5, VAD, word timestamps, temperature 0, int8 CPU", "results": results}  # settings and results
    (args.out / "whisper_benchmark.json").write_text(json.dumps(report, indent=2))  # save it
    print(json.dumps(report, indent=2))  # print it


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
