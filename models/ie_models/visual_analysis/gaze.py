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
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

import math  # load basic maths functions
import threading  # load tools to run work at the same time
from collections import Counter  # load Counter from extra list and counting tools
from dataclasses import dataclass  # load dataclass from tools to make simple data classes
from functools import lru_cache  # load lru_cache from function helper tools
from pathlib import Path  # load Path from file path tools

import numpy as np  # load NumPy, for fast maths on lists of numbers

from ie_models.common.types import GazeFrame, GazeResult  # load GazeFrame, GazeResult from our own "types" file

MAX_FRAMES = 5  # at most 5 pictures at once
MAX_SIDE_PX = 1280  # larger frames are scaled down before analysis
NORMALIZED_SIZE = 224  # the face picture given to the models is 224 x 224 pixels

# Direction bands in degrees, from the camera's point of view. A webcam usually sits above
# the screen, so looking at the screen reads as slightly downward.
CENTER_H_DEG = 15.0  # up to 15 degrees to the side still counts as the screen
CENTER_UP_DEG = 12.0  # up to 12 degrees upwards
CENTER_DOWN_DEG = 25.0  # up to 25 degrees downwards

DIRECTIONS = ("toward_screen", "left", "right", "up", "down")  # the five possible directions

# Frame-quality gates. Beyond these, appearance-based gaze models are trained on few or no
# examples, so an estimate would be guesswork.
MIN_EYE_DISTANCE_PX = 25.0  # distance between the outer eye corners in the frame
MAX_HEAD_YAW_DEG = 45.0  # largest head turn to the side
MAX_HEAD_PITCH_DEG = 35.0  # largest head tilt up or down
MIN_SHARPNESS = 8.0  # variance of the Laplacian of the normalised grey face
# Models disagreeing by this many degrees or more halve the frame's confidence.
DISAGREEMENT_DEG = 12.0  # this much difference halves the confidence


class GazeError(Exception):  # our own error type: gaze error
    """Base class for gaze estimation errors."""


class InvalidFrameError(GazeError, ValueError):  # our own error type: invalid frame
    """No frames, too many frames, or a frame that is not a decodable image."""


class ModelLoadError(GazeError, RuntimeError):  # our own error type: model load
    """A gaze model or the face landmarker could not be loaded."""


# --------------------------------------------------------------------------- networks

def _resnet_parts():  # the building blocks of both networks
    import torch  # load PyTorch, the deep learning library
    from torch import nn  # load nn from PyTorch, the deep learning library

    class BasicBlock(nn.Module):  # one block of a ResNet (Residual Network)
        def __init__(self, cin: int, cout: int, stride: int) -> None:  # number of channels in and out, and step size
            super().__init__()  # set up the PyTorch part
            self.conv1 = nn.Conv2d(cin, cout, 3, stride, 1, bias=False)  # first layer that looks for picture patterns
            self.bn1 = nn.BatchNorm2d(cout)  # keeps the numbers in a good range
            self.conv2 = nn.Conv2d(cout, cout, 3, 1, 1, bias=False)  # second pattern layer
            self.bn2 = nn.BatchNorm2d(cout)  # keeps the numbers in a good range
            self.relu = nn.ReLU(inplace=True)  # sets negative numbers to zero
            self.downsample = None  # normally the shortcut needs no change
            if stride != 1 or cin != cout:  # does the size change?
                self.downsample = nn.Sequential(nn.Conv2d(cin, cout, 1, stride, bias=False), nn.BatchNorm2d(cout))  # then change the shortcut to the same size

        def forward(self, x):  # how data goes through the block
            identity = x if self.downsample is None else self.downsample(x)  # the shortcut
            out = self.relu(self.bn1(self.conv1(x)))  # first layer
            return self.relu(self.bn2(self.conv2(out)) + identity)  # second layer, plus the shortcut

    def stem_and_layers(n_stages: int) -> dict:  # the first layer and the block groups
        widths = [64, 128, 256, 512][:n_stages]  # number of channels in each group
        mods = {  # collects the parts
            "conv1": nn.Conv2d(3, 64, 7, 2, 3, bias=False),  # first pattern layer for the colour picture
            "bn1": nn.BatchNorm2d(64),  # keeps the numbers in a good range
            "relu": nn.ReLU(inplace=True),  # sets negative numbers to zero
            "maxpool": nn.MaxPool2d(3, 2, 1),  # makes the picture smaller
        }  # end of mods
        cin = 64  # 64 channels come in
        for i, w in enumerate(widths):  # go through the groups
            mods[f"layer{i + 1}"] = nn.Sequential(BasicBlock(cin, w, 1 if i == 0 else 2), BasicBlock(w, w, 1))  # two blocks per group
            cin = w  # the channels for the next group
        return mods  # give back the parts

    return torch, nn, stem_and_layers  # give back what both networks need


def build_mpiifacegaze_net():  # build the first gaze network
    """Truncated ResNet-18 (stages 1-3) with a spatial-weights head (ptgaze resnet_simple)."""
    torch, nn, stem_and_layers = _resnet_parts()  # get the building blocks
    import torch.nn.functional as F  # noqa: N812

    class Trunk(nn.Module):  # the part that finds patterns in the face
        def __init__(self) -> None:  # set it up
            super().__init__()  # set up the PyTorch part
            for k, m in stem_and_layers(3).items():  # only the first three groups
                setattr(self, k, m)  # add each part

        def forward(self, x):  # how the picture goes through it
            x = self.maxpool(self.relu(self.bn1(self.conv1(x))))  # first layers
            return self.layer3(self.layer2(self.layer1(x)))  # the three groups

    class Net(nn.Module):  # the whole network
        def __init__(self) -> None:  # set it up
            super().__init__()  # set up the PyTorch part
            self.feature_extractor = Trunk()  # the pattern part
            self.conv = nn.Conv2d(256, 1, 1)  # learns which face areas matter
            self.fc = nn.Linear(256 * 14 * 14, 2)  # gives two numbers: up-down and left-right

        def forward(self, x):  # how the picture goes through it
            x = self.feature_extractor(x)  # find the patterns
            x = x * F.relu(self.conv(x))  # give important face areas more weight
            return self.fc(x.flatten(1))  # calculate the two angles

    return Net()  # give back the network


def build_ethxgaze_net():  # build the second gaze network
    """Standard ResNet-18 with a 2-unit head (timm "resnet18", num_classes=2)."""
    torch, nn, stem_and_layers = _resnet_parts()  # get the building blocks

    class Net(nn.Module):  # the whole network
        def __init__(self) -> None:  # set it up
            super().__init__()  # set up the PyTorch part
            for k, m in stem_and_layers(4).items():  # all four groups
                setattr(self, k, m)  # add each part
            self.fc = nn.Linear(512, 2)  # gives two numbers: up-down and left-right

        def forward(self, x):  # how the picture goes through it
            x = self.maxpool(self.relu(self.bn1(self.conv1(x))))  # first layers
            x = self.layer4(self.layer3(self.layer2(self.layer1(x))))  # the four groups
            return self.fc(x.mean(dim=(2, 3)))  # average over the picture, then the two angles

    return Net()  # give back the network


@dataclass(frozen=True)  # make a simple data class that cannot be changed later
class ModelSpec:  # what a model needs to know about its picture
    """How a model expects its normalised face (ptgaze configs and normalised camera files)."""

    name: str  # the model's name
    build: object  # the function that builds it
    focal: float  # zoom of the imagined camera
    distance: float  # distance of the imagined camera
    center: str  # "mouth": eye + mouth corners (MPIIFaceGaze); "nose": eye corners + nose (ETH-XGaze)
    rgb: bool  # red-green-blue colour order?
    mean: tuple[float, float, float]  # average colours of the training pictures
    std: tuple[float, float, float]  # colour spread of the training pictures


SPECS = {  # the two models we use
    "MPIIFaceGaze": ModelSpec("MPIIFaceGaze", build_mpiifacegaze_net, 1600.0, 1.0, "mouth", False,  # the first model with its camera values
                              (0.406, 0.456, 0.485), (0.225, 0.224, 0.229)),  # BGR order
    "ETH-XGaze": ModelSpec("ETH-XGaze", build_ethxgaze_net, 960.0, 0.6, "nose", True,  # the second model with its camera values
                           (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),  # RGB order
}  # end of SPECS


# --------------------------------------------------------------------------- geometry

def _unit(v: np.ndarray) -> np.ndarray:  # make an arrow one unit long
    return v / np.linalg.norm(v)  # divide by its length


def gaze_angles_to_vector(pitch: float, yaw: float) -> np.ndarray:  # turn two angles into an arrow
    return np.array([-math.cos(pitch) * math.sin(yaw), -math.sin(pitch), -math.cos(pitch) * math.cos(yaw)])  # with sine and cosine


def vector_to_view_angles(gaze: np.ndarray) -> tuple[float, float]:  # turn an arrow into two angles
    """(horizontal, vertical) degrees from the camera's view: + horizontal = image right, + vertical = up."""
    g = _unit(gaze)  # make it one unit long
    return math.degrees(math.atan2(g[0], -g[2])), math.degrees(math.asin(max(-1.0, min(1.0, -g[1]))))  # left-right and up-down in degrees


def angle_between_deg(a: np.ndarray, b: np.ndarray) -> float:  # the angle between two arrows
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(_unit(a), _unit(b)))))))  # calculated from their product


def classify(horizontal_deg: float, vertical_deg: float) -> tuple[str, float]:  # choose the direction from the angles
    """Map angles (camera view; + horizontal = image right, + vertical = up) to a direction.

    Returns (direction, margin_deg): how far the estimate is from the nearest band edge.
    """
    inside_h = CENTER_H_DEG - abs(horizontal_deg)  # how far inside the side limits
    inside_v = min(CENTER_UP_DEG - vertical_deg, vertical_deg + CENTER_DOWN_DEG)  # how far inside the up and down limits
    if inside_h >= 0 and inside_v >= 0:  # inside both?
        return "toward_screen", min(inside_h, inside_v)  # looking at the screen
    h_out, v_out = -inside_h, -inside_v  # how far outside
    if h_out >= v_out:  # is it more sideways?
        # Image right is the candidate's own left (the backend sees unmirrored frames).
        return ("left" if horizontal_deg > 0 else "right"), h_out  # left or right
    return ("up" if vertical_deg > 0 else "down"), v_out  # otherwise up or down


def _margin_confidence(margin_deg: float) -> float:  # how sure a direction is
    # 0.5 on a band edge, rising to 0.95 at 15 degrees inside a band. Not a calibrated probability.
    return 0.5 + 0.45 * min(max(margin_deg, 0.0), 15.0) / 15.0  # more sure when further away from a limit


# --------------------------------------------------------------------------- estimator

@dataclass  # make a simple class that only holds data
class FaceGeometry:  # the position of a face in space
    head_rot: np.ndarray  # 3x3
    model3d: np.ndarray  # 468x3 landmarks in camera coordinates (metres)
    landmarks2d: np.ndarray  # the points in the picture


@dataclass  # make a simple class that only holds data
class VectorEstimate:  # the combined looking direction
    """Ensemble gaze in camera coordinates, or why there is none."""

    gaze: np.ndarray | None  # the arrow of the direction
    per_model: dict[str, np.ndarray]  # the arrow of each model
    spread_deg: float = 0.0  # how much the models disagree
    reason: str = ""  # why there is no result
    face_detected: bool = False  # was a face found?


class GazeEstimator:  # finds the looking direction
    """Loads the face landmarker and the gaze models once; call estimate() per frame sequence."""

    def __init__(self, model_dirs: list[str | Path], landmarker_path: str | Path, flip_tta: bool = True) -> None:  # load the models; also use a mirrored picture
        self.landmarker_path = Path(landmarker_path)  # remember the landmarker path
        if not self.landmarker_path.is_file():  # is the face finder missing?
            raise ModelLoadError(f"Face landmarker not found: {self.landmarker_path}. See README.md (Models) to download it.")  # stop with this error: model load
        if not model_dirs:  # are there no gaze models?
            raise ModelLoadError("No gaze model configured.")  # stop with this error: model load
        try:  # try the steps below and catch any error
            import cv2  # load OpenCV, the image library
            import mediapipe as mp  # load mediapipe
            import torch  # load PyTorch, the deep learning library
            from mediapipe.tasks.python import BaseOptions, vision  # load BaseOptions, vision from mediapipe.tasks.python
            from safetensors import safe_open  # load safe_open from safetensors
            from safetensors.torch import load_file  # load load_file from safe model weight file tools
        except ImportError as exc:  # if this error happens: import
            raise ModelLoadError(f'Gaze estimation needs mediapipe and torch ({exc}): pip install -e "../models[visual]"') from exc  # stop with this error: model load
        self._cv2, self._mp, self._torch = cv2, mp, torch  # keep the three libraries
        self.flip_tta = flip_tta  # remember the flip tta

        self.models: list[tuple[ModelSpec, object]] = []  # the loaded models
        for d in model_dirs:  # go through the model folders
            weights = Path(d) / "model.safetensors"  # the weights file
            if not weights.is_file():  # is it missing?
                raise ModelLoadError(f"Gaze model not found: {weights}. See README.md (Models) to download it.")  # stop with this error: model load
            try:  # try the steps below and catch any error
                with safe_open(str(weights), "pt") as f:  # open the file
                    mode = (f.metadata() or {}).get("mode", "")  # read which model it is
                spec = SPECS[mode]  # find its settings
                net = spec.build()  # build the empty network
                net.load_state_dict(load_file(str(weights)), strict=True)  # fill in the learned numbers
                net.eval()  # ready for use and not for training
            except KeyError as exc:  # if this error happens: key
                raise ModelLoadError(f"{weights}: unknown gaze model mode {exc}; expected one of {list(SPECS)}") from exc  # stop with this error: model load
            except Exception as exc:  # noqa: BLE001 - one clear error for any loading failure
                raise ModelLoadError(f"Could not load the gaze model {weights}: {exc}") from exc  # stop with this error: model load
            self.models.append((spec, net))  # keep the model

        try:  # try the steps below and catch any error
            options = vision.FaceLandmarkerOptions(  # settings of the face finder
                base_options=BaseOptions(model_asset_path=str(self.landmarker_path)),  # its model file
                running_mode=vision.RunningMode.IMAGE,  # for single pictures
                num_faces=1,  # look for one face
            )  # end of options
            self.landmarker = vision.FaceLandmarker.create_from_options(options)  # start the face finder
        except Exception as exc:  # noqa: BLE001
            raise ModelLoadError(f"Could not load the face landmarker: {exc}") from exc  # stop with this error: model load

        from ie_models.visual_analysis.face_model import (  # load these names from our own "face_model" file
            LANDMARKS_3D, LEYE_INDICES, MOUTH_INDICES, NOSE_INDICES, REYE_INDICES,  # the points of the average face and their numbers
        )  # end of this part

        self._template = LANDMARKS_3D  # keep the average face
        self._centers = {  # the points used to find the middle of the face
            "mouth": np.concatenate([REYE_INDICES, LEYE_INDICES, MOUTH_INDICES]),  # eyes and mouth for the first model
            "nose": np.concatenate([REYE_INDICES, LEYE_INDICES, NOSE_INDICES]),  # eyes and nose for the second model
        }  # end of _centers
        self._eye_outer = (int(REYE_INDICES[0]), int(LEYE_INDICES[1]))  # 33, 263
        self._lock = threading.Lock()  # FaceLandmarker is not thread-safe
        names = " + ".join(s.name for s, _ in self.models)  # the names of the models
        self.model_name = f"Gaze ensemble ({names}){' with flip TTA' if flip_tta else ''} + MediaPipe Face Landmarker"  # the name shown to the user

    # -- input
    def decode(self, data: bytes) -> np.ndarray:  # read a picture
        if not data:  # is it empty?
            raise InvalidFrameError("A frame is empty.")  # stop with this error: invalid frame
        image = self._cv2.imdecode(np.frombuffer(data, np.uint8), self._cv2.IMREAD_COLOR)  # decode the picture
        if image is None:  # did that fail?
            raise InvalidFrameError("A frame could not be decoded as an image (send JPEG or PNG).")  # stop with this error: invalid frame
        h, w = image.shape[:2]  # height and width
        scale = MAX_SIDE_PX / max(h, w)  # how much to shrink it
        if scale < 1:  # is it too large?
            image = self._cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=self._cv2.INTER_AREA)  # make it smaller
        return image  # give back the picture

    def _landmarks(self, bgr: np.ndarray) -> np.ndarray | None:  # find the face points
        rgb = np.ascontiguousarray(bgr[:, :, ::-1])  # change the colour order
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)  # in the form MediaPipe needs
        with self._lock:  # only one thread may do this at a time
            result = self.landmarker.detect(mp_image)  # look for the face
        if not result.face_landmarks:  # was none found?
            return None  # give back nothing
        h, w = bgr.shape[:2]  # height and width
        return np.array([(p.x * w, p.y * h) for p in result.face_landmarks[0][:468]], dtype=np.float64)  # the points in pixels

    @staticmethod  # this function needs no object
    def default_camera(width: int, height: int) -> np.ndarray:  # an estimated camera
        # Webcam intrinsics are unknown: assume focal length = image width, centre at the middle.
        return np.array([[width, 0, width / 2], [0, width, height / 2], [0, 0, 1]], dtype=np.float64)  # zoom and middle point

    def _geometry(self, pts: np.ndarray, camera: np.ndarray) -> FaceGeometry | None:  # find the position of the head
        cv2 = self._cv2  # shorter name for OpenCV
        ok, rvec, tvec = cv2.solvePnP(  # fit the average face to the points
            self._template, pts, camera, np.zeros((1, 5)),  # the average face, the points and the camera
            np.zeros(3), np.array([0.0, 0.0, 1.0]), useExtrinsicGuess=True, flags=cv2.SOLVEPNP_ITERATIVE,  # start with a face looking at the camera
        )  # end of this part
        if not ok:  # did that fail?
            return None  # give back nothing
        head_rot, _ = cv2.Rodrigues(np.asarray(rvec, dtype=np.float64).reshape(3))  # the turn of the head
        model3d = self._template @ head_rot.T + np.asarray(tvec, dtype=np.float64).reshape(3)  # the average face at the real position
        return FaceGeometry(head_rot, model3d, pts)  # give back everything

    def _normalize(self, bgr: np.ndarray, geo: FaceGeometry, camera: np.ndarray, spec: ModelSpec):  # cut out the face as if seen from the front
        center = geo.model3d[self._centers[spec.center]].mean(axis=0)  # the middle of the face
        z = _unit(center)  # forward direction to the face
        y = _unit(np.cross(z, geo.head_rot[:, 0]))  # down direction
        x = _unit(np.cross(y, z))  # right direction
        norm_rot = np.vstack([x, y, z])  # the three directions together
        norm_cam = np.array([[spec.focal, 0, 112.0], [0, spec.focal, 112.0], [0, 0, 1.0]])  # the imagined camera
        scale = np.diag([1.0, 1.0, spec.distance / np.linalg.norm(center)])  # move the face to a fixed distance
        warp = norm_cam @ scale @ norm_rot @ np.linalg.inv(camera)  # the whole change of the picture
        face = self._cv2.warpPerspective(bgr, warp, (NORMALIZED_SIZE, NORMALIZED_SIZE))  # apply it
        return face, norm_rot  # give back the face picture and the turn

    def _to_tensor(self, face_bgr: np.ndarray, spec: ModelSpec):  # turn the picture into numbers for the network
        img = face_bgr[:, :, ::-1] if spec.rgb else face_bgr  # the colour order the model needs
        arr = (img.astype(np.float32) / 255.0 - np.array(spec.mean, np.float32)) / np.array(spec.std, np.float32)  # scale the colours like in training
        return self._torch.from_numpy(np.ascontiguousarray(arr.transpose(2, 0, 1)))  # as PyTorch numbers

    def _predict(self, spec: ModelSpec, net, face_bgr: np.ndarray) -> tuple[float, float]:  # run one gaze model
        batch = [self._to_tensor(face_bgr, spec)]  # the face picture
        if self.flip_tta:  # also use the mirrored picture?
            batch.append(self._to_tensor(np.ascontiguousarray(face_bgr[:, ::-1]), spec))  # add it
        with self._torch.no_grad():  # no learning now
            out = net(self._torch.stack(batch)).numpy()  # run the network
        pitch, yaw = float(out[0, 0]), float(out[0, 1])  # up-down and left-right angle
        if self.flip_tta:  # mirroring the face mirrors the yaw; pitch is unchanged
            pitch, yaw = (pitch + float(out[1, 0])) / 2, (yaw - float(out[1, 1])) / 2  # average of both pictures
        return pitch, yaw  # give back the angles

    def _gate(self, bgr: np.ndarray, geo: FaceGeometry, camera: np.ndarray) -> str:  # is the picture good enough?
        a, b = self._eye_outer  # the outer eye corners
        if np.linalg.norm(geo.landmarks2d[a] - geo.landmarks2d[b]) < MIN_EYE_DISTANCE_PX:  # are the eyes too close together?
            return "face too small in the frame"  # the face is too small
        head_pitch, head_yaw = self.head_pose_deg(geo)  # the turn of the head
        if abs(head_yaw) > MAX_HEAD_YAW_DEG:  # turned too far to the side?
            return "head turned too far to the side"  # give this reason
        if abs(head_pitch) > MAX_HEAD_PITCH_DEG:  # tilted too far?
            return "head tilted too far up or down"  # give this reason
        return ""  # no problem

    def head_pose_deg(self, geo: FaceGeometry) -> tuple[float, float]:  # the turn of the head in degrees
        """Head (pitch, yaw) relative to the camera ray through the face; (0, 0) = facing the camera.

        MPIIGaze definition: the z axis of (normalising rotation x head rotation).
        """
        z = _unit(geo.model3d[self._centers["mouth"]].mean(axis=0))  # forward direction to the face
        y = _unit(np.cross(z, geo.head_rot[:, 0]))  # down direction
        x = _unit(np.cross(y, z))  # right direction
        zh = (np.vstack([x, y, z]) @ geo.head_rot)[:, 2]  # where the head points
        return math.degrees(math.asin(max(-1.0, min(1.0, zh[1])))), math.degrees(math.atan2(zh[0], zh[2]))  # as up-down and left-right angle

    def gaze_vector(self, bgr: np.ndarray, camera: np.ndarray | None = None) -> VectorEstimate:  # the looking direction in one picture
        """Ensemble gaze (unit vector, camera coordinates) for one frame, or the reason there is none."""
        pts = self._landmarks(bgr)  # find the face points
        if pts is None:  # was there no face?
            return VectorEstimate(None, {}, reason="no face found")  # give this reason
        h, w = bgr.shape[:2]  # height and width
        camera = self.default_camera(w, h) if camera is None else camera  # use an estimated camera if none is given
        geo = self._geometry(pts, camera)  # find the position of the head
        if geo is None:  # did that fail?
            return VectorEstimate(None, {}, reason="head pose could not be estimated", face_detected=True)  # give this reason
        reason = self._gate(bgr, geo, camera)  # check the quality
        if reason:  # is there a problem?
            return VectorEstimate(None, {}, reason=reason, face_detected=True)  # give the reason
        per_model: dict[str, np.ndarray] = {}  # the result of each model
        for spec, net in self.models:  # go through the models
            face, norm_rot = self._normalize(bgr, geo, camera, spec)  # cut out the face for this model
            if spec is self.models[0][0]:  # check the sharpness only once
                gray = self._cv2.cvtColor(face, self._cv2.COLOR_BGR2GRAY)  # make it grey
                if self._cv2.Laplacian(gray, self._cv2.CV_64F).var() < MIN_SHARPNESS:  # is it too blurry?
                    return VectorEstimate(None, {}, reason="face too blurry", face_detected=True)  # give this reason
            pitch, yaw = self._predict(spec, net, face)  # get the angles
            per_model[spec.name] = _unit(norm_rot.T @ gaze_angles_to_vector(pitch, yaw))  # turn them back to the real camera
        vectors = list(per_model.values())  # all arrows
        gaze = _unit(np.mean(vectors, axis=0))  # the average arrow
        spread = max((angle_between_deg(v, gaze) for v in vectors), default=0.0) * (2 if len(vectors) == 2 else 1)  # how much the models disagree
        return VectorEstimate(gaze, per_model, spread_deg=spread, face_detected=True)  # give back the result

    def analyze_frame(self, bgr: np.ndarray) -> tuple[GazeFrame, np.ndarray | None]:  # the result for one picture
        est = self.gaze_vector(bgr)  # find the direction
        if est.gaze is None:  # was there none?
            return GazeFrame(face_detected=est.face_detected, reason=est.reason), None  # give back the reason
        h_deg, v_deg = vector_to_view_angles(est.gaze)  # the two angles
        direction, margin = classify(h_deg, v_deg)  # the direction and how clear it is
        conf = _margin_confidence(margin)  # how sure it is
        if len(est.per_model) > 1:  # models that disagree make the estimate less certain
            conf *= 1.0 - 0.5 * min(est.spread_deg / DISAGREEMENT_DEG, 1.0)  # less sure when the models disagree
        frame = GazeFrame(  # build the result
            face_detected=True, direction=direction, horizontal_deg=round(h_deg, 1), vertical_deg=round(v_deg, 1),  # direction and angles
            confidence=round(conf, 3), model_spread_deg=round(est.spread_deg, 1),  # confidence and disagreement
        )  # end of frame
        return frame, est.gaze  # give back result and arrow

    def estimate(self, frames: list[bytes]) -> GazeResult:  # the result for all pictures
        if not frames:  # are there no pictures?
            raise InvalidFrameError("Send at least one frame.")  # stop with this error: invalid frame
        if len(frames) > MAX_FRAMES:  # are there too many?
            raise InvalidFrameError(f"Send at most {MAX_FRAMES} frames per request.")  # stop with this error: invalid frame
        images = [self.decode(f) for f in frames]  # validate all before running the models
        analysed = [self.analyze_frame(img) for img in images]  # analyse every picture
        return summarize([f for f, _ in analysed], [v for _, v in analysed], self.model_name)  # combine them


def summarize(frames: list[GazeFrame], vectors: list[np.ndarray | None] | None = None, model: str = "") -> GazeResult:  # combine several pictures
    """Combine a short sequence: average the frames' gaze vectors (temporal smoothing), classify
    the average, and set confidence = share of frames agreeing with it x their mean confidence."""
    usable = [(f, v) for f, v in zip(frames, vectors or [None] * len(frames)) if f.direction]  # the pictures with a result
    if not usable:  # are there none?
        return GazeResult(direction=None, confidence=0.0, frames=frames,  # no direction
                          face_detected=any(f.face_detected for f in frames), model=model)  # but tell if a face was seen
    vecs = [v for _, v in usable if v is not None]  # the arrows
    if vecs:  # are there any?
        h_deg, v_deg = vector_to_view_angles(np.mean(vecs, axis=0))  # the angles of the average arrow
        direction, _ = classify(h_deg, v_deg)  # its direction
    else:  # no vectors (e.g. results rebuilt from stored frames): majority vote
        direction = Counter(f.direction for f, _ in usable).most_common(1)[0][0]  # the direction seen most often
        agree = [f for f, _ in usable if f.direction == direction]  # the pictures that agree
        h_deg = sum(f.horizontal_deg for f in agree) / len(agree)  # their average left-right angle
        v_deg = sum(f.vertical_deg for f in agree) / len(agree)  # their average up-down angle
    agreeing = [f for f, _ in usable if f.direction == direction]  # the pictures that agree with the result
    agreement = len(agreeing) / len(frames)  # frames without a usable estimate count against confidence
    mean_conf = sum(f.confidence for f in agreeing) / len(agreeing) if agreeing else 0.0  # their average confidence
    return GazeResult(  # give back the result
        direction=direction,  # the direction
        confidence=round(agreement * mean_conf, 3),  # more sure when more pictures agree
        horizontal_deg=round(h_deg, 1),  # the rounded left-right angle
        vertical_deg=round(v_deg, 1),  # the rounded up-down angle
        frames=frames,  # all single results
        face_detected=True,  # a face was found
        model=model,  # the model names
    )  # end of the returned result


_load_lock = threading.Lock()  # a lock, so the models are not loaded twice


@lru_cache(maxsize=2)  # keep the loaded models for the next time
def _cached_estimator(model_dirs: tuple[str, ...], landmarker_path: str) -> GazeEstimator:  # get the models
    # Failed loads raise and are not cached, so fixing the files works on the next call.
    return GazeEstimator(list(model_dirs), landmarker_path)  # load them


def load_estimator(model_dirs: str | Path | list[str | Path], landmarker_path: str | Path) -> GazeEstimator:  # get the loaded models
    dirs = [model_dirs] if isinstance(model_dirs, (str, Path)) else list(model_dirs)  # accept one folder or several
    # Serialise the first load: concurrent requests must not load the models twice at once.
    with _load_lock:  # one thread at a time
        return _cached_estimator(tuple(str(Path(d).resolve()) for d in dirs), str(Path(landmarker_path).resolve()))  # load them, or use the loaded ones


def estimate_gaze(frames: list[bytes], model_dirs: str | Path | list[str | Path], landmarker_path: str | Path) -> GazeResult:  # the function the server calls
    """Entry point: validate the request, load the models once, return the combined estimate."""
    if not frames:  # are there no pictures?
        raise InvalidFrameError("Send at least one frame.")  # stop with this error: invalid frame
    if len(frames) > MAX_FRAMES:  # are there too many?
        raise InvalidFrameError(f"Send at most {MAX_FRAMES} frames per request.")  # stop with this error: invalid frame
    return load_estimator(model_dirs, landmarker_path).estimate(frames)  # run the models
