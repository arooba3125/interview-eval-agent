from pydantic import BaseModel  # load BaseModel from Pydantic, which checks the shape of data


class QuestionRead(BaseModel):  # data shape for: question read
    id: str  # unique id of the question
    text: str  # the question text
    topic: str  # the subject of the question
    index: int  # its number in the interview
    total: int  # how many questions there are
