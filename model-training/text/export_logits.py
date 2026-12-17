"""Export validation/test logits of a saved GoEmotions model (inference only, no training).

Used for models trained before v2 (e.g. the BERT-base baseline), so build_ensemble.py can calibrate
and threshold them exactly like the v2 runs, which save their logits themselves.

    python export_logits.py outputs/bert-goemotions-full
        -> outputs/bert-goemotions-full/logits/{val,test}_{logits,labels}.npy
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import argparse  # load tools to read command-line options
import time  # load time tools, to measure how long things take
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers
import torch  # load PyTorch, the deep learning library
from datasets import load_dataset  # load load_dataset from Hugging Face Datasets, to download datasets
from transformers import AutoModelForSequenceClassification, AutoTokenizer  # load AutoModelForSequenceClassification, AutoTokenizer from Hugging Face Transformers, the library of language and speech models


def main() -> None:  # the main steps of this script
    ap = argparse.ArgumentParser()  # set up the options this script accepts
    ap.add_argument("run_dir", type=Path, help="run folder containing model/")  # option: the folder of the model
    ap.add_argument("--max-length", type=int, default=128)  # option: the longest text
    ap.add_argument("--batch-size", type=int, default=64)  # option: texts at once
    args = ap.parse_args()  # read the options that were typed

    model_dir = args.run_dir / "model"  # the model folder
    tok = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)  # load the tokenizer
    model = AutoModelForSequenceClassification.from_pretrained(model_dir, local_files_only=True, dtype=torch.float32).eval()  # load the model, ready for use and not for training
    torch.set_num_threads(max(1, torch.get_num_threads()))  # use the available processor cores

    raw = load_dataset("google-research-datasets/go_emotions", "simplified")  # load the GoEmotions dataset
    labels = raw["train"].features["labels"].feature.names  # the names of the emotions
    assert [model.config.id2label[i] for i in range(len(labels))] == labels, "label order differs from GoEmotions"  # stop if the order is different

    out = args.run_dir / "logits"  # the output folder
    out.mkdir(exist_ok=True)  # make it
    for split, name in (("validation", "val"), ("test", "test")):  # for validation and test
        texts = raw[split]["text"]  # the comments
        y = np.zeros((len(texts), len(labels)), dtype=np.float32)  # a table of zeros
        for r, ls in enumerate(raw[split]["labels"]):  # go through the labels
            y[r, ls] = 1.0  # put a 1 for each true emotion
        chunks, t0 = [], time.time()  # no results yet, and the start time
        with torch.inference_mode():  # no learning now
            for i in range(0, len(texts), args.batch_size):  # go through the comments in groups
                enc = tok(texts[i : i + args.batch_size], truncation=True, max_length=args.max_length,  # turn them into tokens
                          padding=True, return_tensors="pt")  # all equally long
                chunks.append(model(**enc).logits.float().numpy())  # keep the model outputs
        np.save(out / f"{name}_logits.npy", np.concatenate(chunks))  # save the outputs
        np.save(out / f"{name}_labels.npy", y)  # save the true labels
        print(f"{split}: {len(texts)} texts in {time.time() - t0:.0f}s -> {out}")  # print how long it took


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
