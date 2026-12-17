"""Response shape for POST /api/v1/analysis/transcribe."""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from typing import TYPE_CHECKING, Literal  # load TYPE_CHECKING, Literal from type names

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

if TYPE_CHECKING:  # only for type checking, not when running
    from ie_models.common.types import DeliveryReport, Transcript  # load DeliveryReport, Transcript from our own "types" file

DELIVERY_NOTICE = (  # the note shown with the speaking measurements
    "Observable delivery measurements from this recording: pace, long pauses, filler words, "  # lists what is measured
    "relative volume and pitch variation. They describe how the answer was delivered, not the person: they do not "  # says it describes the answer, not the person
    "indicate confidence, anxiety, honesty, passion or job suitability."  # lists what it does not show
)  # end of DELIVERY_NOTICE

TRANSCRIPTION_NOTICE = (  # the note shown with the text
    "Automatic transcription. It can mishear words, so review and correct it. "  # says that words can be misheard
    "It records what was said; it does not assess knowledge, correctness, confidence, "  # says it only records what was said
    "anxiety, passion or job suitability."  # lists what it does not judge
)  # end of TRANSCRIPTION_NOTICE


class TranscriptWord(BaseModel):  # data shape for: transcript word
    word: str  # one spoken word
    start_s: float  # when the word starts, in seconds
    end_s: float  # when the word ends, in seconds


class DeliveryMetricResponse(BaseModel):  # data shape for: delivery metric response
    signal: Literal["speaking_pace", "long_pauses", "filler_words", "volume", "pitch"]  # which measurement this is
    status: Literal["measured", "not_available"]  # was it measured or not?
    value: float | str | None = Field(description="Null when status is not_available.")  # the measured number
    unit: str  # the unit, such as words per minute
    note: str = Field(description="Plain-language description, or why it could not be calculated.")  # an explanation in simple words
    details: dict  # extra numbers


class DeliveryResponse(BaseModel):  # data shape for: delivery response
    analysis_type: Literal["measured_delivery"] = "measured_delivery"  # the name of this analysis
    metrics: list[DeliveryMetricResponse]  # all measurements
    speaking_s: float = Field(description="First recognised word to last, in seconds.")  # the time from the first to the last word
    mean_word_confidence: float | None  # how sure Whisper was about the words
    notice: str = DELIVERY_NOTICE  # the note for the user

    @classmethod  # this function belongs to the class itself
    def from_report(cls, report: DeliveryReport) -> DeliveryResponse:  # build this reply from the measured report
        return cls(  # build and return the object
            metrics=[  # convert every measurement
                DeliveryMetricResponse(  # one measurement
                    signal=m.signal, status=m.status, value=m.value, unit=m.unit, note=m.note, details=m.details  # copy all its values
                )  # end of the DeliveryMetricResponse call
                for m in report.metrics  # do this for each measurement
            ],  # end of this part
            speaking_s=report.speaking_s,  # copy the speaking s
            mean_word_confidence=report.mean_word_confidence,  # copy the mean word confidence
        )  # end of the returned result


class TranscriptionResponse(BaseModel):  # data shape for: transcription response
    transcript: str = Field(description="Recognised text; empty when no speech was detected.")  # the recognised text
    speech_detected: bool  # was any speech found?
    duration_s: float = Field(description="Length of the decoded audio in seconds.")  # length of the recording
    language: str  # the language
    words: list[TranscriptWord]  # every word with its times
    model: str  # the name of the Whisper model
    processed_locally: bool = True  # everything runs on this computer
    notice: str = TRANSCRIPTION_NOTICE  # the note for the user
    delivery: DeliveryResponse | None = Field(  # the speaking measurements, if available
        None, description="Delivery measurements from the same recording (pace, pauses, fillers, volume, pitch)."  # help text for this field
    )  # end of delivery

    @classmethod  # this function belongs to the class itself
    def from_result(cls, result: Transcript, delivery: DeliveryReport | None = None) -> TranscriptionResponse:  # build this reply from Whisper's result
        return cls(  # build and return the object
            delivery=DeliveryResponse.from_report(delivery) if delivery is not None else None,  # add the measurements if there are any
            transcript=result.text,  # the recognised text
            speech_detected=bool(result.text.strip()),  # true when the text is not empty
            duration_s=result.duration_s,  # copy the duration s
            language=result.language,  # copy the language
            words=[TranscriptWord(word=w, start_s=s, end_s=e) for w, s, e in result.words],  # convert each word with its start and end time
            model=result.model,  # copy the model
        )  # end of the returned result
