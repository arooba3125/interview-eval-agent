"""Collects every v1 route module into one router."""
from fastapi import APIRouter  # load APIRouter from FastAPI, the web server library

from app.api.v1.routes import analysis, answers, question_gen, questions, sessions  # load analysis, answers, question_gen, questions, sessions from our own "routes" file

api_router = APIRouter()  # the main router that holds all addresses of version 1
api_router.include_router(sessions.router, prefix="/sessions", tags=["sessions"])  # add the addresses for interview sessions
api_router.include_router(questions.router, prefix="/sessions", tags=["questions"])  # add the addresses for questions
api_router.include_router(answers.router, prefix="/sessions", tags=["answers"])  # add the addresses for answers
api_router.include_router(analysis.router, prefix="/analysis", tags=["analysis"])  # add the addresses for analysis (speech, score, gaze, emotion)
api_router.include_router(question_gen.router, tags=["question generation"])  # add the addresses for Gemini question writing
