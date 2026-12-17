from pathlib import Path  # load Path from file path tools

import pytest  # load pytest, the testing tool

from ie_models.common.types import GazeFrame  # load GazeFrame from our own "types" file
from ie_models.visual_analysis import InvalidFrameError, ModelLoadError, classify, estimate_gaze, summarize  # load InvalidFrameError, ModelLoadError, classify, estimate_gaze, summarize from our own "visual_analysis" file

CKPT = Path(__file__).resolve().parents[1] / "checkpoints"  # the folder with the models
MODEL_DIR = CKPT / "gaze-mpiifacegaze-resnet-simple"  # the first gaze model
LANDMARKER = CKPT / "mediapipe" / "face_landmarker.task"  # the face finder
HAVE_MODELS = (MODEL_DIR / "model.safetensors").is_file() and LANDMARKER.is_file()  # are both there?


@pytest.mark.parametrize(  # repeat the test with each of these inputs
    ("h", "v", "expected"),  # the names of the inputs
    [  # the list of examples
        (0, 0, "toward_screen"),  # straight ahead
        (5, -20, "toward_screen"),  # a little below the camera: looking at the screen
        (30, 0, "left"),  # image right = the candidate's own left
        (-30, 0, "right"),  # to the other side
        (0, 25, "up"),  # up
        (0, -40, "down"),  # down
    ],  # end of this part
)  # end of the pytest.mark.parametrize settings
def test_classify(h, v, expected) -> None:  # test: classify
    assert classify(h, v)[0] == expected  # check that classify(h


def test_summarize_majority_and_agreement() -> None:  # test: summarize majority and agreement
    frames = [  # three example pictures
        GazeFrame(True, "toward_screen", 1, -5, 0.9),  # looking at the screen
        GazeFrame(True, "toward_screen", 3, -7, 0.7),  # looking at the screen
        GazeFrame(True, "left", 30, 0, 0.8),  # looking left
    ]  # end of frames
    r = summarize(frames)  # combine them
    assert r.direction == "toward_screen"  # check that r.direction equals "toward_screen"
    assert r.confidence == pytest.approx(2 / 3 * 0.8, abs=1e-3)  # check that r.confidence equals pytest.approx(2 / 3 * 0.8
    assert r.horizontal_deg == 2.0  # check that r.horizontal_deg equals 2.0


def test_summarize_no_face() -> None:  # test: summarize no face
    r = summarize([GazeFrame(False), GazeFrame(False)])  # two pictures without a face
    assert r.direction is None and r.confidence == 0.0 and not r.face_detected  # check that the result is as expected


def test_frame_count_checked_before_loading(tmp_path) -> None:  # test: frame count checked before loading
    with pytest.raises(InvalidFrameError):  # this must fail with the named error
        estimate_gaze([], tmp_path, tmp_path / "x")  # no pictures
    with pytest.raises(InvalidFrameError):  # this must fail with the named error
        estimate_gaze([b"x"] * 6, tmp_path, tmp_path / "x")  # too many pictures


def test_missing_model(tmp_path) -> None:  # test: missing model
    with pytest.raises(ModelLoadError, match="not found"):  # this must fail with the named error
        estimate_gaze([b"x"], tmp_path, tmp_path / "x")  # no model folder


@pytest.mark.skipif(not HAVE_MODELS, reason="gaze model / face landmarker not downloaded")  # skip this test when the model files are missing
def test_bad_image_and_no_face() -> None:  # test: bad image and no face
    np = pytest.importorskip("numpy")  # skip this test if numpy is not installed
    cv2 = pytest.importorskip("cv2")  # skip this test if cv2 is not installed
    with pytest.raises(InvalidFrameError):  # this must fail with the named error
        estimate_gaze([b"not an image"], MODEL_DIR, LANDMARKER)  # not a picture
    ok, blank = cv2.imencode(".jpg", np.full((240, 320, 3), 128, np.uint8))  # make a plain grey picture
    r = estimate_gaze([blank.tobytes()], MODEL_DIR, LANDMARKER)  # look for a face
    assert r.direction is None and not r.face_detected  # check that r.direction is empty and not r.face_detected


@pytest.mark.skipif(not HAVE_MODELS, reason="gaze model / face landmarker not downloaded")  # skip this test when the model files are missing
def test_sample_portrait_reads_as_toward_screen() -> None:  # test: sample portrait reads as toward screen
    mpl = pytest.importorskip("matplotlib")  # skip this test if matplotlib is not installed
    portrait = Path(mpl.get_data_path()) / "sample_data" / "grace_hopper.jpg"  # an example portrait
    if not portrait.is_file():  # is it missing?
        pytest.skip("matplotlib sample portrait not available")  # skip the test
    r = estimate_gaze([portrait.read_bytes()], MODEL_DIR, LANDMARKER)  # find the direction
    assert r.face_detected  # check that r.face_detected
    assert r.direction == "toward_screen"  # check that r.direction equals "toward_screen"
    assert 0.5 <= r.confidence <= 1.0  # check that 0.5 is at most r.confidence is at most 1.0


ETH_DIR = CKPT / "gaze-eth-xgaze-resnet18"  # the second gaze model
HAVE_ETH = (ETH_DIR / "model.safetensors").is_file()  # is it there?


def test_summarize_averages_vectors_before_classifying() -> None:  # test: summarize averages vectors before classifying
    np = pytest.importorskip("numpy")  # skip this test if numpy is not installed
    from ie_models.visual_analysis.gaze import gaze_angles_to_vector  # load gaze_angles_to_vector from our own "gaze" file

    # Two frames just left of centre and one far right: the averaged gaze is still near the centre.
    frames = [GazeFrame(True, "toward_screen", -5, 0, 0.9), GazeFrame(True, "toward_screen", -5, 0, 0.9),  # two pictures near the middle
              GazeFrame(True, "left", 25, 0, 0.8)]  # and one to the side
    vecs = [gaze_angles_to_vector(0.0, np.radians(5)), gaze_angles_to_vector(0.0, np.radians(5)),  # the arrows of the first two
            gaze_angles_to_vector(0.0, np.radians(-25))]  # the arrow of the third
    r = summarize(frames, vecs)  # combine them
    assert r.direction == "toward_screen"  # check that r.direction equals "toward_screen"
    assert r.confidence == pytest.approx(2 / 3 * 0.9, abs=1e-3)  # check that r.confidence equals pytest.approx(2 / 3 * 0.9


@pytest.mark.skipif(not (HAVE_MODELS and HAVE_ETH), reason="gaze models not downloaded")  # skip this test when the model files are missing
def test_ensemble_with_flip_is_mirror_consistent() -> None:  # test: ensemble with flip is mirror consistent
    cv2 = pytest.importorskip("cv2")  # skip this test if cv2 is not installed
    mpl = pytest.importorskip("matplotlib")  # skip this test if matplotlib is not installed
    from ie_models.visual_analysis.gaze import GazeEstimator, vector_to_view_angles  # load GazeEstimator, vector_to_view_angles from our own "gaze" file

    img = cv2.imread(str(Path(mpl.get_data_path()) / "sample_data" / "grace_hopper.jpg"))  # read the example portrait
    est = GazeEstimator([MODEL_DIR, ETH_DIR], LANDMARKER, flip_tta=True)  # load both models
    h, v = vector_to_view_angles(est.gaze_vector(img).gaze)  # the angles of the picture
    hm, vm = vector_to_view_angles(est.gaze_vector(cv2.flip(img, 1)).gaze)  # the angles of the mirrored picture
    assert abs(h + hm) < 3.0  # mirroring the image mirrors the horizontal angle
    assert abs(v - vm) < 3.0  # check that abs(v - vm) < 3.0
    frame, _ = est.analyze_frame(img)  # the full result
    assert frame.direction == "toward_screen" and frame.model_spread_deg < 10  # check that the result is as expected


@pytest.mark.skipif(not HAVE_MODELS, reason="gaze models not downloaded")  # skip this test when the model files are missing
def test_tiny_face_is_gated() -> None:  # test: tiny face is gated
    cv2 = pytest.importorskip("cv2")  # skip this test if cv2 is not installed
    np = pytest.importorskip("numpy")  # skip this test if numpy is not installed
    mpl = pytest.importorskip("matplotlib")  # skip this test if matplotlib is not installed
    from ie_models.visual_analysis.gaze import GazeEstimator  # load GazeEstimator from our own "gaze" file

    img = cv2.imread(str(Path(mpl.get_data_path()) / "sample_data" / "grace_hopper.jpg"))  # read the example portrait
    small = cv2.resize(img, (img.shape[1] // 8, img.shape[0] // 8))  # make it very small
    canvas = np.full((480, 640, 3), 128, np.uint8)  # a grey background
    canvas[200 : 200 + small.shape[0], 300 : 300 + small.shape[1]] = small  # put the small face on it
    est = GazeEstimator([MODEL_DIR], LANDMARKER)  # load one model
    r = est.gaze_vector(canvas)  # try to find the direction
    assert r.gaze is None and r.reason in ("face too small in the frame", "no face found")  # check that r.gaze is empty and r.reason in ("face too small in the frame"
