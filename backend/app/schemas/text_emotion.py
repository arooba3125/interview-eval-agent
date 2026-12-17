"""Experimental text emotion analysis of an answer transcript.

Describes emotions expressed in the wording only. It is not a measure of the candidate's
knowledge, correctness, confidence, anxiety, passion or job suitability.
"""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from typing import TYPE_CHECKING, Literal  # load TYPE_CHECKING, Literal from type names

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

if TYPE_CHECKING:  # only for type checking, not when running
    from ie_models.common.types import TextEmotionResult  # load TextEmotionResult from our own "types" file

TEXT_EMOTION_NOTICE = (  # the note shown to the user with the result
    "Experimental text emotion analysis. It describes emotions expressed in the wording of the "  # says that it is experimental
    "transcript, using a model trained on Reddit comments (GoEmotions). It is not a measure of "  # says which data the model learned from
    "the candidate's knowledge, correctness, confidence, anxiety, passion or job suitability."  # lists what it does not measure
)  # end of TEXT_EMOTION_NOTICE


class TextEmotionRequest(BaseModel):  # data shape for: text emotion request
    transcript: str = Field(max_length=20_000, description="The candidate's answer transcript.")  # the text of the answer


class LabelScore(BaseModel):  # data shape for: label score
    label: str  # name of the emotion
    score: float = Field(ge=0, le=1)  # its probability (0 to 1)


class TextEmotionResponse(BaseModel):  # data shape for: text emotion response
    analysis_type: Literal["experimental_text_emotion"] = "experimental_text_emotion"  # the name of this analysis
    experimental: Literal[True] = True  # always marked as experimental
    notice: str = TEXT_EMOTION_NOTICE  # the note for the user
    detected_labels: list[str]  # at or above the threshold, highest first; may be empty
    scores: dict[str, float]  # probability for each of the 28 labels
    top_label: LabelScore  # highest-scoring label, even if below the threshold
    threshold: float  # global fallback
    thresholds: dict[str, float] = {}  # per-label detection thresholds (tuned on validation)
    chunks: int  # text windows used (long transcripts are split)
    model: str  # the names of the models used

    @classmethod  # this function belongs to the class itself
    def from_result(cls, result: TextEmotionResult) -> TextEmotionResponse:  # build this reply from the model's result
        return cls(  # build and return the object
            detected_labels=result.labels,  # the emotions that were found
            scores=result.scores,  # copy the scores
            top_label=LabelScore(label=result.top_label, score=result.top_score),  # the strongest emotion and its score
            threshold=result.threshold,  # copy the threshold
            thresholds={k: float(v) for k, v in (result.thresholds or {}).items()} or {k: result.threshold for k in result.scores},  # the cut-off of each emotion, or the same one for all
            chunks=result.chunks,  # copy the chunks
            model=result.model,  # copy the model
        )  # end of the returned result
