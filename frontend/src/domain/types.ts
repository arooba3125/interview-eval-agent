// Mirrors backend/app/schemas. Keep these in sync.

export interface SessionCreate { // the data sent to start a session
  job_role: string; // the chosen job role
  experience_level: string; // the chosen level
  interview_type: string; // the chosen kind of interview
  consent_audio_analysis: boolean; // does the user allow sound analysis?
  consent_video_analysis: boolean; // does the user allow camera analysis?
  /** CV or job description used to choose the questions. Never stored with the session. */
  profile_text?: string; // the CV (Curriculum Vitae) or job text
  /** Let Gemini write the questions (role, level and CV text are sent to Google). */
  use_gemini?: boolean; // should Gemini write the questions?
  /** Ask a follow-up after an answer when there is something worth asking. */
  follow_ups?: boolean; // are follow-up questions wanted?
  /** Let Gemini write the follow-ups: the text of each answer is sent to Google. Off unless chosen. */
  gemini_follow_ups?: boolean; // may Gemini write the follow-ups?
  interviewer?: Interviewer; // the interviewer style
} // end of SessionCreate

export interface Session { // one practice session
  id: string; // its id
  job_role: string; // the job role
  experience_level: string; // the level
  interview_type: string; // the kind of interview
  consent_video_analysis: boolean; // is camera analysis allowed?
  /**
   * "gemini": questions written by Gemini for the role (and CV); "profile": built-in questions matched
   * to a CV or job description; "bank": built-in questions for the role.
   */
  question_source?: "gemini" | "profile" | "bank"; // where the questions come from
  /** Sessions from this version continue until the candidate ends them (no fixed number of questions). */
  open_ended?: boolean; // does it run until the user ends it?
  /** Who writes follow-up questions; absent when they are off. */
  follow_ups?: "local" | "gemini"; // who writes the follow-ups
  /** How questions are asked; absent in sessions from older versions (balanced). */
  interviewer?: Interviewer; // the interviewer style
  /** This session repeats one question from an earlier report. */
  is_retry?: boolean; // is it a repeat of one question?
  /** Why the questions are not personalised although a CV or job description was given. */
  question_note?: string; // a note about the questions
} // end of Session

export interface Question { // one interview question
  id: string; // its id
  text: string; // its text
  topic: string; // its topic
  index: number; // its number, starting at 1
  /** Number of questions in the session, or null when it continues until the candidate ends it. */
  total: number | null; // how many questions there are
  /** The CV or job-description detail this question is about, if any. */
  reason?: string; // why it was chosen
  /** Reference key points of a generated question (built-in questions have theirs on the server). */
  key_points?: KeyPoints; // the points a good answer has
  source?: "gemini" | "bank"; // who wrote it
  /** Text of the question this one follows up on. */
  follow_up_to?: string; // the question before it, for follow-ups
} // end of Question

/** Key points a good answer would state, in the backend's rubric format. */
export interface KeyPoints { // the points a good answer has
  kind: "technical" | "behavioural"; // the kind of question
  core: string[]; // the most important points
  advanced: string[]; // extra points for a deeper answer
  /** Scored without the STAR, knowledge level and on-topic checks, which need a complete answer. */
  follow_up?: boolean; // is it for a follow-up question?
} // end of KeyPoints

export interface LabelScore { // a label with its score
  label: string; // the name
  score: number; // the score
} // end of LabelScore

/**
 * Experimental text emotion analysis (POST /analysis/text-emotion). Describes emotions
 * expressed in the wording only: not knowledge, correctness, confidence, anxiety, passion
 * or job suitability.
 */
export interface TextEmotionResult { // the result of the text emotion model
  analysis_type: "experimental_text_emotion"; // the kind of analysis
  experimental: true; // marked as experimental
  notice: string; // a warning text for the user
  /** Labels at or above the threshold, highest first. May be empty. */
  detected_labels: string[]; // the emotions that were found
  /** Probability (0..1) for every label. */
  scores: Record<string, number>; // the chance of every emotion
  top_label: LabelScore; // the strongest emotion
  /** Global fallback threshold. */
  threshold: number; // the general cut-off
  /** Per-label detection thresholds tuned on validation data (older responses may omit it). */
  thresholds?: Record<string, number>; // a cut-off for each emotion
  chunks: number; // in how many parts the text was split
  model: string; // the name of the model
} // end of TextEmotionResult

/**
 * Response of POST /api/v1/analysis/transcribe: a machine transcription of the recording,
 * made by a local Whisper model. It records what was said; it assesses nothing.
 */
/** One delivery measurement from the actual recording, or "not_available" with the reason. */
/** One reference key point checked against the answer (POST /analysis/answer-score). */
export interface KeyPointScore { // the result for one key point
  text: string; // the point itself
  /** The point as shown to the candidate. */
  display: string; // the text shown to the user
  level: "core" | "advanced" | "star"; // how important it is
  covered: boolean; // was it mentioned in the answer?
  conflict: boolean; // does the answer say the opposite?
  entailment: number; // chance that the answer states it
  contradiction: number; // chance that the answer contradicts it
  /** The part of the answer that states (or appears to contradict) the point. */
  evidence: string; // the sentence that shows it
} // end of KeyPointScore

/** Why the model decided about one key point (POST /analysis/explain-point). */
export interface PointExplanation { // why the model decided so
  decision: "entailment" | "contradiction"; // the decision that is explained
  probability: number; // how sure the model was
  /** The words of the quoted passage. Weight is relative to the strongest word, -1 to 1. */
  words: { text: string; weight: number }[]; // each word with its influence
} // end of PointExplanation

/** Answer content compared with the question's reference key points. */
export interface AnswerScoreResult { // the score of one answer
  analysis_type: "answer_score"; // the kind of analysis
  notice: string; // a note for the user
  kind: "technical" | "behavioural" | "unknown"; // the kind of question
  relevance: number; // how close the answer is to the question
  /** null: not checked (follow-up questions). */
  on_topic: boolean | null; // does the answer fit the question?
  completeness: number | null; // share of main points covered
  depth: number | null; // share of extra points covered
  correctness: number | null; // share without contradictions
  knowledge_level: "limited" | "basic" | "intermediate" | "advanced" | null; // the estimated knowledge level
  key_points: KeyPointScore[]; // the result of each key point
  star: KeyPointScore[]; // the result of each STAR part (Situation, Task, Action, Result)
  suggestions: string[]; // advice for the user
  model: string; // the names of the models
} // end of AnswerScoreResult

export interface DeliveryMetric { // one measurement of how the user spoke
  signal: "speaking_pace" | "long_pauses" | "filler_words" | "volume" | "pitch"; // what was measured
  status: "measured" | "not_available"; // did the measurement work?
  /** Null when status is "not_available": never an estimate. */
  value: number | string | null; // the measured value
  unit: string; // its unit
  /** Plain-language description, or "Could not calculate: <reason>". */
  note: string; // an explanation in words
  details: Record<string, unknown>; // extra details
} // end of DeliveryMetric

/** Delivery measurements returned with the transcript (POST /analysis/transcribe). */
export interface DeliveryMeasurements { // all measurements of one answer
  analysis_type: "measured_delivery"; // the kind of analysis
  metrics: DeliveryMetric[]; // the list of measurements
  speaking_s: number; // seconds spoken
  mean_word_confidence: number | null; // how sure Whisper was about the words
  notice: string; // a note for the user
} // end of DeliveryMeasurements

export interface TranscriptionResult { // the result of speech to text
  /** Empty when no speech was detected. */
  transcript: string; // the text that was spoken
  speech_detected: boolean; // was there any speech?
  duration_s: number; // length of the recording in seconds
  language: string; // the language
  words: { word: string; start_s: number; end_s: number }[]; // every word with start and end time
  model: string; // the name of the model
  processed_locally: boolean; // did it run on this computer?
  notice: string; // a note for the user
  /** Pace, long pauses, filler words and volume change measured from the same recording. */
  delivery: DeliveryMeasurements | null; // how the user spoke
} // end of TranscriptionResult

export type GazeDirection = "toward_screen" | "left" | "right" | "up" | "down"; // the five directions of the eyes

/**
 * Response of POST /api/v1/analysis/gaze: an approximate visual observation of where the eyes
 * point, from a few camera frames analysed locally. Not a psychological or candidate assessment.
 */
export interface GazeResult { // the result of the eye direction model
  analysis_type: "approximate_gaze_direction"; // the kind of analysis
  /** Null when no face was found in any frame. */
  direction: GazeDirection | null; // the direction, or null without a face
  /** 0..1 heuristic (agreement across frames), not a calibrated probability. */
  confidence: number; // how well the pictures agree
  horizontal_deg: number; // angle to the side, in degrees
  vertical_deg: number; // angle up or down, in degrees
  face_detected: boolean; // was a face found?
  frames_received: number; // how many pictures were sent
  model: string; // the name of the model
  processed_locally: boolean; // did it run on this computer?
  frames_stored: boolean; // were the pictures saved?
  notice: string; // a note for the user
  license: string; // the licence of the model
} // end of GazeResult

// ---------------------------------------------------------------------------
// Frontend-only types. The backend has no equivalent yet.
// ---------------------------------------------------------------------------

export type ExperienceLevel = "intern" | "junior" | "mid" | "senior"; // the allowed levels
export type InterviewType = "technical" | "behavioural" | "mixed"; // the allowed kinds of interview
export type Interviewer = "balanced" | "friendly" | "strict" | "expert"; // the allowed interviewer styles

/** What the candidate picks on the setup form, before consent is given. */
export interface InterviewConfig { // the choices on the setup page
  job_role: string; // the job role
  experience_level: ExperienceLevel; // the level
  interview_type: InterviewType; // the kind of interview
  /** Optional CV or job description, to choose matching questions. Kept for this tab only. */
  profile_text?: string; // the CV (Curriculum Vitae) or job text
  /** Let Gemini write the questions, when it is set up on the backend. */
  use_gemini?: boolean; // should Gemini write the questions?
  follow_ups?: boolean; // are follow-up questions wanted?
  gemini_follow_ups?: boolean; // may Gemini write the follow-ups?
  interviewer?: Interviewer; // the interviewer style
} // end of InterviewConfig

/**
 * One answered question, kept for the final report. Only live results are stored: no audio,
 * no camera frames and no transcript text. Records saved by older versions may carry other
 * fields (such as sample feedback); they are ignored and never shown.
 */
export interface QuestionResult { // one answered question with its results
  question: Question; // the question
  answer_duration_s: number; // the length of the answer in seconds
  answered_at: string; // when it was answered
  /**
   * Delivery measured from the actual recording (numbers and notes only).
   * null = could not be measured; absent = saved by an older version.
   */
  measured_delivery?: DeliveryMeasurements | null; // how the user spoke
  /** Experimental text emotion output for the reviewed transcript; null = did not run or failed. */
  text_emotion?: TextEmotionResult | null; // the emotions in the wording
  /** Answer-content score for the reviewed transcript; null = did not run or failed. */
  answer_score?: AnswerScoreResult | null; // the score of the content
  /** Background analysis job on the backend (answers are analysed while the interview goes on). */
  analysis_job_id?: string; // the id of the analysis on the server
  /** pending: still being analysed; done: results above are final; error / lost: see analysis_error. */
  analysis_status?: AnalysisStatus; // how far the analysis is
  analysis_error?: string; // the error text, if it failed
} // end of QuestionResult

export type AnalysisStatus = "pending" | "done" | "error" | "lost"; // the possible states of an analysis

/** GET /analysis/answers/{id}: progress and results of one answer analysed in the background. */
export interface AnswerJob { // the state of one analysis on the server
  job_id: string; // its id
  status: "queued" | "processing" | "done" | "error"; // how far it is
  step: "transcription" | "answer_score" | "text_emotion" | null; // which step is running now
  answers_ahead: number; // how many answers are waiting before it
  transcription: TranscriptionResult | null; // speech to text result
  answer_score: AnswerScoreResult | null; // score of the content
  text_emotion: TextEmotionResult | null; // emotions in the wording
  errors: Partial<Record<"transcription" | "answer_score" | "text_emotion", string>>; // an error text for each step that failed
} // end of AnswerJob

/**
 * A practice session as the browser remembers it (localStorage). Used for the
 * report and the previous-sessions list until the backend stores sessions.
 */
export interface SessionRecord { // one session saved in the browser
  session: Session; // the session itself
  camera_enabled: boolean; // was the camera on?
  started_at: string; // when it started
  completed_at: string | null; // when it ended, or null
  results: QuestionResult[]; // all answered questions
} // end of SessionRecord
