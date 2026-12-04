"""Install and check the filler model trained in finetune_fillers_wavlm.ipynb (inference only).

1. Unpacks downloads/fillers-wavlm.zip into models/checkpoints/filler-wavlm and copies the Colab
   results into results/.
2. Reproduction check: runs the app's detector on the 60-second test excerpt saved on Colab and compares
   the frame probabilities and events (catches a wrong model, wrong normalisation or chunking).
3. Speed: CPU time per minute of audio.

    backend\\.venv\\Scripts\\python model-training\\fillers\\install_filler_model.py

The backend uses the model automatically once models/checkpoints/filler-wavlm exists.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "models"))
from ie_models.vocal_analysis.fillers import FillerDetector, frames_to_events  # noqa: E402

HERE = Path(__file__).resolve().parent
ZIP = HERE / "downloads" / "fillers-wavlm.zip"
TARGET = REPO / "models" / "checkpoints" / "filler-wavlm"
OUT = HERE / "results"


def unpack() -> Path:
    if not ZIP.is_file():
        sys.exit(f"Put fillers-wavlm.zip (from the Colab notebook) in {ZIP.parent} first.")
    tmp = HERE / "downloads" / "fillers-wavlm"
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(ZIP) as z:
        for name in z.namelist():  # refuse paths that would escape the folder
            if Path(name).is_absolute() or ".." in Path(name).parts:
                sys.exit(f"Unexpected path in the zip: {name}")
        z.extractall(tmp)
    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(tmp / "model", TARGET)
    OUT.mkdir(exist_ok=True)
    shutil.copy2(tmp / "fillers_results.json", OUT / "fillers_results.json")
    print("Installed", TARGET)
    return tmp


def main() -> None:
    tmp = unpack()
    results = json.loads((tmp / "fillers_results.json").read_text())
    ex = np.load(tmp / "excerpt.npz")
    audio = ex["audio"].astype(np.float32) / 32768.0

    det = FillerDetector(TARGET)
    t0 = time.perf_counter()
    probs = det.frame_probs(audio)
    secs = time.perf_counter() - t0
    diff = float(np.abs(probs - ex["probs"]).max()) if probs.shape == ex["probs"].shape else float("inf")
    local_events = frames_to_events(probs, **det.postprocess)
    colab_events = frames_to_events(ex["probs"], **det.postprocess)
    ok = diff < 0.05 and len(local_events) == len(colab_events)
    print(f"Reproduction on the 60 s excerpt: max |probability difference| {diff:.4f}; events local {len(local_events)} "
          f"vs Colab {len(colab_events)} -> {'OK' if ok else 'MISMATCH'}")
    per_min = secs / (len(audio) / 16000 / 60)
    print(f"CPU speed: {per_min:.1f} s per minute of audio")

    print("\nTest episodes (all audio):")
    for name, r in results["models"].items():
        t = r["test"]
        print(f"  {name:>6}: F1 {t['f1']:.3f}  precision {t['precision_all']:.3f} (in labelled regions "
              f"{t['precision_in_labelled_regions']:.3f})  recall {t['recall']:.3f}  uh F1 {t['uh_f1']:.3f}  um F1 {t['um_f1']:.3f}")
    print(f"\nSame audio (first {results['whisper_minutes_per_test_episode']} min of each test episode):")
    for name, t in results["same_audio_comparison"].items():
        print(f"  {name:>20}: F1 {t['f1']:.3f}  recall {t['recall']:.3f}  precision {t['precision_all']:.3f}  "
              f"count error per 2 min {t['count_mae_per_2min']} (labelled {t['labelled_fillers_per_2min']})")

    check = {"reproduction": {"max_probability_diff": round(diff, 4), "events_local": len(local_events),
                              "events_colab": len(colab_events), "ok": ok},
             "cpu_seconds_per_audio_minute": round(per_min, 2), "postprocess": det.postprocess}
    (OUT / "fillers_check.json").write_text(json.dumps(check, indent=2))
    print(f"\nWrote {OUT / 'fillers_check.json'}")


if __name__ == "__main__":
    main()
