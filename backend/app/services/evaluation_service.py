"""Runs the three analysis paths on one answer and combines them into feedback."""
from fastapi import UploadFile  # load UploadFile from FastAPI, the web server library

from app.schemas.feedback import AnswerFeedback, ContentAssessment  # load AnswerFeedback, ContentAssessment from our own "feedback" file
from app.services.analysis_service import AnalysisService  # load AnalysisService from our own "analysis_service" file


class EvaluationService:  # early version of the answer evaluation
    def __init__(self, analysis: AnalysisService | None = None) -> None:  # set up the service
        self.analysis = analysis or AnalysisService()  # use the given analysis service or make one

    async def evaluate_answer(  # evaluate one answer
        self, session_id: str, question_id: str, audio: UploadFile, video: UploadFile | None  # the session, question and recordings
    ) -> AnswerFeedback:  # end of the inputs; it gives back AnswerFeedback
        audio_bytes = await audio.read()  # read the recording
        transcript, _delivery = self.analysis.transcribe(audio_bytes)  # turn it into text
        # TODO: score content, analyse video (if consented), build suggestions. Until then the
        # scores below are placeholders (0.0 / "unknown"); the frontend does not display them.
        content = ContentAssessment(  # build the content result
            transcript=transcript.text,  # the recognised text
            relevance=0.0,  # placeholder value
            correctness=0.0,  # placeholder value
            completeness=0.0,  # placeholder value
            knowledge_level="unknown",  # placeholder value
        )  # end of content
        return AnswerFeedback(question_id=question_id, content=content)  # return the feedback
