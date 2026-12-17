"""Question bank access. Starts with a hard-coded sample; later load from the database."""
from app.schemas.question import QuestionRead  # load QuestionRead from our own "question" file

_SAMPLE = [  # a small example question list
    QuestionRead(id="q1", text="Explain the difference between a process and a thread.", topic="operating systems", index=1, total=1),  # one example question
]  # end of _SAMPLE


class QuestionRepository:  # gives access to the stored questions
    def first(self) -> QuestionRead | None:  # get the first question
        return _SAMPLE[0] if _SAMPLE else None  # return it, or nothing if the list is empty
