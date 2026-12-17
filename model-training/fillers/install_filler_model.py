"""Install and check the filler model trained in finetune_fillers_wavlm.ipynb (inference only).

1. Unpacks downloads/fillers-wavlm.zip into models/checkpoints/filler-wavlm and copies the Colab
   results into results/.
2. Reproduction check: runs the app's detector on the 60-second test excerpt saved on Colab and compares
   the frame probabilities and events (catches a wrong model, wrong normalisation or chunking).
3. Speed: CPU time per minute of audio.

    backend\\.venv\\Scripts\\python model-training\\fillers\\install_filler_model.py

The backend uses the model automatically once models/checkpoints/filler-wavlm exists.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import shutil  # load file copying tools
import sys  # load Python system tools
import time  # load time tools, to measure how long things take
import zipfile  # load ZIP file tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

REPO = Path(__file__).resolve().parents[2]  # the main project folder
sys.path.insert(0, str(REPO / "models"))  # let Python find our own model package
from ie_models.vocal_analysis.fillers import FillerDetector, frames_to_events  # noqa: E402

HERE = Path(__file__).resolve().parent  # the folder of this file
ZIP = HERE / "downloads" / "fillers-wavlm.zip"  # the file downloaded from Google Colab
TARGET = REPO / "models" / "checkpoints" / "filler-wavlm"  # where the model belongs
OUT = HERE / "results"  # where the results are saved


def unpack() -> Path:  # unpack the trained model
    if not ZIP.is_file():  # is the file missing?
        sys.exit(f"Put fillers-wavlm.zip (from the Colab notebook) in {ZIP.parent} first.")  # tell the user where to put it
    tmp = HERE / "downloads" / "fillers-wavlm"  # a temporary folder
    shutil.rmtree(tmp, ignore_errors=True)  # delete an older one
    with zipfile.ZipFile(ZIP) as z:  # open the ZIP file
        for name in z.namelist():  # refuse paths that would escape the folder
            if Path(name).is_absolute() or ".." in Path(name).parts:  # does a name point outside the folder?
                sys.exit(f"Unexpected path in the zip: {name}")  # stop for safety
        z.extractall(tmp)  # unpack everything
    if TARGET.exists():  # is there an older model?
        shutil.rmtree(TARGET)  # delete it
    shutil.copytree(tmp / "model", TARGET)  # copy the new model to its place
    OUT.mkdir(exist_ok=True)  # make the results folder if needed
    shutil.copy2(tmp / "fillers_results.json", OUT / "fillers_results.json")  # copy the training results
    print("Installed", TARGET)  # tell that it is done
    return tmp  # give back the temporary folder


def main() -> None:  # the main steps of this script
    tmp = unpack()  # unpack the model
    results = json.loads((tmp / "fillers_results.json").read_text())  # read the training results
    ex = np.load(tmp / "excerpt.npz")  # read the 60-second test sound
    audio = ex["audio"].astype(np.float32) / 32768.0  # change it to numbers from -1 to 1

    det = FillerDetector(TARGET)  # load our model
    t0 = time.perf_counter()  # remember the exact start time
    probs = det.frame_probs(audio)  # the chances for each frame
    secs = time.perf_counter() - t0  # the time it took
    diff = float(np.abs(probs - ex["probs"]).max()) if probs.shape == ex["probs"].shape else float("inf")  # the largest difference to Colab
    local_events = frames_to_events(probs, **det.postprocess)  # the sounds found here
    colab_events = frames_to_events(ex["probs"], **det.postprocess)  # the sounds found on Colab
    ok = diff < 0.05 and len(local_events) == len(colab_events)  # are both almost the same?
    print(f"Reproduction on the 60 s excerpt: max |probability difference| {diff:.4f}; events local {len(local_events)} "  # print the difference
          f"vs Colab {len(colab_events)} -> {'OK' if ok else 'MISMATCH'}")  # and if they match
    per_min = secs / (len(audio) / 16000 / 60)  # the time for one minute of sound
    print(f"CPU speed: {per_min:.1f} s per minute of audio")  # print it

    print("\nTest episodes (all audio):")  # heading
    for name, r in results["models"].items():  # go through the trained models
        t = r["test"]  # its test result
        print(f"  {name:>6}: F1 {t['f1']:.3f}  precision {t['precision_all']:.3f} (in labelled regions "  # print F1, precision
              f"{t['precision_in_labelled_regions']:.3f})  recall {t['recall']:.3f}  uh F1 {t['uh_f1']:.3f}  um F1 {t['um_f1']:.3f}")  # recall, and the F1 of "uh" and "um"
    print(f"\nSame audio (first {results['whisper_minutes_per_test_episode']} min of each test episode):")  # heading
    for name, t in results["same_audio_comparison"].items():  # go through all methods
        print(f"  {name:>20}: F1 {t['f1']:.3f}  recall {t['recall']:.3f}  precision {t['precision_all']:.3f}  "  # print F1, recall and precision
              f"count error per 2 min {t['count_mae_per_2min']} (labelled {t['labelled_fillers_per_2min']})")  # and the error in the count

    check = {"reproduction": {"max_probability_diff": round(diff, 4), "events_local": len(local_events),  # the check results
                              "events_colab": len(colab_events), "ok": ok},  # how many sounds, and if they match
             "cpu_seconds_per_audio_minute": round(per_min, 2), "postprocess": det.postprocess}  # speed and settings
    (OUT / "fillers_check.json").write_text(json.dumps(check, indent=2))  # save them
    print(f"\nWrote {OUT / 'fillers_check.json'}")  # tell where they are


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
