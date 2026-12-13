"""Data shapes passed between pipelines."""
from dataclasses import dataclass, field


@dataclass
class Transcript:
    text: str
    words: list[tuple[str, float, float]] = field(default_factory=list)  # (word, start_s, end_s)
    word_probabilities: list[float] = field(default_factory=list)  # recogniser confidence per word, 0..1
    duration_s: float = 0.0  # length of the decoded audio
    language: str = "en"
    model: str = ""


@dataclass
class DeliveryMetric:
    """One delivery measurement, or "not_available" with the reason in `note`. Never a verdict."""

    signal: str  # speaking_pace | long_pauses | filler_words | volume | pitch
    status: str  # measured | not_available
    value: float | str | None = None
    unit: str = ""
    note: str = ""
    details: dict = field(default_factory=dict)


@dataclass
class DeliveryReport:
    metrics: list[DeliveryMetric]
    speaking_s: float = 0.0
    mean_word_confidence: float | None = None


@dataclass
class GazeFrame:
    """Approximate gaze estimate for one camera frame (a visual observation only)."""

    face_detected: bool
    direction: str | None = None  # toward_screen | left | right | up | down
    horizontal_deg: float = 0.0  # + = toward the image's right (the candidate's own left)
    vertical_deg: float = 0.0  # + = up
    confidence: float = 0.0  # heuristic 0..1, not a calibrated probability
    reason: str = ""  # why there is no estimate (no face, too small, head turned, blurry)
    model_spread_deg: float = 0.0  # disagreement between the ensemble's models


@dataclass
class GazeResult:
    """Combined estimate for a short frame sequence."""

    direction: str | None  # None when no face was found in any frame
    confidence: float
    horizontal_deg: float = 0.0
    vertical_deg: float = 0.0
    frames: list[GazeFrame] = field(default_factory=list)
    face_detected: bool = False
    model: str = ""


@dataclass
class KeyPointResult:
    """One reference key point checked against the answer with the NLI model."""

    text: str
    level: str  # "core" | "advanced" | "star"
    covered: bool
    entailment: float  # highest P(entailment) over the answer passages checked
    contradiction: float  # highest P(contradiction) over the same passages
    conflict: bool = False  # the answer appears to contradict this point
    evidence: str = ""  # answer passage with the highest entailment (or contradiction, for a conflict)
    display: str = ""  # the point as shown to the candidate (second person for behavioural points)


@dataclass
class AnswerScore:
    """Content of one answer compared with the question and its reference key points.

    relevance: 0-1, from the cosine similarity of question and answer embeddings, scaled with the
    calibration. completeness: share of core key points the answer states (None without a rubric).
    knowledge_level: "limited" | "basic" | "intermediate" | "advanced" (technical questions only).
    """

    kind: str  # "technical" | "behavioural" | "unknown" (no rubric for this question)
    relevance: float
    on_topic: bool | None  # None: not checked (follow-up questions)
    completeness: float | None = None
    depth: float | None = None  # share of advanced key points stated
    correctness: float | None = None  # 1 - share of key points the answer appears to contradict
    knowledge_level: str | None = None
    key_points: list[KeyPointResult] = field(default_factory=list)
    star: list[KeyPointResult] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    model: str = ""


@dataclass
class TextEmotionResult:
    """Experimental: emotions expressed in the wording of a transcript.

    Not a measure of knowledge, correctness, confidence, anxiety, passion or job suitability.
    """
    labels: list[str]          # labels at or above the threshold, highest score first (may be empty)
    scores: dict[str, float]   # probability for every label
    top_label: str
    top_score: float
    threshold: float           # global (fallback) detection threshold
    chunks: int = 1            # number of text windows a long transcript was split into
    model: str = ""
    thresholds: dict[str, float] = field(default_factory=dict)  # per-label detection thresholds


@dataclass
class Observation:
    """A measured signal plus a neutral, plain-language note. Never a verdict about the person."""
    signal: str
    value: float | str
    note: str
