// Mirrors backend/app/schemas. Keep these in sync.

export interface SessionCreate {
  job_role: string;
  experience_level: string;
  interview_type: string;
  consent_audio_analysis: boolean;
  consent_video_analysis: boolean;
  /** CV or job description used to choose the questions. Never stored with the session. */
  profile_text?: string;
  /** Let Gemini write the questions (role, level and CV text are sent to Google). */
  use_gemini?: boolean;
  /** Ask a follow-up after an answer when there is something worth asking. */
  follow_ups?: boolean;
  /** Let Gemini write the follow-ups: the text of each answer is sent to Google. Off unless chosen. */
  gemini_follow_ups?: boolean;
  interviewer?: Interviewer;
}

export interface Session {
  id: string;
  job_role: string;
  experience_level: string;
  interview_type: string;
  consent_video_analysis: boolean;
  /**
   * "gemini": questions written by Gemini for the role (and CV); "profile": built-in questions matched
   * to a CV or job description; "bank": built-in questions for the role.
   */
  question_source?: "gemini" | "profile" | "bank";
  /** Sessions from this version continue until the candidate ends them (no fixed number of questions). */
  open_ended?: boolean;
  /** Who writes follow-up questions; absent when they are off. */
  follow_ups?: "local" | "gemini";
  /** How questions are asked; absent in sessions from older versions (balanced). */
  interviewer?: Interviewer;
  /** This session repeats one question from an earlier report. */
  is_retry?: boolean;
  /** Why the questions are not personalised although a CV or job description was given. */
  question_note?: string;
}

export interface Question {
  id: string;
  text: string;
  topic: string;
  index: number;
  /** Number of questions in the session, or null when it continues until the candidate ends it. */
  total: number | null;
  /** The CV or job-description detail this question is about, if any. */
  reason?: string;
  /** Reference key points of a generated question (built-in questions have theirs on the server). */
  key_points?: KeyPoints;
  source?: "gemini" | "bank";
  /** Text of the question this one follows up on. */
  follow_up_to?: string;
}

/** Key points a good answer would state, in the backend's rubric format. */
export interface KeyPoints {
  kind: "technical" | "behavioural";
  core: string[];
  advanced: string[];
  /** Scored without the STAR, knowledge level and on-topic checks, which need a complete answer. */
  follow_up?: boolean;
}

export interface LabelScore {
  label: string;
  score: number;
}

/**
 * Experimental text emotion analysis (POST /analysis/text-emotion). Describes emotions
 * expressed in the wording only: not knowledge, correctness, confidence, anxiety, passion
 * or job suitability.
 */
export interface TextEmotionResult {
  analysis_type: "experimental_text_emotion";
  experimental: true;
  notice: string;
  /** Labels at or above the threshold, highest first. May be empty. */
  detected_labels: string[];
  /** Probability (0..1) for every label. */
  scores: Record<string, number>;
  top_label: LabelScore;
  /** Global fallback threshold. */
  threshold: number;
  /** Per-label detection thresholds tuned on validation data (older responses may omit it). */
  thresholds?: Record<string, number>;
  chunks: number;
  model: string;
}

/**
 * Response of POST /api/v1/analysis/transcribe: a machine transcription of the recording,
 * made by a local Whisper model. It records what was said; it assesses nothing.
 */
/** One delivery measurement from the actual recording, or "not_available" with the reason. */
/** One reference key point checked against the answer (POST /analysis/answer-score). */
export interface KeyPointScore {
  text: string;
  /** The point as shown to the candidate. */
  display: string;
  level: "core" | "advanced" | "star";
  covered: boolean;
  conflict: boolean;
  entailment: number;
  contradiction: number;
  /** The part of the answer that states (or appears to contradict) the point. */
  evidence: string;
}

/** Why the model decided about one key point (POST /analysis/explain-point). */
export interface PointExplanation {
  decision: "entailment" | "contradiction";
  probability: number;
  /** The words of the quoted passage. Weight is relative to the strongest word, -1 to 1. */
  words: { text: string; weight: number }[];
}

/** Answer content compared with the question's reference key points. */
export interface AnswerScoreResult {
  analysis_type: "answer_score";
  notice: string;
  kind: "technical" | "behavioural" | "unknown";
  relevance: number;
  /** null: not checked (follow-up questions). */
  on_topic: boolean | null;
  completeness: number | null;
  depth: number | null;
  correctness: number | null;
  knowledge_level: "limited" | "basic" | "intermediate" | "advanced" | null;
  key_points: KeyPointScore[];
  star: KeyPointScore[];
  suggestions: string[];
  model: string;
}

export interface DeliveryMetric {
  signal: "speaking_pace" | "long_pauses" | "filler_words" | "volume" | "pitch";
  status: "measured" | "not_available";
  /** Null when status is "not_available": never an estimate. */
  value: number | string | null;
  unit: string;
  /** Plain-language description, or "Could not calculate: <reason>". */
  note: string;
  details: Record<string, unknown>;
}

/** Delivery measurements returned with the transcript (POST /analysis/transcribe). */
export interface DeliveryMeasurements {
  analysis_type: "measured_delivery";
  metrics: DeliveryMetric[];
  speaking_s: number;
  mean_word_confidence: number | null;
  notice: string;
}

export interface TranscriptionResult {
  /** Empty when no speech was detected. */
  transcript: string;
  speech_detected: boolean;
  duration_s: number;
  language: string;
  words: { word: string; start_s: number; end_s: number }[];
  model: string;
  processed_locally: boolean;
  notice: string;
  /** Pace, long pauses, filler words and volume change measured from the same recording. */
  delivery: DeliveryMeasurements | null;
}

export type GazeDirection = "toward_screen" | "left" | "right" | "up" | "down";

/**
 * Response of POST /api/v1/analysis/gaze: an approximate visual observation of where the eyes
 * point, from a few camera frames analysed locally. Not a psychological or candidate assessment.
 */
export interface GazeResult {
  analysis_type: "approximate_gaze_direction";
  /** Null when no face was found in any frame. */
  direction: GazeDirection | null;
  /** 0..1 heuristic (agreement across frames), not a calibrated probability. */
  confidence: number;
  horizontal_deg: number;
  vertical_deg: number;
  face_detected: boolean;
  frames_received: number;
  model: string;
  processed_locally: boolean;
  frames_stored: boolean;
  notice: string;
  license: string;
}

// ---------------------------------------------------------------------------
// Frontend-only types. The backend has no equivalent yet.
// ---------------------------------------------------------------------------

export type ExperienceLevel = "intern" | "junior" | "mid" | "senior";
export type InterviewType = "technical" | "behavioural" | "mixed";
export type Interviewer = "balanced" | "friendly" | "strict" | "expert";

/** What the candidate picks on the setup form, before consent is given. */
export interface InterviewConfig {
  job_role: string;
  experience_level: ExperienceLevel;
  interview_type: InterviewType;
  /** Optional CV or job description, to choose matching questions. Kept for this tab only. */
  profile_text?: string;
  /** Let Gemini write the questions, when it is set up on the backend. */
  use_gemini?: boolean;
  follow_ups?: boolean;
  gemini_follow_ups?: boolean;
  interviewer?: Interviewer;
}

/**
 * One answered question, kept for the final report. Only live results are stored: no audio,
 * no camera frames and no transcript text. Records saved by older versions may carry other
 * fields (such as sample feedback); they are ignored and never shown.
 */
export interface QuestionResult {
  question: Question;
  answer_duration_s: number;
  answered_at: string;
  /**
   * Delivery measured from the actual recording (numbers and notes only).
   * null = could not be measured; absent = saved by an older version.
   */
  measured_delivery?: DeliveryMeasurements | null;
  /** Experimental text emotion output for the reviewed transcript; null = did not run or failed. */
  text_emotion?: TextEmotionResult | null;
  /** Answer-content score for the reviewed transcript; null = did not run or failed. */
  answer_score?: AnswerScoreResult | null;
  /** Background analysis job on the backend (answers are analysed while the interview goes on). */
  analysis_job_id?: string;
  /** pending: still being analysed; done: results above are final; error / lost: see analysis_error. */
  analysis_status?: AnalysisStatus;
  analysis_error?: string;
}

export type AnalysisStatus = "pending" | "done" | "error" | "lost";

/** GET /analysis/answers/{id}: progress and results of one answer analysed in the background. */
export interface AnswerJob {
  job_id: string;
  status: "queued" | "processing" | "done" | "error";
  step: "transcription" | "answer_score" | "text_emotion" | null;
  answers_ahead: number;
  transcription: TranscriptionResult | null;
  answer_score: AnswerScoreResult | null;
  text_emotion: TextEmotionResult | null;
  errors: Partial<Record<"transcription" | "answer_score" | "text_emotion", string>>;
}

/**
 * A practice session as the browser remembers it (localStorage). Used for the
 * report and the previous-sessions list until the backend stores sessions.
 */
export interface SessionRecord {
  session: Session;
  camera_enabled: boolean;
  started_at: string;
  completed_at: string | null;
  results: QuestionResult[];
}
