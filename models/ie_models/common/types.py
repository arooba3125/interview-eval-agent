"""Data shapes passed between pipelines."""
from dataclasses import dataclass, field  # load dataclass, field from tools to make simple data classes


@dataclass  # make a simple class that only holds data
class Transcript:  # the result of speech-to-text
    text: str  # the full recognised text
    words: list[tuple[str, float, float]] = field(default_factory=list)  # (word, start_s, end_s)
    word_probabilities: list[float] = field(default_factory=list)  # recogniser confidence per word, 0..1
    duration_s: float = 0.0  # length of the decoded audio
    language: str = "en"  # the language, English by default
    model: str = ""  # the name of the Whisper model


@dataclass  # make a simple class that only holds data
class DeliveryMetric:  # one speaking measurement
    """One delivery measurement, or "not_available" with the reason in `note`. Never a verdict."""

    signal: str  # speaking_pace | long_pauses | filler_words | volume | pitch
    status: str  # measured | not_available
    value: float | str | None = None  # the measured value
    unit: str = ""  # the unit of the value
    note: str = ""  # an explanation in simple words
    details: dict = field(default_factory=dict)  # extra numbers


@dataclass  # make a simple class that only holds data
class DeliveryReport:  # all speaking measurements of one answer
    metrics: list[DeliveryMetric]  # the list of measurements
    speaking_s: float = 0.0  # how long the person spoke, in seconds
    mean_word_confidence: float | None = None  # how sure Whisper was, on average


@dataclass  # make a simple class that only holds data
class GazeFrame:  # the looking direction in one picture
    """Approximate gaze estimate for one camera frame (a visual observation only)."""

    face_detected: bool  # was a face found?
    direction: str | None = None  # toward_screen | left | right | up | down
    horizontal_deg: float = 0.0  # + = toward the image's right (the candidate's own left)
    vertical_deg: float = 0.0  # + = up
    confidence: float = 0.0  # heuristic 0..1, not a calibrated probability
    reason: str = ""  # why there is no estimate (no face, too small, head turned, blurry)
    model_spread_deg: float = 0.0  # disagreement between the ensemble's models


@dataclass  # make a simple class that only holds data
class GazeResult:  # the looking direction over several pictures
    """Combined estimate for a short frame sequence."""

    direction: str | None  # None when no face was found in any frame
    confidence: float  # how sure the result is
    horizontal_deg: float = 0.0  # average left-right angle
    vertical_deg: float = 0.0  # average up-down angle
    frames: list[GazeFrame] = field(default_factory=list)  # the result of every picture
    face_detected: bool = False  # was a face found at all?
    model: str = ""  # the names of the models used


@dataclass  # make a simple class that only holds data
class KeyPointResult:  # the result for one key point
    """One reference key point checked against the answer with the NLI model."""

    text: str  # the key point text
    level: str  # "core" | "advanced" | "star"
    covered: bool  # did the answer state it?
    entailment: float  # highest P(entailment) over the answer passages checked
    contradiction: float  # highest P(contradiction) over the same passages
    conflict: bool = False  # the answer appears to contradict this point
    evidence: str = ""  # answer passage with the highest entailment (or contradiction, for a conflict)
    display: str = ""  # the point as shown to the candidate (second person for behavioural points)


@dataclass  # make a simple class that only holds data
class AnswerScore:  # the score of a whole answer
    """Content of one answer compared with the question and its reference key points.

    relevance: 0-1, from the cosine similarity of question and answer embeddings, scaled with the
    calibration. completeness: share of core key points the answer states (None without a rubric).
    knowledge_level: "limited" | "basic" | "intermediate" | "advanced" (technical questions only).
    """

    kind: str  # "technical" | "behavioural" | "unknown" (no rubric for this question)
    relevance: float  # how close the answer is to the question (0 to 1)
    on_topic: bool | None  # None: not checked (follow-up questions)
    completeness: float | None = None  # the share of main points covered
    depth: float | None = None  # share of advanced key points stated
    correctness: float | None = None  # 1 - share of key points the answer appears to contradict
    knowledge_level: str | None = None  # the estimated level
    key_points: list[KeyPointResult] = field(default_factory=list)  # the result of every key point
    star: list[KeyPointResult] = field(default_factory=list)  # the result of the STAR (Situation, Task, Action, Result) parts
    suggestions: list[str] = field(default_factory=list)  # tips to improve
    model: str = ""  # the names of the models used


@dataclass  # make a simple class that only holds data
class TextEmotionResult:  # the emotions found in a text
    """Experimental: emotions expressed in the wording of a transcript.

    Not a measure of knowledge, correctness, confidence, anxiety, passion or job suitability.
    """
    labels: list[str]          # labels at or above the threshold, highest score first (may be empty)
    scores: dict[str, float]   # probability for every label
    top_label: str  # the strongest emotion
    top_score: float  # its score
    threshold: float           # global (fallback) detection threshold
    chunks: int = 1            # number of text windows a long transcript was split into
    model: str = ""  # the names of the models used
    thresholds: dict[str, float] = field(default_factory=dict)  # per-label detection thresholds


@dataclass  # make a simple class that only holds data
class Observation:  # one simple observation
    """A measured signal plus a neutral, plain-language note. Never a verdict about the person."""
    signal: str  # what was measured
    value: float | str  # the value
    note: str  # the explanation
