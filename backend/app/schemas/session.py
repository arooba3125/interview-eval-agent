from pydantic import BaseModel  # load BaseModel from Pydantic, which checks the shape of data


class SessionCreate(BaseModel):  # data shape for: session create
    job_role: str  # the job the user is practising for
    experience_level: str  # e.g. "junior", "mid", "senior"
    interview_type: str  # e.g. "technical", "behavioural"
    consent_audio_analysis: bool = True  # the user allows voice analysis
    consent_video_analysis: bool = False  # the user allows video analysis (off by default)


class SessionRead(BaseModel):  # data shape for: session read
    id: str  # unique id of the session
    job_role: str  # the job role
    experience_level: str  # the experience level
    interview_type: str  # the type of interview
    consent_video_analysis: bool  # is video analysis allowed?


class SessionSummary(BaseModel):  # data shape for: session summary
    session_id: str  # which session this belongs to
    strengths: list[str]  # what went well
    areas_to_improve: list[str]  # what to improve
    patterns: list[str]  # things that happened often
