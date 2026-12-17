"""Response shape for POST /api/v1/analysis/gaze."""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from typing import TYPE_CHECKING, Literal  # load TYPE_CHECKING, Literal from type names

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

if TYPE_CHECKING:  # only for type checking, not when running
    from ie_models.common.types import GazeResult  # load GazeResult from our own "types" file

GazeDirection = Literal["toward_screen", "left", "right", "up", "down"]  # the five possible looking directions

GAZE_NOTICE = (  # the note shown to the user with the result
    "Approximate visual observation of where the eyes appear to point, estimated from camera "  # says it is only an approximate observation
    "frames. It is not a psychological or candidate assessment: it does not measure confidence, "  # says it is not a judgement of the person
    "anxiety, passion, honesty, knowledge or job suitability."  # lists what it does not measure
)  # end of GAZE_NOTICE

GAZE_LICENSE = (  # the licence text of the gaze models
    "Gaze models trained on MPIIFaceGaze (MPIIGaze family, CC BY-NC-SA 4.0) and ETH-XGaze "  # names the first dataset and its licence
    "(CC BY-NC-SA 4.0 with additional terms): non-commercial research use only. "  # names the second licence: research use only
    "Zhang et al., CVPR 2015; Zhang et al., CVPRW 2017; Zhang et al., ECCV 2020."  # names the research papers
)  # end of GAZE_LICENSE


class GazeFrameResponse(BaseModel):  # data shape for: gaze frame response
    face_detected: bool  # was a face found in this picture?
    direction: GazeDirection | None  # the direction, or nothing
    horizontal_deg: float = Field(description="+ = toward the image's right, i.e. the candidate's own left")  # left-right angle in degrees
    vertical_deg: float = Field(description="+ = up")  # up-down angle in degrees
    confidence: float  # how sure the result is
    reason: str = Field("", description="Why this frame has no estimate (no face, too small, head turned, blurry).")  # why there is no result for this picture
    model_spread_deg: float = Field(0.0, description="Disagreement between the ensemble's gaze models, in degrees.")  # how much the two gaze models disagree


class GazeResponse(BaseModel):  # data shape for: gaze response
    analysis_type: Literal["approximate_gaze_direction"] = "approximate_gaze_direction"  # the name of this analysis
    direction: GazeDirection | None = Field(description="Majority direction; null when no face was found.")  # the direction seen most often
    confidence: float = Field(  # how sure the overall result is
        description="0..1 heuristic: agreement across frames x distance from the direction band edges. "  # help text: how this number is made
        "Not a calibrated probability."  # help text: it is not a true probability
    )  # end of confidence
    horizontal_deg: float  # average left-right angle
    vertical_deg: float  # average up-down angle
    face_detected: bool  # was a face found in any picture?
    frames_received: int  # how many pictures were sent
    frames: list[GazeFrameResponse]  # the result of every picture
    model: str  # the names of the models used
    processed_locally: bool = True  # everything runs on this computer
    frames_stored: bool = False  # pictures are never saved
    notice: str = GAZE_NOTICE  # the note for the user
    license: str = GAZE_LICENSE  # the licence text

    @classmethod  # this function belongs to the class itself
    def from_result(cls, result: GazeResult) -> GazeResponse:  # build this reply from the model's result
        return cls(  # build and return the object
            direction=result.direction,  # copy the direction
            confidence=result.confidence,  # copy the confidence
            horizontal_deg=result.horizontal_deg,  # copy the horizontal deg
            vertical_deg=result.vertical_deg,  # copy the vertical deg
            face_detected=result.face_detected,  # copy the face detected
            frames_received=len(result.frames),  # count the pictures
            frames=[  # convert every picture's result
                GazeFrameResponse(  # the result of one picture
                    face_detected=f.face_detected,  # copy the face detected
                    direction=f.direction,  # copy the direction
                    horizontal_deg=f.horizontal_deg,  # copy the horizontal deg
                    vertical_deg=f.vertical_deg,  # copy the vertical deg
                    confidence=f.confidence,  # copy the confidence
                    reason=f.reason,  # copy the reason
                    model_spread_deg=f.model_spread_deg,  # copy the model spread deg
                )  # end of the GazeFrameResponse call
                for f in result.frames  # do this for each picture
            ],  # end of this part
            model=result.model,  # copy the model
        )  # end of the returned result
