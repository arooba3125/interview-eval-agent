"""Rank practice questions by how well they fit a CV or job description (semantic retrieval)."""
from __future__ import annotations  # allow newer type hints to work in all supported Python versions

from pydantic import BaseModel, Field  # load BaseModel, Field from Pydantic, which checks the shape of data

QUESTION_MATCH_NOTICE = (  # the note shown to the user
    "Questions are ranked by meaning similarity between your text and each question's topic and key "  # says how questions are ranked
    "points. Your text is used only for this and is not stored."  # says the text is not stored
)  # end of QUESTION_MATCH_NOTICE


class CandidateQuestionIn(BaseModel):  # data shape for: candidate question in
    id: str = Field(min_length=1, max_length=200)  # id of the question
    text: str = Field(min_length=1, max_length=1000)  # the question text
    topic: str = Field(default="", max_length=100)  # the subject


class QuestionMatchRequest(BaseModel):  # data shape for: question match request
    profile: str = Field(min_length=20, max_length=20_000, description="CV or job description text")  # the CV or job description text
    questions: list[CandidateQuestionIn] = Field(min_length=1, max_length=300)  # the questions to rank


class QuestionMatchOut(BaseModel):  # data shape for: question match out
    id: str  # id of the question
    similarity: float  # how close it is to the CV text
    evidence: str = Field(description="The line of the profile that matches best, or empty when no line matches clearly")  # the CV line that fits best


class QuestionMatchResponse(BaseModel):  # data shape for: question match response
    analysis_type: str = "question_match"  # the name of this analysis
    notice: str = QUESTION_MATCH_NOTICE  # the note for the user
    matches: list[QuestionMatchOut]  # the ranked questions
