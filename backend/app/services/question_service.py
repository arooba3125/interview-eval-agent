"""Chooses the next question for a session from the prepared question bank."""
from app.repositories.question_repository import QuestionRepository  # load QuestionRepository from our own "question_repository" file
from app.schemas.question import QuestionRead  # load QuestionRead from our own "question" file


class QuestionService:  # chooses questions
    def __init__(self, repo: QuestionRepository | None = None) -> None:  # set up the service
        self.repo = repo or QuestionRepository()  # use the given question list or make one

    def next_question(self, session_id: str) -> QuestionRead | None:  # get the next question
        # TODO: pick by session role/level and skip questions already answered.
        return self.repo.first()  # always the first one for now
