"""Approximate gaze direction from camera frames (appearance-based, full-face).

Pipeline (after Zhang et al.; implementation follows ptgaze, MIT):
  1. MediaPipe Face Landmarker finds 468 face landmarks.
  2. OpenCV solvePnP fits a 3D face template to them -> head pose.
  3. Frame-quality gating: frames whose face is too small, too blurry or turned too far away are
     not estimated (their gaze would be unreliable).
  4. For each model in the ensemble, the face is warped to that model's "normalised" 224x224 view
     (virtual camera facing the face) and the model predicts gaze pitch/yaw. Test-time flip
     augmentation: the mirrored face is predicted too and its (un-mirrored) result averaged in.
  5. Each model's gaze is rotated back to the real camera; the unit vectors are averaged (equal
     weights) and mapped to a coarse direction. Model disagreement lowers the confidence.

Models (both used as-is, no fine-tuning):
  - MPIIFaceGaze ResNet ("resnet_simple"), trained on MPIIFaceGaze.
  - ETH-XGaze ResNet-18, trained on ETH-XGaze (much larger head-pose and gaze range).

Everything runs locally on the CPU and frames are only held in memory.

LICENCE: both models were trained on datasets licensed for non-commercial research only
(MPIIFaceGaze: CC BY-NC-SA 4.0; ETH-XGaze: CC BY-NC-SA 4.0 with additional terms). Cite:
  X. Zhang, Y. Sugano, M. Fritz, A. Bulling. Appearance-based Gaze Estimation in the Wild. CVPR 2015.
  X. Zhang, Y. Sugano, M. Fritz, A. Bulling. It's Written All Over Your Face: Full-Face
  Appearance-Based Gaze Estimation. CVPRW 2017.
  X. Zhang, S. Park, T. Beeler, D. Bradley, S. Tang, O. Hilliges. ETH-XGaze: A Large Scale Dataset
  for Gaze Estimation under Extreme Head Pose and Gaze Variation. ECCV 2020.

The output is an approximate visual observation of where the eyes point. It is not an
assessment of confidence, anxiety, passion, honesty, knowledge or job suitability.
"""
from __future__ import annotations

import math
import threading
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from ie_models.common.types import GazeFrame, GazeResult

MAX_FRAMES = 5
MAX_SIDE_PX = 1280  # larger frames are scaled down before analysis
NORMALIZED_SIZE = 224

# Direction bands in degrees, from the camera's point of view. A webcam usually sits above
# the screen, so looking at the screen reads as slightly downward.
CENTER_H_DEG = 15.0
CENTER_UP_DEG = 12.0
CENTER_DOWN_DEG = 25.0

DIRECTIONS = ("toward_screen", "left", "right", "up", "down")

# Frame-quality gates. Beyond these, appearance-based gaze models are trained on few or no
# examples, so an estimate would be guesswork.
MIN_EYE_DISTANCE_PX = 25.0  # distance between the outer eye corners in the frame
MAX_HEAD_YAW_DEG = 45.0
MAX_HEAD_PITCH_DEG = 35.0
MIN_SHARPNESS = 8.0  # variance of the Laplacian of the normalised grey face
# Models disagreeing by this many degrees or more halve the frame's confidence.
DISAGREEMENT_DEG = 12.0


class GazeError(Exception):
    """Base class for gaze estimation errors."""


class InvalidFrameError(GazeError, ValueError):
    """No frames, too many frames, or a frame that is not a decodable image."""


class ModelLoadError(GazeError, RuntimeError):
    """A gaze model or the face landmarker could not be loaded."""


# --------------------------------------------------------------------------- networks

def _resnet_parts():
    import torch
    from torch import nn

    class BasicBlock(nn.Module):
        def __init__(self, cin: int, cout: int, stride: int) -> None:
            super().__init__()
            self.conv1 = nn.Conv2d(cin, cout, 3, stride, 1, bias=False)
            self.bn1 = nn.BatchNorm2d(cout)
            self.conv2 = nn.Conv2d(cout, cout, 3, 1, 1, bias=False)
            self.bn2 = nn.BatchNorm2d(cout)
            self.relu = nn.ReLU(inplace=True)
            self.downsample = None
            if stride != 1 or cin != cout:
                self.downsample = nn.Sequential(nn.Conv2d(cin, cout, 1, stride, bias=False), nn.BatchNorm2d(cout))

        def forward(self, x):
            identity = x if self.downsample is None else self.downsample(x)
            out = self.relu(self.bn1(self.conv1(x)))
            return self.relu(self.bn2(self.conv2(out)) + identity)

    def stem_and_layers(n_stages: int) -> dict:
        widths = [64, 128, 256, 512][:n_stages]
        mods = {
            "conv1": nn.Conv2d(3, 64, 7, 2, 3, bias=False),
            "bn1": nn.BatchNorm2d(64),
            "relu": nn.ReLU(inplace=True),
            "maxpool": nn.MaxPool2d(3, 2, 1),
        }
        cin = 64
        for i, w in enumerate(widths):
            mods[f"layer{i + 1}"] = nn.Sequential(BasicBlock(cin, w, 1 if i == 0 else 2), BasicBlock(w, w, 1))
            cin = w
        return mods

    return torch, nn, stem_and_layers


def build_mpiifacegaze_net():
    """Truncated ResNet-18 (stages 1-3) with a spatial-weights head (ptgaze resnet_simple)."""
    torch, nn, stem_and_layers = _resnet_parts()
    import torch.nn.functional as F  # noqa: N812

    class Trunk(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            for k, m in stem_and_layers(3).items():
                setattr(self, k, m)

        def forward(self, x):
            x = self.maxpool(self.relu(self.bn1(self.conv1(x))))
            return self.layer3(self.layer2(self.layer1(x)))

    class Net(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.feature_extractor = Trunk()
            self.conv = nn.Conv2d(256, 1, 1)
            self.fc = nn.Linear(256 * 14 * 14, 2)

        def forward(self, x):
            x = self.feature_extractor(x)
            x = x * F.relu(self.conv(x))
            return self.fc(x.flatten(1))

    return Net()


def build_ethxgaze_net():
    """Standard ResNet-18 with a 2-unit head (timm "resnet18", num_classes=2)."""
    torch, nn, stem_and_layers = _resnet_parts()

    class Net(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            for k, m in stem_and_layers(4).items():
                setattr(self, k, m)
            self.fc = nn.Linear(512, 2)

        def forward(self, x):
            x = self.maxpool(self.relu(self.bn1(self.conv1(x))))
            x = self.layer4(self.layer3(self.layer2(self.layer1(x))))
            return self.fc(x.mean(dim=(2, 3)))

    return Net()


@dataclass(frozen=True)
class ModelSpec:
    """How a model expects its normalised face (ptgaze configs and normalised camera files)."""

    name: str
    build: object
    focal: float
    distance: float
    center: str  # "mouth": eye + mouth corners (MPIIFaceGaze); "nose": eye corners + nose (ETH-XGaze)
    rgb: bool
    mean: tuple[float, float, float]
    std: tuple[float, float, float]


SPECS = {
    "MPIIFaceGaze": ModelSpec("MPIIFaceGaze", build_mpiifacegaze_net, 1600.0, 1.0, "mouth", False,
                              (0.406, 0.456, 0.485), (0.225, 0.224, 0.229)),  # BGR order
    "ETH-XGaze": ModelSpec("ETH-XGaze", build_ethxgaze_net, 960.0, 0.6, "nose", True,
                           (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),  # RGB order
}


# --------------------------------------------------------------------------- geometry

def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


def gaze_angles_to_vector(pitch: float, yaw: float) -> np.ndarray:
    return np.array([-math.cos(pitch) * math.sin(yaw), -math.sin(pitch), -math.cos(pitch) * math.cos(yaw)])


def vector_to_view_angles(gaze: np.ndarray) -> tuple[float, float]:
    """(horizontal, vertical) degrees from the camera's view: + horizontal = image right, + vertical = up."""
    g = _unit(gaze)
    return math.degrees(math.atan2(g[0], -g[2])), math.degrees(math.asin(max(-1.0, min(1.0, -g[1]))))


def angle_between_deg(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(_unit(a), _unit(b)))))))


def classify(horizontal_deg: float, vertical_deg: float) -> tuple[str, float]:
    """Map angles (camera view; + horizontal = image right, + vertical = up) to a direction.

    Returns (direction, margin_deg): how far the estimate is from the nearest band edge.
    """
    inside_h = CENTER_H_DEG - abs(horizontal_deg)
    inside_v = min(CENTER_UP_DEG - vertical_deg, vertical_deg + CENTER_DOWN_DEG)
    if inside_h >= 0 and inside_v >= 0:
        return "toward_screen", min(inside_h, inside_v)
    h_out, v_out = -inside_h, -inside_v
    if h_out >= v_out:
        # Image right is the candidate's own left (the backend sees unmirrored frames).
        return ("left" if horizontal_deg > 0 else "right"), h_out
    return ("up" if vertical_deg > 0 else "down"), v_out


def _margin_confidence(margin_deg: float) -> float:
    # 0.5 on a band edge, rising to 0.95 at 15 degrees inside a band. Not a calibrated probability.
    return 0.5 + 0.45 * min(max(margin_deg, 0.0), 15.0) / 15.0


# --------------------------------------------------------------------------- estimator

@dataclass
class FaceGeometry:
    head_rot: np.ndarray  # 3x3
    model3d: np.ndarray  # 468x3 landmarks in camera coordinates (metres)
    landmarks2d: np.ndarray


@dataclass
class VectorEstimate:
    """Ensemble gaze in camera coordinates, or why there is none."""

    gaze: np.ndarray | None
    per_model: dict[str, np.ndarray]
    spread_deg: float = 0.0
    reason: str = ""
    face_detected: bool = False


class GazeEstimator:
    """Loads the face landmarker and the gaze models once; call estimate() per frame sequence."""

    def __init__(self, model_dirs: list[str | Path], landmarker_path: str | Path, flip_tta: bool = True) -> None:
        self.landmarker_path = Path(landmarker_path)
        if not self.landmarker_path.is_file():
            raise ModelLoadError(f"Face landmarker not found: {self.landmarker_path}. See README.md (Models) to download it.")
        if not model_dirs:
            raise ModelLoadError("No gaze model configured.")
        try:
            import cv2
            import mediapipe as mp
            import torch
            from mediapipe.tasks.python import BaseOptions, vision
            from safetensors import safe_open
            from safetensors.torch import load_file
        except ImportError as exc:
            raise ModelLoadError(f'Gaze estimation needs mediapipe and torch ({exc}): pip install -e "../models[visual]"') from exc
        self._cv2, self._mp, self._torch = cv2, mp, torch
        self.flip_tta = flip_tta

        self.models: list[tuple[ModelSpec, object]] = []
        for d in model_dirs:
            weights = Path(d) / "model.safetensors"
            if not weights.is_file():
                raise ModelLoadError(f"Gaze model not found: {weights}. See README.md (Models) to download it.")
            try:
                with safe_open(str(weights), "pt") as f:
                    mode = (f.metadata() or {}).get("mode", "")
                spec = SPECS[mode]
                net = spec.build()
                net.load_state_dict(load_file(str(weights)), strict=True)
                net.eval()
            except KeyError as exc:
                raise ModelLoadError(f"{weights}: unknown gaze model mode {exc}; expected one of {list(SPECS)}") from exc
            except Exception as exc:  # noqa: BLE001 - one clear error for any loading failure
                raise ModelLoadError(f"Could not load the gaze model {weights}: {exc}") from exc
            self.models.append((spec, net))

        try:
            options = vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(self.landmarker_path)),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
            )
            self.landmarker = vision.FaceLandmarker.create_from_options(options)
        except Exception as exc:  # noqa: BLE001
            raise ModelLoadError(f"Could not load the face landmarker: {exc}") from exc

        from ie_models.visual_analysis.face_model import (
            LANDMARKS_3D, LEYE_INDICES, MOUTH_INDICES, NOSE_INDICES, REYE_INDICES,
        )

        self._template = LANDMARKS_3D
        self._centers = {
            "mouth": np.concatenate([REYE_INDICES, LEYE_INDICES, MOUTH_INDICES]),
            "nose": np.concatenate([REYE_INDICES, LEYE_INDICES, NOSE_INDICES]),
        }
        self._eye_outer = (int(REYE_INDICES[0]), int(LEYE_INDICES[1]))  # 33, 263
        self._lock = threading.Lock()  # FaceLandmarker is not thread-safe
        names = " + ".join(s.name for s, _ in self.models)
        self.model_name = f"Gaze ensemble ({names}){' with flip TTA' if flip_tta else ''} + MediaPipe Face Landmarker"

    # -- input
    def decode(self, data: bytes) -> np.ndarray:
        if not data:
            raise InvalidFrameError("A frame is empty.")
        image = self._cv2.imdecode(np.frombuffer(data, np.uint8), self._cv2.IMREAD_COLOR)
        if image is None:
            raise InvalidFrameError("A frame could not be decoded as an image (send JPEG or PNG).")
        h, w = image.shape[:2]
        scale = MAX_SIDE_PX / max(h, w)
        if scale < 1:
            image = self._cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=self._cv2.INTER_AREA)
        return image

    def _landmarks(self, bgr: np.ndarray) -> np.ndarray | None:
        rgb = np.ascontiguousarray(bgr[:, :, ::-1])
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        with self._lock:
            result = self.landmarker.detect(mp_image)
        if not result.face_landmarks:
            return None
        h, w = bgr.shape[:2]
        return np.array([(p.x * w, p.y * h) for p in result.face_landmarks[0][:468]], dtype=np.float64)

    @staticmethod
    def default_camera(width: int, height: int) -> np.ndarray:
        # Webcam intrinsics are unknown: assume focal length = image width, centre at the middle.
        return np.array([[width, 0, width / 2], [0, width, height / 2], [0, 0, 1]], dtype=np.float64)

    def _geometry(self, pts: np.ndarray, camera: np.ndarray) -> FaceGeometry | None:
        cv2 = self._cv2
        ok, rvec, tvec = cv2.solvePnP(
            self._template, pts, camera, np.zeros((1, 5)),
            np.zeros(3), np.array([0.0, 0.0, 1.0]), useExtrinsicGuess=True, flags=cv2.SOLVEPNP_ITERATIVE,
        )
        if not ok:
            return None
        head_rot, _ = cv2.Rodrigues(np.asarray(rvec, dtype=np.float64).reshape(3))
        model3d = self._template @ head_rot.T + np.asarray(tvec, dtype=np.float64).reshape(3)
        return FaceGeometry(head_rot, model3d, pts)

    def _normalize(self, bgr: np.ndarray, geo: FaceGeometry, camera: np.ndarray, spec: ModelSpec):
        center = geo.model3d[self._centers[spec.center]].mean(axis=0)
        z = _unit(center)
        y = _unit(np.cross(z, geo.head_rot[:, 0]))
        x = _unit(np.cross(y, z))
        norm_rot = np.vstack([x, y, z])
        norm_cam = np.array([[spec.focal, 0, 112.0], [0, spec.focal, 112.0], [0, 0, 1.0]])
        scale = np.diag([1.0, 1.0, spec.distance / np.linalg.norm(center)])
        warp = norm_cam @ scale @ norm_rot @ np.linalg.inv(camera)
        face = self._cv2.warpPerspective(bgr, warp, (NORMALIZED_SIZE, NORMALIZED_SIZE))
        return face, norm_rot

    def _to_tensor(self, face_bgr: np.ndarray, spec: ModelSpec):
        img = face_bgr[:, :, ::-1] if spec.rgb else face_bgr
        arr = (img.astype(np.float32) / 255.0 - np.array(spec.mean, np.float32)) / np.array(spec.std, np.float32)
        return self._torch.from_numpy(np.ascontiguousarray(arr.transpose(2, 0, 1)))

    def _predict(self, spec: ModelSpec, net, face_bgr: np.ndarray) -> tuple[float, float]:
        batch = [self._to_tensor(face_bgr, spec)]
        if self.flip_tta:
            batch.append(self._to_tensor(np.ascontiguousarray(face_bgr[:, ::-1]), spec))
        with self._torch.no_grad():
            out = net(self._torch.stack(batch)).numpy()
        pitch, yaw = float(out[0, 0]), float(out[0, 1])
        if self.flip_tta:  # mirroring the face mirrors the yaw; pitch is unchanged
            pitch, yaw = (pitch + float(out[1, 0])) / 2, (yaw - float(out[1, 1])) / 2
        return pitch, yaw

    def _gate(self, bgr: np.ndarray, geo: FaceGeometry, camera: np.ndarray) -> str:
        a, b = self._eye_outer
        if np.linalg.norm(geo.landmarks2d[a] - geo.landmarks2d[b]) < MIN_EYE_DISTANCE_PX:
            return "face too small in the frame"
        head_pitch, head_yaw = self.head_pose_deg(geo)
        if abs(head_yaw) > MAX_HEAD_YAW_DEG:
            return "head turned too far to the side"
        if abs(head_pitch) > MAX_HEAD_PITCH_DEG:
            return "head tilted too far up or down"
        return ""

    def head_pose_deg(self, geo: FaceGeometry) -> tuple[float, float]:
        """Head (pitch, yaw) relative to the camera ray through the face; (0, 0) = facing the camera.

        MPIIGaze definition: the z axis of (normalising rotation x head rotation).
        """
        z = _unit(geo.model3d[self._centers["mouth"]].mean(axis=0))
        y = _unit(np.cross(z, geo.head_rot[:, 0]))
        x = _unit(np.cross(y, z))
        zh = (np.vstack([x, y, z]) @ geo.head_rot)[:, 2]
        return math.degrees(math.asin(max(-1.0, min(1.0, zh[1])))), math.degrees(math.atan2(zh[0], zh[2]))

    def gaze_vector(self, bgr: np.ndarray, camera: np.ndarray | None = None) -> VectorEstimate:
        """Ensemble gaze (unit vector, camera coordinates) for one frame, or the reason there is none."""
        pts = self._landmarks(bgr)
        if pts is None:
            return VectorEstimate(None, {}, reason="no face found")
        h, w = bgr.shape[:2]
        camera = self.default_camera(w, h) if camera is None else camera
        geo = self._geometry(pts, camera)
        if geo is None:
            return VectorEstimate(None, {}, reason="head pose could not be estimated", face_detected=True)
        reason = self._gate(bgr, geo, camera)
        if reason:
            return VectorEstimate(None, {}, reason=reason, face_detected=True)
        per_model: dict[str, np.ndarray] = {}
        for spec, net in self.models:
            face, norm_rot = self._normalize(bgr, geo, camera, spec)
            if spec is self.models[0][0]:
                gray = self._cv2.cvtColor(face, self._cv2.COLOR_BGR2GRAY)
                if self._cv2.Laplacian(gray, self._cv2.CV_64F).var() < MIN_SHARPNESS:
                    return VectorEstimate(None, {}, reason="face too blurry", face_detected=True)
            pitch, yaw = self._predict(spec, net, face)
            per_model[spec.name] = _unit(norm_rot.T @ gaze_angles_to_vector(pitch, yaw))
        vectors = list(per_model.values())
        gaze = _unit(np.mean(vectors, axis=0))
        spread = max((angle_between_deg(v, gaze) for v in vectors), default=0.0) * (2 if len(vectors) == 2 else 1)
        return VectorEstimate(gaze, per_model, spread_deg=spread, face_detected=True)

    def analyze_frame(self, bgr: np.ndarray) -> tuple[GazeFrame, np.ndarray | None]:
        est = self.gaze_vector(bgr)
        if est.gaze is None:
            return GazeFrame(face_detected=est.face_detected, reason=est.reason), None
        h_deg, v_deg = vector_to_view_angles(est.gaze)
        direction, margin = classify(h_deg, v_deg)
        conf = _margin_confidence(margin)
        if len(est.per_model) > 1:  # models that disagree make the estimate less certain
            conf *= 1.0 - 0.5 * min(est.spread_deg / DISAGREEMENT_DEG, 1.0)
        frame = GazeFrame(
            face_detected=True, direction=direction, horizontal_deg=round(h_deg, 1), vertical_deg=round(v_deg, 1),
            confidence=round(conf, 3), model_spread_deg=round(est.spread_deg, 1),
        )
        return frame, est.gaze

    def estimate(self, frames: list[bytes]) -> GazeResult:
        if not frames:
            raise InvalidFrameError("Send at least one frame.")
        if len(frames) > MAX_FRAMES:
            raise InvalidFrameError(f"Send at most {MAX_FRAMES} frames per request.")
        images = [self.decode(f) for f in frames]  # validate all before running the models
        analysed = [self.analyze_frame(img) for img in images]
        return summarize([f for f, _ in analysed], [v for _, v in analysed], self.model_name)


def summarize(frames: list[GazeFrame], vectors: list[np.ndarray | None] | None = None, model: str = "") -> GazeResult:
    """Combine a short sequence: average the frames' gaze vectors (temporal smoothing), classify
    the average, and set confidence = share of frames agreeing with it x their mean confidence."""
    usable = [(f, v) for f, v in zip(frames, vectors or [None] * len(frames)) if f.direction]
    if not usable:
        return GazeResult(direction=None, confidence=0.0, frames=frames,
                          face_detected=any(f.face_detected for f in frames), model=model)
    vecs = [v for _, v in usable if v is not None]
    if vecs:
        h_deg, v_deg = vector_to_view_angles(np.mean(vecs, axis=0))
        direction, _ = classify(h_deg, v_deg)
    else:  # no vectors (e.g. results rebuilt from stored frames): majority vote
        direction = Counter(f.direction for f, _ in usable).most_common(1)[0][0]
        agree = [f for f, _ in usable if f.direction == direction]
        h_deg = sum(f.horizontal_deg for f in agree) / len(agree)
        v_deg = sum(f.vertical_deg for f in agree) / len(agree)
    agreeing = [f for f, _ in usable if f.direction == direction]
    agreement = len(agreeing) / len(frames)  # frames without a usable estimate count against confidence
    mean_conf = sum(f.confidence for f in agreeing) / len(agreeing) if agreeing else 0.0
    return GazeResult(
        direction=direction,
        confidence=round(agreement * mean_conf, 3),
        horizontal_deg=round(h_deg, 1),
        vertical_deg=round(v_deg, 1),
        frames=frames,
        face_detected=True,
        model=model,
    )


_load_lock = threading.Lock()


@lru_cache(maxsize=2)
def _cached_estimator(model_dirs: tuple[str, ...], landmarker_path: str) -> GazeEstimator:
    # Failed loads raise and are not cached, so fixing the files works on the next call.
    return GazeEstimator(list(model_dirs), landmarker_path)


def load_estimator(model_dirs: str | Path | list[str | Path], landmarker_path: str | Path) -> GazeEstimator:
    dirs = [model_dirs] if isinstance(model_dirs, (str, Path)) else list(model_dirs)
    # Serialise the first load: concurrent requests must not load the models twice at once.
    with _load_lock:
        return _cached_estimator(tuple(str(Path(d).resolve()) for d in dirs), str(Path(landmarker_path).resolve()))


def estimate_gaze(frames: list[bytes], model_dirs: str | Path | list[str | Path], landmarker_path: str | Path) -> GazeResult:
    """Entry point: validate the request, load the models once, return the combined estimate."""
    if not frames:
        raise InvalidFrameError("Send at least one frame.")
    if len(frames) > MAX_FRAMES:
        raise InvalidFrameError(f"Send at most {MAX_FRAMES} frames per request.")
    return load_estimator(model_dirs, landmarker_path).estimate(frames)
