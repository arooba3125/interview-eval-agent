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
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
CKPT = REPO / "models" / "checkpoints"
MODELS = {
    "MPIIFaceGaze": CKPT / "gaze-mpiifacegaze-resnet-simple",
    "ETH-XGaze": CKPT / "gaze-eth-xgaze-resnet18",
}
LANDMARKER = CKPT / "mediapipe" / "face_landmarker.task"


def convert_calibration(root: Path) -> None:
    from scipy.io import loadmat

    for subject in sorted(root.glob("p[0-9][0-9]")):
        mat = loadmat(subject / "Calibration" / "Camera.mat")
        out = {"camera_matrix": mat["cameraMatrix"].tolist(), "dist_coeffs": mat["distCoeffs"].ravel().tolist()}
        (subject / "Calibration" / "camera.json").write_text(json.dumps(out))
        print("wrote", subject / "Calibration" / "camera.json")


def read_annotations(subject: Path) -> list[dict]:
    rows = []
    for line in (subject / f"{subject.name}.txt").read_text().split("\n"):
        parts = line.split()
        if len(parts) < 28:
            continue
        # path | screen x,y | 6 landmarks (12) | head pose (6) | face centre fc (3) | gaze target gt (3) | eye
        v = np.array(parts[1:27], dtype=np.float64)
        rows.append({"path": subject / parts[0], "fc": v[20:23], "gt": v[23:26]})
    return rows


def angle_deg(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    return float(np.degrees(np.arccos(np.clip(a @ b, -1, 1))))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--per-subject", type=int, default=200, help="frames per participant (evenly spaced)")
    ap.add_argument("--convert-calibration", action="store_true")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "results")
    args = ap.parse_args()
    if args.convert_calibration:
        convert_calibration(args.root)
        return

    sys.path.insert(0, str(REPO / "models"))
    import cv2

    from ie_models.visual_analysis.gaze import GazeEstimator, classify, vector_to_view_angles

    configs = {
        "MPIIFaceGaze": GazeEstimator([MODELS["MPIIFaceGaze"]], LANDMARKER, flip_tta=False),
        "MPIIFaceGaze + flip": GazeEstimator([MODELS["MPIIFaceGaze"]], LANDMARKER, flip_tta=True),
        "ETH-XGaze": GazeEstimator([MODELS["ETH-XGaze"]], LANDMARKER, flip_tta=False),
        "ETH-XGaze + flip": GazeEstimator([MODELS["ETH-XGaze"]], LANDMARKER, flip_tta=True),
        "ensemble": GazeEstimator(list(MODELS.values()), LANDMARKER, flip_tta=False),
        "ensemble + flip (app)": GazeEstimator(list(MODELS.values()), LANDMARKER, flip_tta=True),
    }
    errors = {k: [] for k in [*configs, "ensemble + flip, default intrinsics"]}
    labels_ok = {k: [] for k in errors}
    rejected = {k: 0 for k in errors}
    per_subject: dict[str, dict[str, float]] = {}
    total, t0 = 0, time.time()

    for subject in sorted(args.root.glob("p[0-9][0-9]")):
        cam = json.loads((subject / "Calibration" / "camera.json").read_text())
        K, dist = np.array(cam["camera_matrix"]), np.array(cam["dist_coeffs"])
        rows = read_annotations(subject)
        step = max(1, len(rows) // args.per_subject)
        subject_err = {k: [] for k in errors}
        for row in rows[::step][: args.per_subject]:
            img = cv2.imread(str(row["path"]))
            if img is None:
                continue
            img = cv2.undistort(img, K, dist)  # the pipeline assumes an undistorted image
            truth = row["gt"] - row["fc"]
            true_label = classify(*vector_to_view_angles(truth))[0]
            total += 1
            runs = [(name, est, K) for name, est in configs.items()]
            runs.append(("ensemble + flip, default intrinsics", configs["ensemble + flip (app)"], None))
            for name, est, cam_k in runs:
                res = est.gaze_vector(img, camera=cam_k)
                if res.gaze is None:
                    rejected[name] += 1
                    continue
                e = angle_deg(res.gaze, truth)
                errors[name].append(e)
                subject_err[name].append(e)
                labels_ok[name].append(classify(*vector_to_view_angles(res.gaze))[0] == true_label)
        per_subject[subject.name] = {k: round(float(np.mean(v)), 2) if v else None for k, v in subject_err.items()}
        print(f"{subject.name}: " + ", ".join(f"{k} {v}" for k, v in per_subject[subject.name].items()), flush=True)

    summary = {
        name: {
            "frames": total,
            "estimated": len(errors[name]),
            "rejected_by_gates_pct": round(100 * rejected[name] / max(total, 1), 1),
            "mean_error_deg": round(float(np.mean(errors[name])), 2) if errors[name] else None,
            "median_error_deg": round(float(np.median(errors[name])), 2) if errors[name] else None,
            "direction_label_agreement_pct": round(100 * float(np.mean(labels_ok[name])), 1) if labels_ok[name] else None,
        }
        for name in errors
    }
    args.out.mkdir(parents=True, exist_ok=True)
    result = {
        "dataset": "MPIIFaceGaze (original frames), evenly spaced subset",
        "per_subject_frames": args.per_subject,
        "note": "MPIIFaceGaze-model numbers are optimistic (trained on this dataset); ETH-XGaze numbers are cross-dataset.",
        "minutes": round((time.time() - t0) / 60, 1),
        "summary": summary,
        "per_subject_mean_error_deg": per_subject,
    }
    (args.out / "gaze_mpiifacegaze_eval.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
