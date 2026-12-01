from pathlib import Path

import pytest

from ie_models.common.types import GazeFrame
from ie_models.visual_analysis import InvalidFrameError, ModelLoadError, classify, estimate_gaze, summarize

CKPT = Path(__file__).resolve().parents[1] / "checkpoints"
MODEL_DIR = CKPT / "gaze-mpiifacegaze-resnet-simple"
LANDMARKER = CKPT / "mediapipe" / "face_landmarker.task"
HAVE_MODELS = (MODEL_DIR / "model.safetensors").is_file() and LANDMARKER.is_file()


@pytest.mark.parametrize(
    ("h", "v", "expected"),
    [
        (0, 0, "toward_screen"),
        (5, -20, "toward_screen"),  # a little below the camera: looking at the screen
        (30, 0, "left"),  # image right = the candidate's own left
        (-30, 0, "right"),
        (0, 25, "up"),
        (0, -40, "down"),
    ],
)
def test_classify(h, v, expected) -> None:
    assert classify(h, v)[0] == expected


def test_summarize_majority_and_agreement() -> None:
    frames = [
        GazeFrame(True, "toward_screen", 1, -5, 0.9),
        GazeFrame(True, "toward_screen", 3, -7, 0.7),
        GazeFrame(True, "left", 30, 0, 0.8),
    ]
    r = summarize(frames)
    assert r.direction == "toward_screen"
    assert r.confidence == pytest.approx(2 / 3 * 0.8, abs=1e-3)
    assert r.horizontal_deg == 2.0


def test_summarize_no_face() -> None:
    r = summarize([GazeFrame(False), GazeFrame(False)])
    assert r.direction is None and r.confidence == 0.0 and not r.face_detected


def test_frame_count_checked_before_loading(tmp_path) -> None:
    with pytest.raises(InvalidFrameError):
        estimate_gaze([], tmp_path, tmp_path / "x")
    with pytest.raises(InvalidFrameError):
        estimate_gaze([b"x"] * 6, tmp_path, tmp_path / "x")


def test_missing_model(tmp_path) -> None:
    with pytest.raises(ModelLoadError, match="not found"):
        estimate_gaze([b"x"], tmp_path, tmp_path / "x")


@pytest.mark.skipif(not HAVE_MODELS, reason="gaze model / face landmarker not downloaded")
def test_bad_image_and_no_face() -> None:
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    with pytest.raises(InvalidFrameError):
        estimate_gaze([b"not an image"], MODEL_DIR, LANDMARKER)
    ok, blank = cv2.imencode(".jpg", np.full((240, 320, 3), 128, np.uint8))
    r = estimate_gaze([blank.tobytes()], MODEL_DIR, LANDMARKER)
    assert r.direction is None and not r.face_detected


@pytest.mark.skipif(not HAVE_MODELS, reason="gaze model / face landmarker not downloaded")
def test_sample_portrait_reads_as_toward_screen() -> None:
    mpl = pytest.importorskip("matplotlib")
    portrait = Path(mpl.get_data_path()) / "sample_data" / "grace_hopper.jpg"
    if not portrait.is_file():
        pytest.skip("matplotlib sample portrait not available")
    r = estimate_gaze([portrait.read_bytes()], MODEL_DIR, LANDMARKER)
    assert r.face_detected
    assert r.direction == "toward_screen"
    assert 0.5 <= r.confidence <= 1.0


ETH_DIR = CKPT / "gaze-eth-xgaze-resnet18"
HAVE_ETH = (ETH_DIR / "model.safetensors").is_file()


def test_summarize_averages_vectors_before_classifying() -> None:
    np = pytest.importorskip("numpy")
    from ie_models.visual_analysis.gaze import gaze_angles_to_vector

    # Two frames just left of centre and one far right: the averaged gaze is still near the centre.
    frames = [GazeFrame(True, "toward_screen", -5, 0, 0.9), GazeFrame(True, "toward_screen", -5, 0, 0.9),
              GazeFrame(True, "left", 25, 0, 0.8)]
    vecs = [gaze_angles_to_vector(0.0, np.radians(5)), gaze_angles_to_vector(0.0, np.radians(5)),
            gaze_angles_to_vector(0.0, np.radians(-25))]
    r = summarize(frames, vecs)
    assert r.direction == "toward_screen"
    assert r.confidence == pytest.approx(2 / 3 * 0.9, abs=1e-3)


@pytest.mark.skipif(not (HAVE_MODELS and HAVE_ETH), reason="gaze models not downloaded")
def test_ensemble_with_flip_is_mirror_consistent() -> None:
    cv2 = pytest.importorskip("cv2")
    mpl = pytest.importorskip("matplotlib")
    from ie_models.visual_analysis.gaze import GazeEstimator, vector_to_view_angles

    img = cv2.imread(str(Path(mpl.get_data_path()) / "sample_data" / "grace_hopper.jpg"))
    est = GazeEstimator([MODEL_DIR, ETH_DIR], LANDMARKER, flip_tta=True)
    h, v = vector_to_view_angles(est.gaze_vector(img).gaze)
    hm, vm = vector_to_view_angles(est.gaze_vector(cv2.flip(img, 1)).gaze)
    assert abs(h + hm) < 3.0  # mirroring the image mirrors the horizontal angle
    assert abs(v - vm) < 3.0
    frame, _ = est.analyze_frame(img)
    assert frame.direction == "toward_screen" and frame.model_spread_deg < 10


@pytest.mark.skipif(not HAVE_MODELS, reason="gaze models not downloaded")
def test_tiny_face_is_gated() -> None:
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    mpl = pytest.importorskip("matplotlib")
    from ie_models.visual_analysis.gaze import GazeEstimator

    img = cv2.imread(str(Path(mpl.get_data_path()) / "sample_data" / "grace_hopper.jpg"))
    small = cv2.resize(img, (img.shape[1] // 8, img.shape[0] // 8))
    canvas = np.full((480, 640, 3), 128, np.uint8)
    canvas[200 : 200 + small.shape[0], 300 : 300 + small.shape[1]] = small
    est = GazeEstimator([MODEL_DIR], LANDMARKER)
    r = est.gaze_vector(canvas)
    assert r.gaze is None and r.reason in ("face too small in the frame", "no face found")
