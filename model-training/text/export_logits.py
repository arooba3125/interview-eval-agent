"""Export validation/test logits of a saved GoEmotions model (inference only, no training).

Used for models trained before v2 (e.g. the BERT-base baseline), so build_ensemble.py can calibrate
and threshold them exactly like the v2 runs, which save their logits themselves.

    python export_logits.py outputs/bert-goemotions-full
        -> outputs/bert-goemotions-full/logits/{val,test}_{logits,labels}.npy
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import torch
from datasets import load_dataset
from transformers import AutoModelForSequenceClassification, AutoTokenizer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path, help="run folder containing model/")
    ap.add_argument("--max-length", type=int, default=128)
    ap.add_argument("--batch-size", type=int, default=64)
    args = ap.parse_args()

    model_dir = args.run_dir / "model"
    tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_dir, local_files_only=True, dtype=torch.float32).eval()
    torch.set_num_threads(max(1, torch.get_num_threads()))

    raw = load_dataset("google-research-datasets/go_emotions", "simplified")
    labels = raw["train"].features["labels"].feature.names
    assert [model.config.id2label[i] for i in range(len(labels))] == labels, "label order differs from GoEmotions"

    out = args.run_dir / "logits"
    out.mkdir(exist_ok=True)
    for split, name in (("validation", "val"), ("test", "test")):
        texts = raw[split]["text"]
        y = np.zeros((len(texts), len(labels)), dtype=np.float32)
        for r, ls in enumerate(raw[split]["labels"]):
            y[r, ls] = 1.0
        chunks, t0 = [], time.time()
        with torch.inference_mode():
            for i in range(0, len(texts), args.batch_size):
                enc = tok(texts[i : i + args.batch_size], truncation=True, max_length=args.max_length,
                          padding=True, return_tensors="pt")
                chunks.append(model(**enc).logits.float().numpy())
        np.save(out / f"{name}_logits.npy", np.concatenate(chunks))
        np.save(out / f"{name}_labels.npy", y)
        print(f"{split}: {len(texts)} texts in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
