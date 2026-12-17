"""Questions written by Gemini for a role and CV, and text read from an uploaded CV file."""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from typing import Literal  # load Literal from type names

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

from app.schemas.answer_score import KeyPointsIn  # load KeyPointsIn from our own "answer_score" file

Interviewer = Literal["balanced", "friendly", "strict", "expert"]  # how questions are worded, never how they are scored

GENERATOR_NOTICE = (  # the privacy note shown to the user
    "Questions are written by Google's Gemini API. Your role, experience level and the CV or job "  # says who writes the questions
    "description text are sent to Google for this. Your recordings are never sent: they are analysed on "  # says which text is sent and that recordings are not
    "this computer. The text of an answer is sent only if you let Gemini write follow-up questions."  # says when the answer text is sent
)  # end of GENERATOR_NOTICE


class GeneratorStatus(BaseModel):  # data shape for: generator status
    available: bool  # is Gemini ready to use?
    provider: Literal["gemini"] = "gemini"  # the service that writes the questions
    model: str  # the Gemini model name
    notice: str = GENERATOR_NOTICE  # the privacy note


class GenerateQuestionsRequest(BaseModel):  # data shape for: generate questions request
    job_role: str = Field(min_length=2, max_length=80)  # the job the user is practising for
    experience_level: str = Field(min_length=1, max_length=30)  # the experience level
    kinds: list[Literal["technical", "behavioural"]] = Field(min_length=1, max_length=6)  # the type of each question wanted
    profile: str = Field(default="", max_length=20_000, description="CV or job description text (optional)")  # the CV (Curriculum Vitae) text
    asked: list[str] = Field(default_factory=list, max_length=200, description="Questions already asked")  # earlier questions, so they are not repeated
    interviewer: Interviewer = "balanced"  # the interviewer style


class GeneratedQuestionOut(BaseModel):  # data shape for: generated question out
    text: str  # the question text
    topic: str  # the subject
    kind: Literal["technical", "behavioural"]  # technical or behavioural
    reason: str = Field(description="The CV detail the question is about, or empty")  # the CV detail behind the question
    key_points: KeyPointsIn  # what a good answer should include


class GenerateQuestionsResponse(BaseModel):  # data shape for: generate questions response
    provider: Literal["gemini"] = "gemini"  # the service that wrote them
    model: str  # the Gemini model name
    questions: list[GeneratedQuestionOut]  # the new questions


class FollowUpRequest(BaseModel):  # data shape for: follow up request
    job_id: str = Field(min_length=1, max_length=64, description="The analysed answer (POST /analysis/answers)")  # the job id of the answer
    job_role: str = Field(min_length=2, max_length=80)  # the job the user is practising for
    experience_level: str = Field(min_length=1, max_length=30)  # the experience level
    kind: Literal["technical", "behavioural"]  # technical or behavioural
    asked: list[str] = Field(default_factory=list, max_length=200, description="Questions already asked")  # earlier questions, so they are not repeated
    use_gemini: bool = Field(default=False, description="Send the answer's transcript to Gemini to write the question. "  # may the answer text be sent to Gemini?
                                                        "Only with the candidate's agreement")  # only if the user agreed
    interviewer: Interviewer = "balanced"  # the interviewer style


class FollowUpOut(BaseModel):  # data shape for: follow up out
    text: str  # the question text
    topic: str = Field(description="Empty for follow-ups made locally")  # the subject
    source: Literal["local", "gemini"]  # made on this computer or by Gemini
    key_points: KeyPointsIn  # what a good answer should include


class FollowUpResponse(BaseModel):  # data shape for: follow up response
    question: FollowUpOut | None = Field(description="null when there is nothing useful to ask")  # the question, or nothing


class ProfileTextResponse(BaseModel):  # data shape for: profile text response
    text: str  # the text found in the file
    truncated: bool  # was the text cut because it was too long?
    words: int  # number of words
