"""Evaluate the gaze pipeline on MPIIFaceGaze (no training).

Runs the app's full pipeline (MediaPipe landmarks -> head pose -> normalisation -> model) on the
original MPIIFaceGaze frames and compares with the dataset's ground-truth 3D gaze (gt - fc).

Reported per configuration: mean / median angular error (degrees), the share of frames rejected
by the quality gates, and agreement of the coarse direction label (toward_screen/left/right/up/down)
with the label of the ground-truth gaze.

Configurations: each model alone and the ensemble, with and without flip test-time augmentation,
using the dataset's real camera intrinsics, plus the ensemble with the app's default intrinsics
(focal length = image width), which is what the app uses for a webcam.

IMPORTANT (contamination): the MPIIFaceGaze model was trained on MPIIFaceGaze, so its numbers here
are optimistic. The ETH-XGaze model never saw this dataset: its numbers are a fair cross-dataset test.

Prepare once (calibration .mat -> json, needs scipy, e.g. in model-training/text/.venv):
    python evaluate_gaze_mpiifacegaze.py --convert-calibration <MPIIFaceGaze dir>
Then (backend venv, which has mediapipe):
    python evaluate_gaze_mpiifacegaze.py <MPIIFaceGaze dir> --per-subject 200
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import argparse  # load tools to read command-line options
import json  # load JSON (JavaScript Object Notation) tools, to read and write data files
import sys  # load Python system tools
import time  # load time tools, to measure how long things take
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

REPO = Path(__file__).resolve().parents[2]  # the main project folder
CKPT = REPO / "models" / "checkpoints"  # the folder with the models
MODELS = {  # the two gaze models
    "MPIIFaceGaze": CKPT / "gaze-mpiifacegaze-resnet-simple",  # the first one
    "ETH-XGaze": CKPT / "gaze-eth-xgaze-resnet18",  # the second one
}  # end of MODELS
LANDMARKER = CKPT / "mediapipe" / "face_landmarker.task"  # the face finder


def convert_calibration(root: Path) -> None:  # change the camera files into a simpler form
    from scipy.io import loadmat  # load loadmat from file reading tools from SciPy

    for subject in sorted(root.glob("p[0-9][0-9]")):  # go through the people
        mat = loadmat(subject / "Calibration" / "Camera.mat")  # read the camera file
        out = {"camera_matrix": mat["cameraMatrix"].tolist(), "dist_coeffs": mat["distCoeffs"].ravel().tolist()}  # the camera values
        (subject / "Calibration" / "camera.json").write_text(json.dumps(out))  # save them
        print("wrote", subject / "Calibration" / "camera.json")  # tell that it is done


def read_annotations(subject: Path) -> list[dict]:  # read the true looking directions
    rows = []  # collects them
    for line in (subject / f"{subject.name}.txt").read_text().split("\n"):  # go through the lines
        parts = line.split()  # split the line
        if len(parts) < 28:  # is it incomplete?
            continue  # skip to the next one
        # path | screen x,y | 6 landmarks (12) | head pose (6) | face centre fc (3) | gaze target gt (3) | eye
        v = np.array(parts[1:27], dtype=np.float64)  # the numbers of this line
        rows.append({"path": subject / parts[0], "fc": v[20:23], "gt": v[23:26]})  # keep the picture, face centre and target
    return rows  # give them back


def angle_deg(a: np.ndarray, b: np.ndarray) -> float:  # the angle between two directions
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)  # make both one unit long
    return float(np.degrees(np.arccos(np.clip(a @ b, -1, 1))))  # the angle in degrees


def main() -> None:  # the main steps of this script
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)  # set up the options this script accepts
    ap.add_argument("root", type=Path)  # option: the dataset folder
    ap.add_argument("--per-subject", type=int, default=200, help="frames per participant (evenly spaced)")  # option: pictures per person
    ap.add_argument("--convert-calibration", action="store_true")  # option: only change the camera files
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "results")  # option: where to save
    args = ap.parse_args()  # read the options that were typed
    if args.convert_calibration:  # only change the camera files?
        convert_calibration(args.root)  # do it
        return  # stop here

    sys.path.insert(0, str(REPO / "models"))  # let Python find our own model package
    import cv2  # load OpenCV, the image library

    from ie_models.visual_analysis.gaze import GazeEstimator, classify, vector_to_view_angles  # load GazeEstimator, classify, vector_to_view_angles from our own "gaze" file

    configs = {  # the versions to compare
        "MPIIFaceGaze": GazeEstimator([MODELS["MPIIFaceGaze"]], LANDMARKER, flip_tta=False),  # the first model alone
        "MPIIFaceGaze + flip": GazeEstimator([MODELS["MPIIFaceGaze"]], LANDMARKER, flip_tta=True),  # the first model, also with a mirrored picture
        "ETH-XGaze": GazeEstimator([MODELS["ETH-XGaze"]], LANDMARKER, flip_tta=False),  # the second model alone
        "ETH-XGaze + flip": GazeEstimator([MODELS["ETH-XGaze"]], LANDMARKER, flip_tta=True),  # the second model, also with a mirrored picture
        "ensemble": GazeEstimator(list(MODELS.values()), LANDMARKER, flip_tta=False),  # both models
        "ensemble + flip (app)": GazeEstimator(list(MODELS.values()), LANDMARKER, flip_tta=True),  # both models with mirrored pictures, as in the app
    }  # end of configs
    errors = {k: [] for k in [*configs, "ensemble + flip, default intrinsics"]}  # the errors of each version
    labels_ok = {k: [] for k in errors}  # was the direction right?
    rejected = {k: 0 for k in errors}  # the number of rejected pictures
    per_subject: dict[str, dict[str, float]] = {}  # the results of each person
    total, t0 = 0, time.time()  # counter and start time

    for subject in sorted(args.root.glob("p[0-9][0-9]")):  # go through the people
        cam = json.loads((subject / "Calibration" / "camera.json").read_text())  # read the camera values
        K, dist = np.array(cam["camera_matrix"]), np.array(cam["dist_coeffs"])  # as number tables
        rows = read_annotations(subject)  # the true directions
        step = max(1, len(rows) // args.per_subject)  # take pictures at equal distances
        subject_err = {k: [] for k in errors}  # the errors for this person
        for row in rows[::step][: args.per_subject]:  # go through the pictures
            img = cv2.imread(str(row["path"]))  # read the picture
            if img is None:  # did that fail?
                continue  # skip to the next one
            img = cv2.undistort(img, K, dist)  # the pipeline assumes an undistorted image
            truth = row["gt"] - row["fc"]  # the true direction
            true_label = classify(*vector_to_view_angles(truth))[0]  # as screen, left, right, up or down
            total += 1  # count the picture
            runs = [(name, est, K) for name, est in configs.items()]  # all versions with the real camera
            runs.append(("ensemble + flip, default intrinsics", configs["ensemble + flip (app)"], None))  # and the app with an estimated camera
            for name, est, cam_k in runs:  # go through them
                res = est.gaze_vector(img, camera=cam_k)  # find the direction
                if res.gaze is None:  # was the picture rejected?
                    rejected[name] += 1  # count it
                    continue  # skip to the next one
                e = angle_deg(res.gaze, truth)  # the error in degrees
                errors[name].append(e)  # keep it
                subject_err[name].append(e)  # keep it for this person
                labels_ok[name].append(classify(*vector_to_view_angles(res.gaze))[0] == true_label)  # is the direction name right?
        per_subject[subject.name] = {k: round(float(np.mean(v)), 2) if v else None for k, v in subject_err.items()}  # the average error for this person
        print(f"{subject.name}: " + ", ".join(f"{k} {v}" for k, v in per_subject[subject.name].items()), flush=True)  # print it

    summary = {  # the overview
        name: {  # for each version
            "frames": total,  # all pictures
            "estimated": len(errors[name]),  # pictures with a result
            "rejected_by_gates_pct": round(100 * rejected[name] / max(total, 1), 1),  # rejected pictures in percent
            "mean_error_deg": round(float(np.mean(errors[name])), 2) if errors[name] else None,  # the average error
            "median_error_deg": round(float(np.median(errors[name])), 2) if errors[name] else None,  # the middle error
            "direction_label_agreement_pct": round(100 * float(np.mean(labels_ok[name])), 1) if labels_ok[name] else None,  # how often the direction name was right
        }  # end of name
        for name in errors  # go through the versions
    }  # end of summary
    args.out.mkdir(parents=True, exist_ok=True)  # make the results folder
    result = {  # the final results
        "dataset": "MPIIFaceGaze (original frames), evenly spaced subset",  # the dataset
        "per_subject_frames": args.per_subject,  # pictures per person
        "note": "MPIIFaceGaze-model numbers are optimistic (trained on this dataset); ETH-XGaze numbers are cross-dataset.",  # a warning about the first model
        "minutes": round((time.time() - t0) / 60, 1),  # the time it took
        "summary": summary,  # the overview
        "per_subject_mean_error_deg": per_subject,  # the results of each person
    }  # end of result
    (args.out / "gaze_mpiifacegaze_eval.json").write_text(json.dumps(result, indent=2))  # save them
    print(json.dumps(summary, indent=2))  # print the overview


if __name__ == "__main__":  # run only when this file is started directly
    main()  # start the main function
